"""Push, pull and apply (T-SYNC-2…4). Transport-free, so the same code runs behind `/sync/v1` and in tests.

A record is the envelope from data architecture §2.6.2:
    {schema_version, seq, id, site_id, origin_node, hlc, entity, op, payload, payload_sha256}

Applying is idempotent by id. Records are written with plain SQL, so they never re-enter the receiving node's
outbox and can't echo back. Each record runs in its own savepoint: one that can't be applied is parked
(E-SYN-4) and the rest still go in.
"""
import hashlib
import json
import pathlib
import uuid
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models.base import Base
from ..models.operations import Blob, NodeState, Outbox, ParkedRecord
from . import hlc
from .capture import record, synced

SCHEMA_VERSION = 1
ACCEPTED_SCHEMAS = {SCHEMA_VERSION, SCHEMA_VERSION - 1}  # N and N-1 (§2.6.5)

# Facts that are only ever added (T-SYNC-4a): an id seen before is a duplicate, never a change.
APPEND_ONLY = {"tracking.scan_event", "tracking.position_fix", "audit.audit_event", "safety.incident_transition",
               "safety.alert_action", "perception.observation", "perception.telemetry_sample", "perception.evidence",
               "perception.zone_check", "site_config.config_version", "safety.incident_handover"}
# T-SYNC-4d: registration status only moves forward. at_camp is a stage of being on the trail.
REG_RANK = {"booked": 0, "checked_in": 1, "on_trail": 2, "at_camp": 2, "checked_out": 3}


def _sha(payload) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def envelope(o: Outbox) -> dict:
    return {"schema_version": SCHEMA_VERSION, "seq": o.seq, "id": str(o.record_id),
            "site_id": str(o.site_id) if o.site_id else None, "origin_node": o.origin_node, "hlc": o.hlc,
            "entity": o.entity, "op": o.op, "payload": o.payload, "payload_sha256": _sha(o.payload)}


def collect(db: Session, after_seq: int, *, site_id: uuid.UUID | None = None, max_bytes: int | None = None,
            limit: int = 2000) -> tuple[list[dict], int, bool]:
    """Outbox records after `after_seq`, oldest first, up to about `max_bytes`. Returns (records, last_seq, more)."""
    max_bytes = max_bytes or get_settings().sync_batch_bytes
    q = select(Outbox).where(Outbox.seq > after_seq).order_by(Outbox.seq).limit(limit + 1)
    if site_id is not None:
        q = q.where(Outbox.site_id == site_id)
    rows = db.scalars(q).all()
    out, size, last = [], 0, after_seq
    for o in rows[:limit]:
        env = envelope(o)
        n = len(json.dumps(env, default=str))
        if out and size + n > max_bytes:
            return out, last, True
        out.append(env)
        size += n
        last = o.seq
    return out, last, len(rows) > limit


def _q(name: str) -> str:
    return ".".join(f'"{p}"' for p in name.split("."))


def _columns(table) -> list[str]:
    return [c.name for c in table.columns if c.identity is None]


def _upsert(conn, table, payload: dict, *, update: bool) -> None:
    cols = _columns(table)
    names = ", ".join(f'"{c}"' for c in cols)
    sql = (f"INSERT INTO {_q(table.fullname)} ({names}) SELECT {names} FROM "
           f"jsonb_populate_record(NULL::{_q(table.fullname)}, CAST(:row AS jsonb)) ON CONFLICT (id) DO ")
    if update:
        sql += "UPDATE SET " + ", ".join(f'"{c}" = EXCLUDED."{c}"' for c in cols if c != "id")
    else:
        sql += "NOTHING"
    conn.execute(text(sql), {"row": json.dumps(payload)})


def _existing(conn, entity: str, rid: str) -> dict | None:
    return conn.execute(text(f"SELECT to_jsonb(t) FROM {_q(entity)} t WHERE t.id = :i"), {"i": rid}).scalar()


class Reconcile(Exception):
    """Applied, but a person needs to look at it (E-BK-3)."""


def apply_one(conn, rec: dict) -> None:
    entity, payload, rid = rec["entity"], rec["payload"], rec["id"]
    table = Base.metadata.tables.get(entity)
    if table is None or not synced(table):
        raise ValueError(f"unknown_entity: {entity}")
    if rec["op"] == "delete":
        conn.execute(text(f"DELETE FROM {_q(entity)} WHERE id = :i"), {"i": rid})
        return
    if str(payload.get("id")) != rid:
        raise ValueError("id_mismatch")
    if entity in APPEND_ONLY:
        _upsert(conn, table, payload, update=False)
        return
    old = _existing(conn, entity, rid)
    if old is None:
        _upsert(conn, table, payload, update=False)
        return
    if entity == "booking.registration":
        new, cur = payload.get("status"), old.get("status")
        if new == "cancelled" and REG_RANK.get(cur, 0) >= 1:
            # The site checked people in before it heard of the cancellation: the check-in stands (E-BK-3), and
            # the site's state goes back out so the other side converges.
            payload = {**payload, "status": cur, "cancellation": "pending_reconciliation"}
            _upsert(conn, table, payload, update=True)
            record(conn, entity, [rid])
            raise Reconcile(f"Cancelled elsewhere after check-in here (status kept: {cur})")
        if cur == "cancelled" and REG_RANK.get(new, 0) >= 1:
            payload = {**payload, "cancellation": "pending_reconciliation"}
            _upsert(conn, table, payload, update=True)
            raise Reconcile(f"Checked in on site after it was cancelled here (status now: {new})")
        if new in REG_RANK and REG_RANK.get(cur, -1) > REG_RANK[new]:
            payload = {**payload, "status": cur}
    elif entity == "safety.incident":
        nv, ov = int(payload.get("version") or 0), int(old.get("version") or 0)
        if nv < ov:
            return
        if nv == ov:
            differs = any(payload.get(k) != old.get(k) for k in ("status", "outcome", "resolved_at"))
            if differs:
                conn.execute(text("UPDATE safety.incident SET needs_review = true WHERE id = :i"), {"i": rid})
            return
    _upsert(conn, table, payload, update=True)


def _park(db: Session, node: str, rec: dict, code: str, detail: str) -> None:
    existing = db.scalars(select(ParkedRecord).where(ParkedRecord.record_id == uuid.UUID(rec["id"]),
                                                     ParkedRecord.resolved_at.is_(None),
                                                     ParkedRecord.code == code)).first()
    if existing:
        existing.attempts += 1
        existing.record, existing.detail = rec, detail
    else:
        db.add(ParkedRecord(origin_node=node, record_id=uuid.UUID(rec["id"]), entity=rec.get("entity", "?"),
                            record=rec, code=code, detail=detail))


def apply(db: Session, node: str, records: list[dict], *, site_id: uuid.UUID | None = None) -> dict:
    """Applies records in order. Returns {accepted_seq, applied, duplicates, rejected:[{id, seq, code, detail}]}.
    `site_id` limits records to one site (a field station may only push its own site's data)."""
    accepted, applied, rejected = 0, 0, []
    for rec in records:
        code, detail = None, None
        if rec.get("schema_version") not in ACCEPTED_SCHEMAS:
            code, detail = "update_required", f"schema {rec.get('schema_version')} is too old"
        elif _sha(rec.get("payload")) != rec.get("payload_sha256"):
            code, detail = "checksum", "payload does not match its sha256"
        elif site_id is not None and rec.get("site_id") and rec["site_id"] != str(site_id):
            code, detail = "site_scope", "record belongs to another site"
        if code is None:
            sp = db.begin_nested()
            try:
                apply_one(db.connection(), rec)
                sp.commit()
                applied += 1
            except Reconcile as e:
                sp.commit()
                applied += 1
                code, detail = "reconciliation", str(e)
                if rec["entity"] == "booking.registration":
                    from .. import webhooks
                    webhooks.registration_event(db, uuid.UUID(rec["id"]), "registration.reconciliation")
            except Exception as e:  # noqa: BLE001 - any failure parks the record; the batch carries on
                sp.rollback()
                msg = str(e).splitlines()[0][:300]
                code, detail = ("unknown_entity" if msg.startswith("unknown_entity") else "apply_failed"), msg
        hlc.receive(rec.get("hlc"))
        if code:
            _park(db, node, rec, code, detail)
            if code != "reconciliation":
                rejected.append({"id": rec.get("id"), "seq": rec.get("seq"), "code": code, "detail": detail})
        accepted = max(accepted, int(rec.get("seq") or 0))
    db.commit()
    return {"accepted_seq": accepted, "applied": applied, "rejected": rejected}


def retry_parked(db: Session) -> int:
    """Tries parked records again (a parent may have arrived since). Returns how many went in."""
    done = 0
    for p in db.scalars(select(ParkedRecord).where(ParkedRecord.resolved_at.is_(None),
                                                   ParkedRecord.code == "apply_failed")).all():
        sp = db.begin_nested()
        try:
            apply_one(db.connection(), p.record)
            sp.commit()
            p.resolved_at = datetime.now(UTC)
            done += 1
        except Exception as e:  # noqa: BLE001
            sp.rollback()
            p.attempts += 1
            p.detail = str(e).splitlines()[0][:300]
    db.commit()
    return done


def node_state(db: Session, node: str, site_id: uuid.UUID | None = None) -> NodeState:
    s = db.scalars(select(NodeState).where(NodeState.node == node)).first()
    if s is None:
        s = NodeState(node=node, site_id=site_id, pushed_seq=0, pull_cursor=0)
        db.add(s)
        db.flush()
    return s


def status(db: Session, site_id: uuid.UUID | None = None) -> dict:
    """What the dashboard shows (T-SYNC-8): online/offline, items queued, oldest unsent age, last success."""
    s = get_settings()
    now = datetime.now(UTC)
    if s.role == "cloud":
        nodes = db.scalars(select(NodeState).where(NodeState.site_id == site_id) if site_id else
                           select(NodeState)).all()
        return {"role": "cloud", "nodes": [{"node": n.node, "last_seen_at": n.last_ok_at, "heartbeat": n.heartbeat,
                                            "clock_offset_s": n.clock_offset_s} for n in nodes]}
    st = db.scalars(select(NodeState).where(NodeState.node == "cloud")).first()
    pushed = st.pushed_seq if st else 0
    q = select(Outbox).where(Outbox.seq > pushed)
    queued = db.scalar(select(text("count(*)")).select_from(q.subquery()))
    oldest = db.scalar(select(Outbox.created_at).where(Outbox.seq > pushed).order_by(Outbox.seq).limit(1))
    from ..models.operations import Evidence
    files = db.scalar(select(text("count(*)")).select_from(
        select(Evidence.id).where(Evidence.uploaded_at.is_(None)).subquery()))
    parked = db.scalar(select(text("count(*)")).select_from(
        select(ParkedRecord.id).where(ParkedRecord.resolved_at.is_(None)).subquery()))
    configured = bool(s.cloud_url)
    online = bool(st and st.last_ok_at and (now - st.last_ok_at).total_seconds() < max(120, 4 * s.sync_interval_s))
    return {"role": s.role, "configured": configured,
            "state": "not_set_up" if not configured else ("online" if online else "offline"),
            "queued": queued, "oldest_unsent_s": int((now - oldest).total_seconds()) if oldest else None,
            "files_waiting": files, "parked": parked,
            "last_ok_at": st.last_ok_at if st else None, "last_error": st.last_error if st else None,
            "clock_offset_s": st.clock_offset_s if st else None}


# ---------------- evidence blobs (T-SYNC-6) ----------------
def blob_path(sha256: str) -> pathlib.Path:
    return pathlib.Path(get_settings().data_dir) / "blobs" / sha256[:2] / sha256


def blob_append(db: Session, sha256: str, size: int, offset: int, chunk: bytes) -> Blob:
    """Resumable upload by content hash. Raises ValueError('offset', expected) on a mismatch."""
    if len(sha256) != 64 or any(c not in "0123456789abcdef" for c in sha256):
        raise ValueError("bad_hash", 0)
    b = db.get(Blob, sha256)
    path = blob_path(sha256)
    if b is None:
        path.parent.mkdir(parents=True, exist_ok=True)
        b = Blob(sha256=sha256, size=size, offset=0, path=str(path))
        db.add(b)
        db.flush()
    if b.complete_at is not None:
        return b
    if offset != b.offset:
        raise ValueError("offset", b.offset)
    if b.offset + len(chunk) > b.size:
        raise ValueError("too_large", b.offset)
    with open(path, "ab" if b.offset else "wb") as f:
        f.write(chunk)
    b.offset += len(chunk)
    if b.offset == b.size:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for part in iter(lambda: f.read(1 << 20), b""):
                h.update(part)
        if h.hexdigest() != sha256:
            path.unlink(missing_ok=True)
            b.offset = 0
            db.commit()
            raise ValueError("checksum", 0)
        b.complete_at = datetime.now(UTC)
    db.commit()
    return b
