"""Creating and de-duplicating alerts (T-ALT-1). Rules only ever raise or refresh alerts; they never close them (R5)."""
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models.operations import Alert
from ..outbox import emit

DEDUP_WINDOW = timedelta(minutes=15)
SEVERITY_ORDER = {"info": 0, "warning": 1, "critical": 2}


@dataclass
class Candidate:
    rule: str
    severity: str
    dedup_key: str
    title: str
    group_ids: list[uuid.UUID] = field(default_factory=list)
    lon: float | None = None
    lat: float | None = None
    zone_id: uuid.UUID | None = None
    confidence: float | None = None


def upsert(db: Session, site_id: uuid.UUID, c: Candidate, now: datetime) -> tuple[Alert, bool]:
    """Returns (alert, created).

    An alert that is still open, acknowledged or escalated absorbs its own condition however long since it was last
    seen, so a pause in rule evaluation never duplicates it. A dismissed alert's condition is raised again only once
    DEDUP_WINDOW has passed since the dismissal was last seen, so one bad GPS fix doesn't immediately re-alert.
    """
    existing = db.scalars(select(Alert).where(
        Alert.site_id == site_id, Alert.dedup_key == c.dedup_key,
        Alert.status.in_(["open", "acknowledged", "escalated"]),
    ).order_by(Alert.last_seen.desc())).first()
    if existing is None:
        recent_dismissal = db.scalars(select(Alert).where(
            Alert.site_id == site_id, Alert.dedup_key == c.dedup_key, Alert.status == "dismissed",
            Alert.last_seen >= now - DEDUP_WINDOW)).first()
        if recent_dismissal is not None:
            return recent_dismissal, False
    geom = func.ST_SetSRID(func.ST_MakePoint(c.lon, c.lat), 4326) if c.lon is not None else None
    if existing:
        existing.last_seen = now
        existing.title = c.title  # e.g. minutes late keeps growing
        if SEVERITY_ORDER[c.severity] > SEVERITY_ORDER[existing.severity]:  # severity only rises
            existing.severity = c.severity
        if geom is not None:
            existing.geom = geom
        existing.version += 1
        emit(db, existing)
        return existing, False
    a = Alert(site_id=site_id, rule=c.rule, severity=c.severity, dedup_key=c.dedup_key, geom=geom, zone_id=c.zone_id,
              group_ids=[str(g) for g in c.group_ids], confidence=c.confidence, first_seen=now, last_seen=now,
              title=c.title)
    db.add(a)
    db.flush()
    emit(db, a)
    return a, True
