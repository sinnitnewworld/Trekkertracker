"""Zone checks and the drone-based rules (TRD §7.3: A1 count, A11 crowding, visual A5, A2/A7 from detections).

A zone check counts the people seen together in the zone during one scan (`count_people`); a person counts if the
AI was at least c sure of them at some point (`sure_tracks`). When the same scan was
also uploaded later with telemetry, the upload's observations are used instead of the live ones (T-TD-4).
Count mismatch on its own is shown on the zone (D36, T-EDGE-9) and is not an alert; the visual group-separation
alert (A5) needs the count to stay below expected for two valid checks in a row, and only on closed trails (D41).
"""
import uuid
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..models.operations import DetectionLabel, Observation, Patrol, PlannerInstruction, VideoSource, ZoneCheck
from ..models.platform import Site
from ..models.site_config import ConfigVersion, Zone
from ..rules.alerts import Candidate, upsert
from ..rules.engine import params
from .zones import VALID_COVERAGE, expected_presence, searching

COVERAGE = {"whole": 1.0, "most": 0.8, "part": 0.5}
UPLOAD_KINDS = ("upload", "upload_360")
SECOND_LOOK = "second_look"  # D80: the station's own slower look at its recording; counts ahead of live


def _published(db: Session, site_id: uuid.UUID) -> uuid.UUID | None:
    return db.scalar(select(ConfigVersion.id).where(ConfigVersion.site_id == site_id,
                                                    ConfigVersion.status == "published"))


def a1_conf(db: Session, site_id: uuid.UUID) -> float:
    v = _published(db, site_id)
    p = params(db, v, "A1") if v else None
    return float(p["conf"]) if p else 0.4


def best_observations(db: Session, ins: PlannerInstruction, conf: float) -> list[Observation]:
    """Person observations for a scan, in its zone, from the best source (an upload with telemetry beats live)."""
    rows = sure_tracks(not_rejected(db, db.scalars(select(Observation).where(
        Observation.instruction_id == ins.id, Observation.cls == "person",
        Observation.zone_id == ins.zone_id)).all()), conf)
    kinds = {vs.id: vs.kind for vs in db.scalars(select(VideoSource).where(
        VideoSource.id.in_({o.video_source_id for o in rows}))).all()} if rows else {}
    uploaded = [o for o in rows if kinds.get(o.video_source_id) in UPLOAD_KINDS]
    second = [o for o in rows if kinds.get(o.video_source_id) == SECOND_LOOK]
    return uploaded or second or rows


def not_rejected(db: Session, obs: list[Observation]) -> list[Observation]:
    """Drops every sighting of a person (track) that someone marked "not a person" on the review panel (D80)."""
    sources = {o.video_source_id for o in obs}
    if not sources:
        return obs
    bad = set(db.execute(select(Observation.video_source_id, Observation.track_id)
                         .join(DetectionLabel, DetectionLabel.observation_id == Observation.id)
                         .where(Observation.video_source_id.in_(sources), DetectionLabel.label == "incorrect")).all())
    return [o for o in obs if (o.video_source_id, o.track_id) not in bad]


def sure_tracks(obs: list[Observation], conf: float) -> list[Observation]:
    """Observations of people the AI was at least `conf` sure of at some point. Judged per person (track), not per
    frame: someone confirmed at 0.8 whose box was faint in one frame (turned away, half behind a tree) is still
    there in that frame, and dropping that frame made the count dip."""
    best: dict = {}
    for o in obs:
        k = (o.video_source_id, o.track_id if o.track_id is not None else o.id)
        best[k] = max(best.get(k, 0.0), o.confidence)
    return [o for o in obs if best[(o.video_source_id, o.track_id if o.track_id is not None else o.id)] >= conf]


def count_people(obs: list[Observation]) -> int:
    """How many people a scan saw: the most seen together in one frame, held for at least two frames.

    Not the number of tracks: the tracker starts a new track whenever it loses someone (the camera moved, they
    were hidden for a moment), so one person over a minute's scan can be several tracks, and the count came out
    too high. People are stored for whole frames (pipeline.STORE_EVERY_S), so a frame's observations are everyone
    the AI saw in it. "At least two frames" keeps one odd frame (a double box) from raising the count. Several
    video sources over the same zone show the same people, so the largest of them counts, not their sum.
    """
    best = 0
    by_source: dict = {}
    for o in obs:
        by_source.setdefault(o.video_source_id, {}).setdefault(o.frame_t, set()).add(
            o.track_id if o.track_id is not None else o.id)
    for frames in by_source.values():
        counts = sorted((len(ids) for ids in frames.values()), reverse=True)
        best = max(best, counts[1] if len(counts) > 1 else counts[0])
    return best


TRACKED_MIN_FRAMES = 3  # stored frames (about one a second) a person must be in to count as a different person


def count_tracked(obs: list[Observation]) -> int:
    """About how many different people a video showed (D82): the people (track ids) seen for about three seconds
    or more. The tracker gives someone lost and found again their old id (tracker.rejoin), so this is people, not
    sightings. Never less than `count_people`, the most seen together.

    An estimate for people to read ("about 32 different people tracked"). Headcount checks and alerts keep
    `count_people`: a count that is too high could hide a missing trekker, and joining tracks can't be certain
    in a crowd. Measured on 8 trek videos (docs/qa/detection-check-4.md): within the real count or a little
    over it for small groups; about 30% over in a dense camp crowd."""
    frames: dict = {}
    for o in obs:
        frames.setdefault((o.video_source_id, o.track_id if o.track_id is not None else o.id), set()).add(o.frame_t)
    per_source: dict = {}
    for (src, _), ts in frames.items():
        if len(ts) >= TRACKED_MIN_FRAMES:
            per_source[src] = per_source.get(src, 0) + 1
    # Several sources over the same place show the same people: the largest, not the sum (as count_people).
    return max(max(per_source.values(), default=0), count_people(obs) if obs else 0)



def zone_check_for_instruction(db: Session, ins: PlannerInstruction, now: datetime | None = None) -> ZoneCheck | None:
    """Writes (or rewrites, after an upload) the zone check for a finished scan. None if the pilot was elsewhere."""
    if ins.status != "done" or not ins.at_instructed_point:
        return None
    patrol = db.get(Patrol, ins.patrol_id)
    obs = best_observations(db, ins, a1_conf(db, patrol.site_id))
    n = count_people(obs)
    coverage = ins.coverage_fraction if ins.coverage_fraction is not None else COVERAGE["most"]
    checked_at = ins.done_at or now or datetime.now(UTC)
    zc = db.scalars(select(ZoneCheck).where(ZoneCheck.patrol_id == patrol.id, ZoneCheck.zone_id == ins.zone_id,
                                            ZoneCheck.checked_at == checked_at)).first()
    if zc is None:
        zc = ZoneCheck(site_id=patrol.site_id, zone_id=ins.zone_id, patrol_id=patrol.id, checked_at=checked_at,
                       people_count=n, coverage_fraction=coverage)
        db.add(zc)
    else:
        zc.people_count, zc.coverage_fraction = n, coverage
    db.flush()
    run_rules(db, patrol.site_id, ins.zone_id, obs, n, checked_at)
    return zc


def manual_check(db: Session, site_id: uuid.UUID, zone_id: uuid.UUID, video_source_id: uuid.UUID,
                 start: datetime, end: datetime, coverage: float, patrol_id: uuid.UUID | None) -> ZoneCheck:
    """Tier 1 manual tag (T-DRN-2): the pilot or operator says which zone a stretch of footage showed."""
    conf = a1_conf(db, site_id)
    obs = sure_tracks(not_rejected(db, db.scalars(select(Observation).where(
        Observation.video_source_id == video_source_id, Observation.cls == "person",
        Observation.frame_t >= start, Observation.frame_t <= end)).all()), conf)
    for o in obs:
        if o.zone_id is None:
            o.zone_id = zone_id
    n = count_people(obs)
    zc = ZoneCheck(site_id=site_id, zone_id=zone_id, patrol_id=patrol_id, checked_at=end, people_count=n,
                   coverage_fraction=coverage)
    db.add(zc)
    db.flush()
    run_rules(db, site_id, zone_id, obs, n, end)
    return zc


def _trail_length_in_zone_m(db: Session, zone_id: uuid.UUID) -> float:
    return float(db.scalar(text("""
        SELECT coalesce(max(ST_Length(geography(ST_Intersection(r.geom, z.geom)))), 0)
        FROM site_config.zone z JOIN site_config.route_zone rz ON rz.zone_id = z.id
        JOIN site_config.route r ON r.id = rz.route_id WHERE z.id = :z"""), {"z": zone_id}) or 0)


def run_rules(db: Session, site_id: uuid.UUID, zone_id: uuid.UUID, obs: list[Observation], count: int,
              now: datetime) -> list[dict]:
    v = _published(db, site_id)
    if v is None:
        return []
    zone = db.get(Zone, zone_id)
    cands: list[Candidate] = []
    # A11 crowding: people per 100 m of trail in the zone.
    p11 = params(db, v, "A11")
    length = _trail_length_in_zone_m(db, zone_id)
    if p11 and length > 0 and count / (length / 100) > p11["per_100m"]:
        cands.append(Candidate("A11", "warning", f"crowding:{zone_id}",
                               f"Crowding in {zone.label}: {count} people on {int(length)} m of trail",
                               zone_id=zone_id))
    # Visual A5: fewer than expected in N valid checks in a row (closed trails only).
    p5 = params(db, v, "A5")
    site = db.get(Site, site_id)
    if p5 and site.trail_mode == "closed":
        expected = expected_presence(db, site_id, now).get(zone_id, {}).get("expected", 0)
        recent = db.scalars(select(ZoneCheck).where(ZoneCheck.zone_id == zone_id, ZoneCheck.checked_at <= now)
                            .order_by(ZoneCheck.checked_at.desc()).limit(int(p5["checks_in_a_row"]))).all()
        if expected and len(recent) == int(p5["checks_in_a_row"]) and all(
                c.coverage_fraction >= VALID_COVERAGE and c.people_count < expected for c in recent):
            cands.append(Candidate("A5", "warning", f"separation_visual:{zone_id}",
                                   f"{zone.label}: {recent[0].people_count} seen, {expected} expected, "
                                   f"{len(recent)} checks in a row", zone_id=zone_id))
    # A7 and A2 from placed detections, after their error radius (T-GEO-3).
    p7, p2 = params(db, v, "A7"), params(db, v, "A2")
    latest: dict = {}
    for o in obs:
        if o.geom is not None:
            latest[(o.video_source_id, o.track_id)] = o
    for o in latest.values():
        radius = o.error_radius_m or 0
        if p7:
            area = db.execute(text("""
                SELECT a.id, a.label FROM site_config.map_area a, perception.observation o
                WHERE o.id = :o AND a.config_version_id = :v AND a.kind = 'restricted'
                  AND ST_Contains(a.geom, o.geom)
                  AND ST_Distance(geography(ST_ExteriorRing(a.geom)), geography(o.geom)) > :r LIMIT 1"""),
                {"o": o.id, "v": v, "r": radius}).first()
            if area:
                lon, lat = _xy(db, o)
                cands.append(Candidate("A7", "critical", f"restricted_visual:{area.id}",
                                       f"Person seen inside {area.label} (from drone)", lon=lon, lat=lat,
                                       zone_id=zone_id, confidence=o.confidence))
        # Open trails (T-SITE-2): people off the path are normal, so drone off-trail alerts only run in a zone that
        # is being searched. GPS-based off-trail alerts are unaffected.
        if p2 and (site.trail_mode == "closed" or searching(site, zone_id, now)):
            row = db.execute(text("""
                SELECT min(ST_Distance(geography(s.geom), geography(o.geom)) - s.corridor_width_m) off
                FROM site_config.route_segment s JOIN site_config.route r ON r.id = s.route_id,
                     perception.observation o
                WHERE o.id = :o AND r.config_version_id = :v"""), {"o": o.id, "v": v}).first()
            allowed = db.scalar(text("""SELECT 1 FROM site_config.map_area a, perception.observation o
                WHERE o.id = :o AND a.config_version_id = :v AND a.kind IN ('allowed', 'populated')
                  AND ST_Contains(a.geom, o.geom) LIMIT 1"""), {"o": o.id, "v": v})
            if row and row.off is not None and not allowed and row.off - radius > p2["extra_m"]:
                lon, lat = _xy(db, o)
                cands.append(Candidate("A2", "warning", f"offroute_visual:{zone_id}",
                                       f"Person seen about {int(row.off)} m off the trail in {zone.label} (from drone)",
                                       lon=lon, lat=lat, zone_id=zone_id, confidence=o.confidence))
    out = []
    for c in cands:
        alert, created = upsert(db, site_id, c, now)
        out.append({"alert_id": alert.id, "rule": c.rule, "created": created})
    return out


def _xy(db: Session, o: Observation) -> tuple[float, float]:
    r = db.execute(text("SELECT ST_X(geom), ST_Y(geom) FROM perception.observation WHERE id = :o"), {"o": o.id}).one()
    return r[0], r[1]
