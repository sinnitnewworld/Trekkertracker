"""Turn back (D51, D52), running the rules, closing a trek with billing (D31, D17, D49), manual resolution."""
import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..auth.principal import Principal
from ..codes import next_group_code
from ..db import get_session
from ..models.operations import Alert, AlertAction, BillingCount, Incident
from ..models.people import Registration, ScanEvent, Trek, TrekGroup, Trekker, TurnBack
from ..models.platform import Site
from ..models.site_config import RoutePoint
from ..outbox import emit
from ..rules.alerts import Candidate, upsert
from ..rules.engine import evaluate
from .deps import problem, require, require_any

router = APIRouter(prefix="/app/v1/sites/{site_id}", tags=["on the trail"])
STAFF = {"guide", "porter", "cook", "handler"}


class TurnBackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID
    trekker_ids: list[uuid.UUID] = Field(min_length=1)
    reason: Literal["tired", "unwell", "injured", "weather", "personal", "other"]
    escort_trekker_id: uuid.UUID | None = None
    exit_point_id: uuid.UUID | None = None


class ResolveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Literal["confirmed_by_leader", "confirmed_by_guide", "left_by_other_route", "evacuated", "other"]
    note: str = Field(min_length=3, max_length=500)


@router.post("/groups/{group_id}/turn-back")
def turn_back(site_id: uuid.UUID, group_id: uuid.UUID, body: TurnBackIn, db: Session = Depends(get_session),
              p: Principal = Depends(require_any("checkin.all", "checkin.own_company", "turnback.approve"))):
    if db.get(TurnBack, body.id):
        tb = db.get(TurnBack, body.id)
        return {"turn_back_id": tb.id, "new_group_code": db.get(TrekGroup, tb.new_group_id).code,
                "approval": tb.approval}
    g = db.get(TrekGroup, group_id)
    if g is None or g.site_id != site_id:
        raise problem(404, "not_found", "Group not found")
    reg = db.get(Registration, g.registration_id)
    if not p.can("checkin.all", site_id) and not p.can("turnback.approve", site_id) and \
            reg.operator_account_id not in p.operator_account_ids():
        raise problem(403, "forbidden", "Not your group")
    movers = db.scalars(select(Trekker).where(Trekker.id.in_(body.trekker_ids))).all()
    if len(movers) != len(body.trekker_ids) or any(m.group_id != g.id for m in movers):
        raise problem(422, "validation_failed", "Everyone turning back must be in this group")
    escort = None
    if body.escort_trekker_id:
        escort = db.get(Trekker, body.escort_trekker_id)
        if escort is None or escort.group_id != g.id or escort.role not in STAFF:
            raise problem(422, "validation_failed", "The escort must be a guide or staff member of this group")
    exit_pt = db.get(RoutePoint, body.exit_point_id) if body.exit_point_id else None
    if exit_pt is not None and exit_pt.kind != "exit":
        raise problem(422, "validation_failed", "Choose an exit point")
    new = TrekGroup(site_id=site_id, trek_id=g.trek_id, registration_id=g.registration_id, parent_group_id=g.id,
                    code=f"{g.code}-R" if not db.scalars(select(TrekGroup).where(TrekGroup.trek_id == g.trek_id,
                                                                                  TrekGroup.code == f"{g.code}-R")).first()
                    else next_group_code(db, g.trek_id),
                    direction="return", exit_target_point_id=exit_pt.id if exit_pt else None,
                    expected_size=sum(1 for m in movers if m.role == "trekker"))
    db.add(new)
    db.flush()
    for m in movers + ([escort] if escort and escort not in movers else []):
        m.group_id, m.status = new.id, "returning"
    g.expected_size = max(0, g.expected_size - new.expected_size)
    tb = TurnBack(id=body.id, site_id=site_id, group_id=g.id, new_group_id=new.id, reason=body.reason,
                  escort_trekker_id=escort.id if escort else None, exit_point_id=new.exit_target_point_id,
                  approval="not_needed" if escort else "pending")
    db.add(tb)
    now = datetime.now(UTC)
    warnings = []
    if tb.approval == "pending":
        upsert(db, site_id, Candidate("turn_back_no_escort", "warning", f"turnback_approval:{tb.id}",
                                      f"{len(movers)} from {g.code} returning without an escort: approve or refuse",
                                      [new.id]), now)
    if body.reason in {"unwell", "injured"}:  # D52
        upsert(db, site_id, Candidate("turn_back_health", "warning", f"turnback_health:{tb.id}",
                                      f"{len(movers)} from {g.code} returning: {body.reason}", [new.id]), now)
    remaining_staff = db.scalar(select(func.count()).select_from(Trekker).where(
        Trekker.group_id == g.id, Trekker.role == "guide")) or 0
    if remaining_staff == 0:
        warnings.append("main_group_has_no_guide")  # E-TB-4
    emit(db, new)
    emit(db, tb)
    audit.record(db, action="turn_back", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="turn_back", entity_id=str(tb.id), payload={"reason": body.reason, "count": len(movers)})
    db.commit()
    body_out = {"turn_back_id": tb.id, "new_group_id": new.id, "new_group_code": new.code, "approval": tb.approval,
                "warnings": warnings}
    return JSONResponse(content=_json(body_out), status_code=202 if tb.approval == "pending" else 200)


def _json(d: dict) -> dict:
    return {k: (str(v) if isinstance(v, uuid.UUID) else v) for k, v in d.items()}


@router.post("/turn-backs/{tb_id}/{decision}")
def decide_turn_back(site_id: uuid.UUID, tb_id: uuid.UUID, decision: Literal["approve", "refuse"],
                     db: Session = Depends(get_session), p: Principal = Depends(require("turnback.approve"))):
    tb = db.get(TurnBack, tb_id)
    if tb is None or tb.site_id != site_id:
        raise problem(404, "not_found", "Turn back not found")
    if tb.approval != "pending":
        raise problem(409, "conflict", f"Already {tb.approval}")
    tb.approval, tb.approved_by = ("approved" if decision == "approve" else "refused"), p.user_id
    # The decision answers the "approve or refuse" alert, so it leaves the open list.
    for a in db.scalars(select(Alert).where(Alert.site_id == site_id, Alert.dedup_key == f"turnback_approval:{tb.id}",
                                            Alert.status.in_(["open", "acknowledged"]))).all():
        a.status = "dismissed"
        a.version += 1
        db.add(AlertAction(alert_id=a.id, user_id=p.user_id, action="dismiss", reason="other",
                           note=f"Turn back {tb.approval}"))
        emit(db, a)
    audit.record(db, action=f"turn_back.{decision}", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="turn_back", entity_id=str(tb.id))
    db.commit()
    return {"turn_back_id": tb.id, "approval": tb.approval}


@router.post("/rules/run")
def run_rules(site_id: uuid.UUID, db: Session = Depends(get_session), _: Principal = Depends(require("alert.handle"))):
    """Runs the GPS/scan rules now. In the field station a background worker calls the same function."""
    return {"results": [{**r, "alert_id": str(r["alert_id"])} for r in evaluate(db, site_id)]}


@router.post("/treks/{trek_id}/trekkers/{trekker_id}/close-manual")
def close_manual(site_id: uuid.UUID, trek_id: uuid.UUID, trekker_id: uuid.UUID, body: ResolveIn,
                 db: Session = Depends(get_session), p: Principal = Depends(require("trekker.resolve"))):
    tk = db.get(Trekker, trekker_id)
    if tk is None or tk.site_id != site_id or db.get(TrekGroup, tk.group_id).trek_id != trek_id:
        raise problem(404, "not_found", "Trekker not found on this trek")
    tk.status = "evacuated" if body.reason == "evacuated" else "closed_manual"
    audit.record(db, action="trekker.close_manual", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="trekker", entity_id=str(tk.id), payload={"reason": body.reason, "note": body.note})
    emit(db, tk)
    db.commit()
    return {"trekker_id": tk.id, "status": tk.status}


@router.post("/treks/{trek_id}/close")
def close_trek(site_id: uuid.UUID, trek_id: uuid.UUID, db: Session = Depends(get_session),
               p: Principal = Depends(require("trek.close"))):
    trek = db.get(Trek, trek_id)
    if trek is None or trek.site_id != site_id:
        raise problem(404, "not_found", "Trek not found")
    group_ids = db.scalars(select(TrekGroup.id).where(TrekGroup.trek_id == trek_id)).all()
    unresolved = db.scalars(select(Trekker).where(Trekker.group_id.in_(group_ids),
                                                  Trekker.status.notin_(["checked_out", "closed_manual", "evacuated",
                                                                         "registered"]))).all()
    open_incidents = db.scalars(select(Incident).join(Alert, Alert.id == Incident.alert_id).where(
        Incident.site_id == site_id, Incident.status.notin_(["resolved", "false_alarm"]))).all()
    open_incidents = [i for i in open_incidents
                      if set(db.get(Alert, i.alert_id).group_ids or []) & {str(x) for x in group_ids}]
    if unresolved or open_incidents:
        raise _blocked(unresolved, open_incidents, db)
    trek.status = "closed"
    site = db.get(Site, site_id)
    payer_default = (site.billing_policy or {}).get("payer", "none")
    for reg in db.scalars(select(Registration).where(Registration.trek_id == trek_id)).all():
        if db.scalars(select(BillingCount).where(BillingCount.registration_id == reg.id)).first():
            continue
        billable = db.scalar(select(func.count(func.distinct(ScanEvent.trekker_id)))
                             .join(Trekker, Trekker.id == ScanEvent.trekker_id)
                             .join(TrekGroup, TrekGroup.id == Trekker.group_id)
                             .where(TrekGroup.registration_id == reg.id, ScanEvent.kind == "check_in",
                                    Trekker.role == "trekker")) or 0
        payer = "company" if reg.operator_account_id else payer_default
        if reg.provisional:
            payer = "pending_match"  # D38: billed only once matched to a booking
        bc = BillingCount(registration_id=reg.id, payer=payer, billable_trekkers=billable,
                          extra_over_booking=reg.override_extra_count, finalised_at=datetime.now(UTC))
        db.add(bc)
        db.flush()
        emit(db, bc)
    emit(db, trek)
    audit.record(db, action="trek.close", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="trek", entity_id=str(trek.id))
    db.commit()
    return {"trek_id": trek.id, "status": trek.status}


def _blocked(unresolved, incidents, db):
    from fastapi import HTTPException

    return HTTPException(409, detail={
        "code": "close_blocked", "title": "Everyone must be accounted for before the trek can close",
        "unresolved_trekkers": [{"id": str(t.id), "code": t.short_code, "status": t.status} for t in unresolved],
        "open_incidents": [{"id": str(i.id), "code": i.code, "status": i.status} for i in incidents]})
