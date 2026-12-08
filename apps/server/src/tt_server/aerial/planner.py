"""Patrol planner, assisted mode (TRD §8: T-PAT-1..4, T-DRN-8, T-WX-2).

Priority = staleness (time since the last check ÷ the zone's interval; never checked counts as 2) + 2 for open alerts
in the zone (T-PAT-3) + 1 when groups are expected there now. A zone with an open alert raised since its last check
goes first (automatic re-inspection, F-ALT-7), and so does a zone an operator asked to re-inspect. Zones with no drone
check possible (no-fly, weather, night) are left out; night doesn't stop a drone with a thermal camera. A zone being
scanned by another patrol is not offered (no overlap).
"""
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..models.operations import Drone, Patrol, PlannerInstruction
from ..models.platform import Site
from ..perception.georef import distance_m
from ..perception.zones import zone_statuses
from . import search
from .patrols import site_point
from .profiles import profile_for

DEFAULT_ALT_M = 60.0  # well under the 120 m ceiling; sites can set settings.patrol.alt_m
DEFAULT_PITCH = -45.0
RETURN_MARGIN = 0.2  # keep 20 % of a full battery's flight time in hand


REINSPECT = 100.0


def _needs_reinspection(db: Session, site_id: uuid.UUID) -> dict:
    """zone_id → the newest open alert or re-inspect request there (when it was raised or asked for)."""
    rows = db.execute(text("""
        SELECT a.zone_id, max(greatest(a.first_seen, coalesce(r.at, a.first_seen))) raised
        FROM safety.alert a LEFT JOIN safety.alert_action r ON r.alert_id = a.id AND r.action = 'reinspect'
        WHERE a.site_id = :s AND a.zone_id IS NOT NULL AND a.status IN ('open', 'acknowledged', 'escalated')
        GROUP BY a.zone_id"""), {"s": site_id}).all()
    return {r.zone_id: r.raised for r in rows}


def priorities(db: Session, site_id: uuid.UUID, now: datetime, only: list | None = None,
               exclude: set | None = None, thermal: bool = False) -> list[dict]:
    rows = []
    alerts = _needs_reinspection(db, site_id)
    for z in zone_statuses(db, site_id, now):
        if z["status"] == "aerial_unavailable" and not (thermal and z["reason"] == "night"):
            continue
        if only and str(z["zone_id"]) not in {str(x) for x in only}:
            continue
        if exclude and z["zone_id"] in exclude:
            continue
        stale = 2.0 if z["last_check_at"] is None else \
            (now - z["last_check_at"]).total_seconds() / max(z["patrol_interval_s"], 60)
        score = stale + (2.0 if z["status"] == "alert" else 0) + (1.0 if z["expected"] else 0)
        raised = alerts.get(z["zone_id"])
        reinspect = raised is not None and (z["last_check_at"] is None or raised > z["last_check_at"])
        if reinspect:
            score += REINSPECT
        rows.append({**z, "priority": round(score, 2), "reinspect": reinspect})
    return sorted(rows, key=lambda r: -r["priority"])


def _busy_zones(db: Session, site_id: uuid.UUID, patrol_id: uuid.UUID) -> set:
    return set(db.scalars(select(PlannerInstruction.zone_id).join(Patrol, Patrol.id == PlannerInstruction.patrol_id)
                          .where(Patrol.site_id == site_id, Patrol.id != patrol_id, Patrol.status == "active",
                                 PlannerInstruction.status.in_(["issued", "scanning"]))).all())


def _target(db: Session, zone_id: uuid.UUID) -> tuple[float, float]:
    """Point on the trail nearest the middle of the zone (or the middle, if no trail crosses it): (lon, lat)."""
    r = db.execute(text("""
        SELECT ST_X(p) lon, ST_Y(p) lat FROM (
          SELECT coalesce(
            (SELECT ST_ClosestPoint(ST_Intersection(r.geom, z.geom), ST_Centroid(z.geom))
             FROM site_config.route_zone rz JOIN site_config.route r ON r.id = rz.route_id
             WHERE rz.zone_id = z.id AND ST_Intersects(r.geom, z.geom) LIMIT 1),
            ST_PointOnSurface(z.geom)) p
          FROM site_config.zone z WHERE z.id = :z) q"""), {"z": zone_id}).one()
    return r.lon, r.lat


def battery_advice(db: Session, patrol: Patrol, target: tuple[float, float] | None, scan_s: int,
                   now: datetime) -> dict:
    """Estimated minutes left and whether this instruction fits (T-PAT-4, T-WX-2). No live battery on the test drones,
    so this counts down from the level the pilot entered at the start."""
    drone = db.get(Drone, patrol.drone_id)
    prof = drone.capability_profile or profile_for(drone.model)
    full = float(prof.get("max_flight_min", 20))
    temp = (patrol.conditions or {}).get("temp_c")
    cold = float(prof.get("cold_factor", 0.8)) if temp is not None and float(temp) < 10 else 1.0
    start_min = (patrol.battery_start_pct or 100) / 100 * full * cold
    since = (patrol.conditions or {}).get("battery_at")
    since = datetime.fromisoformat(since) if since else patrol.started_at
    left = start_min - (now - since).total_seconds() / 60
    need = scan_s / 60
    base = site_point(db.get(Site, patrol.site_id))
    if target and base:
        d = distance_m(base[0], base[1], target[1], target[0])
        need += 2 * d / float(prof.get("cruise_ms", 6.0)) / 60
    margin = full * RETURN_MARGIN
    out = {"minutes_left": round(max(left, 0), 1), "minutes_needed": round(need, 1), "return_now": False,
           "reason": None, "cold": cold < 1}
    if left < margin:
        out.update(return_now=True, reason="Battery estimate is at the safety margin: return and land")
    elif left - need < margin:
        out.update(return_now=True, reason="Not enough battery for this zone and the way back: return and land")
    return out


def as_dict(db: Session, ins: PlannerInstruction, patrol: Patrol, now: datetime) -> dict:
    lon, lat = db.execute(text("SELECT ST_X(target), ST_Y(target) FROM aerial.planner_instruction WHERE id = :i"),
                          {"i": ins.id}).one()
    status = next((z for z in zone_statuses(db, patrol.site_id, now) if z["zone_id"] == ins.zone_id), None)
    origin = search.drone_origin(db, patrol, now)
    out = {"instruction_id": ins.id, "kind": ins.kind or "scan", "zone_id": ins.zone_id,
           "zone": status["label"] if status else "",
           "target": [lon, lat], "alt_m": ins.alt_m, "pitch_deg": ins.pitch_deg, "scan_s": ins.scan_s,
           "status": ins.status, "scan_started_at": ins.scan_started_at,
           "at_instructed_point": ins.at_instructed_point,
           "expected": [{"group_label": g["code"], "count": g["people"]} for g in (status or {}).get("groups", [])],
           "expected_total": (status or {}).get("expected", 0),
           "fly": search.fly_to(origin, lon, lat),
           "battery": battery_advice(db, patrol, (lon, lat), ins.scan_s, now)}
    if ins.kind == "search":
        radius = search.ring_radius_m(ins.search_ring or 1)
        prev = db.scalars(select(PlannerInstruction).where(
            PlannerInstruction.patrol_id == patrol.id, PlannerInstruction.kind == "search",
            PlannerInstruction.zone_id == ins.zone_id, PlannerInstruction.search_ring == (ins.search_ring or 1) - 1)
            .order_by(PlannerInstruction.created_at.desc())).first()
        out["search"] = {"ring": ins.search_ring, "radius_m": radius, "missing": ins.missing,
                         "points": search.ring_points(lon, lat, radius),
                         "previous_ring_seen": prev.people_seen if prev else None,
                         "last_known": search.last_known(db, (status or {}).get("groups", []), now, origin)}
    return out


def next_instruction(db: Session, patrol: Patrol, now: datetime | None = None) -> dict | None:
    now = now or datetime.now(UTC)
    current = db.scalars(select(PlannerInstruction).where(
        PlannerInstruction.patrol_id == patrol.id, PlannerInstruction.status.in_(["issued", "scanning"]))
        .order_by(PlannerInstruction.created_at)).first()
    if current is not None:
        return as_dict(db, current, patrol, now)
    drone = db.get(Drone, patrol.drone_id)
    thermal = bool((drone.capability_profile or profile_for(drone.model)).get("thermal"))
    queue = priorities(db, patrol.site_id, now, patrol.zone_ids or None, _busy_zones(db, patrol.site_id, patrol.id),
                       thermal=thermal)
    if not queue:
        return None
    z = queue[0]
    lon, lat = _target(db, z["zone_id"])
    cfg = ((db.get(Site, patrol.site_id).settings or {}).get("patrol") or {})
    scan_s = int(min(90, 30 + 10 * len(z["groups"])))
    ins = PlannerInstruction(patrol_id=patrol.id, zone_id=z["zone_id"],
                             target=func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326),
                             alt_m=float(cfg.get("alt_m", DEFAULT_ALT_M)),
                             pitch_deg=float(cfg.get("pitch_deg", DEFAULT_PITCH)), scan_s=scan_s, status="issued")
    db.add(ins)
    db.flush()
    return as_dict(db, ins, patrol, now)


def flight_plan(db: Session, site_id: uuid.UUID, drone: Drone, battery_pct: int, temp_c: float | None,
                now: datetime) -> dict:
    """Battery and flight-time plan for one flight (F-DRN-7): the zones that fit, in priority order, with the time
    each takes (fly there, scan) and the flight back, keeping 20 % of a full battery in hand. An estimate from the
    drone's rated flight time; the test drones report no live battery level."""
    prof = drone.capability_profile or profile_for(drone.model)
    full = float(prof.get("max_flight_min", 20))
    cold = float(prof.get("cold_factor", 0.8)) if temp_c is not None and temp_c < 10 else 1.0
    have = battery_pct / 100 * full * cold
    margin = full * RETURN_MARGIN
    speed = float(prof.get("cruise_ms", 6.0)) * 60  # metres per minute
    base = site_point(db.get(Site, site_id))
    pos = (base[1], base[0]) if base else None  # (lon, lat)
    used, zones = 0.0, []
    for z in priorities(db, site_id, now, thermal=bool(prof.get("thermal"))):
        lon, lat = _target(db, z["zone_id"])
        there = distance_m(pos[1], pos[0], lat, lon) / speed if pos else 0
        back = distance_m(base[0], base[1], lat, lon) / speed if base else 0
        scan = min(90, 30 + 10 * len(z["groups"])) / 60
        if used + there + scan + back > have - margin:
            break
        used += there + scan
        pos = (lon, lat)
        zones.append({"zone_id": z["zone_id"], "label": z["label"], "minutes": round(there + scan, 1),
                      "reinspect": z.get("reinspect", False)})
    back = distance_m(base[0], base[1], pos[1], pos[0]) / speed if base and pos else 0
    total = used + back
    return {"flight_min": round(have, 1), "safety_margin_min": round(margin, 1), "cold": cold < 1,
            "zones": zones, "planned_min": round(total, 1), "spare_min": round(have - margin - total, 1),
            "note": None if zones else "Not enough battery for even one zone and the way back"}
