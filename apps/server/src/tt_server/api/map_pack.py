"""Offline map packs and the trail catalogue.

The site's own pack (PRD D72, TRD T-UI-3, T-UI-6) and one pack per catalogue trail (D73), served from the station's
disk to its own screens; no internet. The catalogue lists trails that well-known organisers run, so a trek can be
planned by organiser, trail, group size and date, with the trail's map."""
import re
import uuid

from fastapi import APIRouter, Depends, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from .. import audit, catalogue, maps
from ..auth.principal import Principal
from ..db import get_session
from ..models.platform import Site
from .deps import problem, require
from .treks import published_route

router = APIRouter(prefix="/app/v1/sites/{site_id}/map-pack", tags=["map pack"])
trails_router = APIRouter(prefix="/app/v1/sites/{site_id}/catalogue", tags=["trail catalogue"])
CACHE = {"Cache-Control": "private, max-age=86400"}
_RANGE = re.compile(r"^\d{1,5}-\d{1,5}$")


class BuildIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    basemap: bool = True
    terrain: bool = True


class RouteLink(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route_id: uuid.UUID | None = None  # the route's stable_id on this site's map; None removes the link


# ------------------------------------------------------------------ shared by site and trail packs

def _info(key, base: str) -> dict:
    man = maps.manifest(key)
    return {"status": maps.status(key), "manifest": man, "base": base if man else None}


def _tile(key, layer: str, z: int, x: int, y: int) -> Response:
    if layer not in ("basemap", "terrain") or not (0 <= z <= 22 and 0 <= x < 2 ** z and 0 <= y < 2 ** z):
        raise problem(404, "not_found", "No such tile")
    t = maps.tile(key, layer, z, x, y)
    if t is None:
        return Response(status_code=204, headers=CACHE)
    data, ctype, enc = t
    headers = dict(CACHE)
    if enc:
        headers["Content-Encoding"] = enc
    return Response(data, media_type=ctype, headers=headers)


def _glyphs(key, stack: str, rng: str) -> Response:
    """Label glyphs. A missing range (a script we didn't pack) is an empty answer, so the map still draws."""
    font = stack.split(",")[0].strip()
    p = maps.pack_dir(key) / "fonts" / font / f"{rng}.pbf"
    if font not in maps.FONTS or not _RANGE.match(rng) or not p.is_file():
        return Response(b"", media_type="application/x-protobuf", headers=CACHE)
    return FileResponse(p, media_type="application/x-protobuf", headers=CACHE)


def _sprite(key, name: str) -> Response:
    if name not in maps.SPRITES:
        raise problem(404, "not_found", "No such icon set")
    p = maps.pack_dir(key) / "sprites" / name
    if not p.is_file():
        raise problem(404, "not_found", "This pack has no icons")
    return FileResponse(p, media_type="application/json" if name.endswith(".json") else "image/png", headers=CACHE)


def _request(db: Session, key, site_id: uuid.UUID, p: Principal, body: BuildIn, entity: str, entity_id: str) -> dict:
    if maps.status(key).get("state") in ("requested", "building"):
        raise problem(409, "already_building", "A map pack is already being made for this place")
    maps.request_build(key, by=str(p.user_id), basemap=body.basemap, terrain=body.terrain)
    audit.record(db, action="map_pack.request", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity=entity, entity_id=entity_id, payload=body.model_dump())
    db.commit()
    return maps.status(key)


# ------------------------------------------------------------------ the site's own pack

@router.get("")
def get_pack(site_id: uuid.UUID, _=Depends(require("dashboard.view"))):
    return _info(site_id, f"/app/v1/sites/{site_id}/map-pack")


@router.post("/build", status_code=202)
def request_build(site_id: uuid.UUID, body: BuildIn, db: Session = Depends(get_session),
                  p: Principal = Depends(require("config.publish"))):
    try:
        maps.site_bbox(db, site_id)
    except maps.PackError as e:
        raise problem(422, "no_published_map", str(e)) from None
    return _request(db, site_id, site_id, p, body, "site", str(site_id))


@router.get("/tiles/{layer}/{z}/{x}/{y}")
def get_tile(site_id: uuid.UUID, layer: str, z: int, x: int, y: int, _=Depends(require("dashboard.view"))):
    return _tile(site_id, layer, z, x, y)


@router.get("/fonts/{stack}/{rng}.pbf")
def get_glyphs(site_id: uuid.UUID, stack: str, rng: str, _=Depends(require("dashboard.view"))):
    return _glyphs(site_id, stack, rng)


@router.get("/sprites/{name}")
def get_sprite(site_id: uuid.UUID, name: str, _=Depends(require("dashboard.view"))):
    return _sprite(site_id, name)


# ------------------------------------------------------------------ the trail catalogue (D73)

def _trail(trail_id: str) -> dict:
    t = catalogue.trail(trail_id)
    if t is None:
        raise problem(404, "not_found", "No such trail in the catalogue")
    return t


def _links(site: Site) -> dict:
    return dict((site.settings or {}).get("catalogue_routes", {}))


@trails_router.get("")
def get_catalogue(site_id: uuid.UUID, db: Session = Depends(get_session), _=Depends(require("dashboard.view"))):
    """Organisers, their trails, which route on this site's map each trail is, and each trail's map pack."""
    site = db.get(Site, site_id)
    if site is None:
        raise problem(404, "not_found", "Site not found")
    links = _links(site)
    data = catalogue.data()
    trails = []
    for t in data["trails"]:
        route = None
        if t["id"] in links:
            r = published_route(db, site_id, uuid.UUID(links[t["id"]]))
            route = {"route_id": str(r.stable_id), "name": r.name} if r else None
        key = maps.trail_key(t["id"])
        trails.append({**t, "route": route,
                       "map_pack": _info(key, f"/app/v1/sites/{site_id}/catalogue/trails/{t['id']}/map-pack")})
    return {"checked": data["checked"], "about": data["about"], "organisers": data["organisers"], "trails": trails}


@trails_router.put("/trails/{trail_id}/route")
def link_route(site_id: uuid.UUID, trail_id: str, body: RouteLink, db: Session = Depends(get_session),
               p: Principal = Depends(require("config.publish"))):
    """Says which route on this site's published map is this trail, so treks planned from the list run on it."""
    _trail(trail_id)
    site = db.get(Site, site_id)
    links = _links(site)
    if body.route_id is None:
        links.pop(trail_id, None)
    else:
        if published_route(db, site_id, body.route_id) is None:
            raise problem(422, "unknown_route", "That route is not on this site's published map")
        links[trail_id] = str(body.route_id)
    site.settings = {**(site.settings or {}), "catalogue_routes": links}
    flag_modified(site, "settings")
    audit.record(db, action="catalogue.link_route", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="trail", entity_id=trail_id, payload={"route_id": str(body.route_id) if body.route_id else None})
    db.commit()
    return {"trail_id": trail_id, "route_id": links.get(trail_id)}


@trails_router.get("/trails/{trail_id}/map-pack")
def get_trail_pack(site_id: uuid.UUID, trail_id: str, _=Depends(require("dashboard.view"))):
    _trail(trail_id)
    return _info(maps.trail_key(trail_id), f"/app/v1/sites/{site_id}/catalogue/trails/{trail_id}/map-pack")


@trails_router.post("/trails/{trail_id}/map-pack/build", status_code=202)
def request_trail_build(site_id: uuid.UUID, trail_id: str, body: BuildIn, db: Session = Depends(get_session),
                        p: Principal = Depends(require("config.publish"))):
    t = _trail(trail_id)
    if not catalogue.has_points(t):
        raise problem(422, "no_points", "This trail has no known points yet. Import its GPX track on the Map page "
                      "and link it to this trail; the site's own map pack then covers it.")
    return _request(db, maps.trail_key(trail_id), site_id, p, body, "trail", trail_id)


@trails_router.get("/trails/{trail_id}/map-pack/tiles/{layer}/{z}/{x}/{y}")
def get_trail_tile(site_id: uuid.UUID, trail_id: str, layer: str, z: int, x: int, y: int,
                   _=Depends(require("dashboard.view"))):
    _trail(trail_id)
    return _tile(maps.trail_key(trail_id), layer, z, x, y)


@trails_router.get("/trails/{trail_id}/map-pack/fonts/{stack}/{rng}.pbf")
def get_trail_glyphs(site_id: uuid.UUID, trail_id: str, stack: str, rng: str, _=Depends(require("dashboard.view"))):
    _trail(trail_id)
    return _glyphs(maps.trail_key(trail_id), stack, rng)


@trails_router.get("/trails/{trail_id}/map-pack/sprites/{name}")
def get_trail_sprite(site_id: uuid.UUID, trail_id: str, name: str, _=Depends(require("dashboard.view"))):
    _trail(trail_id)
    return _sprite(maps.trail_key(trail_id), name)
