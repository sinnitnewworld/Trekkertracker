"""GeoJSON in/out via PostGIS (ST_GeomFromGeoJSON / ST_AsGeoJSON)."""
import json

from sqlalchemy import func
from sqlalchemy.orm import Session

ALLOWED = {"Point", "LineString", "Polygon"}


class GeoError(ValueError):
    pass


def from_geojson(value: dict, expect: str):
    """Accepts a geometry or a Feature; returns a SQL expression with SRID 4326."""
    geom = value.get("geometry", value) if isinstance(value, dict) else None
    if not isinstance(geom, dict) or geom.get("type") != expect:
        raise GeoError(f"Expected a GeoJSON {expect}")
    return func.ST_SetSRID(func.ST_GeomFromGeoJSON(json.dumps(geom)), 4326)


def to_geojson(db: Session, column_value) -> dict | None:
    if column_value is None:
        return None
    return json.loads(db.scalar(func.ST_AsGeoJSON(column_value)))
