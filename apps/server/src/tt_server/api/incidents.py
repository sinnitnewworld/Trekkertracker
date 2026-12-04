"""Alerts, incidents, radio script, SMS queue and agency handovers (App API §2.10–2.11, D10, D16, D59)."""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from .. import audit
from ..auth.principal import Principal
from ..db import get_session
from ..models.operations import Alert, AlertAction, Incident, IncidentHandover, IncidentTransition, Notification
from ..models.platform import DutyRoster, SiteAgency
from ..outbox import emit
from ..safety.escalation import open_incident
from ..safety.scripts import handover_summary, location, radio_script
from ..safety import attention
from .deps import problem, require

router = APIRouter(prefix="/app/v1/sites/{site_id}", tags=["alerts and incidents"])

ORDER = ["open", "team_notified", "en_route", "on_scene", "resolved"]
TERMINAL = {"resolved", "false_alarm"}


class DismissIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Literal["false_positive", "legitimate", "duplicate", "other"]
    note: str | None = Field(None, max_length=500)


class TransitionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    to: Literal["open", "team_notified", "en_route", "on_scene", "resolved", "false_alarm"]
    note: str | None = Field(None, max_length=500)
    outcome: Literal["resolved", "false_alarm", "evacuated"] | None = None


class SmsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    roster_ids: list[uuid.UUID] = Field(min_length=1)


class HandoverIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agency_id: uuid.UUID
    channel: Literal["radio", "phone", "sms", "in_person"]


def _alert(db: Session, site_id: uuid.UUID, alert_id: uuid.UUID) -> Alert:
    a = db.get(Alert, alert_id)
    if a is None or a.site_id != site_id:
        raise problem(404, "not_found", "Alert not found")
    return a


def _incident(db: Session, site_id: uuid.UUID, inc_id: uuid.UUID) -> Incident:
    i = db.get(Incident, inc_id)
    if i is None or i.site_id != site_id:
        raise problem(404, "not_found", "Incident not found")
    return i


def _alert_out(db: Session, a: Alert) -> dict:
    return {"id": a.id, "rule": a.rule, "title": a.title, "severity": a.severity, "status": a.status,
            "group_ids": a.group_ids, "confidence": a.confidence, "first_seen": a.first_seen, "last_seen": a.last_seen,
            "location": location(db, a), "version": a.version,
            # Lets the dashboard approve or refuse a turn back without an escort from the alert (D51).
            "turn_back_id": a.dedup_key.split(":", 1)[1] if a.dedup_key.startswith("turnback_approval:") else None}


def _act(db: Session, a: Alert, p: Principal, action: str, reason: str | None = None, note: str | None = None):
    if action in ("ack", "dismiss", "escalate"):
        attention.clear_for_alert(db, a.id)
    db.add(AlertAction(alert_id=a.id, user_id=p.user_id, action=action, reason=reason, note=note))
    audit.record(db, action=f"alert.{action}", actor_kind="user", actor_id=str(p.user_id), site_id=a.site_id,
                 entity="alert", entity_id=str(a.id), payload={"reason": reason})


@router.get("/alerts")
def list_alerts(site_id: uuid.UUID, status: str | None = None, db: Session = Depends(get_session),
                _: Principal = Depends(require("dashboard.view"))):
    q = select(Alert).where(Alert.site_id == site_id)
    q = q.where(Alert.status == status) if status else q.where(Alert.status.in_(["open", "acknowledged"]))
    sev = case({"critical": 0, "warning": 1, "info": 2}, value=Alert.severity)
    return [_alert_out(db, a) for a in db.scalars(q.order_by(sev, Alert.first_seen)).all()]


@router.post("/alerts/{alert_id}/ack")
def ack(site_id: uuid.UUID, alert_id: uuid.UUID, db: Session = Depends(get_session),
        p: Principal = Depends(require("alert.handle"))):
    a = _alert(db, site_id, alert_id)
    if a.status == "open":
        a.status = "acknowledged"
        a.version += 1
        _act(db, a, p, "ack")
        emit(db, a)
        db.commit()
    return _alert_out(db, a)


@router.post("/alerts/{alert_id}/dismiss")
def dismiss(site_id: uuid.UUID, alert_id: uuid.UUID, body: DismissIn, db: Session = Depends(get_session),
            p: Principal = Depends(require("alert.handle"))):
    a = _alert(db, site_id, alert_id)
    if a.status == "escalated":
        raise problem(409, "already_escalated", "This alert is an incident now. Close it from the incident.")
    a.status = "dismissed"
    a.version += 1
    _act(db, a, p, "dismiss", body.reason, body.note)
    emit(db, a)
    db.commit()
    return _alert_out(db, a)


@router.post("/alerts/{alert_id}/reinspect")
def reinspect(site_id: uuid.UUID, alert_id: uuid.UUID, db: Session = Depends(get_session),
              p: Principal = Depends(require("alert.handle"))):
    """Asks for another drone look. The patrol planner (R1 step 7) moves the alert's zone to the front."""
    a = _alert(db, site_id, alert_id)
    _act(db, a, p, "reinspect")
    db.commit()
    return {"alert_id": a.id, "reinspect_requested": True}


@router.post("/alerts/{alert_id}/escalate", status_code=201)
def escalate(site_id: uuid.UUID, alert_id: uuid.UUID, db: Session = Depends(get_session),
             p: Principal = Depends(require("alert.escalate"))):
    a = _alert(db, site_id, alert_id)
    if a.status == "escalated":
        existing = db.scalars(select(Incident).where(Incident.alert_id == a.id)).first()
        raise problem(409, "already_escalated", f"Already escalated as {existing.code}" if existing else "Already escalated")
    if a.status == "dismissed":
        raise problem(409, "conflict", "This alert was dismissed")
    _act(db, a, p, "escalate")
    inc = open_incident(db, a, p.user_id)
    db.commit()
    return _incident_out(db, inc)


def _incident_out(db: Session, inc: Incident) -> dict:
    trs = db.scalars(select(IncidentTransition).where(IncidentTransition.incident_id == inc.id)
                     .order_by(IncidentTransition.at)).all()
    nots = db.scalars(select(Notification).where(Notification.incident_id == inc.id)).all()
    hos = db.scalars(select(IncidentHandover).where(IncidentHandover.incident_id == inc.id)).all()
    return {"id": inc.id, "code": inc.code, "status": inc.status, "alert_id": inc.alert_id, "outcome": inc.outcome,
            "version": inc.version, "opened_at": inc.opened_at,
            "timeline": [{"from": t.from_status, "to": t.to_status, "at": t.at, "by": t.user_id, "note": t.note}
                         for t in trs],
            "notifications": [{"id": n.id, "channel": n.channel, "status": n.status} for n in nots],
            "handovers": [{"agency_id": h.agency_id, "channel": h.channel, "at": h.at} for h in hos]}


@router.get("/incidents/{inc_id}")
def get_incident(site_id: uuid.UUID, inc_id: uuid.UUID, db: Session = Depends(get_session),
                 _: Principal = Depends(require("incident.manage"))):
    return _incident_out(db, _incident(db, site_id, inc_id))


def _move(db: Session, inc: Incident, to: str, p: Principal, note: str | None) -> None:
    db.add(IncidentTransition(incident_id=inc.id, from_status=inc.status, to_status=to, user_id=p.user_id, note=note))
    inc.status = to
    inc.version += 1
    if to in TERMINAL:
        from datetime import UTC, datetime

        inc.resolved_at = datetime.now(UTC)
    emit(db, inc)
    audit.record(db, action=f"incident.{to}", actor_kind="user", actor_id=str(p.user_id), site_id=inc.site_id,
                 entity="incident", entity_id=str(inc.id), payload={"note": note})


@router.post("/incidents/{inc_id}/transitions")
def transition(site_id: uuid.UUID, inc_id: uuid.UUID, body: TransitionIn, if_match: str | None = Header(None),
               db: Session = Depends(get_session), p: Principal = Depends(require("incident.manage"))):
    inc = _incident(db, site_id, inc_id)
    if if_match is None or if_match.strip('"') != str(inc.version):
        raise problem(412, "precondition_failed", "Someone else updated this incident. Reload and try again.")
    if inc.status in TERMINAL:
        raise problem(409, "conflict", "This incident is closed")
    backwards = body.to in ORDER and inc.status in ORDER and ORDER.index(body.to) < ORDER.index(inc.status)
    if backwards and not body.note:
        raise problem(422, "validation_failed", "Moving back a step needs a note")
    _move(db, inc, body.to, p, body.note)
    if body.to in TERMINAL:
        inc.outcome = body.outcome or body.to
    db.commit()
    return _incident_out(db, inc)


@router.get("/incidents/{inc_id}/radio-script")
def get_radio_script(site_id: uuid.UUID, inc_id: uuid.UUID, db: Session = Depends(get_session),
                     _: Principal = Depends(require("incident.manage"))):
    inc = _incident(db, site_id, inc_id)
    return radio_script(db, inc, db.get(Alert, inc.alert_id))


@router.post("/incidents/{inc_id}/radio-script/read-out")
def read_out(site_id: uuid.UUID, inc_id: uuid.UUID, db: Session = Depends(get_session),
             p: Principal = Depends(require("incident.manage"))):
    inc = _incident(db, site_id, inc_id)
    script = radio_script(db, inc, db.get(Alert, inc.alert_id))
    db.add(Notification(incident_id=inc.id, channel="radio_script", payload={"lines": script["lines"]},
                        status="sent"))
    if inc.status == "open":
        _move(db, inc, "team_notified", p, "Radio script read out")
    db.commit()
    return _incident_out(db, inc)


@router.post("/incidents/{inc_id}/notifications/sms", status_code=202)
def queue_sms(site_id: uuid.UUID, inc_id: uuid.UUID, body: SmsIn, db: Session = Depends(get_session),
              p: Principal = Depends(require("incident.manage"))):
    """Queues SMS to roster entries (staff only). Sent by the notifier whenever there is signal (D16, TQ1)."""
    inc = _incident(db, site_id, inc_id)
    script = radio_script(db, inc, db.get(Alert, inc.alert_id))
    queued = []
    for rid in body.roster_ids:
        r = db.get(DutyRoster, rid)
        if r is None or r.site_id != site_id or not r.phone:
            raise problem(422, "validation_failed", f"Roster entry {rid} isn't on this site's roster with a phone")
        n = Notification(incident_id=inc.id, channel="sms", recipient_ref=str(r.id),
                         payload={"text": " ".join(script["lines"]) + (f" {script['coords']}" if script["coords"] else "")})
        db.add(n)
        db.flush()
        emit(db, n)
        queued.append(n.id)
    audit.record(db, action="incident.sms_queued", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="incident", entity_id=str(inc.id), payload={"count": len(queued)})
    db.commit()
    return {"queued": queued}


@router.post("/incidents/{inc_id}/notifications/{n_id}/cancel")
def cancel_sms(site_id: uuid.UUID, inc_id: uuid.UUID, n_id: uuid.UUID, db: Session = Depends(get_session),
               p: Principal = Depends(require("incident.manage"))):
    """E-ALT-3: an SMS still waiting can be cancelled (e.g. escalated by mistake). One already sent can't."""
    inc = _incident(db, site_id, inc_id)
    n = db.get(Notification, n_id)
    if n is None or n.incident_id != inc.id or n.channel != "sms":
        raise problem(404, "not_found", "Message not found")
    if n.status != "queued":
        raise problem(409, "already_sent", "This message has already gone out (or failed) and can't be cancelled")
    n.status = "cancelled"
    audit.record(db, action="incident.sms_cancelled", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="incident", entity_id=str(inc.id), payload={"notification_id": str(n.id)})
    db.commit()
    return _incident_out(db, inc)


@router.get("/incidents/{inc_id}/handover")
def get_handover(site_id: uuid.UUID, inc_id: uuid.UUID, db: Session = Depends(get_session),
                 _: Principal = Depends(require("incident.manage"))):
    inc = _incident(db, site_id, inc_id)
    trs = db.scalars(select(IncidentTransition).where(IncidentTransition.incident_id == inc.id)
                     .order_by(IncidentTransition.at)).all()
    return handover_summary(db, inc, db.get(Alert, inc.alert_id), trs)


@router.post("/incidents/{inc_id}/handovers", status_code=201)
def record_handover(site_id: uuid.UUID, inc_id: uuid.UUID, body: HandoverIn, db: Session = Depends(get_session),
                    p: Principal = Depends(require("incident.manage"))):
    inc = _incident(db, site_id, inc_id)
    ag = db.get(SiteAgency, body.agency_id)
    if ag is None or ag.site_id != site_id:
        raise problem(422, "validation_failed", "Agency isn't in this site's contacts")
    h = IncidentHandover(incident_id=inc.id, agency_id=ag.id, channel=body.channel, by_user_id=p.user_id)
    db.add(h)
    db.flush()
    emit(db, h)
    audit.record(db, action="incident.handover", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="incident", entity_id=str(inc.id), payload={"agency": ag.name, "channel": body.channel})
    db.commit()
    return _incident_out(db, inc)
