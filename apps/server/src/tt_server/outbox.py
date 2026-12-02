"""Transactional outbox (T-SYNC-1): every synced write also records an outbox row in the same transaction."""
import uuid
from datetime import date, datetime, time

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from .models.operations import Outbox


def _plain(v):
    if isinstance(v, (uuid.UUID, datetime, date, time)):
        return str(v)
    if hasattr(v, "desc") and hasattr(v, "data"):  # geometry element
        return None
    return v


def emit(db: Session, obj, op: str = "upsert") -> None:
    mapper = inspect(obj).mapper
    table = mapper.local_table
    payload = {c.key: _plain(getattr(obj, c.key)) for c in mapper.column_attrs if c.key not in {"geom", "area", "target"}}
    db.add(Outbox(record_id=obj.id, site_id=getattr(obj, "site_id", None), entity=f"{table.schema}.{table.name}",
                  op=op, payload=payload))
