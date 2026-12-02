"""Shared base, column helpers and domain schemas (architecture doc 2 §2.4.1)."""
import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, MetaData, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from ..ids import uuid7

SCHEMAS = [
    "platform", "site_config", "booking", "identity", "tracking", "aerial",
    "perception", "safety", "notification", "billing", "audit", "sync",
]

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


def now() -> datetime:
    return datetime.now(UTC)


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid7)


def fk(target: str, *, nullable: bool = False, index: bool = True, use_alter: bool = False) -> Mapped:
    return mapped_column(Uuid, ForeignKey(target, use_alter=use_alter), nullable=nullable, index=index)


def created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=now, nullable=False)


def updated() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=now, onupdate=now, nullable=False)


def ts(nullable: bool = True) -> Mapped:
    return mapped_column(DateTime(timezone=True), nullable=nullable)
