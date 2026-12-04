"""Alert handling and escalation (R1 step 8). Only a logged-in operator's escalation creates an incident."""
import pathlib
import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from tt_server.models.operations import Alert, Incident, Notification
from tt_server.models.platform import DutyRoster, SiteAgency
from tt_server.rules.engine import evaluate

from .conftest import login_as
from .test_rules import add_fix, at, started_group

SRC = pathlib.Path(__file__).resolve().parents[1] / "src" / "tt_server"


def test_architecture_only_escalation_creates_incidents():  # T-ALT-5, ADR-009
    offenders = []
    for f in SRC.rglob("*.py"):
        rel = f.relative_to(SRC).as_posix()
        if rel in {"safety/escalation.py", "models/operations.py"}:
            continue
        if re.search(r"\bIncident\(", f.read_text()):
            offenders.append(rel)
    assert offenders == []
    callers = [f.relative_to(SRC).as_posix() for f in SRC.rglob("*.py") if "open_incident(" in f.read_text()
               and f.name != "escalation.py"]
    assert callers == ["api/incidents.py"]


def test_rules_never_create_incidents(client, make, db):
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    add_fix(db, site, gid, 20, 75.716, 13.203)  # restricted area: critical
    evaluate(db, site.id, at(21))
    assert db.scalars(select(Incident).where(Incident.site_id == site.id)).all() == []


def _critical_alert(client, make, db):
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    for m in range(0, 12, 2):
        add_fix(db, site, gid, 10 + m, 75.705, 13.2040)
    evaluate(db, site.id, at(22))
    login_as(client, make, "operator", site)
    alerts = client.get(f"/app/v1/sites/{site.id}/alerts").json()
    return site, cfg, trek, gid, alerts[0]


def test_operator_escalates_once_and_gets_radio_script(client, make, db):
    site, cfg, trek, gid, alert = _critical_alert(client, make, db)
    assert alert["severity"] == "critical" and alert["location"]["coords"]
    r = client.post(f"/app/v1/sites/{site.id}/alerts/{alert['id']}/escalate")
    assert r.status_code == 201 and r.json()["code"] == "INC-0001" and r.json()["status"] == "open"
    again = client.post(f"/app/v1/sites/{site.id}/alerts/{alert['id']}/escalate")
    assert again.status_code == 409 and again.json()["code"] == "already_escalated"
    script = client.get(f"/app/v1/sites/{site.id}/incidents/{r.json()['id']}/radio-script").json()
    assert script["lines"][0] == "Ground team, this is control. Incident 0001."
    assert "off the trail" in script["lines"][1] and re.fullmatch(r"13\.\d{5}, 75\.\d{5}", script["coords"])
    assert any("metres" in line for line in script["lines"])
    out = client.post(f"/app/v1/sites/{site.id}/incidents/{r.json()['id']}/radio-script/read-out").json()
    assert out["status"] == "team_notified"


def test_pilot_and_guide_cannot_escalate(client, make, db):
    site, cfg, trek, gid, alert = _critical_alert(client, make, db)
    for role in ("pilot", "guide"):
        login_as(client, make, role, site)
        assert client.post(f"/app/v1/sites/{site.id}/alerts/{alert['id']}/escalate").status_code == 403


def test_incident_transitions_need_current_version_and_notes_to_go_back(client, make, db):
    site, cfg, trek, gid, alert = _critical_alert(client, make, db)
    inc = client.post(f"/app/v1/sites/{site.id}/alerts/{alert['id']}/escalate").json()
    url = f"/app/v1/sites/{site.id}/incidents/{inc['id']}/transitions"
    assert client.post(url, json={"to": "en_route"}, headers={"If-Match": "999"}).status_code == 412
    r = client.post(url, json={"to": "en_route"}, headers={"If-Match": str(inc["version"])})
    assert r.status_code == 200 and r.json()["status"] == "en_route"
    v = r.json()["version"]
    back = client.post(url, json={"to": "open"}, headers={"If-Match": str(v)})
    assert back.status_code == 422
    done = client.post(url, json={"to": "resolved", "outcome": "evacuated"}, headers={"If-Match": str(v)})
    assert done.json()["status"] == "resolved" and done.json()["outcome"] == "evacuated"
    assert client.post(url, json={"to": "on_scene"}, headers={"If-Match": str(done.json()["version"])}).status_code == 409


def test_sms_goes_only_to_roster_and_agency_handover_is_recorded(client, make, db):
    site, cfg, trek, gid, alert = _critical_alert(client, make, db)
    inc = client.post(f"/app/v1/sites/{site.id}/alerts/{alert['id']}/escalate").json()
    staff, _ = make.user()
    roster = DutyRoster(site_id=site.id, user_id=staff.id, duty="ground_team", phone="+910000000000",
                        starts_at=datetime.now(UTC))
    agency = SiteAgency(site_id=site.id, name="Forest range office", role="forest", radio_channel="CH4")
    db.add_all([roster, agency])
    db.commit()
    bad = client.post(f"/app/v1/sites/{site.id}/incidents/{inc['id']}/notifications/sms",
                      json={"roster_ids": [str(uuid.uuid4())]})
    assert bad.status_code == 422
    ok = client.post(f"/app/v1/sites/{site.id}/incidents/{inc['id']}/notifications/sms",
                     json={"roster_ids": [str(roster.id)]})
    assert ok.status_code == 202
    n = db.scalars(select(Notification).where(Notification.channel == "sms")).all()[-1]
    assert n.status == "queued" and "Incident 0001" in n.payload["text"]
    summary = client.get(f"/app/v1/sites/{site.id}/incidents/{inc['id']}/handover").json()
    assert summary["incident"] == "INC-0001" and summary["location"]["coords"]
    h = client.post(f"/app/v1/sites/{site.id}/incidents/{inc['id']}/handovers",
                    json={"agency_id": str(agency.id), "channel": "radio"})
    assert h.status_code == 201 and h.json()["handovers"][0]["channel"] == "radio"
    # E-ALT-3: a queued SMS can be cancelled; once sent it can't.
    url = f"/app/v1/sites/{site.id}/incidents/{inc['id']}/notifications/{n.id}/cancel"
    assert client.post(url).json()["notifications"][-1]["status"] == "cancelled"
    assert client.post(url).status_code == 409


def test_dismiss_needs_reason_and_condition_returns_after_15_min(client, make, db):
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    add_fix(db, site, gid, 20, 75.705, 13.2040)
    evaluate(db, site.id, at(21))
    login_as(client, make, "operator", site)
    a = client.get(f"/app/v1/sites/{site.id}/alerts").json()[0]
    assert client.post(f"/app/v1/sites/{site.id}/alerts/{a['id']}/dismiss", json={}).status_code == 422
    assert client.post(f"/app/v1/sites/{site.id}/alerts/{a['id']}/dismiss",
                       json={"reason": "legitimate", "note": "Photo stop"}).json()["status"] == "dismissed"
    add_fix(db, site, gid, 25, 75.705, 13.2040)
    assert [x for x in evaluate(db, site.id, at(26)) if x["created"]] == []  # within 15 min of dismissal
    add_fix(db, site, gid, 45, 75.705, 13.2040)
    assert [x for x in evaluate(db, site.id, at(46)) if x["created"]]  # still off the trail later: raised again


def test_open_incident_blocks_trek_close(client, make, db):  # D31
    site, cfg, trek, gid, alert = _critical_alert(client, make, db)
    client.post(f"/app/v1/sites/{site.id}/alerts/{alert['id']}/escalate")
    login_as(client, make, "site_lead", site)
    r = client.post(f"/app/v1/sites/{site.id}/treks/{trek['trek_id']}/close")
    assert r.status_code == 409 and r.json()["open_incidents"][0]["code"] == "INC-0001"
    assert db.scalars(select(Alert).where(Alert.site_id == site.id, Alert.status == "escalated")).first()
    _ = timedelta  # keep import for readability of time-based tests
