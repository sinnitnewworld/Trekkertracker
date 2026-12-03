"""Authority view (T-ROLE-7, D61): counts by zone, escalated incidents, hazard, wildlife and restricted-area events,
no-fly state and reports. No groups by company, no unconfirmed person alerts, no evidence, no video."""
import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth.principal import Principal
from ..db import get_session
from ..models.operations import Alert, Incident
from ..models.people import Trek
from ..models.site_config import Zone
from ..perception.zones import current_zones, expected_presence
from .deps import problem, require
from .operations import active_no_fly
from .views import _today

router = APIRouter(prefix="/app/v1/sites/{site_id}/authority", tags=["authority view"])
VIEW = require("authority.view")
HAZARD_RULES = {"A8": "Wildlife", "A9": "Fire or smoke", "A10": "Trail obstruction"}


def _zone_label(db: Session, zone_id) -> str | None:
    z = db.get(Zone, zone_id) if zone_id else None
    return z.label if z else None


@router.get("/overview")
def overview(site_id: uuid.UUID, db: Session = Depends(get_session), _: Principal = Depends(VIEW)):
    today = _today(db, site_id)
    presence = expected_presence(db, site_id)
    zones = [{"zone": z.label, "people": presence.get(z.id, {}).get("expected", 0)} for z in current_zones(db, site_id)]
    nf = active_no_fly(db, site_id)
    running = db.scalar(select(func.count()).select_from(Trek).where(Trek.site_id == site_id, Trek.status == "running",
                                                                     Trek.start_date <= today, Trek.end_date >= today))
    open_inc = db.scalar(select(func.count()).select_from(Incident).where(
        Incident.site_id == site_id, Incident.resolved_at.is_(None)))
    return {"date": today.isoformat(), "people_on_trail": sum(z["people"] for z in zones), "zones": zones,
            "treks_running": running, "open_incidents": open_inc,
            "no_fly": {"active": nf is not None, "reason": nf.reason if nf else None},
            "note": "People per zone is where groups are expected to be, from check-ins, GPS and checkpoint scans."}


def _incidents(db: Session, site_id: uuid.UUID, since: datetime) -> list[dict]:
    rows = db.execute(select(Incident, Alert).join(Alert, Alert.id == Incident.alert_id)
                      .where(Incident.site_id == site_id, Incident.opened_at >= since)
                      .order_by(Incident.opened_at.desc())).all()
    return [{"code": i.code, "status": i.status, "outcome": i.outcome, "opened_at": i.opened_at.isoformat(),
             "resolved_at": i.resolved_at.isoformat() if i.resolved_at else None, "what": a.title,
             "zone": _zone_label(db, a.zone_id)} for i, a in rows]


@router.get("/incidents")
def incidents(site_id: uuid.UUID, days: int = 30, db: Session = Depends(get_session), _: Principal = Depends(VIEW)):
    return _incidents(db, site_id, datetime.now(UTC) - timedelta(days=min(max(days, 1), 366)))


def _events(db: Session, site_id: uuid.UUID, since: datetime, until: datetime | None = None) -> list[dict]:
    q = select(Alert).where(Alert.site_id == site_id, Alert.first_seen >= since)
    if until:
        q = q.where(Alert.first_seen < until)
    escalated = {i.alert_id for i in db.scalars(select(Incident).where(Incident.site_id == site_id)).all()}
    out = []
    for a in db.scalars(q.order_by(Alert.first_seen.desc())).all():
        if a.rule in HAZARD_RULES:
            kind = HAZARD_RULES[a.rule]
        elif a.rule == "A7" and a.id in escalated:  # restricted area, confirmed by a person's escalation
            kind = "Restricted area"
        else:
            continue
        out.append({"kind": kind, "what": a.title, "zone": _zone_label(db, a.zone_id),
                    "first_seen": a.first_seen.isoformat(), "status": a.status})
    return out


@router.get("/events")
def events(site_id: uuid.UUID, days: int = 7, db: Session = Depends(get_session), _: Principal = Depends(VIEW)):
    return _events(db, site_id, datetime.now(UTC) - timedelta(days=min(max(days, 1), 366)))


@router.get("/reports")
def reports(site_id: uuid.UUID, start: date = Query(alias="from"), end: date = Query(alias="to"),
            db: Session = Depends(get_session), _: Principal = Depends(VIEW)):
    """One line per day: people checked in and out, incidents, hazard events. Counts only."""
    if end < start or (end - start).days > 366:
        raise problem(422, "validation_failed", "Use a range of at most a year")
    from .reports import day_counts

    days = []
    d = start
    while d <= end:
        c = day_counts(db, site_id, d)
        days.append({"date": d.isoformat(), "checked_in": c["checked_in"], "checked_out": c["checked_out"],
                     "incidents": c["incidents"], "hazard_events": c["hazard_events"]})
        d += timedelta(days=1)
    return {"from": start.isoformat(), "to": end.isoformat(), "days": days,
            "totals": {k: sum(x[k] for x in days) for k in ("checked_in", "checked_out", "incidents",
                                                              "hazard_events")}}
