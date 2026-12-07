"""Tracker App: anonymous group GPS sharing (App API §2.6, T-TRK-1). No accounts, no personal fields."""
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth.security import new_token, token_hash
from ..db import get_session
from ..models.people import Credential, PositionFix, TrackerSession, Trekker
from ..outbox import emit
from .deps import problem

router = APIRouter(prefix="/app/v1/tracker", tags=["tracker app"])


class SessionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    credential_token: str = Field(description="Any group member's wristband QR")


class Fix(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID
    t: datetime
    lon: float = Field(ge=-180, le=180)
    lat: float = Field(ge=-90, le=90)
    accuracy_m: float | None = Field(None, ge=0)
    battery_pct: float | None = Field(None, ge=0, le=100)


class FixBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fixes: list[Fix] = Field(max_length=500)


def _session(authorization: str = Header(""), db: Session = Depends(get_session)) -> TrackerSession:
    token = authorization.removeprefix("Bearer ").strip()
    s = db.scalars(select(TrackerSession).where(TrackerSession.token_hash == token_hash(token))).first() if token else None
    if s is None or s.ended_at is not None:
        raise problem(401, "unauthenticated", "Sharing has stopped. Scan the wristband again to restart.")
    # Sharing ends when everyone in the group has checked out.
    active = db.scalar(select(func.count()).select_from(Trekker).where(Trekker.group_id == s.group_id,
                                                                     Trekker.status != "checked_out")) or 0
    if active == 0:
        s.ended_at = func.now()
        db.commit()
        raise problem(401, "unauthenticated", "This group has checked out. Sharing has stopped.")
    return s


@router.post("/sessions", status_code=201)
def start(body: SessionIn, request: Request, db: Session = Depends(get_session)):
    # Wrong wristband codes count with wrong logins from the same address, so codes can't be guessed (VAPT F6).
    from .session import FAILURES, _client_ip, _ip_throttled  # noqa: PLC0415

    _ip_throttled(request)
    cred = db.scalars(select(Credential).where(Credential.token == body.credential_token)).first()
    if cred is None or cred.revoked_at is not None:
        FAILURES.add(_client_ip(request))
        raise problem(401, "unauthenticated", "That wristband isn't active")
    tk = db.get(Trekker, cred.trekker_id)
    token, h = new_token()
    db.add(TrackerSession(site_id=tk.site_id, group_id=tk.group_id, token_hash=h))
    db.commit()
    return {"session_token": token, "interval_s": 30}


@router.post("/fixes")
def add_fixes(body: FixBatch, s: TrackerSession = Depends(_session), db: Session = Depends(get_session)):
    accepted = 0
    for f in body.fixes:
        if db.get(PositionFix, f.id):
            continue
        pf = PositionFix(id=f.id, site_id=s.site_id, group_id=s.group_id, source="tracker_app",
                         geom=func.ST_SetSRID(func.ST_MakePoint(f.lon, f.lat), 4326), accuracy_m=f.accuracy_m,
                         battery_pct=f.battery_pct, fixed_at=f.t)
        db.add(pf)
        db.flush()
        emit(db, pf)
        accepted += 1
    db.commit()
    return {"accepted": accepted}


@router.delete("/sessions/current", status_code=204)
def stop(s: TrackerSession = Depends(_session), db: Session = Depends(get_session)):
    s.ended_at = func.now()
    db.commit()
