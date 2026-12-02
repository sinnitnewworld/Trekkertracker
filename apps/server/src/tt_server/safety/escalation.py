"""The ONLY place an incident is created (T-ALT-5, ADR-009).

Called solely from the escalate endpoint, with the logged-in user's ID. An architecture test fails the build if
`Incident(` appears anywhere else in the code.
"""
import uuid

from sqlalchemy.orm import Session

from .. import audit
from ..codes import next_incident_code
from ..models.operations import Alert, Incident, IncidentTransition
from ..outbox import emit


def open_incident(db: Session, alert: Alert, user_id: uuid.UUID) -> Incident:
    inc = Incident(site_id=alert.site_id, alert_id=alert.id, code=next_incident_code(db, alert.site_id),
                   status="open", opened_by=user_id)
    db.add(inc)
    db.flush()
    db.add(IncidentTransition(incident_id=inc.id, from_status="none", to_status="open", user_id=user_id,
                              note="Escalated from alert"))
    alert.status = "escalated"
    alert.version += 1
    emit(db, inc)
    emit(db, alert)
    audit.record(db, action="incident.open", actor_kind="user", actor_id=str(user_id), site_id=alert.site_id,
                 entity="incident", entity_id=str(inc.id), payload={"alert_id": str(alert.id)})
    return inc
