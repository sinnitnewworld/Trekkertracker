"""Break-glass: time-limited support access to one site (F-ROLE-7, T-ROLE-10).

A support engineer asks, with a reason, for up to 4 hours. A site lead (or platform admin) approves or refuses; it
can be ended early. While active, the dashboard shows it to everyone at the site, the access is read-only, and every
request made with it is written to the audit log.
"""
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..auth.principal import Principal
from ..db import get_session
from ..models.platform import BreakGlassGrant, Site, User
from .deps import current_principal, problem, require

router = APIRouter(prefix="/app/v1", tags=["break-glass"])
MAX_HOURS = 4


class AskIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=10, max_length=500)
    hours: int = Field(2, ge=1, le=MAX_HOURS)


class DecideIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str | None = Field(None, max_length=300)


def _state(g: BreakGlassGrant, now: datetime) -> str:
    if g.status == "active" and g.ends_at <= now:
        return "ended"
    return g.status


def _out(db: Session, g: BreakGlassGrant, now: datetime) -> dict:
    who = db.get(User, g.user_id)
    by = db.get(User, g.approved_by) if g.approved_by else None
    return {"id": g.id, "site_id": g.site_id, "user": who.display_name or who.username if who else None,
            "reason": g.reason, "hours": g.hours, "status": _state(g, now), "asked_at": g.starts_at if
            g.status == "pending" else None, "starts_at": g.starts_at if g.status != "pending" else None,
            "ends_at": g.ends_at if g.status in ("active", "ended") else None,
            "decided_by": (by.display_name or by.username) if by else None, "decided_at": g.decided_at}


def _grant(db: Session, site_id: uuid.UUID, grant_id: uuid.UUID) -> BreakGlassGrant:
    g = db.get(BreakGlassGrant, grant_id)
    if g is None or g.site_id != site_id:
        raise problem(404, "not_found", "Request not found")
    return g


@router.post("/sites/{site_id}/break-glass", status_code=201)
def ask(site_id: uuid.UUID, body: AskIn, db: Session = Depends(get_session),
        p: Principal = Depends(current_principal)):
    """A support engineer asks for access to this site."""
    if not any(g.role == "support_engineer" and (g.scope_type == "platform" or g.site_id == site_id)
               for g in p.grants):
        raise problem(403, "forbidden", "Only support engineers ask for break-glass access")
    if db.get(Site, site_id) is None:
        raise problem(404, "not_found", "Site not found")
    now = datetime.now(UTC)
    g = BreakGlassGrant(user_id=p.user_id, site_id=site_id, reason=body.reason, hours=body.hours, starts_at=now,
                        ends_at=now, status="pending")
    db.add(g)
    db.flush()
    audit.record(db, action="breakglass.requested", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="break_glass_grant", entity_id=str(g.id), payload={"hours": body.hours, "reason": body.reason})
    db.commit()
    return _out(db, g, now)


@router.get("/sites/{site_id}/break-glass")
def site_list(site_id: uuid.UUID, db: Session = Depends(get_session),
              _: Principal = Depends(require("dashboard.view"))):
    """Pending and active requests (shown on the dashboard), then the last few decided ones."""
    now = datetime.now(UTC)
    rows = db.scalars(select(BreakGlassGrant).where(BreakGlassGrant.site_id == site_id)
                      .order_by(BreakGlassGrant.starts_at.desc()).limit(20)).all()
    out = [_out(db, g, now) for g in rows]
    return sorted(out, key=lambda x: {"active": 0, "pending": 1}.get(x["status"], 2))


@router.get("/break-glass/mine")
def mine(db: Session = Depends(get_session), p: Principal = Depends(current_principal)):
    now = datetime.now(UTC)
    rows = db.scalars(select(BreakGlassGrant).where(BreakGlassGrant.user_id == p.user_id)
                      .order_by(BreakGlassGrant.starts_at.desc()).limit(20)).all()
    return [_out(db, g, now) | {"site": (db.get(Site, g.site_id).name if g.site_id else None)} for g in rows]


def _decide(db: Session, site_id, grant_id, p: Principal, action: str, note: str | None) -> dict:
    g = _grant(db, site_id, grant_id)
    now = datetime.now(UTC)
    if g.user_id == p.user_id:
        raise problem(403, "forbidden", "You can't decide your own request")
    if action in ("approve", "refuse") and g.status != "pending":
        raise problem(409, "already_decided", "This request has already been decided")
    if action == "end" and _state(g, now) != "active":
        raise problem(409, "not_active", "This access isn't active")
    if action == "approve":
        g.status, g.approved_by, g.starts_at, g.ends_at = "active", p.user_id, now, now + timedelta(hours=g.hours)
    elif action == "refuse":
        g.status, g.approved_by = "refused", p.user_id
    else:
        g.status, g.ends_at = "ended", now
    g.decided_at = now
    audit.record(db, action=f"breakglass.{'approved' if action == 'approve' else 'refused' if action == 'refuse' else 'ended'}",
                 actor_kind="user", actor_id=str(p.user_id), site_id=site_id, entity="break_glass_grant",
                 entity_id=str(g.id), payload={"note": note} if note else None)
    db.commit()
    return _out(db, g, now)


@router.post("/sites/{site_id}/break-glass/{grant_id}/approve")
def approve(site_id: uuid.UUID, grant_id: uuid.UUID, body: DecideIn | None = None, db: Session = Depends(get_session),
            p: Principal = Depends(require("breakglass.grant"))):
    return _decide(db, site_id, grant_id, p, "approve", body.note if body else None)


@router.post("/sites/{site_id}/break-glass/{grant_id}/refuse")
def refuse(site_id: uuid.UUID, grant_id: uuid.UUID, body: DecideIn | None = None, db: Session = Depends(get_session),
           p: Principal = Depends(require("breakglass.grant"))):
    return _decide(db, site_id, grant_id, p, "refuse", body.note if body else None)


@router.post("/sites/{site_id}/break-glass/{grant_id}/end")
def end(site_id: uuid.UUID, grant_id: uuid.UUID, db: Session = Depends(get_session),
        p: Principal = Depends(current_principal)):
    """Ends access early: the site lead, a platform admin, or the support engineer themself."""
    g = _grant(db, site_id, grant_id)
    if g.user_id == p.user_id:
        now = datetime.now(UTC)
        if _state(g, now) != "active":
            raise problem(409, "not_active", "This access isn't active")
        g.status, g.ends_at, g.decided_at = "ended", now, now
        audit.record(db, action="breakglass.ended", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                     entity="break_glass_grant", entity_id=str(g.id))
        db.commit()
        return _out(db, g, now)
    if not p.can("breakglass.grant", site_id):
        raise problem(403, "forbidden", "You don't have permission for this action")
    return _decide(db, site_id, grant_id, p, "end", None)
