"""Append-only, hash-chained audit log (T-SEC-6)."""
import hashlib
import json
import uuid

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .ids import uuid7
from .models.operations import AuditEvent

GENESIS = "0" * 64


def _h(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def record(db: Session, *, action: str, actor_kind: str, actor_id: str | None = None, site_id: uuid.UUID | None = None,
           entity: str | None = None, entity_id: str | None = None, payload: dict | None = None) -> AuditEvent:
    db.execute(text("SELECT pg_advisory_xact_lock(7461)"))  # one writer at a time keeps the chain linear
    last = db.scalars(select(AuditEvent).order_by(AuditEvent.seq.desc()).limit(1)).first()
    prev = last.hash if last else GENESIS
    payload_hash = hashlib.sha256(json.dumps(payload or {}, sort_keys=True, default=str).encode()).hexdigest()
    ev = AuditEvent(id=uuid7(), site_id=site_id, actor_kind=actor_kind, actor_id=actor_id, action=action, entity=entity,
                    entity_id=entity_id, payload_hash=payload_hash, prev_hash=prev)
    ev.hash = _h(prev, str(ev.id), action, actor_kind, actor_id or "", entity or "", entity_id or "", payload_hash)
    db.add(ev)
    db.flush()
    return ev


def verify_chain(db: Session) -> bool:
    prev = GENESIS
    for ev in db.scalars(select(AuditEvent).order_by(AuditEvent.seq)).all():
        expected = _h(prev, str(ev.id), ev.action, ev.actor_kind, ev.actor_id or "", ev.entity or "",
                      ev.entity_id or "", ev.payload_hash)
        if ev.prev_hash != prev or ev.hash != expected:
            return False
        prev = ev.hash
    return True
