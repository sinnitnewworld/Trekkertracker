"""Expected presence and the GPS/scan rules A2, A3, A6, A7 (TRD §7.3, T-RULE-1, D30, D42, D51, D54).

Drone-based rules (A1, A11, visual A2/A3/A5) are added in R1 step 7 on top of the same alert path.
"""
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import multiday
from ..config import get_settings
from ..models.people import Trek, TrekGroup, Trekker, TurnBack
from ..models.platform import Site
from ..models.site_config import AlertRuleConfig, Checkpoint, MapArea, RouteSegment
from .alerts import Candidate, upsert

ACTIVE = ("checked_in", "on_trail", "at_camp", "returning")
DEFAULTS = {
    "A2": {"extra_m": 25, "max_accuracy_m": 50, "recent_min": 10},
    "A3": {"radius_m": 10, "minutes": 10},
    "A6": {"gps_recent_min": 30, "critical_after_min": 30},
    "A7": {"recent_min": 10},
    # Drone rules (R1 step 7): person confidence for counting, crowding per 100 m of trail, visual group separation.
    "A1": {"conf": 0.4},
    "A11": {"per_100m": 25},
    "A5": {"checks_in_a_row": 2, "spread_m": 500, "gps_recent_min": 15},
    # Hazards from drone video (R4): minimum model confidence; wildlife only within near_m of the trail.
    "A4": {"conf": 0.5},
    "A8": {"conf": 0.5, "near_m": 300},
    "A9": {"conf": 0.5},
    "A10": {"conf": 0.5},
}


def params(db: Session, version_id: uuid.UUID, rule: str) -> dict | None:
    row = db.scalars(select(AlertRuleConfig).where(AlertRuleConfig.config_version_id == version_id,
                                                   AlertRuleConfig.rule == rule)).first()
    if row is not None and not row.enabled:
        return None
    return {**DEFAULTS[rule], **(row.params if row else {})}


def trek_start(db: Session, trek: Trek) -> datetime:
    tz = ZoneInfo(db.get(Site, trek.site_id).timezone)
    return datetime.combine(trek.start_date, trek.start_time, tzinfo=tz).astimezone(UTC)


def _latest_fix(db: Session, group_id: uuid.UUID, since: datetime):
    """Most recent fix from the group or any member (lon, lat, accuracy, at)."""
    return db.execute(text("""
        SELECT ST_X(geom) lon, ST_Y(geom) lat, accuracy_m, fixed_at FROM tracking.position_fix
        WHERE (group_id = :g OR trekker_id IN (SELECT id FROM identity.trekker WHERE group_id = :g))
          AND fixed_at >= :since ORDER BY fixed_at DESC LIMIT 1"""), {"g": group_id, "since": since}).first()


def _last_known(db: Session, g: TrekGroup) -> tuple[float, float] | None:
    """Where a late group was last known to be: its latest GPS fix, else the place of its latest scan."""
    fix = _latest_fix(db, g.id, datetime.min.replace(tzinfo=UTC))
    if fix is not None:
        return fix.lon, fix.lat
    row = db.execute(text("""
        SELECT ST_X(coalesce(c.geom, p.geom)) lon, ST_Y(coalesce(c.geom, p.geom)) lat
        FROM tracking.scan_event s
        JOIN identity.trekker t ON t.id = s.trekker_id
        LEFT JOIN site_config.checkpoint c ON c.id = s.checkpoint_id
        LEFT JOIN site_config.route_point p ON p.id = s.point_id
        WHERE t.group_id = :g AND coalesce(c.geom, p.geom) IS NOT NULL
        ORDER BY s.scanned_at DESC LIMIT 1"""), {"g": g.id}).first()
    return (row.lon, row.lat) if row else None


def _inside(db: Session, version_id: uuid.UUID, kind: str, lon: float, lat: float) -> MapArea | None:
    return db.scalars(select(MapArea).where(
        MapArea.config_version_id == version_id, MapArea.kind == kind,
        text("ST_Contains(site_config.map_area.geom, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))")
    ).params(lon=lon, lat=lat)).first()


def _in_camp(db: Session, route_id: uuid.UUID, lon: float, lat: float) -> bool:
    return bool(db.scalar(text("""
        SELECT 1 FROM site_config.route_point WHERE route_id = :r AND kind = 'camp' AND area IS NOT NULL
          AND ST_Contains(area, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)) LIMIT 1"""),
        {"r": route_id, "lon": lon, "lat": lat}))


def evaluate(db: Session, site_id: uuid.UUID, now: datetime | None = None) -> list[dict]:
    """Runs the rules for every active group at the site. Returns new or refreshed alerts."""
    now = now or datetime.now(UTC)
    results: list[dict] = []
    groups = db.scalars(select(TrekGroup).where(TrekGroup.site_id == site_id)).all()
    on_trail = []
    for g in groups:
        members = db.scalars(select(Trekker).where(Trekker.group_id == g.id)).all()
        active = [m for m in members if m.status in ACTIVE]
        if active:
            on_trail.append((g, active))
    # Camp kits (R3): each group's rules run on the control point responsible for it.
    multiday.update_owners(db, site_id, [g for g, _ in on_trail], now)
    cps = {cp.id: cp for cp in multiday.control_points(db, site_id)}
    me = get_settings().control_point_id
    for g, active in on_trail:
        if cps and not multiday.runs_here(g, cps, me):
            continue
        trek = db.get(Trek, g.trek_id)
        v = trek.config_version_id
        cands: list[Candidate] = []
        fix = None
        p2 = params(db, v, "A2")
        if p2:
            fix = _latest_fix(db, g.id, now - timedelta(minutes=p2["recent_min"]))
        late = _overdue(db, g, trek, active, now)
        if late:
            # A late alert carries the last known position, so the radio script can send the team there.
            where = _last_known(db, g)
            for c in late:
                c.lon, c.lat = where if where else (None, None)
        cands += late
        if fix is not None:
            cands += _gps_rules(db, g, trek, fix, now)
        cands += _spread(db, g, trek, active, now)
        for c in cands:
            alert, created = upsert(db, site_id, c, now)
            results.append({"alert_id": alert.id, "rule": c.rule, "severity": alert.severity, "title": c.title,
                            "created": created})
    db.commit()
    return results


def _overdue(db: Session, g: TrekGroup, trek: Trek, active: list[Trekker], now: datetime) -> list[Candidate]:
    p = params(db, trek.config_version_id, "A6")
    if p is None:
        return []
    if g.direction != "return" and multiday.has_stages(db, trek.id):
        return multiday.overdue(db, g, active, now, p, trek.route_id)  # roll calls at camps (D54)
    start = trek_start(db, trek)
    out: list[Candidate] = []
    if g.direction == "return":
        tb = db.scalars(select(TurnBack).where(TurnBack.new_group_id == g.id)).first()
        if tb is not None:
            walked = max(tb.at - start, timedelta(minutes=30))
            due = tb.at + walked * 1.5 + timedelta(minutes=30)
            if now > due:
                late = int((now - due).total_seconds() // 60)
                out.append(Candidate("A6", "critical" if late >= p["critical_after_min"] else "warning",
                                     f"overdue:{g.id}:exit", f"{g.code} (returning) is {late} min late at the exit",
                                     [g.id]))
        return out
    cps = db.scalars(select(Checkpoint).where(Checkpoint.route_id == trek.route_id).order_by(Checkpoint.seq)).all()
    ids = [m.id for m in active]
    for cp in cps:
        due = start + timedelta(minutes=cp.expected_offset_min + cp.tolerance_min)
        if now <= due:
            break
        scanned = set(db.scalars(text("SELECT DISTINCT trekker_id FROM tracking.scan_event WHERE checkpoint_id = :c "
                                      "AND trekker_id = ANY(:ids)"), {"c": cp.id, "ids": ids}).all())
        if len(scanned) == len(ids):
            continue
        # Recent GPS at or beyond the checkpoint counts as having reached it.
        beyond = db.scalar(text("""
            SELECT 1 FROM tracking.position_fix f, site_config.route r, site_config.checkpoint c
            WHERE r.id = :r AND c.id = :c
              AND (f.group_id = :g OR f.trekker_id = ANY(:ids))
              AND f.fixed_at >= :since
              AND ST_LineLocatePoint(r.geom, f.geom) >= ST_LineLocatePoint(r.geom, c.geom) - 0.01
            LIMIT 1"""), {"r": trek.route_id, "c": cp.id, "g": g.id, "ids": ids,
                          "since": now - timedelta(minutes=p["gps_recent_min"])})
        if beyond:
            continue
        late = int((now - due).total_seconds() // 60)
        sev = "critical" if late >= p["critical_after_min"] else "warning"
        if scanned:
            out.append(Candidate("A6", sev, f"overdue:{g.id}:{cp.id}:partial",
                                 f"{len(ids) - len(scanned)} of {len(ids)} in {g.code} not scanned at {cp.label}",
                                 [g.id]))
        else:
            out.append(Candidate("A6", sev, f"overdue:{g.id}:{cp.id}", f"{g.code} is {late} min late at {cp.label}",
                                 [g.id]))
        break  # report the first missed checkpoint only
    return out


def _spread(db: Session, g: TrekGroup, trek: Trek, active: list[Trekker], now: datetime) -> list[Candidate]:
    """A5 from GPS (F-AI-4): members sharing their own location are far apart along the trail. Only people whose own
    phones report count; a group sharing one leader's phone can't be checked this way (the drone count still can)."""
    p = params(db, trek.config_version_id, "A5")
    if p is None or len(active) < 2:
        return []
    rows = db.execute(text("""
        SELECT DISTINCT ON (f.trekker_id) f.trekker_id,
               ST_LineLocatePoint(r.geom, f.geom) * ST_Length(geography(r.geom)) AS along,
               ST_X(f.geom) lon, ST_Y(f.geom) lat
        FROM tracking.position_fix f, site_config.route r
        WHERE r.id = :r AND f.trekker_id = ANY(:ids) AND f.fixed_at >= :since AND coalesce(f.accuracy_m, 0) <= 50
        ORDER BY f.trekker_id, f.fixed_at DESC"""),
        {"r": trek.route_id, "ids": [m.id for m in active],
         "since": now - timedelta(minutes=p["gps_recent_min"])}).all()
    if len(rows) < 2:
        return []
    rows = sorted(rows, key=lambda r: r.along)
    spread = rows[-1].along - rows[0].along
    if spread <= p["spread_m"]:
        return []
    # Where most of the group is, so the stragglers stand out: the side of the biggest gap with fewer people.
    gaps = [(rows[i + 1].along - rows[i].along, i) for i in range(len(rows) - 1)]
    _, at = max(gaps)
    behind, ahead = rows[:at + 1], rows[at + 1:]
    few, word = (behind, "behind") if len(behind) <= len(ahead) else (ahead, "ahead")
    lead = few[0]
    return [Candidate("A5", "warning", f"separation_gps:{g.id}",
                      f"{g.code} is spread over {int(spread)} m of trail: {len(few)} "
                      f"{'person' if len(few) == 1 else 'people'} {word} of the rest", [g.id], lead.lon, lead.lat)]


def _gps_rules(db: Session, g: TrekGroup, trek: Trek, fix, now: datetime) -> list[Candidate]:
    v = trek.config_version_id
    out: list[Candidate] = []
    allowed = _inside(db, v, "allowed", fix.lon, fix.lat)
    in_camp = _in_camp(db, trek.route_id, fix.lon, fix.lat)
    # A7: inside a restricted area.
    p7 = params(db, v, "A7")
    restricted = _inside(db, v, "restricted", fix.lon, fix.lat)
    if p7 and restricted is not None:
        out.append(Candidate("A7", "critical", f"restricted:{g.id}:{restricted.id}",
                             f"{g.code} is inside {restricted.label}", [g.id], fix.lon, fix.lat))
    # A2: off the corridor (accuracy-aware), unless in an allowed area or at camp.
    p2 = params(db, v, "A2")
    off_by = None
    if p2 and allowed is None and not in_camp and (fix.accuracy_m or 0) <= p2["max_accuracy_m"]:
        width = db.scalar(select(RouteSegment.corridor_width_m).where(RouteSegment.route_id == trek.route_id)
                          .order_by(RouteSegment.corridor_width_m.desc())) or 25
        dist = db.scalar(text("SELECT ST_Distance(geography(geom), geography(ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))) "
                              "FROM site_config.route WHERE id = :r"), {"lon": fix.lon, "lat": fix.lat, "r": trek.route_id})
        margin = width + p2["extra_m"] + (fix.accuracy_m or 0)
        if dist > margin:
            off_by = int(dist - width)
    # A3: not moving.
    p3 = params(db, v, "A3")
    stationary_min = None
    if p3 and not in_camp:
        window = p3["minutes"] if allowed is None else max(p3["minutes"], allowed.max_dwell_min or 0)
        row = db.execute(text("""
            SELECT count(*) n, min(fixed_at) first, max(fixed_at) last,
                   max(ST_Distance(geography(geom), geography(ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)))) spread
            FROM tracking.position_fix
            WHERE (group_id = :g OR trekker_id IN (SELECT id FROM identity.trekker WHERE group_id = :g))
              AND fixed_at >= :since"""), {"g": g.id, "lon": fix.lon, "lat": fix.lat,
                                           "since": now - timedelta(minutes=window)}).first()
        span = (row.last - row.first).total_seconds() / 60 if row.n else 0
        if row.n >= 3 and span >= window * 0.8 and row.spread <= p3["radius_m"] + (fix.accuracy_m or 0):
            stationary_min = int(span)
    if off_by is not None and stationary_min is not None:
        out.append(Candidate("A2+A3", "critical", f"offroute_stationary:{g.id}",
                             f"{g.code}: {off_by} m off the trail and not moving for {stationary_min} min",
                             [g.id], fix.lon, fix.lat))
    elif off_by is not None:
        out.append(Candidate("A2", "warning", f"offroute:{g.id}", f"{g.code} is {off_by} m off the trail",
                             [g.id], fix.lon, fix.lat))
    elif stationary_min is not None:
        where = f" at {allowed.label} (over its {allowed.max_dwell_min} min limit)" if allowed else ""
        out.append(Candidate("A3", "warning", f"stationary:{g.id}",
                             f"{g.code} has not moved for {stationary_min} min{where}", [g.id], fix.lon, fix.lat))
    return out
