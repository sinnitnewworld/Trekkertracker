"""Camp links on the dashboard: LoRa and satellite messages (D56, T-MD-7, T-MD-8)."""
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import links
from ..auth.principal import Principal
from ..auth.security import token_hash
from ..config import get_settings
from ..db import get_session
from ..models.operations import LinkMessage
from ..models.platform import DeviceEnrolment
from .deps import problem, require

router = APIRouter(prefix="/app/v1/sites/{site_id}/links", tags=["camp links"])
gateway_router = APIRouter(prefix="/sync/v1", tags=["camp links"])


def _out(db: Session, m: LinkMessage) -> dict:
    cp = links.cp_by_node(db, m.from_node)
    return {"id": m.id, "direction": m.direction, "channel": m.channel, "kind": m.kind, "priority": m.priority,
            "from": cp.label if cp else m.from_node, "summary": links.describe(m), "text": m.text,
            "hops": m.hops, "size_bytes": m.size_bytes, "created_at": m.created_at, "sent_at": m.sent_at,
            "last_error": m.last_error}


@router.get("/messages")
def messages(site_id: uuid.UUID, direction: str | None = None, limit: int = 50, db: Session = Depends(get_session),
             _: Principal = Depends(require("dashboard.view"))):
    """Recent messages: at the base, what arrived from camps; at a camp, what is queued and sent."""
    if not _this_site(site_id):
        return []  # link messages belong to the station's own site; other sites have none here
    q = select(LinkMessage).order_by(LinkMessage.created_at.desc())
    if direction in ("in", "out"):
        q = q.where(LinkMessage.direction == direction)
    if get_settings().site_id is not None:
        return [_out(db, m) for m in db.scalars(q.limit(min(limit, 200))).all()]
    # A server not tied to one site keeps every site's messages: show only those from this site's camps.
    return [_out(db, m) for m in db.scalars(q.limit(2000)).all() if _of_site(db, m, site_id)][:min(limit, 200)]


def _of_site(db: Session, m: LinkMessage, site_id: uuid.UUID) -> bool:
    """On a station tied to one site every message is that site's; otherwise the sending camp says which site."""
    if get_settings().site_id is not None:
        return True
    cp = links.cp_by_node(db, m.from_node)
    return cp is not None and cp.site_id == site_id


def _this_site(site_id: uuid.UUID) -> bool:
    """Link messages are kept per node, and a field station or camp kit serves one site (D14)."""
    own = get_settings().site_id
    return own is None or str(own) == str(site_id)


class TextIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=6, max_length=400)


@router.post("/inbound", status_code=201)
def paste(site_id: uuid.UUID, body: TextIn, db: Session = Depends(get_session),
          _: Principal = Depends(require("alert.handle"))):
    """The base operator pastes a satellite text that arrived from a camp (e.g. on the messenger's phone app)."""
    msg = links.parse_satellite(db, body.text, site_id)
    if msg is None:
        raise problem(422, "not_a_camp_message", "That doesn't look like a camp message",
                      "Camp messages start with TT1, e.g. 'TT1 S camp-1a2b3c 031400Z G2 P14 C14 A0 I0'.")
    if msg.get("duplicate"):
        return {"duplicate": True}
    m = db.scalars(select(LinkMessage).where(LinkMessage.msg_id == msg["m"], LinkMessage.direction == "in")).first()
    return _out(db, m)


@router.post("/messages/{message_id}/sent")
def mark_sent(site_id: uuid.UUID, message_id: uuid.UUID, db: Session = Depends(get_session),
              _: Principal = Depends(require("alert.handle"))):
    """At a camp with a manual messenger: the operator has sent the text shown."""
    m = db.get(LinkMessage, message_id)
    if m is None or m.direction != "out" or not _this_site(site_id) or not _of_site(db, m, site_id):
        raise problem(404, "not_found", "Message not found")
    m.sent_at = m.sent_at or datetime.now(UTC)
    db.commit()
    return _out(db, m)


@gateway_router.post("/satellite", status_code=202)
def gateway(body: TextIn, request: Request, db: Session = Depends(get_session)):
    """A satellite provider's gateway posts camp texts here, with a `gateway` device token for the site."""
    token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    e = db.scalars(select(DeviceEnrolment).where(DeviceEnrolment.token_hash == token_hash(token))).first() \
        if token else None
    if e is None or e.revoked_at is not None or e.kind != "gateway":
        raise problem(401, "unauthenticated", "Unknown or revoked gateway token")
    msg = links.parse_satellite(db, body.text, e.site_id)
    if msg is None:
        raise problem(422, "not_a_camp_message", "Not a camp message")
    return {"accepted": not msg.get("duplicate")}

