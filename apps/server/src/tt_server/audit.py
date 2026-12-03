"""Append-only, hash-chained audit log (T-SEC-6)."""
import hashlib
import json
import uuid

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .config import get_settings
from .ids import uuid7
from .models.operations import AuditEvent

GENESIS = "0" * 64


def _h(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def record(db: Session, *, action: str, actor_kind: str, actor_id: str | None = None, site_id: uuid.UUID | None = None,
           entity: str | None = None, entity_id: str | None = None, payload: dict | None = None) -> AuditEvent:
    db.execute(text("SELECT pg_advisory_xact_lock(7461)"))  # one writer at a time keeps the chain linear
    node = get_settings().node_id
    last = db.scalars(select(AuditEvent).where(AuditEvent.node == node).order_by(AuditEvent.seq.desc()).limit(1)).first()
    prev = last.hash if last else GENESIS
    payload_hash = hashlib.sha256(json.dumps(payload or {}, sort_keys=True, default=str).encode()).hexdigest()
    ev = AuditEvent(id=uuid7(), site_id=site_id, actor_kind=actor_kind, actor_id=actor_id, action=action, entity=entity,
                    entity_id=entity_id, payload_hash=payload_hash, prev_hash=prev, node=node)
    ev.hash = _h(prev, str(ev.id), action, actor_kind, actor_id or "", entity or "", entity_id or "", payload_hash)
    db.add(ev)
    db.flush()
    return ev


def verify_chain(db: Session) -> bool:
    """Checks every node's chain. Events synced from another node keep that node's order, so they are checked in the
    order of their own chain links rather than by local sequence number."""
    events = db.scalars(select(AuditEvent).order_by(AuditEvent.seq)).all()
    by_node: dict[str, list] = {}
    for ev in events:
        by_node.setdefault(ev.node, []).append(ev)
    own = get_settings().node_id
    return all(_verify(evs, from_genesis=node == own) for node, evs in by_node.items())


def _verify(events: list, from_genesis: bool = True) -> bool:
    """This node's own chain: one unbroken chain from the start. Another node's chain may arrive in segments
    (only events after the sync cursor, and only this site's, are sent here); every link that is here must still be
    intact, with no forks."""
    by_prev = {}
    for ev in events:
        if ev.prev_hash in by_prev:
            return False  # a fork
        by_prev[ev.prev_hash] = ev
    if not events:
        return True
    hashes = {ev.hash for ev in events}
    roots = [p for p in by_prev if p not in hashes]
    if from_genesis and roots != [GENESIS]:
        return False
    seen = 0
    for root in roots:
        prev = root
        while prev in by_prev:
            ev = by_prev[prev]
            expected = _h(prev, str(ev.id), ev.action, ev.actor_kind, ev.actor_id or "", ev.entity or "",
                          ev.entity_id or "", ev.payload_hash)
            if ev.hash != expected:
                return False
            prev, seen = ev.hash, seen + 1
    return seen == len(events)
