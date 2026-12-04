"""Site configuration: drafts, shared zones, routes, points, checkpoints, areas, rules, publish
(App API §2.2, TRD §4.2, T-SITE-1/3/8, D40, D47, D54)."""
import json
import math
import re
import uuid
import xml.etree.ElementTree as ET
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .. import audit
from ..auth.principal import Principal
from ..db import get_session
from ..geo import GeoError, from_geojson, to_geojson
from ..ids import uuid7
from ..models.site_config import (AlertRuleConfig, Checkpoint, ConfigVersion, MapArea, Route, RoutePoint,
                                  RouteSegment, RouteZone, Zone)
from ..outbox import emit
from ..sync.capture import delete_where
from .deps import problem, require

router = APIRouter(prefix="/app/v1/sites/{site_id}/config", tags=["site configuration"])


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ZoneIn(Strict):
    label: str = Field(max_length=40)
    geometry: dict
    patrol_interval_s: int = Field(900, ge=60, le=86400)


class SegmentIn(Strict):
    seq: int
    geometry: dict
    corridor_width_m: float = Field(25, gt=0, le=500)


class RouteIn(Strict):
    name: str = Field(max_length=120)
    geometry: dict
    corridor_width_m: float = Field(25, gt=0, le=500)
    segments: list[SegmentIn] | None = None


class ImportIn(Strict):
    name: str = Field(max_length=120)
    format: Literal["geojson", "gpx", "kml"]
    data: dict | str
    corridor_width_m: float = Field(25, gt=0, le=500)


class RouteZonesIn(Strict):
    zone_ids: list[uuid.UUID]


class PointIn(Strict):
    kind: Literal["entry", "exit", "turnaround", "camp"]
    label: str = Field(max_length=80)
    geometry: dict
    area: dict | None = None


class CheckpointIn(Strict):
    seq: int
    label: str = Field(max_length=80)
    geometry: dict
    expected_offset_min: int = Field(ge=0)
    tolerance_min: int = Field(20, ge=0)


class AreaIn(Strict):
    kind: Literal["restricted", "hazard", "allowed", "populated"]
    label: str = Field(max_length=80)
    geometry: dict
    max_dwell_min: int | None = Field(None, ge=1)


class RuleIn(Strict):
    params: dict = {}
    enabled: bool = True


class SplitIn(Strict):
    route_id: uuid.UUID
    zone_length_m: float = Field(gt=50, le=20000)


def _geo(value: dict, kind: str):
    try:
        return from_geojson(value, kind)
    except GeoError as e:
        raise problem(422, "invalid_geometry", str(e)) from None


def _published(db: Session, site_id: uuid.UUID) -> ConfigVersion | None:
    return db.scalars(select(ConfigVersion).where(ConfigVersion.site_id == site_id,
                                                  ConfigVersion.status == "published")).first()


def _draft(db: Session, site_id: uuid.UUID, draft_id: uuid.UUID) -> ConfigVersion:
    v = db.get(ConfigVersion, draft_id)
    if v is None or v.site_id != site_id:
        raise problem(404, "not_found", "Draft not found")
    if v.status != "draft":
        raise problem(409, "conflict", "This version is already published. Start a new draft.")
    return v


def _route_in_draft(db: Session, draft: ConfigVersion, route_id: uuid.UUID) -> Route:
    r = db.get(Route, route_id)
    if r is None or r.config_version_id != draft.id:
        raise problem(404, "not_found", "Route not found in this draft")
    return r


# ------------------------------------------------------------------ read


def _dump(db: Session, version: ConfigVersion) -> dict:
    vid = version.id
    zones = db.scalars(select(Zone).where(Zone.config_version_id == vid)).all()
    routes = db.scalars(select(Route).where(Route.config_version_id == vid)).all()
    areas = db.scalars(select(MapArea).where(MapArea.config_version_id == vid)).all()
    rules = db.scalars(select(AlertRuleConfig).where(AlertRuleConfig.config_version_id == vid)).all()
    out_routes = []
    for r in routes:
        segs = db.scalars(select(RouteSegment).where(RouteSegment.route_id == r.id).order_by(RouteSegment.seq)).all()
        rz = db.scalars(select(RouteZone).where(RouteZone.route_id == r.id).order_by(RouteZone.seq)).all()
        pts = db.scalars(select(RoutePoint).where(RoutePoint.route_id == r.id)).all()
        cps = db.scalars(select(Checkpoint).where(Checkpoint.route_id == r.id).order_by(Checkpoint.seq)).all()
        out_routes.append({
            "id": r.id, "stable_id": r.stable_id, "name": r.name, "geometry": to_geojson(db, r.geom),
            "segments": [{"seq": s.seq, "corridor_width_m": s.corridor_width_m, "geometry": to_geojson(db, s.geom)}
                         for s in segs],
            "zone_ids": [z.zone_id for z in rz],
            "points": [{"id": p.id, "kind": p.kind, "label": p.label, "geometry": to_geojson(db, p.geom),
                        "area": to_geojson(db, p.area)} for p in pts],
            "checkpoints": [{"id": c.id, "seq": c.seq, "label": c.label, "geometry": to_geojson(db, c.geom),
                             "expected_offset_min": c.expected_offset_min, "tolerance_min": c.tolerance_min}
                            for c in cps],
        })
    return {
        "version_id": vid, "number": version.number, "status": version.status,
        "zones": [{"id": z.id, "label": z.label, "patrol_interval_s": z.patrol_interval_s,
                   "geometry": to_geojson(db, z.geom)} for z in zones],
        "routes": out_routes,
        "areas": [{"id": a.id, "kind": a.kind, "label": a.label, "max_dwell_min": a.max_dwell_min,
                   "geometry": to_geojson(db, a.geom)} for a in areas],
        "rules": [{"rule": r.rule, "params": r.params, "enabled": r.enabled} for r in rules],
    }


@router.get("")
def get_published(site_id: uuid.UUID, db: Session = Depends(get_session), _=Depends(require("dashboard.view"))):
    v = _published(db, site_id)
    if v is None:
        raise problem(404, "not_found", "No published map yet. Create a draft and publish it.")
    return _dump(db, v)


@router.get("/drafts/{draft_id}")
def get_draft(site_id: uuid.UUID, draft_id: uuid.UUID, db: Session = Depends(get_session),
              _=Depends(require("config.edit"))):
    return _dump(db, _draft(db, site_id, draft_id))


# ------------------------------------------------------------------ drafts


@router.post("/drafts", status_code=201)
def create_draft(site_id: uuid.UUID, db: Session = Depends(get_session), p: Principal = Depends(require("config.edit"))):
    existing = db.scalars(select(ConfigVersion).where(ConfigVersion.site_id == site_id,
                                                      ConfigVersion.status == "draft")).first()
    if existing:
        return {"draft_id": existing.id, "number": existing.number, "reused": True}
    last = db.scalar(select(func.max(ConfigVersion.number)).where(ConfigVersion.site_id == site_id)) or 0
    draft = ConfigVersion(id=uuid7(), site_id=site_id, number=last + 1, status="draft")
    db.add(draft)
    db.flush()
    pub = _published(db, site_id)
    if pub:
        _copy_version(db, pub, draft)
    audit.record(db, action="config.draft", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="config_version", entity_id=str(draft.id))
    db.commit()
    return {"draft_id": draft.id, "number": draft.number, "reused": False}


def _copy_version(db: Session, src: ConfigVersion, dst: ConfigVersion) -> None:
    zmap: dict[uuid.UUID, uuid.UUID] = {}
    for z in db.scalars(select(Zone).where(Zone.config_version_id == src.id)).all():
        nz = Zone(id=uuid7(), site_id=z.site_id, config_version_id=dst.id, label=z.label, geom=z.geom,
                  patrol_interval_s=z.patrol_interval_s, reference_image_ids=z.reference_image_ids)
        zmap[z.id] = nz.id
        db.add(nz)
    db.flush()
    for r in db.scalars(select(Route).where(Route.config_version_id == src.id)).all():
        nr = Route(id=uuid7(), site_id=r.site_id, config_version_id=dst.id, stable_id=r.stable_id, name=r.name,
                   geom=r.geom)
        db.add(nr)
        db.flush()
        for s in db.scalars(select(RouteSegment).where(RouteSegment.route_id == r.id)).all():
            db.add(RouteSegment(route_id=nr.id, seq=s.seq, geom=s.geom, corridor_width_m=s.corridor_width_m))
        for rz in db.scalars(select(RouteZone).where(RouteZone.route_id == r.id)).all():
            db.add(RouteZone(route_id=nr.id, zone_id=zmap[rz.zone_id], seq=rz.seq))
        for pt in db.scalars(select(RoutePoint).where(RoutePoint.route_id == r.id)).all():
            db.add(RoutePoint(route_id=nr.id, kind=pt.kind, label=pt.label, geom=pt.geom, area=pt.area))
        for c in db.scalars(select(Checkpoint).where(Checkpoint.route_id == r.id)).all():
            db.add(Checkpoint(route_id=nr.id, seq=c.seq, label=c.label, geom=c.geom,
                              expected_offset_min=c.expected_offset_min, tolerance_min=c.tolerance_min))
    for a in db.scalars(select(MapArea).where(MapArea.config_version_id == src.id)).all():
        db.add(MapArea(site_id=a.site_id, config_version_id=dst.id, kind=a.kind, label=a.label, geom=a.geom,
                       max_dwell_min=a.max_dwell_min))
    for r in db.scalars(select(AlertRuleConfig).where(AlertRuleConfig.config_version_id == src.id)).all():
        db.add(AlertRuleConfig(config_version_id=dst.id, rule=r.rule, params=r.params, enabled=r.enabled))
    db.flush()


@router.delete("/drafts/{draft_id}", status_code=204)
def discard_draft(site_id: uuid.UUID, draft_id: uuid.UUID, db: Session = Depends(get_session),
                  p: Principal = Depends(require("config.edit"))):
    d = _draft(db, site_id, draft_id)
    routes = select(Route.id).where(Route.config_version_id == d.id)
    for model in (RouteSegment, RouteZone, RoutePoint, Checkpoint):
        delete_where(db, model, model.route_id.in_(routes))
    for model in (Route, Zone, MapArea, AlertRuleConfig):
        delete_where(db, model, model.config_version_id == d.id)
    db.delete(d)
    audit.record(db, action="config.discard", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="config_version", entity_id=str(draft_id))
    db.commit()


# ------------------------------------------------------------------ edits


@router.put("/drafts/{draft_id}/zones/{zone_id}")
def put_zone(site_id: uuid.UUID, draft_id: uuid.UUID, zone_id: uuid.UUID, body: ZoneIn,
             db: Session = Depends(get_session), _=Depends(require("config.edit"))):
    d = _draft(db, site_id, draft_id)
    z = db.get(Zone, zone_id)
    if z is not None and z.config_version_id != d.id:
        raise problem(409, "conflict", "Zone belongs to another version")
    if z is None:
        z = Zone(id=zone_id, site_id=site_id, config_version_id=d.id)
        db.add(z)
    z.label, z.geom, z.patrol_interval_s = body.label, _geo(body.geometry, "Polygon"), body.patrol_interval_s
    db.commit()
    return {"id": z.id}


@router.delete("/drafts/{draft_id}/zones/{zone_id}", status_code=204)
def delete_zone(site_id: uuid.UUID, draft_id: uuid.UUID, zone_id: uuid.UUID, db: Session = Depends(get_session),
                _=Depends(require("config.edit"))):
    d = _draft(db, site_id, draft_id)
    z = db.get(Zone, zone_id)
    if z is None or z.config_version_id != d.id:
        raise problem(404, "not_found", "Zone not found in this draft")
    delete_where(db, RouteZone, RouteZone.zone_id == zone_id)
    db.delete(z)
    db.commit()


def _save_route(db: Session, d: ConfigVersion, site_id: uuid.UUID, route_id: uuid.UUID, name: str, line,
                width: float, segments: list[SegmentIn] | None) -> Route:
    r = db.get(Route, route_id)
    if r is not None and r.config_version_id != d.id:
        raise problem(409, "conflict", "Route belongs to another version")
    if r is None:
        r = Route(id=route_id, site_id=site_id, config_version_id=d.id, stable_id=route_id)
        db.add(r)
    r.name, r.geom = name, line
    db.flush()
    delete_where(db, RouteSegment, RouteSegment.route_id == r.id)
    if segments:
        for s in segments:
            db.add(RouteSegment(route_id=r.id, seq=s.seq, geom=_geo(s.geometry, "LineString"),
                                corridor_width_m=s.corridor_width_m))
    else:
        db.add(RouteSegment(route_id=r.id, seq=1, geom=line, corridor_width_m=width))
    return r


@router.put("/drafts/{draft_id}/routes/{route_id}")
def put_route(site_id: uuid.UUID, draft_id: uuid.UUID, route_id: uuid.UUID, body: RouteIn,
              db: Session = Depends(get_session), _=Depends(require("config.edit"))):
    d = _draft(db, site_id, draft_id)
    r = _save_route(db, d, site_id, route_id, body.name, _geo(body.geometry, "LineString"), body.corridor_width_m,
                    body.segments)
    db.commit()
    return {"id": r.id}


def _parse_xml(text: str, what: str) -> ET.Element:
    """GPX and KML files never need a DOCTYPE or entities; refusing them rules out entity-expansion attacks."""
    if re.search(r"<!(DOCTYPE|ENTITY)", text, re.I):
        raise problem(422, "invalid_geometry", f"Not a valid {what} file", "The file declares a DOCTYPE or entities")
    try:
        return ET.fromstring(text)
    except ET.ParseError:
        raise problem(422, "invalid_geometry", f"Not a valid {what} file") from None


def _gpx_to_linestring(text: str) -> dict:
    root = _parse_xml(text, "GPX")
    pts = []
    for el in root.iter():
        tag = re.sub(r"^\{.*\}", "", el.tag)
        if tag in {"trkpt", "rtept"}:
            try:
                pts.append([float(el.attrib["lon"]), float(el.attrib["lat"])])
            except (KeyError, ValueError):
                raise problem(422, "invalid_geometry", "A GPX point has no valid lat and lon") from None
    if len(pts) < 2:
        raise problem(422, "invalid_geometry", "The GPX file has no track or route with at least two points")
    return {"type": "LineString", "coordinates": pts}


def _kml_to_linestring(text_: str) -> dict:
    """The first LineString (or gx:Track) in a KML file, as from Google Earth or most GPS apps."""
    root = _parse_xml(text_, "KML")
    try:
        return _kml_line(root)
    except ValueError:
        raise problem(422, "invalid_geometry", "The KML file has coordinates that are not numbers") from None


def _kml_line(root: ET.Element) -> dict:
    for el in root.iter():
        tag = re.sub(r"^\{.*\}", "", el.tag)
        if tag == "LineString":
            coords = next((c.text for c in el.iter() if re.sub(r"^\{.*\}", "", c.tag) == "coordinates"), "") or ""
            pts = [[float(v) for v in t.split(",")[:2]] for t in coords.split() if t.count(",") >= 1]
            if len(pts) >= 2:
                return {"type": "LineString", "coordinates": pts}
    pts = [[float(v) for v in (el.text or "").split()[:2]] for el in root.iter()
           if re.sub(r"^\{.*\}", "", el.tag) == "coord" and len((el.text or "").split()) >= 2]
    if len(pts) >= 2:
        return {"type": "LineString", "coordinates": pts}
    raise problem(422, "invalid_geometry", "The KML file has no line (path) with at least two points")


@router.post("/drafts/{draft_id}/routes/import", status_code=201)
def import_route(site_id: uuid.UUID, draft_id: uuid.UUID, body: ImportIn, db: Session = Depends(get_session),
                 _=Depends(require("config.edit"))):
    d = _draft(db, site_id, draft_id)
    if isinstance(body.data, str) and len(body.data) > 5_000_000:
        raise problem(413, "too_large", "The file is too large", "Route files up to 5 MB")
    if body.format in ("gpx", "kml"):
        if not isinstance(body.data, str):
            raise problem(422, "invalid_geometry", "GPX or KML data must be the file's text")
        geom = _gpx_to_linestring(body.data) if body.format == "gpx" else _kml_to_linestring(body.data)
    else:
        data = body.data if isinstance(body.data, dict) else {}
        if data.get("type") == "FeatureCollection":
            lines = [f["geometry"] for f in data.get("features", []) if f.get("geometry", {}).get("type") == "LineString"]
            if not lines:
                raise problem(422, "invalid_geometry", "No LineString found in the GeoJSON")
            geom = lines[0]
        else:
            geom = data
    r = _save_route(db, d, site_id, uuid7(), body.name, _geo(geom, "LineString"), body.corridor_width_m, None)
    db.commit()
    return {"id": r.id}


@router.put("/drafts/{draft_id}/routes/{route_id}/zones")
def put_route_zones(site_id: uuid.UUID, draft_id: uuid.UUID, route_id: uuid.UUID, body: RouteZonesIn,
                    db: Session = Depends(get_session), _=Depends(require("config.edit"))):
    d = _draft(db, site_id, draft_id)
    _route_in_draft(db, d, route_id)
    for zid in body.zone_ids:
        z = db.get(Zone, zid)
        if z is None or z.config_version_id != d.id:
            raise problem(422, "validation_failed", f"Zone {zid} isn't in this draft")
    delete_where(db, RouteZone, RouteZone.route_id == route_id)
    for i, zid in enumerate(body.zone_ids, start=1):
        db.add(RouteZone(route_id=route_id, zone_id=zid, seq=i))
    db.commit()
    return {"route_id": route_id, "zone_ids": body.zone_ids}


@router.put("/drafts/{draft_id}/routes/{route_id}/points/{point_id}")
def put_point(site_id: uuid.UUID, draft_id: uuid.UUID, route_id: uuid.UUID, point_id: uuid.UUID, body: PointIn,
              db: Session = Depends(get_session), _=Depends(require("config.edit"))):
    d = _draft(db, site_id, draft_id)
    _route_in_draft(db, d, route_id)
    if body.kind == "camp" and body.area is None:
        raise problem(422, "validation_failed", "A camp needs an area polygon")
    pt = db.get(RoutePoint, point_id)
    if pt is not None and pt.route_id != route_id:  # an id from another route (or site) is never taken over
        raise problem(409, "conflict", "That point id belongs to another route")
    pt = pt or RoutePoint(id=point_id, route_id=route_id)
    pt.kind, pt.label, pt.geom = body.kind, body.label, _geo(body.geometry, "Point")
    pt.area = _geo(body.area, "Polygon") if body.area else None
    db.add(pt)
    db.commit()
    return {"id": pt.id}


@router.put("/drafts/{draft_id}/routes/{route_id}/checkpoints/{cp_id}")
def put_checkpoint(site_id: uuid.UUID, draft_id: uuid.UUID, route_id: uuid.UUID, cp_id: uuid.UUID,
                   body: CheckpointIn, db: Session = Depends(get_session), _=Depends(require("config.edit"))):
    d = _draft(db, site_id, draft_id)
    _route_in_draft(db, d, route_id)
    c = db.get(Checkpoint, cp_id)
    if c is not None and c.route_id != route_id:
        raise problem(409, "conflict", "That checkpoint id belongs to another route")
    c = c or Checkpoint(id=cp_id, route_id=route_id)
    c.seq, c.label, c.geom = body.seq, body.label, _geo(body.geometry, "Point")
    c.expected_offset_min, c.tolerance_min = body.expected_offset_min, body.tolerance_min
    db.add(c)
    db.commit()
    return {"id": c.id}


@router.put("/drafts/{draft_id}/areas/{area_id}")
def put_area(site_id: uuid.UUID, draft_id: uuid.UUID, area_id: uuid.UUID, body: AreaIn,
             db: Session = Depends(get_session), _=Depends(require("config.edit"))):
    d = _draft(db, site_id, draft_id)
    if body.kind == "allowed" and body.max_dwell_min is None:
        raise problem(422, "validation_failed", "An allowed area needs a time limit (max_dwell_min, D30)")
    a = db.get(MapArea, area_id) or MapArea(id=area_id, site_id=site_id, config_version_id=d.id)
    a.kind, a.label, a.geom, a.max_dwell_min = body.kind, body.label, _geo(body.geometry, "Polygon"), body.max_dwell_min
    db.add(a)
    db.commit()
    return {"id": a.id}


@router.put("/drafts/{draft_id}/rules/{rule}")
def put_rule(site_id: uuid.UUID, draft_id: uuid.UUID, rule: str, body: RuleIn, db: Session = Depends(get_session),
             _=Depends(require("config.edit"))):
    d = _draft(db, site_id, draft_id)
    r = db.scalars(select(AlertRuleConfig).where(AlertRuleConfig.config_version_id == d.id,
                                                 AlertRuleConfig.rule == rule)).first()
    if r is None:
        r = AlertRuleConfig(config_version_id=d.id, rule=rule)
        db.add(r)
    r.params, r.enabled = body.params, body.enabled
    db.commit()
    return {"rule": rule, "params": r.params, "enabled": r.enabled}


@router.post("/drafts/{draft_id}/zones/auto-split", status_code=201)
def auto_split(site_id: uuid.UUID, draft_id: uuid.UUID, body: SplitIn, db: Session = Depends(get_session),
               _=Depends(require("config.edit"))):
    """Cut a route into zones of about zone_length_m, reusing existing zones the route already runs through (D40)."""
    d = _draft(db, site_id, draft_id)
    r = _route_in_draft(db, d, body.route_id)
    width = db.scalar(select(func.max(RouteSegment.corridor_width_m)).where(RouteSegment.route_id == r.id)) or 25
    length = db.scalar(text("SELECT ST_Length(geography(geom)) FROM site_config.route WHERE id = :r"), {"r": r.id})
    n = max(1, math.ceil(length / body.zone_length_m))
    existing = list(db.scalars(select(Zone).where(Zone.config_version_id == d.id)).all())
    count = len(existing)
    ordered: list[uuid.UUID] = []
    created = 0
    for i in range(n):
        a, b = i / n, (i + 1) / n
        # Share of this piece of route already inside an existing zone of the draft.
        best = db.execute(text("""
            SELECT z.id,
                   ST_Length(geography(ST_Intersection(ST_LineSubstring(r.geom, :a, :b), z.geom)))
                   / NULLIF(ST_Length(geography(ST_LineSubstring(r.geom, :a, :b))), 0) AS share
            FROM site_config.route r JOIN site_config.zone z ON z.config_version_id = :v
            WHERE r.id = :r ORDER BY share DESC NULLS LAST LIMIT 1"""), {"a": a, "b": b, "r": r.id, "v": d.id}).first()
        if best is not None and (best.share or 0) > 0.5:
            if not ordered or ordered[-1] != best.id:
                ordered.append(best.id)
            continue
        count += 1
        buffered = db.scalar(text("""
            SELECT ST_AsGeoJSON(geometry(ST_Buffer(geography(ST_LineSubstring(geom, :a, :b)), :w)))
            FROM site_config.route WHERE id = :r"""), {"a": a, "b": b, "w": width, "r": r.id})
        z = Zone(id=uuid7(), site_id=site_id, config_version_id=d.id, label=f"Zone {count}",
                 geom=from_geojson(json.loads(buffered), "Polygon"))
        db.add(z)
        db.flush()
        existing.append(z)
        ordered.append(z.id)
        created += 1
    delete_where(db, RouteZone, RouteZone.route_id == r.id)
    for i, zid in enumerate(ordered, start=1):
        db.add(RouteZone(route_id=r.id, zone_id=zid, seq=i))
    db.commit()
    return {"route_id": r.id, "zone_ids": ordered, "created": created, "reused": len(ordered) - created}


# ------------------------------------------------------------------ publish


def _validate(db: Session, d: ConfigVersion) -> list[dict]:
    errors: list[dict] = []
    for table, label in (("zone", "Zone"), ("map_area", "Area")):
        bad = db.execute(text(f"SELECT label FROM site_config.{table} WHERE config_version_id = :v "
                              "AND NOT ST_IsValid(geom)"), {"v": d.id}).scalars().all()
        errors += [{"field": f"{label} {lbl}", "code": "invalid_geometry",
                    "message": "Shape crosses itself or isn't closed"} for lbl in bad]
    routes = db.scalars(select(Route).where(Route.config_version_id == d.id)).all()
    if not routes:
        errors.append({"field": "routes", "code": "required", "message": "Add at least one route"})
    for r in routes:
        kinds = set(db.scalars(select(RoutePoint.kind).where(RoutePoint.route_id == r.id)).all())
        if "entry" not in kinds:
            errors.append({"field": f"Route {r.name}", "code": "required", "message": "Add at least one entry point"})
        if "exit" not in kinds:
            errors.append({"field": f"Route {r.name}", "code": "required", "message": "Add at least one exit point"})
        zone_ids = db.scalars(select(RouteZone.zone_id).where(RouteZone.route_id == r.id)).all()
        if not zone_ids:
            errors.append({"field": f"Route {r.name}", "code": "required", "message": "List the zones it passes through"})
        else:
            covered = db.scalar(text("""
                SELECT ST_Length(geography(ST_Intersection(r.geom, u.g))) / NULLIF(ST_Length(geography(r.geom)), 0)
                FROM site_config.route r,
                     (SELECT ST_Union(z.geom) AS g FROM site_config.route_zone rz
                      JOIN site_config.zone z ON z.id = rz.zone_id WHERE rz.route_id = :r) u
                WHERE r.id = :r"""), {"r": r.id})
            if covered is None or covered < 0.95:
                pct = 0 if covered is None else round(covered * 100)
                errors.append({"field": f"Route {r.name}", "code": "zones_incomplete",
                               "message": f"Its zones cover {pct}% of the route; they must cover at least 95%"})
        width = db.scalar(select(func.max(RouteSegment.corridor_width_m)).where(RouteSegment.route_id == r.id)) or 25
        far = db.execute(text("""
            SELECT c.label FROM site_config.checkpoint c JOIN site_config.route r ON r.id = c.route_id
            WHERE c.route_id = :r AND NOT ST_DWithin(geography(c.geom), geography(r.geom), :w)"""),
            {"r": r.id, "w": width}).scalars().all()
        errors += [{"field": f"Checkpoint {lbl}", "code": "off_route", "message": f"More than {width:.0f} m from the route"}
                   for lbl in far]
    return errors


@router.post("/drafts/{draft_id}/publish")
def publish(site_id: uuid.UUID, draft_id: uuid.UUID, db: Session = Depends(get_session),
            p: Principal = Depends(require("config.publish"))):
    d = _draft(db, site_id, draft_id)
    errors = _validate(db, d)
    if errors:
        raise _validation_problem(errors)
    prev = _published(db, site_id)
    if prev:
        prev.status = "superseded"
    d.status, d.published_by = "published", p.user_id
    emit(db, d, "version")
    audit.record(db, action="config.publish", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="config_version", entity_id=str(d.id), payload={"number": d.number})
    db.commit()
    return {"version_id": d.id, "number": d.number, "status": d.status}


def _validation_problem(errors: list[dict]) -> HTTPException:
    return HTTPException(422, detail={"code": "validation_failed", "title": "Fix these before publishing",
                                      "errors": errors})
