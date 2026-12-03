"""Delivers notifications that an operator queued for an incident (TRD §9.4). Never creates them (T-ALT-5)."""
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models.operations import Incident, Notification
from ..models.platform import DutyRoster
from ..outbox import emit
from ..providers.sms import SmsError, get_provider

MAX_BACKOFF = timedelta(minutes=30)
OVERDUE = timedelta(minutes=10)  # still not sent after this: shown on the dashboard


def deliver_queued(db: Session, site_id: uuid.UUID, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    q = (select(Notification).join(Incident, Incident.id == Notification.incident_id)
         .where(Incident.site_id == site_id, Notification.channel == "sms", Notification.status == "queued",
                or_(Notification.next_attempt_at.is_(None), Notification.next_attempt_at <= now)))
    sent = failed = 0
    provider = get_provider()
    for n in db.scalars(q).all():
        r = db.get(DutyRoster, uuid.UUID(n.recipient_ref)) if n.recipient_ref else None
        if r is None or not r.phone:
            n.status, n.last_error = "failed", "No phone on the roster entry"
            failed += 1
            continue
        try:
            provider.send(r.phone, n.payload.get("text", ""))
            n.status, n.sent_at, n.last_error = "sent", now, None
            sent += 1
        except SmsError as e:
            n.attempts += 1
            n.last_error = str(e)[:200]
            n.next_attempt_at = now + min(timedelta(minutes=2 ** (n.attempts - 1)), MAX_BACKOFF)
            failed += 1
        emit(db, n)
    db.flush()
    return {"sent": sent, "retrying": failed}


def overdue(db: Session, site_id: uuid.UUID, now: datetime | None = None) -> list[Notification]:
    """Messages still not sent after 10 minutes, for the dashboard (TRD §9.4 Retries)."""
    now = now or datetime.now(UTC)
    return db.scalars(select(Notification).join(Incident, Incident.id == Notification.incident_id).where(
        Incident.site_id == site_id, Notification.channel == "sms", Notification.status != "sent",
        Notification.queued_at <= now - OVERDUE)).all()
