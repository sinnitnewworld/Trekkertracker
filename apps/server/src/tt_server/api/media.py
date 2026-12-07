"""Media server authentication hook (MediaMTX `authMethod: http`, device and media API §4.2).

Publishing to `live/<video_source_id>` needs that source's stream key as the password, while its patrol is active.
Reading (analysis, dashboard playback through the station) needs the station's read token, from this machine only.
"""
import hmac
import ipaddress
import threading
import time
import uuid
from collections import deque

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..auth.security import token_hash
from ..config import get_settings
from ..db import get_session
from ..models.operations import Patrol, VideoSource

router = APIRouter(tags=["media"])


def _in(ip: str, networks: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    nets = [n.strip() for n in networks.split(",") if n.strip()]
    return any(addr in ipaddress.ip_network(n, strict=False) for n in nets)


def _from_station(ip: str) -> bool:
    return _in(ip, get_settings().media_reader_networks)


class _Failures:
    """Wrong stream keys or read tokens per client address, in the last minute (VAPT F5)."""

    LIMIT, WINDOW = 20, 60.0

    def __init__(self) -> None:
        self.seen: dict[str, deque] = {}
        self.lock = threading.Lock()

    def _recent(self, ip: str) -> deque:
        now = time.monotonic()
        q = self.seen.setdefault(ip, deque())
        while q and q[0] < now - self.WINDOW:
            q.popleft()
        return q

    def blocked(self, ip: str) -> bool:
        with self.lock:
            return len(self._recent(ip)) >= self.LIMIT

    def add(self, ip: str) -> None:
        with self.lock:
            self._recent(ip).append(time.monotonic())
            if len(self.seen) > 10_000:
                self.seen = {k: q for k, q in self.seen.items() if q}


FAILURES = _Failures()


@router.post("/media/auth", include_in_schema=False)
async def media_auth(request: Request, db: Session = Depends(get_session)):
    # Only the station's own media server may ask (VAPT F5). Compose sets TT_MEDIA_AUTH_CALLERS to the station
    # network; empty (a developer's machine, tests) allows any caller.
    callers = get_settings().media_auth_callers
    if callers and not _in(request.client.host if request.client else "", callers):
        return Response(status_code=403)
    try:
        body = await request.json()
    except ValueError:
        return Response(status_code=400)
    action, path = body.get("action"), str(body.get("path") or "")
    user, password = str(body.get("user") or ""), str(body.get("password") or "")
    who = str(body.get("ip") or "0.0.0.0")  # noqa: S104 - the address of the drone or reader, as the media server saw it
    if FAILURES.blocked(who):
        return Response(status_code=429)
    if action in ("read", "playback"):
        ok = user == "station" and hmac.compare_digest(password.encode(), get_settings().media_read_token.encode()) \
            and _from_station(who)
        if not ok:
            FAILURES.add(who)
        return Response(status_code=200 if ok else 401)
    if action != "publish" or not path.startswith("live/"):
        return Response(status_code=401)
    try:
        vs = db.get(VideoSource, uuid.UUID(path.removeprefix("live/")))
    except ValueError:
        return Response(status_code=401)
    if vs is None or not vs.stream_key_hash or not password or \
            not hmac.compare_digest(token_hash(password), vs.stream_key_hash):
        FAILURES.add(who)
        return Response(status_code=401)
    if db.get(Patrol, vs.patrol_id).status != "active":
        return Response(status_code=401)
    return Response(status_code=200)
