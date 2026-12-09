"""Login, guide PIN login, step-up, logout, me (App API §2.1, T-SEC-1, T-ROLE-4, T-ROLE-5)."""
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..auth.principal import Principal
from ..auth.security import hash_secret, new_token, token_hash, valid_pin, verify_secret, verify_totp
from ..config import get_settings
from ..db import get_session
from ..models.operations import AuditEvent
from ..models.platform import AuthSession, DeviceEnrolment, PinAttempt, User
from .deps import COOKIE, current_principal, current_session, problem

router = APIRouter(prefix="/app/v1/session", tags=["session"])


class LoginIn(BaseModel):
    username: str
    password: str
    # Optional (D76): only needed when the station asks for it at login. Given and right, it also counts as a
    # step-up, so risky actions don't ask again for a few minutes.
    totp: str | None = Field(default=None, max_length=8)


class PinIn(BaseModel):
    device_token: str
    username: str
    pin: str


class StepUpIn(BaseModel):
    totp: str


class MeOut(BaseModel):
    user_id: uuid.UUID
    kind: str
    roles: list[dict]
    permissions_platform: list[str]


def _open_session(db: Session, user: User, method: str, device_id: uuid.UUID | None, hours: float) -> str:
    token, h = new_token()
    now = datetime.now(UTC)
    db.add(AuthSession(user_id=user.id, token_hash=h, method=method, device_id=device_id,
                       expires_at=now + timedelta(hours=hours),
                       last_stepup_at=now if method == "password_totp" else None))
    return token


def _usable(user: User | None) -> bool:
    return user is not None and user.disabled_at is None and user.locked_local_at is None


THROTTLE_WINDOW = timedelta(minutes=15)
_DUMMY_HASH = hash_secret("not a real password")


def _throttled(db: Session, action: str, actor_id: str | None, client: str | None = None, limit: int = 0) -> None:
    """Too many wrong passwords or codes: wait (the audit log is the counter).

    For logins the count is per username AND per device address, so someone typing wrong passwords on purpose
    can't lock the site lead out from another machine (VAPT 2026-12); a per-address limit stops guessing
    across many usernames.
    """
    q = select(func.count()).select_from(AuditEvent).where(
        AuditEvent.action == action, AuditEvent.at > datetime.now(UTC) - THROTTLE_WINDOW)
    if actor_id is not None:
        q = q.where(AuditEvent.actor_id == actor_id)
    if client is not None:
        q = q.where(AuditEvent.entity == "client", AuditEvent.entity_id == client)
    if db.scalar(q) >= (limit or get_settings().login_max_failures):
        raise problem(status.HTTP_429_TOO_MANY_REQUESTS, "too_many_attempts",
                      "Too many wrong tries. Wait 15 minutes, then try again.")


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=get_settings().cookie_secure)


@router.post("/login", response_model=MeOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_session)):
    client = (request.client.host if request.client else "unknown")[:64]
    _throttled(db, "login.failed", body.username[:64], client)
    _throttled(db, "login.failed", None, client, limit=get_settings().login_max_failures * 5)
    user = db.scalars(select(User).where(User.username == body.username)).first()
    code = (body.totp or "").strip()
    if not code and get_settings().login_code_required:
        raise problem(status.HTTP_401_UNAUTHORIZED, "code_required", "This station also needs the authenticator code")
    if not _usable(user):
        verify_secret(_DUMMY_HASH, body.password)  # same work as a real check, so timing doesn't reveal usernames
    if not _usable(user) or not verify_secret(user.password_hash, body.password) or (
        code and not verify_totp(user.totp_secret, code)
    ):
        audit.record(db, action="login.failed", actor_kind="user", actor_id=body.username[:64],
                     entity="client", entity_id=client)
        db.commit()
        raise problem(status.HTTP_401_UNAUTHORIZED, "unauthenticated",
                      "Wrong username, password or code" if code else "Wrong username or password")
    token = _open_session(db, user, "password_totp" if code else "password", None, get_settings().session_hours)
    audit.record(db, action="login", actor_kind="user", actor_id=str(user.id))
    db.commit()
    _set_cookie(response, token)
    return _me(db, user)


@router.post("/pin", response_model=MeOut)
def pin_login(body: PinIn, response: Response, db: Session = Depends(get_session)):
    """Guide PIN on a shared, enrolled Checkpoint device (T-ROLE-5)."""
    device = db.scalars(select(DeviceEnrolment).where(DeviceEnrolment.token_hash == token_hash(body.device_token))).first()
    if device is None or device.revoked_at is not None or device.kind != "checkpoint":
        raise problem(status.HTTP_401_UNAUTHORIZED, "unauthenticated", "This device isn't enrolled")
    user = db.scalars(select(User).where(User.username == body.username)).first()
    if not _usable(user):
        raise problem(status.HTTP_401_UNAUTHORIZED, "unauthenticated", "Wrong guide or PIN")
    att = db.scalars(select(PinAttempt).where(PinAttempt.user_id == user.id, PinAttempt.device_id == device.id)).first()
    if att is None:
        att = PinAttempt(user_id=user.id, device_id=device.id, failures=0, locked=False)
        db.add(att)
    if att.locked:
        raise problem(status.HTTP_423_LOCKED, "pin_locked", "Too many wrong PINs on this device. Ask the site lead.")
    if not valid_pin(body.pin) or not verify_secret(user.pin_hash, body.pin):
        att.failures += 1
        att.locked = att.failures >= get_settings().pin_max_attempts
        audit.record(db, action="pin.failed", actor_kind="user", actor_id=str(user.id), entity="device",
                     entity_id=str(device.id))
        db.commit()
        raise problem(status.HTTP_401_UNAUTHORIZED, "unauthenticated", "Wrong guide or PIN")
    att.failures = 0
    # Idle lock is enforced by the app; the server session lasts one shift.
    token = _open_session(db, user, "pin", device.id, get_settings().session_hours)
    audit.record(db, action="login.pin", actor_kind="user", actor_id=str(user.id), entity="device",
                 entity_id=str(device.id))
    db.commit()
    _set_cookie(response, token)
    return _me(db, user)


@router.post("/stepup", status_code=204)
def step_up(body: StepUpIn, sess: AuthSession = Depends(current_session), db: Session = Depends(get_session)):
    user = db.get(User, sess.user_id)
    _throttled(db, "stepup.failed", str(user.id))
    if not verify_totp(user.totp_secret, body.totp):
        audit.record(db, action="stepup.failed", actor_kind="user", actor_id=str(user.id))
        db.commit()
        raise problem(status.HTTP_401_UNAUTHORIZED, "unauthenticated", "Wrong code")
    sess.last_stepup_at = datetime.now(UTC)
    audit.record(db, action="stepup", actor_kind="user", actor_id=str(user.id))
    db.commit()


@router.post("/logout", status_code=204)
def logout(response: Response, sess: AuthSession = Depends(current_session), db: Session = Depends(get_session)):
    sess.revoked_at = datetime.now(UTC)
    db.commit()
    response.delete_cookie(COOKIE)


@router.get("/me", response_model=MeOut)
def me(p: Principal = Depends(current_principal), db: Session = Depends(get_session)):
    return _me(db, db.get(User, p.user_id))


def _me(db: Session, user: User) -> MeOut:
    from ..auth.principal import load_principal

    p = load_principal(db, user)
    return MeOut(
        user_id=user.id,
        kind=user.kind,
        roles=[{"role": g.role, "scope_type": g.scope_type, "site_id": g.site_id,
                "operator_account_id": g.operator_account_id} for g in p.grants],
        permissions_platform=sorted(p.permissions(None)),
    )


@router.get("/sites")
def my_sites(p: Principal = Depends(current_principal), db: Session = Depends(get_session)):
    """Sites this user can open, for the site picker."""
    from ..models.platform import Site

    ids = p.site_ids()
    q = select(Site) if ids is None else select(Site).where(Site.id.in_(ids))
    return [{"id": s.id, "name": s.name, "timezone": s.timezone} for s in db.scalars(q.order_by(Site.name)).all()]
