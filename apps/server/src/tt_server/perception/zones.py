"""Expected presence per zone and zone status (TRD §7.3, T-RULE-1, T-EDGE-9, T-EDGE-7, T-WX-4, T-MD-9).

Expected presence is worked out per group and summed per zone across every route and company (D40):
the group's place on its route comes from recent GPS, else its last checkpoint scan moved on at the planned pace,
else the plan from the trek start.
"""
import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..models.operations import Alert, NoFlyFlag, ZoneCheck
from ..models.people import Trek, TrekGroup, Trekker, TurnBack
from ..models.site_config import ConfigVersion, Zone
from ..rules.engine import ACTIVE, trek_start
from ..config import get_settings
from ..multiday import group_stages, has_stages
from .sun import is_night

GPS_RECENT = timedelta(minutes=30)
VALID_COVERAGE = 0.8  # a zone check counts for mismatch only if it covered most of the zone


def _fraction_of(db: Session, route_id: uuid.UUID, lon: float, lat: float) -> float:
    return float(db.scalar(text("SELECT ST_LineLocatePoint(geom, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)) "
                                "FROM site_config.route WHERE id = :r"), {"r": route_id, "lon": lon, "lat": lat}))


def group_fraction(db: Session, g: TrekGroup, trek: Trek, now: datetime) -> tuple[float, str]:
    """Where the group should be on its route now (0 = start, 1 = end), and how that was worked out."""
    fix = db.execute(text("""
        SELECT ST_X(geom) lon, ST_Y(geom) lat, fixed_at FROM tracking.position_fix
        WHERE (group_id = :g OR trekker_id IN (SELECT id FROM identity.trekker WHERE group_id = :g))
          AND fixed_at >= :since ORDER BY fixed_at DESC LIMIT 1"""), {"g": g.id, "since": now - GPS_RECENT}).first()
    if fix is not None:
        return _fraction_of(db, trek.route_id, fix.lon, fix.lat), "gps"
    if g.direction != "return" and has_stages(db, trek.id):
        return _stage_fraction(db, g, trek, now)
    start = trek_start(db, trek)
    per_min = 1.0 / max(trek.expected_duration_min, 1)
    if g.direction == "return":
        tb = db.scalars(select(TurnBack).where(TurnBack.new_group_id == g.id)).first()
        if tb is not None:
            at_turn = min(1.0, max(0.0, (tb.at - start).total_seconds() / 60 * per_min))
            return max(0.0, at_turn - (now - tb.at).total_seconds() / 60 * per_min), "plan"
    scan = db.execute(text("""
        SELECT ST_LineLocatePoint(r.geom, c.geom) f, s.scanned_at FROM tracking.scan_event s
        JOIN identity.trekker t ON t.id = s.trekker_id JOIN site_config.checkpoint c ON c.id = s.checkpoint_id
        JOIN site_config.route r ON r.id = c.route_id
        WHERE t.group_id = :g ORDER BY s.scanned_at DESC LIMIT 1"""), {"g": g.id}).first()
    if scan is not None:
        return min(1.0, scan.f + (now - scan.scanned_at).total_seconds() / 60 * per_min), "scan"
    return min(1.0, max(0.0, (now - start).total_seconds() / 60 * per_min)), "plan"


def _point_fraction(db: Session, route_id: uuid.UUID, point_id) -> float:
    return float(db.scalar(text("SELECT ST_LineLocatePoint(r.geom, p.geom) FROM site_config.route r, "
                                "site_config.route_point p WHERE r.id = :r AND p.id = :p"),
                           {"r": route_id, "p": point_id}) or 0.0)


def _stage_fraction(db: Session, g: TrekGroup, trek: Trek, now: datetime) -> tuple[float, str]:
    """On a multi-day trek: at the camp of the latest arrival roll call; walking a stage at that stage's planned
    pace from the latest scan (or from the planned departure); waiting at a camp before departure (D54)."""
    stages = group_stages(db, g)
    if not stages:
        return 0.0, "plan"
    last = db.execute(text("""
        SELECT s.kind, s.scanned_at, coalesce(ST_LineLocatePoint(r.geom, c.geom), ST_LineLocatePoint(r.geom, p.geom)) f
        FROM tracking.scan_event s JOIN identity.trekker t ON t.id = s.trekker_id
        JOIN booking.trek k ON k.id = :trek JOIN site_config.route r ON r.id = k.route_id
        LEFT JOIN site_config.checkpoint c ON c.id = s.checkpoint_id
        LEFT JOIN site_config.route_point p ON p.id = s.point_id
        WHERE t.group_id = :g AND (c.id IS NOT NULL OR p.id IS NOT NULL)
        ORDER BY s.scanned_at DESC LIMIT 1"""), {"g": g.id, "trek": trek.id}).first()
    fr = {st.seq: (_point_fraction(db, trek.route_id, st.from_point_id) if st.from_point_id else 0.0,
                   _point_fraction(db, trek.route_id, st.to_point_id)) for st in stages}
    if last is not None and last.kind == "camp_in":
        return float(last.f), "scan"
    # The stage being walked: the first whose end lies beyond the latest known place.
    here = float(last.f) if last is not None else fr[stages[0].seq][0]
    st = next((x for x in stages if fr[x.seq][1] > here + 0.001), stages[-1])
    a, b = fr[st.seq]
    minutes = max(1.0, ((st.arrive_from - (st.depart_from or st.arrive_from)).total_seconds() / 60) or 1.0)
    pace = (b - a) / minutes
    if last is not None and last.kind != "check_in":
        return min(b, here + (now - last.scanned_at).total_seconds() / 60 * pace), "scan"
    if st.depart_from is None or now <= st.depart_from:
        return a, "plan"
    return min(b, a + (now - st.depart_from).total_seconds() / 60 * pace), "plan"


def group_zone(db: Session, g: TrekGroup, now: datetime) -> uuid.UUID | None:
    """The zone the group should be in now."""
    trek = db.get(Trek, g.trek_id)
    frac, _ = group_fraction(db, g, trek, now)
    return db.scalar(text("""
        SELECT z.id FROM site_config.zone z JOIN site_config.route_zone rz ON rz.zone_id = z.id
        JOIN site_config.route r ON r.id = rz.route_id
        WHERE r.id = :r ORDER BY ST_Distance(z.geom, ST_LineInterpolatePoint(r.geom, :f)) LIMIT 1"""),
        {"r": trek.route_id, "f": max(0.0, min(1.0, frac))})


def expected_presence(db: Session, site_id: uuid.UUID, now: datetime | None = None) -> dict[uuid.UUID, dict]:
    """zone_id → {expected, groups: [{code, people, basis}]} for groups on the trail now."""
    now = now or datetime.now(UTC)
    out: dict[uuid.UUID, dict] = {}
    for g in db.scalars(select(TrekGroup).where(TrekGroup.site_id == site_id)).all():
        people = sum(1 for m in db.scalars(select(Trekker).where(Trekker.group_id == g.id)).all() if m.status in ACTIVE)
        if not people:
            continue
        trek = db.get(Trek, g.trek_id)
        frac, basis = group_fraction(db, g, trek, now)
        zone_id = db.scalar(text("""
            SELECT z.id FROM site_config.zone z JOIN site_config.route_zone rz ON rz.zone_id = z.id
            JOIN site_config.route r ON r.id = rz.route_id
            WHERE r.id = :r ORDER BY ST_Distance(z.geom, ST_LineInterpolatePoint(r.geom, :f)) LIMIT 1"""),
            {"r": trek.route_id, "f": max(0.0, min(1.0, frac))})
        if zone_id is None:
            continue
        z = out.setdefault(zone_id, {"expected": 0, "groups": []})
        z["expected"] += people
        z["groups"].append({"group_id": g.id, "code": g.code, "people": people, "basis": basis})
    return out


def label_order(label: str) -> list:
    """Sort key that puts "Zone 2" before "Zone 10" (numbers compared as numbers, the rest ignoring case)."""
    return [(0, int(x), "") if x.isdigit() else (1, 0, x.casefold()) for x in re.split(r"(\d+)", label or "") if x]


def current_zones(db: Session, site_id: uuid.UUID) -> list[Zone]:
    v = db.scalars(select(ConfigVersion).where(ConfigVersion.site_id == site_id, ConfigVersion.status == "published")
                   ).first()
    if v is None:
        return []
    return sorted(db.scalars(select(Zone).where(Zone.config_version_id == v.id)).all(), key=lambda z: label_order(z.label))


def _centroid(db: Session, zone_id: uuid.UUID) -> tuple[float, float]:
    r = db.execute(text("SELECT ST_Y(ST_Centroid(geom)) lat, ST_X(ST_Centroid(geom)) lon FROM site_config.zone "
                        "WHERE id = :z"), {"z": zone_id}).first()
    return r.lat, r.lon


def no_drone_reason(db: Session, site_id: uuid.UUID, lat: float, lon: float, now: datetime) -> str | None:
    flag = db.scalars(select(NoFlyFlag).where(NoFlyFlag.site_id == site_id, NoFlyFlag.starts_at <= now,
                                              (NoFlyFlag.ends_at.is_(None)) | (NoFlyFlag.ends_at > now))).first()
    if flag is not None:
        return flag.reason
    if get_settings().night_rule and is_night(now, lat, lon):
        return "night"
    return None


def zone_statuses(db: Session, site_id: uuid.UUID, now: datetime | None = None) -> list[dict]:
    """Status per zone: alert, warning (count mismatch), stale (check overdue), clear, unknown (never checked),
    or aerial_unavailable (no-fly, weather, night: shown as "No drone check", never as overdue)."""
    now = now or datetime.now(UTC)
    presence = expected_presence(db, site_id, now)
    open_alert_zones = set(db.scalars(select(Alert.zone_id).where(
        Alert.site_id == site_id, Alert.status.in_(["open", "acknowledged", "escalated"]),
        Alert.zone_id.is_not(None))).all())
    from ..models.platform import Site  # noqa: PLC0415
    site = db.get(Site, site_id)
    out = []
    for z in current_zones(db, site_id):
        lat, lon = _centroid(db, z.id)
        exp = presence.get(z.id, {"expected": 0, "groups": []})
        last = db.scalars(select(ZoneCheck).where(ZoneCheck.zone_id == z.id).order_by(ZoneCheck.checked_at.desc())).first()
        row = {"zone_id": z.id, "label": z.label, "expected": exp["expected"], "groups": exp["groups"],
               "search_until": (searches(site, now).get(str(z.id)) or {}).get("until"),
               "last_check_at": last.checked_at if last else None, "last_count": last.people_count if last else None,
               "patrol_interval_s": z.patrol_interval_s, "reason": None}
        nd = no_drone_reason(db, site_id, lat, lon, now)
        if z.id in open_alert_zones:
            row["status"] = "alert"
        elif nd:
            row["status"], row["reason"] = "aerial_unavailable", nd
        elif last is None:
            row["status"] = "unknown"
        elif (now - last.checked_at).total_seconds() > z.patrol_interval_s:
            row["status"] = "stale"
        elif (last.coverage_fraction >= VALID_COVERAGE and last.people_count < exp["expected"]
              and (site.trail_mode == "closed" or searching(site, z.id, now))):  # off on open trails (T-SITE-2)
            row["status"], row["reason"] = "warning", "count_mismatch"  # T-EDGE-9: not an alert
        else:
            row["status"] = "clear"
        out.append(row)
    return out


def searches(site, now: datetime | None = None) -> dict[str, dict]:
    """Zone searches still running: zone_id → {until, reason}."""
    now = now or datetime.now(UTC)
    return {z: s for z, s in ((site.settings or {}).get("searches") or {}).items()
            if datetime.fromisoformat(s["until"]) > now}


def searching(site, zone_id: uuid.UUID, now: datetime | None = None) -> bool:
    return str(zone_id) in searches(site, now)


def alert_zone(db: Session, alert: Alert | None) -> Zone | None:
    """The alert's zone; for an alert with no zone of its own (off the trail), the nearest zone on the site's
    published map, so people outside the control room still get a place name."""
    if alert is None:
        return None
    if alert.zone_id:
        return db.get(Zone, alert.zone_id)
    if alert.geom is None:
        return None
    return db.scalars(select(Zone).join(ConfigVersion, ConfigVersion.id == Zone.config_version_id)
                      .where(Zone.site_id == alert.site_id, ConfigVersion.status == "published")
                      .order_by(func.ST_Distance(Zone.geom, select(Alert.geom).where(Alert.id == alert.id)
                                                 .scalar_subquery())).limit(1)).first()
