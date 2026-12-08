"""Change capture for the transactional outbox (T-SYNC-1).

A session hook records an outbox row for every insert, update and delete of a synced table, inside the same
transaction as the change. The payload is the whole row as Postgres JSON (`to_jsonb`), so geometry travels as
hex EWKB and goes back in unchanged on the other side. Bulk `update()`/`delete()` statements are not seen by the
hook: use `update_where` and `delete_where` for those.
"""
import uuid

from sqlalchemy import event, insert, inspect, select, text
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models.base import Base
from ..models.operations import Outbox
from . import hlc

# Node-local tables: sessions, PIN lockouts, idempotency records, device tokens, upload progress, and webhooks
# (sent from the cloud only; their signing secrets never go to a field station).
LOCAL = {"platform.auth_session", "platform.pin_attempt", "platform.idempotency_record", "platform.device_enrolment",
         "platform.webhook_delivery", "platform.webhook_subscription", "perception.upload", "perception.second_look",
         "tracking.unbound_reading"}  # unbound wearable readings stay on the station 24 h (T-DEV-2)
_ORDER = {f"{t.schema}.{t.name}": i for i, t in enumerate(Base.metadata.sorted_tables)}
_NOT_SITE_PARENTS = {"platform.user", "platform.operator_account", "platform.authority_account"}


def entity_of(table) -> str:
    return f"{table.schema}.{table.name}"


def synced(table) -> bool:
    name = entity_of(table)
    return table.schema != "sync" and name not in LOCAL and list(table.primary_key.columns.keys()) == ["id"]


def rows(conn, entity: str, ids: list) -> dict[str, dict]:
    if not ids:
        return {}
    res = conn.execute(text(f"SELECT t.id::text, to_jsonb(t) FROM {entity} t WHERE t.id = ANY(:ids)"),
                       {"ids": [uuid.UUID(str(i)) for i in ids]})
    return {r[0]: r[1] for r in res}


def site_of(conn, entity: str, row: dict, depth: int = 0) -> str | None:
    """The row's site, following foreign keys up to three parents for tables without a site_id."""
    if row.get("site_id"):
        return row["site_id"]
    if entity == "platform.site":
        return row.get("id")
    if depth >= 3:
        return None
    table = Base.metadata.tables.get(entity)
    if table is None:
        return None
    for fk in table.foreign_keys:
        ref = entity_of(fk.column.table)
        value = row.get(fk.parent.name)
        if not value or ref in _NOT_SITE_PARENTS or fk.column.name != "id":
            continue
        parent = rows(conn, ref, [value]).get(str(value))
        if parent:
            site = site_of(conn, ref, parent, depth + 1)
            if site:
                return site
    return None


def record(conn, entity: str, ids: list, op: str = "upsert") -> None:
    """Write outbox rows for these ids (current row state; `op='delete'` records only the id)."""
    node = get_settings().node_id
    current = rows(conn, entity, ids) if op != "delete" else {}
    values = []
    for i in ids:
        payload = current.get(str(i)) if op != "delete" else {"id": str(i)}
        if payload is None:
            continue
        values.append({"record_id": uuid.UUID(str(i)), "site_id": site_of(conn, entity, payload) if op != "delete"
                       else None, "entity": entity, "op": op, "payload": payload, "origin_node": node,
                       "hlc": hlc.now(node)})
    if values:
        conn.execute(insert(Outbox), values)


def _after_flush(session: Session, _ctx) -> None:
    groups: dict[tuple[str, str], list] = {}
    for op, objs in (("upsert", session.new), ("upsert", [o for o in session.dirty if session.is_modified(o)]),
                     ("delete", session.deleted)):
        for obj in objs:
            table = inspect(obj).mapper.local_table
            if not synced(table) or getattr(obj, "id", None) is None:
                continue
            groups.setdefault((entity_of(table), op), []).append(obj.id)
    if not groups:
        return
    conn = session.connection()
    keys = sorted(groups, key=lambda k: (k[1] == "delete", _ORDER.get(k[0], 0) * (-1 if k[1] == "delete" else 1)))
    for entity, op in keys:
        if op == "delete":
            # Deleted rows are gone already; their site is looked up from earlier outbox rows.
            ids = list(dict.fromkeys(groups[(entity, op)]))
            node = get_settings().node_id
            sites = dict(conn.execute(select(Outbox.record_id, Outbox.site_id).where(
                Outbox.record_id.in_(ids), Outbox.site_id.isnot(None))).all())
            conn.execute(insert(Outbox), [{"record_id": i, "site_id": sites.get(i), "entity": entity, "op": "delete",
                                           "payload": {"id": str(i)}, "origin_node": node, "hlc": hlc.now(node)}
                                          for i in ids])
        else:
            record(conn, entity, list(dict.fromkeys(groups[(entity, op)])))


event.listen(Session, "after_flush", _after_flush)


def update_where(db: Session, model, *criteria, **values) -> list:
    """Bulk update that is still captured for sync."""
    ids = list(db.scalars(select(model.id).where(*criteria)))
    if ids:
        db.execute(model.__table__.update().where(model.id.in_(ids)).values(**values))
        record(db.connection(), entity_of(model.__table__), ids)
    return ids


def delete_where(db: Session, model, *criteria) -> list:
    """Bulk delete that is still captured for sync."""
    ids = list(db.scalars(select(model.id).where(*criteria)))
    if ids:
        entity = entity_of(model.__table__)
        current = rows(db.connection(), entity, ids)
        node = get_settings().node_id
        db.execute(model.__table__.delete().where(model.id.in_(ids)))
        db.connection().execute(insert(Outbox), [
            {"record_id": i, "site_id": site_of(db.connection(), entity, current.get(str(i), {})), "entity": entity,
             "op": "delete", "payload": {"id": str(i)}, "origin_node": node, "hlc": hlc.now(node)} for i in ids])
    return ids
