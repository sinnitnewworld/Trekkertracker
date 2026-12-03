"""Kept for older call sites. Every synced write is now captured automatically (`sync/capture.py`, T-SYNC-1)."""
from sqlalchemy.orm import Session

from .sync import capture  # noqa: F401  (registers the session hook)


def emit(db: Session, obj, op: str = "upsert") -> None:
    """No-op: the session hook records the outbox row when the change is flushed."""
