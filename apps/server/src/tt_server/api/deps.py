"""Request dependencies: database session, current principal, permission checks."""
import uuid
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


def problem(status_code: int, code: str, title: str, detail: str | None = None,
            headers: dict[str, str] | None = None) -> HTTPException:
    """RFC 9457-style error body (API README §2.2)."""
    return HTTPException(status_code, detail={"code": code, "title": title, "detail": detail}, headers=headers)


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


def _log_break_glass(db: Session, p: Principal, site_id, request: Request, permission: str) -> None:
    """Every request made with break-glass access is in the audit log (T-ROLE-10)."""
    from .. import audit  # noqa: PLC0415

    audit.record(db, action="breakglass.access", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="request", entity_id=request.url.path[:120],
                 payload={"method": request.method, "path": request.url.path, "permission": permission})
    db.commit()


def _site_of(raw) -> uuid.UUID | None:
    """The site id from the request; a malformed one is refused cleanly (VAPT 2026-12: it was a 500)."""
    if not raw:
        return None
    try:
        return uuid.UUID(str(raw))
    except ValueError:
        raise problem(status.HTTP_404_NOT_FOUND, "not_found", "No such site") from None


def require(permission: str) -> Callable[..., Principal]:
    """Dependency factory: permission at the request's site (path or query `site_id`), plus step-up if needed."""

    def check(request: Request, p: Principal = Depends(current_principal),
              db: Session = Depends(get_session)) -> Principal:
        site_id = _site_of(request.path_params.get("site_id") or request.query_params.get("site_id")
                           or get_settings().site_id)
        if not p.can(permission, site_id):
            raise problem(status.HTTP_403_FORBIDDEN, "forbidden", "You don't have permission for this action")
        if p.only_by_break_glass(permission, site_id):
            _log_break_glass(db, p, site_id, request, permission)
        if permission in STEP_UP and permission not in NEVER_STEP_UP and not p.stepped_up:
            raise problem(status.HTTP_403_FORBIDDEN, "step_up_required", "Enter your authenticator code again")
        return p

    return check


def require_any(*permissions: str) -> Callable[..., Principal]:
    """Passes if the caller has any one of the permissions at the request's site (no step-up)."""

    def check(request: Request, p: Principal = Depends(current_principal),
              db: Session = Depends(get_session)) -> Principal:
        site_id = _site_of(request.path_params.get("site_id") or get_settings().site_id)
        allowed = [perm for perm in permissions if p.can(perm, site_id)]
        if not allowed:
            raise problem(status.HTTP_403_FORBIDDEN, "forbidden", "You don't have permission for this action")
        if all(p.only_by_break_glass(perm, site_id) for perm in allowed):
            _log_break_glass(db, p, site_id, request, allowed[0])
        return p

    return check
