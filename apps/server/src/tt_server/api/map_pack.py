"""The site's offline map pack: what is in it, asking for a new one, and serving its tiles, labels and icons to the
station's own screens (PRD D72, TRD T-UI-3, T-UI-6). Everything is served from the station's disk; no internet."""
import re
import uuid

from fastapi import APIRouter, Depends, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from .. import audit, maps
from ..auth.principal import Principal
from ..db import get_session
from .deps import problem, require

router = APIRouter(prefix="/app/v1/sites/{site_id}/map-pack", tags=["map pack"])
CACHE = {"Cache-Control": "private, max-age=86400"}


class BuildIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    basemap: bool = True
    terrain: bool = True


@router.get("")
def get_pack(site_id: uuid.UUID, _=Depends(require("dashboard.view"))):
    man = maps.manifest(site_id)
    return {"status": maps.status(site_id), "manifest": man,
            "base": f"/app/v1/sites/{site_id}/map-pack" if man else None}


@router.post("/build", status_code=202)
def request_build(site_id: uuid.UUID, body: BuildIn, db: Session = Depends(get_session),
                  p: Principal = Depends(require("config.publish"))):
    if maps.status(site_id).get("state") in ("requested", "building"):
        raise problem(409, "already_building", "A map pack is already being made for this site")
    try:
        maps.site_bbox(db, site_id)
    except maps.PackError as e:
        raise problem(422, "no_published_map", str(e)) from None
    maps.request_build(site_id, by=str(p.user_id), basemap=body.basemap, terrain=body.terrain)
    audit.record(db, action="map_pack.request", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="site", entity_id=str(site_id), payload=body.model_dump())
    db.commit()
    return maps.status(site_id)


@router.get("/tiles/{layer}/{z}/{x}/{y}")
def get_tile(site_id: uuid.UUID, layer: str, z: int, x: int, y: int, _=Depends(require("dashboard.view"))):
    if layer not in ("basemap", "terrain") or not (0 <= z <= 22 and 0 <= x < 2 ** z and 0 <= y < 2 ** z):
        raise problem(404, "not_found", "No such tile")
    t = maps.tile(site_id, layer, z, x, y)
    if t is None:
        return Response(status_code=204, headers=CACHE)
    data, ctype, enc = t
    headers = dict(CACHE)
    if enc:
        headers["Content-Encoding"] = enc
    return Response(data, media_type=ctype, headers=headers)


_RANGE = re.compile(r"^\d{1,5}-\d{1,5}$")


@router.get("/fonts/{stack}/{rng}.pbf")
def get_glyphs(site_id: uuid.UUID, stack: str, rng: str, _=Depends(require("dashboard.view"))):
    """Label glyphs. A missing range (a script we didn't pack) is an empty answer, so the map still draws."""
    font = stack.split(",")[0].strip()
    if font not in maps.FONTS or not _RANGE.match(rng):
        return Response(b"", media_type="application/x-protobuf", headers=CACHE)
    p = maps.pack_dir(site_id) / "fonts" / font / f"{rng}.pbf"
    if not p.is_file():
        return Response(b"", media_type="application/x-protobuf", headers=CACHE)
    return FileResponse(p, media_type="application/x-protobuf", headers=CACHE)


@router.get("/sprites/{name}")
def get_sprite(site_id: uuid.UUID, name: str, _=Depends(require("dashboard.view"))):
    if name not in maps.SPRITES:
        raise problem(404, "not_found", "No such icon set")
    p = maps.pack_dir(site_id) / "sprites" / name
    if not p.is_file():
        raise problem(404, "not_found", "This pack has no icons")
    return FileResponse(p, media_type="application/json" if name.endswith(".json") else "image/png", headers=CACHE)
