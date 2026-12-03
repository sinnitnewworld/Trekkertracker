"""Attention escalation for unacknowledged alerts (T-EDGE-5, D32, ADR-015).

Separate from notification on purpose: it can only page staff on the site's duty roster, only says
"Unacknowledged alert at <site>, <place>", and has no way to create incidents or reach outside contacts.
"""
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..config import get_settings
from ..models.operations import Alert, AttentionPage
from ..models.platform import DutyRoster, Site
from ..models.site_config import Zone
from ..providers.sms import SmsError, get_provider
from .scripts import location

SEVERITIES = ("critical", "warning")


def timings(site: Site) -> tuple[int, int]:
    s = (site.settings or {}).get("attention", {})
    cfg = get_settings()
    return int(s.get("banner_after_s", cfg.attention_banner_after_s)), int(s.get("page_after_s", cfg.attention_page_after_s))


def state(db: Session, site_id: uuid.UUID, now: datetime | None = None) -> list[dict]:
    """What the dashboard should do for each open alert: `sound` from the start, `banner` after 1 min,
    `paged` once the backup has been paged (3 min)."""
    now = now or datetime.now(UTC)
    site = db.get(Site, site_id)
    banner_s, page_s = timings(site)
    out = []
    for a in db.scalars(select(Alert).where(Alert.site_id == site_id, Alert.status == "open",
                                            Alert.severity.in_(SEVERITIES))).all():
        age = (now - a.first_seen).total_seconds()
        paged = db.scalars(select(AttentionPage).where(AttentionPage.alert_id == a.id)).first() is not None
        stage = "paged" if paged else "banner" if age >= banner_s else "sound"
        out.append({"alert_id": a.id, "severity": a.severity, "title": a.title, "stage": stage,
                    "unacknowledged_s": int(age), "page_after_s": page_s})
    return out


def _place(db: Session, a: Alert) -> str:
    if a.zone_id:
        z = db.get(Zone, a.zone_id)
        if z is not None:
            return z.label
    loc = location(db, a)
    if loc and loc.get("landmark"):
        return f"near {loc['landmark']['label']}"
    return "location unknown"


def page_unacknowledged(db: Session, site_id: uuid.UUID, now: datetime | None = None) -> list[AttentionPage]:
    """Pages the on-duty backup for open alerts unacknowledged past the page time. Once per alert per person."""
    now = now or datetime.now(UTC)
    site = db.get(Site, site_id)
    _, page_s = timings(site)
    due = db.scalars(select(Alert).where(Alert.site_id == site_id, Alert.status == "open",
                                         Alert.severity.in_(SEVERITIES),
                                         Alert.first_seen <= now - timedelta(seconds=page_s))).all()
    if not due:
        return []
    backups = db.scalars(select(DutyRoster).where(DutyRoster.site_id == site_id, DutyRoster.duty == "backup",
                                                  DutyRoster.starts_at <= now, DutyRoster.ends_at.is_(None))).all()
    pages = []
    for a in due:
        for r in backups:
            if db.scalars(select(AttentionPage).where(AttentionPage.alert_id == a.id,
                                                      AttentionPage.staff_user_id == r.user_id)).first():
                continue
            text = f"Unacknowledged alert at {site.name}, {_place(db, a)}"
            # Always on the LAN: the staff phone polls /attention/mine. SMS too where the roster has a number.
            pages.append(AttentionPage(alert_id=a.id, staff_user_id=r.user_id, channel="lan_push", status="sent"))
            if r.phone:
                try:
                    get_provider().send(r.phone, text)
                    pages.append(AttentionPage(alert_id=a.id, staff_user_id=r.user_id, channel="sms", status="sent"))
                except SmsError:
                    pages.append(AttentionPage(alert_id=a.id, staff_user_id=r.user_id, channel="sms", status="failed"))
            audit.record(db, action="attention.page", actor_kind="system", actor_id="attention", site_id=site_id,
                         entity="alert", entity_id=str(a.id), payload={"staff": str(r.user_id)})
    db.add_all(pages)
    db.flush()
    return pages


def clear_for_alert(db: Session, alert_id: uuid.UUID, now: datetime | None = None) -> None:
    """Once the alert is handled, its pages are marked done."""
    for pg in db.scalars(select(AttentionPage).where(AttentionPage.alert_id == alert_id,
                                                     AttentionPage.acked_at.is_(None))).all():
        pg.acked_at = now or datetime.now(UTC)
