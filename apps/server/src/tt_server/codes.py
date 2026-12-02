"""Human-readable codes: group G-<n> per trek, trekker T-<n> per site, incident INC-<nnnn> per site."""
import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session


def _lock(db: Session, key: str) -> None:
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": key})


def next_group_code(db: Session, trek_id: uuid.UUID) -> str:
    _lock(db, f"group:{trek_id}")
    n = db.scalar(text("SELECT count(*) FROM identity.trek_group WHERE trek_id = :t"), {"t": trek_id}) or 0
    return f"G-{n + 1}"


def next_trekker_code(db: Session, site_id: uuid.UUID) -> str:
    _lock(db, f"trekker:{site_id}")
    n = db.scalar(text("SELECT coalesce(max(substring(short_code from 3)::int), 0) FROM identity.trekker "
                       "WHERE site_id = :s AND short_code ~ '^T-[0-9]+$'"), {"s": site_id})
    return f"T-{n + 1}"


def next_incident_code(db: Session, site_id: uuid.UUID) -> str:
    _lock(db, f"incident:{site_id}")
    n = db.scalar(text("SELECT count(*) FROM safety.incident WHERE site_id = :s"), {"s": site_id}) or 0
    return f"INC-{n + 1:04d}"
