"""Radio script and agency handover text (D16, D59). Plain words, coordinates to 5 decimal places."""
import math

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..models.operations import Alert, Incident


def _bearing(lon1, lat1, lon2, lat2) -> str:
    y = math.sin(math.radians(lon2 - lon1)) * math.cos(math.radians(lat2))
    x = math.cos(math.radians(lat1)) * math.sin(math.radians(lat2)) - \
        math.sin(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.cos(math.radians(lon2 - lon1))
    deg = (math.degrees(math.atan2(y, x)) + 360) % 360
    return ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"][
        int((deg + 22.5) // 45) % 8]


def location(db: Session, alert: Alert) -> dict | None:
    if alert.geom is None:
        return None
    row = db.execute(text("SELECT ST_X(geom) lon, ST_Y(geom) lat FROM safety.alert WHERE id = :a"), {"a": alert.id}).first()
    landmark = db.execute(text("""
        SELECT label, ST_X(geom) lon, ST_Y(geom) lat,
               ST_Distance(geography(geom), geography(ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))) d
        FROM (SELECT c.label, c.geom FROM site_config.checkpoint c
                JOIN site_config.route r ON r.id = c.route_id
                JOIN site_config.config_version v ON v.id = r.config_version_id
               WHERE r.site_id = :site AND v.status = 'published'
              UNION ALL
              SELECT p.label, p.geom FROM site_config.route_point p
                JOIN site_config.route r ON r.id = p.route_id
                JOIN site_config.config_version v ON v.id = r.config_version_id
               WHERE r.site_id = :site AND v.status = 'published') p
        ORDER BY d LIMIT 1"""), {"lon": row.lon, "lat": row.lat, "site": alert.site_id}).first()
    out = {"lon": round(row.lon, 5), "lat": round(row.lat, 5), "coords": f"{row.lat:.5f}, {row.lon:.5f}"}
    if landmark:
        out["landmark"] = {"label": landmark.label, "distance_m": int(round(landmark.d, -1)),
                           "direction": _bearing(landmark.lon, landmark.lat, row.lon, row.lat)}
    return out


def radio_script(db: Session, inc: Incident, alert: Alert) -> dict:
    loc = location(db, alert)
    lines = [f"Ground team, this is control. Incident {inc.code.removeprefix('INC-')}.", f"{alert.title}."]
    if loc and loc.get("landmark"):
        lm = loc["landmark"]
        where = f"About {lm['distance_m']} metres {lm['direction']} of {lm['label']}."
        # Late alerts carry where the group was last seen, not where it is now.
        lines.append(f"Last known position: {where[0].lower()}{where[1:]}" if alert.rule == "A6" else where)
    lines.append("Confirm when you are on the way.")
    return {"incident_id": inc.id, "code": inc.code, "lines": lines, "coords": loc["coords"] if loc else None}


def handover_summary(db: Session, inc: Incident, alert: Alert, transitions: list) -> dict:
    loc = location(db, alert)
    return {
        "incident": inc.code, "what": alert.title, "severity": alert.severity,
        "location": loc, "groups": alert.group_ids,
        "timeline": [{"status": t.to_status, "at": t.at.isoformat()} for t in transitions],
    }
