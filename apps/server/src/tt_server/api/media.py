"""Media server authentication hook (MediaMTX `authMethod: http`, device and media API §4.2).

Publishing to `live/<video_source_id>` needs that source's stream key as the password, while its patrol is active.
Publishing to `live/<drone stream code>` (the short address) needs no password: the code is the key, and it works only
while that drone has an active patrol.
Reading (analysis, dashboard playback through the station) needs the station's read token, from this machine only.
"""
import hmac
import ipaddress
import uuid

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..aerial.patrols import STREAM_CODE_RE, live_source_for_code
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
    if not isinstance(body, dict):
        return Response(status_code=400)
    action, path = body.get("action"), str(body.get("path") or "")
    user, password = body.get("user") or "", body.get("password") or ""
    if action in ("read", "playback"):
        local = _from_station(body.get("ip") or "0.0.0.0")  # noqa: S104
        want = get_settings().media_read_token
        ok = bool(want) and user == "station" and hmac.compare_digest(password.encode(), want.encode()) and local
        return Response(status_code=200 if ok else 401)
    if action != "publish" or not path.startswith("live/"):
        return Response(status_code=401)
    name = path.removeprefix("live/")
    if STREAM_CODE_RE.match(name):
        # The drone's short stream name is its own key; it works only while that drone's patrol is active.
        return Response(status_code=200 if live_source_for_code(db, name) is not None else 401)
    try:
        vs = db.get(VideoSource, uuid.UUID(name))
    except ValueError:
        return Response(status_code=401)
    if vs is None or not vs.stream_key_hash or not password or not hmac.compare_digest(token_hash(password), vs.stream_key_hash):
        return Response(status_code=401)
    if db.get(Patrol, vs.patrol_id).status != "active":
        return Response(status_code=401)
    return Response(status_code=200)
