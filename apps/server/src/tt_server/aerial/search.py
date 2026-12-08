"""Search for people a scan did not find, and "fly here" leads for the pilot.

When a finished scan counts fewer people than are expected in the zone, the planner keeps the pilot on that zone with
a widening search: ring 1 is a circle of 50 m round the group's last known position (or the scan point), and each ring
after that is twice as wide, up to 400 m. It goes on, ring by ring, until the pilot says the people were found, stops
the search, or the battery estimate says to come back. A search that ends without the people being found raises a
warning for the control room, so nobody assumes they turned up.

Leads are the things worth flying to: a possible fall (person lying down) and a group seen apart from itself, each with
the bearing and distance from where the drone last was. The pilot answers "Found them" or "Not here"; both answers are
kept as labels on the detection (F-AI-9) and are never used to retrain anything automatically.
"""
import math
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..models.operations import (Alert, DetectionLabel, Observation, Patrol, PlannerInstruction, TelemetrySample,
                                 VideoSource)
from ..models.platform import Site
from ..perception.detector import iou_of
from ..perception.georef import distance_m
from ..perception.hazards import FALL
from ..rules.alerts import Candidate, upsert
from .patrols import site_point

RING_BASE_M = 50.0
RING_MAX_M = 400.0
FIX_MAX_AGE = timedelta(hours=2)  # older positions are not shown as "last known"
TELEMETRY_MAX_AGE = timedelta(minutes=10)
LEAD_WINDOW = timedelta(hours=2)
LEAD_MIN_CONF = 0.3  # falls below the alert threshold still get a card, marked as unsure
COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
EARTH_R = 6371008.8


def ring_radius_m(ring: int) -> float:
    return min(RING_BASE_M * 2 ** (ring - 1), RING_MAX_M)


def ring_scan_s(ring: int) -> int:
    return int(min(60 + 30 * ring, 180))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def compass(b: float) -> str:
    return COMPASS[int((b + 22.5) // 45) % 8]


def offset(lat: float, lon: float, dist_m: float, bearing: float) -> tuple[float, float]:
    """The point dist_m away on the given bearing: (lat, lon)."""
    d, b = dist_m / EARTH_R, math.radians(bearing)
    p1, l1 = math.radians(lat), math.radians(lon)
    p2 = math.asin(math.sin(p1) * math.cos(d) + math.cos(p1) * math.sin(d) * math.cos(b))
    l2 = l1 + math.atan2(math.sin(b) * math.sin(d) * math.cos(p1), math.cos(d) - math.sin(p1) * math.sin(p2))
    return math.degrees(p2), (math.degrees(l2) + 540) % 360 - 180


def ring_points(lon: float, lat: float, radius_m: float) -> list[dict]:
    """Eight points round the circle, clockwise from north: fly them in order, camera pointing outwards."""
    out = []
    for i, name in enumerate(COMPASS):
        plat, plon = offset(lat, lon, radius_m, i * 45)
        out.append({"compass": name, "lon": round(plon, 6), "lat": round(plat, 6)})
    return out


def fly_to(origin: dict | None, lon: float | None, lat: float | None) -> dict | None:
    if origin is None or lon is None or lat is None:
        return None
    b = bearing_deg(origin["lat"], origin["lon"], lat, lon)
    return {"bearing_deg": round(b), "compass": compass(b),
            "distance_m": round(distance_m(origin["lat"], origin["lon"], lat, lon))}


def drone_origin(db: Session, patrol: Patrol, now: datetime) -> dict | None:
    """Where the drone last was: its own telemetry if recent, else the last scan point, else the station."""
    t = db.execute(select(TelemetrySample.lat, TelemetrySample.lon, TelemetrySample.t)
                   .join(VideoSource, VideoSource.id == TelemetrySample.video_source_id)
                   .where(VideoSource.patrol_id == patrol.id, TelemetrySample.t >= now - TELEMETRY_MAX_AGE)
                   .order_by(TelemetrySample.t.desc()).limit(1)).first()
    if t is not None:
        return {"lat": t.lat, "lon": t.lon, "from": "drone", "at": t.t}
    p = db.execute(text("""
        SELECT ST_Y(target) lat, ST_X(target) lon, scan_started_at at FROM aerial.planner_instruction
        WHERE patrol_id = :p AND scan_started_at IS NOT NULL ORDER BY scan_started_at DESC LIMIT 1"""),
        {"p": patrol.id}).first()
    if p is not None:
        return {"lat": p.lat, "lon": p.lon, "from": "scan_point", "at": p.at}
    base = site_point(db.get(Site, patrol.site_id))
    if base:
        return {"lat": base[0], "lon": base[1], "from": "station", "at": None}
    return None


def last_known(db: Session, groups: list[dict], now: datetime, origin: dict | None) -> list[dict]:
    """Each group's newest position fix (from anyone in it) in the last two hours. Group code only: no names."""
    out = []
    for g in groups:
        r = db.execute(text("""
            SELECT ST_X(f.geom) lon, ST_Y(f.geom) lat, f.fixed_at, f.source FROM tracking.position_fix f
            WHERE (f.group_id = :g OR f.trekker_id IN (SELECT id FROM identity.trekker WHERE group_id = :g))
              AND f.fixed_at >= :since
            ORDER BY f.fixed_at DESC LIMIT 1"""), {"g": g["group_id"], "since": now - FIX_MAX_AGE}).first()
        if r is None:
            out.append({"group_label": g["code"], "people": g["people"], "lon": None, "lat": None, "at": None,
                        "age_min": None, "source": None, "fly": None})
            continue
        out.append({"group_label": g["code"], "people": g["people"], "lon": r.lon, "lat": r.lat, "at": r.fixed_at,
                    "age_min": round((now - r.fixed_at).total_seconds() / 60), "source": r.source,
                    "fly": fly_to(origin, r.lon, r.lat)})
    return out


def target_of(db: Session, ins: PlannerInstruction) -> tuple[float, float]:
    """(lon, lat)"""
    r = db.execute(text("SELECT ST_X(target) lon, ST_Y(target) lat FROM aerial.planner_instruction WHERE id = :i"),
                   {"i": ins.id}).one()
    return r.lon, r.lat


def start_search(db: Session, patrol: Patrol, scan: PlannerInstruction, missing: int, known: list[dict],
                 now: datetime) -> PlannerInstruction:
    """Ring 1 round the freshest last known position of the zone's groups, or round the scan point."""
    fixes = [k for k in known if k["lon"] is not None]
    if fixes:
        best = max(fixes, key=lambda k: k["at"])
        lon, lat = best["lon"], best["lat"]
    else:
        lon, lat = target_of(db, scan)
    ins = PlannerInstruction(patrol_id=patrol.id, zone_id=scan.zone_id,
                             target=func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326), alt_m=scan.alt_m,
                             pitch_deg=scan.pitch_deg, scan_s=ring_scan_s(1), status="issued", kind="search",
                             search_ring=1, missing=missing)
    db.add(ins)
    db.flush()
    return ins


def next_ring(db: Session, prev: PlannerInstruction) -> PlannerInstruction:
    lon, lat = target_of(db, prev)
    ring = (prev.search_ring or 1) + 1
    ins = PlannerInstruction(patrol_id=prev.patrol_id, zone_id=prev.zone_id,
                             target=func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326), alt_m=prev.alt_m,
                             pitch_deg=prev.pitch_deg, scan_s=ring_scan_s(ring), status="issued", kind="search",
                             search_ring=ring, missing=prev.missing)
    db.add(ins)
    db.flush()
    return ins


def unresolved(db: Session, patrol: Patrol, ins: PlannerInstruction, zone_label: str, why: str,
               now: datetime) -> Alert:
    """The search stopped and the missing people were not confirmed found: tell the control room."""
    lon, lat = target_of(db, ins)
    n = ins.missing or 0
    who = "1 person" if n == 1 else f"{n} people"
    alert, _ = upsert(db, patrol.site_id, Candidate(
        "A5", "warning", f"search_unresolved:{ins.zone_id}",
        f"Drone search in {zone_label or 'a zone'} stopped ({why}): {who} still not seen",
        lon=lon, lat=lat, zone_id=ins.zone_id), now)
    return alert


def _answered(db: Session, patrol: Patrol) -> tuple[set, set]:
    rows = db.execute(select(DetectionLabel.observation_id, DetectionLabel.alert_id).where(
        DetectionLabel.site_id == patrol.site_id, DetectionLabel.at >= patrol.started_at,
        DetectionLabel.note.like("pilot:%"))).all()
    return {r.observation_id for r in rows if r.observation_id}, {r.alert_id for r in rows if r.alert_id}


def leads(db: Session, patrol: Patrol, now: datetime) -> dict:
    """Possible falls and separated groups worth flying to, nearest first, that the pilot has not answered yet."""
    origin = drone_origin(db, patrol, now)
    done_obs, done_alerts = _answered(db, patrol)
    out: list[dict] = []
    seen_evidence: set[str] = set()
    alerts = db.execute(
        select(Alert, func.ST_X(Alert.geom), func.ST_Y(Alert.geom)).where(
            Alert.site_id == patrol.site_id, Alert.rule.in_(["A4", "A5"]),
            Alert.status.in_(["open", "acknowledged", "escalated"]), Alert.last_seen >= now - LEAD_WINDOW)
        .order_by(Alert.last_seen.desc()).limit(20)).all()
    for a, lon, lat in alerts:
        seen_evidence.update(a.evidence_ids or [])  # its own detection is not shown again as a second card
        if a.id in done_alerts:
            continue
        if lon is None and a.zone_id is not None:
            lon, lat = db.execute(text("SELECT ST_X(ST_PointOnSurface(geom)), ST_Y(ST_PointOnSurface(geom)) "
                                       "FROM site_config.zone WHERE id = :z"), {"z": a.zone_id}).one()
        out.append({"kind": "alert", "id": a.id, "type": "fall" if a.rule == "A4" else "apart",
                    "title": a.title, "at": a.last_seen, "lon": lon, "lat": lat, "confidence": a.confidence,
                    "evidence_id": (a.evidence_ids or [None])[0], "zone_id": a.zone_id,
                    "fly": fly_to(origin, lon, lat)})
    obs = db.execute(
        select(Observation, func.ST_X(Observation.geom), func.ST_Y(Observation.geom))
        .join(VideoSource, VideoSource.id == Observation.video_source_id)
        .where(VideoSource.patrol_id == patrol.id, Observation.cls.in_(FALL),
               Observation.confidence >= LEAD_MIN_CONF, Observation.frame_t >= now - LEAD_WINDOW)
        .order_by(Observation.confidence.desc()).limit(200)).all()
    tracks: set = set()
    places: dict = {}  # video source -> boxes (fractions of the frame) already shown as a card
    for o, _lon, _lat in obs:  # sightings behind an alert card: the same person, so no second card for them
        if o.evidence_id and str(o.evidence_id) in seen_evidence:
            tracks.add((o.video_source_id, o.track_id if o.track_id is not None else o.id))
            if (box := _frac_box(o)) is not None:
                places.setdefault(o.video_source_id, []).append(box)
    for o, lon, lat in obs:
        key = (o.video_source_id, o.track_id if o.track_id is not None else o.id)
        if o.id in done_obs or key in tracks:
            continue
        # Each fall look (one every ~10 s) gets its own track, so the same person lying in the same place came
        # back as a new card every look: one card per place in the picture.
        box = _frac_box(o)
        if box is not None and any(iou_of(box, b) >= 0.3 for b in places.get(o.video_source_id, [])):
            continue
        tracks.add(key)
        if box is not None:
            places.setdefault(o.video_source_id, []).append(box)
        if lon is None and o.instruction_id is not None:
            lon, lat = target_of(db, db.get(PlannerInstruction, o.instruction_id))
        out.append({"kind": "observation", "id": o.id, "type": "fall", "title": "Possible person lying down",
                    "at": o.frame_t, "lon": lon, "lat": lat, "confidence": round(o.confidence, 2),
                    "evidence_id": o.evidence_id, "zone_id": o.zone_id, "placement": o.placement,
                    "error_radius_m": o.error_radius_m, "fly": fly_to(origin, lon, lat)})
    out.sort(key=lambda x: (x["fly"] is None, (x["fly"] or {}).get("distance_m", 0)))
    return {"from": origin, "leads": out[:10]}


def _frac_box(o: Observation) -> tuple[float, float, float, float] | None:
    if not o.bbox_px or not o.frame_w or not o.frame_h:
        return None
    x1, y1, x2, y2 = o.bbox_px
    return (x1 / o.frame_w, y1 / o.frame_h, x2 / o.frame_w, y2 / o.frame_h)


def answer_lead(db: Session, patrol: Patrol, kind: str, lead_id: uuid.UUID, answer: str,
                user_id: uuid.UUID) -> DetectionLabel | None:
    """Found them → the detection was right. Not here → unsure (the person may have moved, or it was wrong)."""
    obs = db.get(Observation, lead_id) if kind == "observation" else None
    alert = db.get(Alert, lead_id) if kind == "alert" else None
    target = obs or alert
    if target is None or target.site_id != patrol.site_id:
        return None
    if alert is not None and alert.evidence_ids:
        obs = db.scalars(select(Observation).where(
            Observation.evidence_id == uuid.UUID(alert.evidence_ids[0]))).first()
    found = answer == "found"
    lab = DetectionLabel(site_id=patrol.site_id, observation_id=lead_id if kind == "observation" else None,
                         alert_id=lead_id if kind == "alert" else None, label="correct" if found else "unsure",
                         note="pilot: found them here" if found else "pilot: not at this spot",
                         user_id=user_id, model_id=obs.model_id if obs else None,
                         model_version=obs.model_version if obs else None)
    db.add(lab)
    db.flush()
    return lab
