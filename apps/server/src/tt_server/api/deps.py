"""Request dependencies: database session, current principal, permission checks."""
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..auth.principal import Principal, load_principal
from ..auth.roles import NEVER_STEP_UP, STEP_UP
from ..auth.security import token_hash
from ..config import get_settings
from ..db import get_session
from ..models.platform import AuthSession, DeviceEnrolment, User

COOKIE = "tt_session"


def problem(status_code: int, code: str, title: str, detail: str | None = None) -> HTTPException:
    """RFC 9457-style error body (API README §2.2)."""
    return HTTPException(status_code, detail={"code": code, "title": title, "detail": detail})


def current_session(request: Request, db: Session = Depends(get_session)) -> AuthSession:
    token = request.cookies.get(COOKIE) or request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not token:
        raise problem(status.HTTP_401_UNAUTHORIZED, "unauthenticated", "Log in first")
    sess = db.scalars(select(AuthSession).where(AuthSession.token_hash == token_hash(token))).first()
    now = datetime.now(UTC)
    if sess is None or sess.revoked_at is not None or sess.expires_at <= now:
        raise problem(status.HTTP_401_UNAUTHORIZED, "unauthenticated", "Session expired. Log in again.")
    if sess.device_id is not None:
        # Shift handover lists checkpoint phones not heard from recently (T-EDGE-6). At most once a minute.
        db.execute(update(DeviceEnrolment).where(
            DeviceEnrolment.id == sess.device_id,
            (DeviceEnrolment.last_seen_at.is_(None)) | (DeviceEnrolment.last_seen_at < now - timedelta(minutes=1))
        ).values(last_seen_at=now))
        db.commit()
    return sess


def current_principal(sess: AuthSession = Depends(current_session), db: Session = Depends(get_session)) -> Principal:
    user = db.get(User, sess.user_id)
    if user is None or user.disabled_at is not None or user.locked_local_at is not None:
        raise problem(status.HTTP_401_UNAUTHORIZED, "unauthenticated", "This account is disabled or locked")
    p = load_principal(db, user)
    window = timedelta(minutes=get_settings().stepup_minutes)
    p.stepped_up = sess.last_stepup_at is not None and datetime.now(UTC) - sess.last_stepup_at <= window
    return p


def require(permission: str) -> Callable[..., Principal]:
    """Dependency factory: permission at the request's site (path or query `site_id`), plus step-up if needed."""

    def check(request: Request, p: Principal = Depends(current_principal)) -> Principal:
        raw = request.path_params.get("site_id") or request.query_params.get("site_id") or get_settings().site_id
        site_id = None
        if raw:
            import uuid

            site_id = uuid.UUID(str(raw))
        if not p.can(permission, site_id):
            raise problem(status.HTTP_403_FORBIDDEN, "forbidden", "You don't have permission for this action")
        if permission in STEP_UP and permission not in NEVER_STEP_UP and not p.stepped_up:
            raise problem(status.HTTP_403_FORBIDDEN, "step_up_required", "Enter your authenticator code again")
        return p

    return check


def require_any(*permissions: str) -> Callable[..., Principal]:
    """Passes if the caller has any one of the permissions at the request's site (no step-up)."""

    def check(request: Request, p: Principal = Depends(current_principal)) -> Principal:
        import uuid

        raw = request.path_params.get("site_id") or get_settings().site_id
        site_id = uuid.UUID(str(raw)) if raw else None
        if not any(p.can(perm, site_id) for perm in permissions):
            raise problem(status.HTTP_403_FORBIDDEN, "forbidden", "You don't have permission for this action")
        return p

    return check
