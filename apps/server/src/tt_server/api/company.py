"""Company view (T-SITE-6, T-SITE-7, D45, D46). Booking companies see their own bookings and groups, and incident
notices for their own groups after an operator escalated. Never other companies' groups, zone totals, raw alerts,
observations, evidence or video.

Scoping is done here, in the queries, from the caller's company grants; there is no parameter that widens it.
"""
import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..auth.principal import Principal
from ..db import get_session
from ..models.operations import Alert, Incident, NodeState
from ..models.people import Registration, ScanEvent, Trek, TrekGroup, Trekker
from ..models.platform import OperatorAccount, OperatorSite, Site
from ..models.site_config import Checkpoint, Route
from ..perception.zones import alert_zone, group_fraction
from .deps import current_principal, problem
from .views import _groups

router = APIRouter(prefix="/app/v1/company", tags=["company view"])
NOTICE_STATUS = {"open", "team_notified", "en_route", "on_scene", "resolved", "false_alarm"}


def company(p: Principal = Depends(current_principal)) -> set[uuid.UUID]:
    """The operator accounts this caller may see. Only company.view grants count."""
    from ..auth.roles import ROLE_PERMISSIONS

    ids = {g.operator_account_id for g in p.grants
           if g.operator_account_id is not None and "company.view" in ROLE_PERMISSIONS[g.role]}
    if not ids:
        raise problem(403, "forbidden", "This view is for booking companies")
    return ids


def _as_of(db: Session, site_id: uuid.UUID) -> str | None:
    """In the cloud, data is as fresh as the site's last sync. On the field station it is live."""
    from ..config import get_settings

    if get_settings().role != "cloud":
        return datetime.now(UTC).isoformat()
    t = db.scalar(select(func.max(NodeState.last_ok_at)).where(NodeState.site_id == site_id))
    return t.isoformat() if t else None


def _own_group(db: Session, accounts: set[uuid.UUID], group_id: uuid.UUID) -> TrekGroup | None:
    g = db.get(TrekGroup, group_id)
    if g is None:
        return None
    reg = db.get(Registration, g.registration_id)
    return g if reg and reg.operator_account_id in accounts else None


@router.get("/me")
def me(accounts: set[uuid.UUID] = Depends(company), db: Session = Depends(get_session)):
    sites = db.execute(select(Site.id, Site.name).join(OperatorSite, OperatorSite.site_id == Site.id)
                       .where(OperatorSite.operator_account_id.in_(accounts)).distinct().order_by(Site.name)).all()
    return {"accounts": [{"id": str(a.id), "name": a.name} for a in
                         db.scalars(select(OperatorAccount).where(OperatorAccount.id.in_(accounts))).all()],
            "sites": [{"id": str(i), "name": n} for i, n in sites]}


@router.get("/treks")
def treks(day: date | None = Query(None, alias="date"), accounts: set[uuid.UUID] = Depends(company),
          db: Session = Depends(get_session)):
    day = day or datetime.now(UTC).date()
    rows = db.execute(select(Trek, Route.name, Site.name).join(Registration, Registration.trek_id == Trek.id)
                      .join(Route, Route.id == Trek.route_id).join(Site, Site.id == Trek.site_id)
                      .where(Registration.operator_account_id.in_(accounts), Trek.start_date <= day,
                             Trek.end_date >= day).distinct().order_by(Trek.start_time)).all()
    return [{"trek_id": str(t.id), "site_id": str(t.site_id), "site": site, "route": route,
             "start_date": t.start_date.isoformat(), "start_time": t.start_time.strftime("%H:%M"),
             "status": t.status, "as_of": _as_of(db, t.site_id)} for t, route, site in rows]


def _last_checkpoint(db: Session, g: TrekGroup) -> dict | None:
    row = db.execute(select(Checkpoint.label, ScanEvent.scanned_at).join(Checkpoint, Checkpoint.id == ScanEvent.checkpoint_id)
                     .join(Trekker, Trekker.id == ScanEvent.trekker_id).where(Trekker.group_id == g.id)
                     .order_by(ScanEvent.scanned_at.desc()).limit(1)).first()
    return {"label": row[0], "at": row[1].isoformat()} if row else None


def group_status(db: Session, g: TrekGroup, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    trek = db.get(Trek, g.trek_id)
    frac, basis = group_fraction(db, g, trek, now)
    zone = db.scalar(text("""
        SELECT z.label FROM site_config.zone z JOIN site_config.route_zone rz ON rz.zone_id = z.id
        JOIN site_config.route r ON r.id = rz.route_id
        WHERE r.id = :r ORDER BY ST_Distance(z.geom, ST_LineInterpolatePoint(r.geom, :f)) LIMIT 1"""),
        {"r": trek.route_id, "f": max(0.0, min(1.0, frac))})
    late = db.scalars(select(Alert).where(Alert.site_id == g.site_id, Alert.rule == "A6",
                                          Alert.status.in_(["open", "acknowledged", "escalated"]))).all()
    late = [a for a in late if str(g.id) in [str(x) for x in (a.group_ids or [])]]
    members = db.scalars(select(Trekker).where(Trekker.group_id == g.id)).all()
    return {"progress_pct": round(max(0.0, min(1.0, frac)) * 100), "progress_basis": basis, "zone": zone,
            "last_checkpoint": _last_checkpoint(db, g),
            "overdue": bool(late), "overdue_since": min(a.first_seen for a in late).isoformat() if late else None,
            "early_exits": sum(1 for m in members if m.status in ("turned_back", "returning"))}


@router.get("/registrations")
def registrations(trek_id: uuid.UUID | None = None, day: date | None = Query(None, alias="date"),
                  accounts: set[uuid.UUID] = Depends(company), db: Session = Depends(get_session)):
    q = select(Registration).join(Trek, Trek.id == Registration.trek_id).where(
        Registration.operator_account_id.in_(accounts))
    if trek_id:
        q = q.where(Registration.trek_id == trek_id)
    else:
        d = day or datetime.now(UTC).date()
        q = q.where(Trek.start_date <= d, Trek.end_date >= d)
    out = []
    for r in db.scalars(q.order_by(Registration.booking_ref)).all():
        groups = _groups(db, [r.trek_id], accounts)
        groups = [dict(x, **group_status(db, db.get(TrekGroup, x["id"])))
                  for x in groups if x["registration_id"] == r.id]
        for x in groups:
            x.pop("company", None)
        out.append({"registration_id": str(r.id), "booking_ref": r.booking_ref, "trek_id": str(r.trek_id),
                    "status": r.status, "cancellation": r.cancellation, "participant_count": r.participant_count,
                    "checked_in": sum(x["trekkers"] for x in groups), "staff": sum(x["staff"] for x in groups),
                    "checked_out": sum(x["checked_out"] for x in groups), "groups": groups,
                    "as_of": _as_of(db, r.site_id)})
    return out


@router.get("/groups/{group_id}")
def group(group_id: uuid.UUID, accounts: set[uuid.UUID] = Depends(company), db: Session = Depends(get_session)):
    g = _own_group(db, accounts, group_id)
    if g is None:
        raise problem(404, "not_found", "No such group in your bookings")
    base = next(x for x in _groups(db, [g.trek_id], accounts) if x["id"] == g.id)
    base.pop("company", None)
    return {**base, **group_status(db, g)}


def notices(db: Session, accounts: set[uuid.UUID], since: datetime | None = None) -> list[dict]:
    """Incident notices for the caller's groups: only after a person escalated (an incident exists)."""
    rows = db.execute(select(Incident, Alert).join(Alert, Alert.id == Incident.alert_id)
                      .where(Incident.opened_at >= (since or datetime.now(UTC) - timedelta(days=30)))
                      .order_by(Incident.opened_at.desc())).all()
    out = []
    for inc, alert in rows:
        gids = [uuid.UUID(str(x)) for x in (alert.group_ids or [])]
        if not gids:
            continue
        mine = db.execute(select(TrekGroup, Registration).join(Registration, Registration.id ==
                                                               TrekGroup.registration_id)
                          .where(TrekGroup.id.in_(gids), Registration.operator_account_id.in_(accounts))).all()
        zone = alert_zone(db, alert)
        status = inc.status if inc.status in NOTICE_STATUS else ("false_alarm" if inc.outcome == "false_alarm"
                                                                  else "resolved" if inc.resolved_at else "open")
        for g, reg in mine:
            out.append({"trek_id": str(g.trek_id), "incident_code": inc.code, "booking_ref": reg.booking_ref, "group_code": g.code,
                        "zone": zone.label if zone else None, "status": status, "opened_at": inc.opened_at.isoformat(),
                        "possible_involvement": len(gids) > 1})
    return out


@router.get("/incidents")
def incidents(accounts: set[uuid.UUID] = Depends(company), db: Session = Depends(get_session)):
    return notices(db, accounts)


@router.get("/reports/trek/{trek_id}")
def trek_report(trek_id: uuid.UUID, accounts: set[uuid.UUID] = Depends(company), db: Session = Depends(get_session)):
    regs = registrations(trek_id=trek_id, day=None, accounts=accounts, db=db)
    if not regs:
        raise problem(404, "not_found", "You have no bookings on this trek")
    trek = db.get(Trek, trek_id)
    return {"trek_id": str(trek_id), "date": trek.start_date.isoformat(), "status": trek.status,
            "bookings": [{k: r[k] for k in ("booking_ref", "status", "participant_count", "checked_in", "staff",
                                            "checked_out", "cancellation")} for r in regs],
            "incidents": [n for n in notices(db, accounts) if n["trek_id"] == str(trek_id)],
            "as_of": regs[0]["as_of"]}
