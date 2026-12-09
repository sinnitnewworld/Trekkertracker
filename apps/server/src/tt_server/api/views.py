"""Read models for the screens: overview, groups, incident list, check-in day pack (App API §2.3, §2.4, §2.9)."""
import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..auth.principal import Principal
from ..db import get_session
from ..models.operations import Alert, Incident
from ..models.people import Credential, Registration, Trek, TrekGroup, Trekker
from ..models.platform import OperatorAccount, Site
from ..models.site_config import Checkpoint, Route, RoutePoint
from ..geo import to_geojson
from .deps import require, require_any

router = APIRouter(prefix="/app/v1/sites/{site_id}", tags=["screens"])

ON_TRAIL = ("on_trail", "at_camp", "returning")


def _today(db: Session, site_id: uuid.UUID) -> date:
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo(db.get(Site, site_id).timezone)).date()


def _groups(db: Session, trek_ids: list[uuid.UUID], account_ids: set[uuid.UUID] | None = None) -> list[dict]:
    q = (select(TrekGroup, Registration, OperatorAccount.name)
         .join(Registration, Registration.id == TrekGroup.registration_id)
         .outerjoin(OperatorAccount, OperatorAccount.id == Registration.operator_account_id)
         .where(TrekGroup.trek_id.in_(trek_ids)))
    if account_ids is not None:
        q = q.where(Registration.operator_account_id.in_(account_ids))
    out = []
    for g, reg, company in db.execute(q.order_by(TrekGroup.code)).all():
        members = db.scalars(select(Trekker).where(Trekker.group_id == g.id)).all()
        statuses = [m.status for m in members]
        out.append({
            "id": g.id, "code": g.code, "trek_id": g.trek_id, "registration_id": reg.id, "booking_ref": reg.booking_ref,
            "company": company, "partner_label": g.partner_label, "direction": g.direction,
            "expected_size": g.expected_size, "parent_group_id": g.parent_group_id,
            "trekkers": sum(1 for m in members if m.role == "trekker"),
            "staff": sum(1 for m in members if m.role != "trekker"),
            "on_trail": sum(1 for s in statuses if s in ON_TRAIL),
            "checked_out": sum(1 for s in statuses if s in ("checked_out", "closed_manual", "evacuated")),
            "minors_present": reg.minors_present,
        })
    return out


@router.get("/overview")
def overview(site_id: uuid.UUID, db: Session = Depends(get_session), _: Principal = Depends(require("dashboard.view"))):
    today = _today(db, site_id)
    treks = db.scalars(select(Trek).where(Trek.site_id == site_id, Trek.start_date <= today, Trek.end_date >= today)
                       .order_by(Trek.start_time)).all()
    trek_ids = [t.id for t in treks]
    members = db.execute(select(Trekker.status, func.count()).join(TrekGroup, TrekGroup.id == Trekker.group_id)
                         .where(TrekGroup.trek_id.in_(trek_ids), Trekker.role == "trekker")
                         .group_by(Trekker.status)).all() if trek_ids else []
    by = dict(members)
    staff_out = db.scalar(select(func.count()).select_from(Trekker).join(TrekGroup, TrekGroup.id == Trekker.group_id)
                          .where(TrekGroup.trek_id.in_(trek_ids), Trekker.role != "trekker",
                                 Trekker.status.in_(ON_TRAIL))) if trek_ids else 0
    sev = dict(db.execute(select(Alert.severity, func.count()).where(
        Alert.site_id == site_id, Alert.status.in_(["open", "acknowledged"])).group_by(Alert.severity)).all())
    incidents_open = db.scalar(select(func.count()).select_from(Incident).where(
        Incident.site_id == site_id, Incident.status.notin_(["resolved", "false_alarm"]))) or 0
    routes = {r.id: r for r in db.scalars(select(Route).where(Route.id.in_([t.route_id for t in treks]))).all()}
    return {
        "date": today,
        "treks": [{"id": t.id, "route": routes[t.route_id].name, "start_time": t.start_time.strftime("%H:%M"),
                   "status": t.status, "start_date": t.start_date, "end_date": t.end_date} for t in treks],
        "people": {"registered": sum(by.values()), "checked_in": by.get("checked_in", 0),
                   "on_trail": sum(by.get(s, 0) for s in ON_TRAIL),
                   # Guides and other staff out there too: the groups table counts them, so the total must as well.
                   "staff_on_trail": staff_out or 0,
                   "checked_out": by.get("checked_out", 0) + by.get("closed_manual", 0) + by.get("evacuated", 0)},
        "alerts": {"critical": sev.get("critical", 0), "warning": sev.get("warning", 0), "info": sev.get("info", 0)},
        "incidents_open": incidents_open,
        "groups": _groups(db, trek_ids),
    }


@router.get("/incidents")
def list_incidents(site_id: uuid.UUID, db: Session = Depends(get_session),
                   _: Principal = Depends(require("incident.manage"))):
    order = case({"open": 0, "team_notified": 1, "en_route": 2, "on_scene": 3}, value=Incident.status, else_=9)
    rows = db.execute(select(Incident, Alert).join(Alert, Alert.id == Incident.alert_id)
                      .where(Incident.site_id == site_id).order_by(order, Incident.opened_at.desc())).all()
    return [{"id": i.id, "code": i.code, "status": i.status, "title": a.title, "severity": a.severity,
             "opened_at": i.opened_at, "version": i.version} for i, a in rows]


@router.get("/checkin/day-pack")
def day_pack(site_id: uuid.UUID, day: date | None = Query(None, alias="date"), db: Session = Depends(get_session),
             p: Principal = Depends(require_any("checkin.all", "checkin.own_company"))):
    """Everything a Checkpoint App caches to work offline for a day (App API §2.4). Company guides get only
    their own company's bookings, groups and wristband codes (T-ROLE-6)."""
    day = day or _today(db, site_id)
    accounts = None if p.can("checkin.all", site_id) else p.operator_account_ids()
    treks = db.scalars(select(Trek).where(Trek.site_id == site_id, Trek.start_date <= day, Trek.end_date >= day)).all()
    out_treks = []
    for t in treks:
        route = db.get(Route, t.route_id)
        pts = db.scalars(select(RoutePoint).where(RoutePoint.route_id == route.id)).all()
        cps = db.scalars(select(Checkpoint).where(Checkpoint.route_id == route.id).order_by(Checkpoint.seq)).all()
        regs_q = select(Registration, OperatorAccount.name).outerjoin(
            OperatorAccount, OperatorAccount.id == Registration.operator_account_id).where(Registration.trek_id == t.id)
        if accounts is not None:
            regs_q = regs_q.where(Registration.operator_account_id.in_(accounts))
        regs = db.execute(regs_q).all()
        out_treks.append({
            "id": t.id, "route": route.name, "start_time": t.start_time.strftime("%H:%M"), "status": t.status,
            "points": [{"id": x.id, "kind": x.kind, "label": x.label, "geometry": to_geojson(db, x.geom)} for x in pts],
            "checkpoints": [{"id": c.id, "seq": c.seq, "label": c.label} for c in cps],
            "registrations": [{"id": r.id, "booking_ref": r.booking_ref, "company": name,
                               "participant_count": r.participant_count, "minors_present": r.minors_present,
                               "status": r.status, "provisional": r.provisional} for r, name in regs],
        })
    trek_ids = [t.id for t in treks]
    groups = _groups(db, trek_ids, accounts)
    gids = [g["id"] for g in groups]
    trekkers = db.scalars(select(Trekker).where(Trekker.group_id.in_(gids))).all() if gids else []
    creds = db.scalars(select(Credential).where(Credential.trekker_id.in_([t.id for t in trekkers]),
                                                Credential.revoked_at.is_(None))).all() if trekkers else []
    return {
        "date": day, "generated_at": datetime.now(UTC), "treks": out_treks, "groups": groups,
        "trekkers": [{"id": t.id, "group_id": t.group_id, "code": t.short_code, "role": t.role, "status": t.status}
                     for t in trekkers],
        "credentials": [{"trekker_id": c.trekker_id, "token": c.token, "kind": c.kind} for c in creds],
    }



@router.get("/contacts")
def contacts(site_id: uuid.UUID, db: Session = Depends(get_session), _: Principal = Depends(require("incident.manage"))):
    """Duty roster (staff only) and outside agencies, for SMS and handovers (D16, D59)."""
    from ..models.platform import DutyRoster, SiteAgency, User

    roster = db.execute(select(DutyRoster, User.display_name).join(User, User.id == DutyRoster.user_id)
                        .where(DutyRoster.site_id == site_id, DutyRoster.ends_at.is_(None))).all()
    agencies = db.scalars(select(SiteAgency).where(SiteAgency.site_id == site_id).order_by(SiteAgency.name)).all()
    return {"roster": [{"id": r.id, "name": name, "duty": r.duty, "has_phone": bool(r.phone)} for r, name in roster],
            "agencies": [{"id": a.id, "name": a.name, "role": a.role, "radio_channel": a.radio_channel,
                          "phone": a.phone} for a in agencies]}
