"""Media server authentication hook (MediaMTX `authMethod: http`, device and media API §4.2).

Publishing to `live/<video_source_id>` needs that source's stream key as the password, while its patrol is active.
Reading (analysis, dashboard playback through the station) needs the station's read token, from this machine only.
"""
import ipaddress
import uuid

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..auth.security import token_hash
from ..config import get_settings
from ..db import get_session
from ..models.operations import Patrol, VideoSource

router = APIRouter(tags=["media"])


def _from_station(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    nets = [n.strip() for n in get_settings().media_reader_networks.split(",") if n.strip()]
    return any(addr in ipaddress.ip_network(n, strict=False) for n in nets)


@router.post("/media/auth", include_in_schema=False)
async def media_auth(request: Request, db: Session = Depends(get_session)):
    try:
        body = await request.json()
    except ValueError:
        return Response(status_code=400)
    action, path = body.get("action"), str(body.get("path") or "")
    user, password = body.get("user") or "", body.get("password") or ""
    if action in ("read", "playback"):
        local = _from_station(body.get("ip") or "0.0.0.0")  # noqa: S104
        ok = user == "station" and password == get_settings().media_read_token and local
        return Response(status_code=200 if ok else 401)
    if action != "publish" or not path.startswith("live/"):
        return Response(status_code=401)
    try:
        vs = db.get(VideoSource, uuid.UUID(path.removeprefix("live/")))
    except ValueError:
        return Response(status_code=401)
    if vs is None or not vs.stream_key_hash or not password or token_hash(password) != vs.stream_key_hash:
        return Response(status_code=401)
    if db.get(Patrol, vs.patrol_id).status != "active":
        return Response(status_code=401)
    return Response(status_code=200)
