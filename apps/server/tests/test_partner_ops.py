"""Webhooks, billing, the daily report and retention (R1 step 9)."""
import hashlib
import hmac
import json
import pathlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, text

from tt_server import retention, webhooks
from tt_server.api.partner import send_daily_reports
from tt_server.config import get_settings
from tt_server.models.operations import Evidence, Observation, Outbox, VideoSource, WebhookDelivery
from tt_server.models.people import PositionFix, Registration
from tt_server.models.platform import Site

from .conftest import login_as
from .test_incidents import _critical_alert
from .test_rules import started_group


@pytest.fixture
def cloud(monkeypatch):
    monkeypatch.setattr(get_settings(), "role", "cloud")
    monkeypatch.setattr(get_settings(), "webhook_allow_private", True)


class Receiver:
    def __init__(self, codes=(200,)):
        self.codes, self.calls = list(codes), []

    def __call__(self, url, body, headers, timeout=10):
        self.calls.append((url, body, headers))
        return (self.codes.pop(0) if self.codes else 200), ""


def subscribe(client, h, events=None, url="http://hooks.example.test/tt"):
    r = client.post("/api/v1/webhooks", json={"url": url, **({"events": events} if events else {})},
                    headers={**h, "Idempotency-Key": f"hook-{uuid.uuid4()}"})
    assert r.status_code == 201, r.text
    return r.json()


def drain(db):
    webhooks.generate(db)


def test_webhook_subscription_rules(client, make, db, monkeypatch):
    site, cfg, trek, gid, trekkers, creds, h = started_group(client, make, db)
    r = client.post("/api/v1/webhooks", json={"url": "http://127.0.0.1/hook"},
                    headers={**h, "Idempotency-Key": "hook-key-1"})
    assert r.status_code == 422 and r.json()["errors"][0]["message"] == "Use an https:// URL"
    r = client.post("/api/v1/webhooks", json={"url": "https://10.0.0.5/hook"}, headers={**h, "Idempotency-Key": "hook-key-2"})
    assert r.json()["errors"][0]["message"] == "The URL points to a private network address"
    r = client.post("/api/v1/webhooks", json={"url": "https://x.test", "events": ["registration.sold"]},
                    headers={**h, "Idempotency-Key": "hook-key-3"})
    assert r.json()["errors"][0]["code"] == "unknown_event"
    monkeypatch.setattr(get_settings(), "webhook_allow_private", True)
    w = subscribe(client, h)
    assert w["secret"].startswith("whsec_") and "registration.incident" in w["events"]
    listed = client.get("/api/v1/webhooks", headers=h).json()["items"]
    assert [x["webhook_id"] for x in listed] == [w["webhook_id"]] and "secret" not in listed[0]
    assert client.delete(f"/api/v1/webhooks/{w['webhook_id']}", headers=h).status_code == 204
    assert client.get("/api/v1/webhooks", headers=h).json()["items"] == []
    # Webhook secrets stay in the cloud: never captured for sync to a field station.
    assert db.scalar(select(func.count()).select_from(Outbox).where(Outbox.entity == "platform.webhook_subscription")) == 0


def test_status_webhooks_are_signed_ordered_and_sent_once(client, make, db, cloud):
    site, cfg, trek, gid, trekkers, creds, h = started_group(client, make, db)
    w = subscribe(client, h)
    drain(db)
    rx = Receiver()
    webhooks.deliver_due(db, post=rx)
    events = [json.loads(b)["type"] for _, b, _ in rx.calls]
    assert events[-1] == "registration.checked_in"
    url, body, headers = rx.calls[-1]
    sent = json.loads(body)
    assert sent["booking_ref"] == "BK-1" and sent["checked_in_count"] == 2 and sent["status"] == "checked_in"
    assert set(sent) == {"event_id", "type", "occurred_at", "booking_ref", "status", "checked_in_count",
                         "checked_out_count"}  # nothing else, never personal data
    t, v1 = (x.split("=", 1)[1] for x in headers["X-TT-Signature"].split(","))
    assert v1 == hmac.new(w["secret"].encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()
    # Reading the same outbox rows again queues nothing new.
    webhooks.generate(db)
    db.execute(text("UPDATE sync.node_state SET pull_cursor = 0 WHERE node = 'webhooks'"))
    db.commit()
    webhooks.generate(db)
    webhooks.deliver_due(db, post=rx)
    assert len([c for c in rx.calls if json.loads(c[1])["type"] == "registration.checked_in"]) == 1


def test_webhook_retries_then_gives_up_after_24_hours(client, make, db, cloud):
    site, cfg, trek, gid, trekkers, creds, h = started_group(client, make, db)
    subscribe(client, h, events=["registration.checked_in"])
    drain(db)
    rx = Receiver(codes=[500, 503])
    now = datetime.now(UTC)
    assert webhooks.deliver_due(db, now, post=rx)["retry"] == 1
    d = db.scalars(select(WebhookDelivery).order_by(WebhookDelivery.created_at.desc())).first()
    assert d.status == "queued" and d.last_error == "HTTP 500" and d.next_attempt_at == now + timedelta(minutes=1)
    assert webhooks.deliver_due(db, now, post=rx) == {"sent": 0, "retry": 0, "failed": 0}  # not due yet
    webhooks.deliver_due(db, now + timedelta(minutes=1), post=rx)
    assert d.next_attempt_at == now + timedelta(minutes=3)  # backoff doubles
    rx.codes = [500]
    assert webhooks.deliver_due(db, now + timedelta(hours=25), post=rx)["failed"] == 1
    db.refresh(d)
    assert d.status == "failed" and d.attempts == 3


def test_incident_webhook_carries_group_zone_and_status_only(client, make, db, cloud):
    site, cfg, trek, gid, alert = _critical_alert(client, make, db)
    acct_reg = db.scalars(select(Registration).where(Registration.site_id == site.id)).first()
    from .test_booking_checkin import partner_key  # noqa: F401  (same account as the booking)
    from tt_server.models.platform import ApiKey
    import secrets
    from tt_server.auth.security import token_hash

    prefix = secrets.token_hex(4)
    key = f"tt_{prefix}_{secrets.token_urlsafe(24)}"
    db.add(ApiKey(operator_account_id=acct_reg.operator_account_id, prefix=prefix, key_hash=token_hash(key)))
    db.commit()
    subscribe(client, {"Authorization": f"Bearer {key}"}, events=["registration.incident"])
    client.post(f"/app/v1/sites/{site.id}/alerts/{alert['id']}/escalate")
    drain(db)
    rx = Receiver()
    webhooks.deliver_due(db, post=rx)
    body = json.loads(rx.calls[-1][1])
    assert body["type"] == "registration.incident"
    assert body["incident"] == {"group_code": "G-1", "zone": body["incident"]["zone"], "status": "open",
                                "possible_involvement": False}
    assert body["incident"]["zone"].startswith("Zone")


def test_cancel_after_check_in_sends_reconciliation(client, make, db, cloud):
    site, cfg, trek, gid, trekkers, creds, h = started_group(client, make, db)
    subscribe(client, h, events=["registration.reconciliation", "registration.cancelled"])
    drain(db)
    r = client.post("/api/v1/registrations/BK-1/cancel", headers={**h, "Idempotency-Key": "cancel-123"})
    assert r.json()["status"] == "checked_in" and r.json()["cancellation"] == "pending_reconciliation"
    drain(db)
    rx = Receiver()
    webhooks.deliver_due(db, post=rx)
    assert [json.loads(b)["type"] for _, b, _ in rx.calls] == ["registration.reconciliation"]


def test_billing_and_daily_report_for_the_company(client, make, db, cloud):
    site, cfg, trek, gid, trekkers, creds, h = started_group(client, make, db, n=2, staff=("guide",))
    login_as(client, make, "site_lead", site)
    exit_id = next(p["id"] for p in cfg["routes"][0]["points"] if p["kind"] == "exit")
    client.post(f"/app/v1/sites/{site.id}/checkin/checkout/batch", json={"scans": [
        {"id": str(uuid.uuid4()), "credential_token": c["token"], "point_id": exit_id,
         "scanned_at": datetime.now(UTC).isoformat()} for c in creds]})
    assert client.post(f"/app/v1/sites/{site.id}/treks/{trek['trek_id']}/close").status_code == 200
    day = trek["start_date"]
    b = client.get(f"/api/v1/billing?from={day}&to={day}", headers=h).json()
    assert b["total_trekkers"] == 2 and b["items"][0]["booking_ref"] == "BK-1" and b["next_cursor"] is None
    assert client.get("/api/v1/billing?from=x&to=y", headers=h).status_code == 422
    site_view = client.get(f"/app/v1/sites/{site.id}/billing?from={day}&to={day}").json()
    assert site_view["total_trekkers"] == 2 and site_view["totals"][0]["payer"] == "company"

    rep = client.get(f"/api/v1/reports/daily?site_id={site.id}&date={day}", headers=h).json()
    assert rep["totals"] == {"bookings": 1, "booked_people": 2, "checked_in": 2, "checked_out": 2,
                             "not_checked_out": 0, "incidents": 0}
    other = make.site("Not booked")
    assert client.get(f"/api/v1/reports/daily?site_id={other.id}&date={day}", headers=h).status_code == 403
    subscribe(client, h, events=["report.daily"])
    assert send_daily_reports(db, site.id, datetime.fromisoformat(day).date()) == 1
    assert send_daily_reports(db, site.id, datetime.fromisoformat(day).date()) == 0  # once per day
    rx = Receiver()
    webhooks.deliver_due(db, post=rx)
    assert json.loads(rx.calls[-1][1])["report"]["totals"]["checked_in"] == 2


# ---------------- retention ----------------
POLICY = {"routine_evidence_days": 30, "incident_evidence_days": 365, "raw_video_days": 7, "position_fix_days": 90,
          "min_evidence_days": 7}


def gone(db, e) -> bool:
    return db.scalar(select(func.count()).select_from(Evidence).where(Evidence.id == e.id)) == 0


def _source(db, site):
    from tt_server.aerial.profiles import profile_for
    from tt_server.models.operations import Drone, Patrol, Pilot
    from tt_server.models.platform import User

    u = User(username=f"p{uuid.uuid4().hex[:8]}", kind="staff", display_name="Pilot")
    d = Drone(site_id=site.id, label="Atom", model="Potensic Atom 2", capability_profile=profile_for("Potensic Atom 2"))
    db.add_all([u, d])
    db.flush()
    pl = Pilot(user_id=u.id, rpc_ref="RPC", valid_until=datetime.now(UTC) + timedelta(days=9))
    db.add(pl)
    db.flush()
    pt = Patrol(site_id=site.id, drone_id=d.id, pilot_id=pl.id, mode="manual")
    db.add(pt)
    db.flush()
    vs = VideoSource(patrol_id=pt.id, kind="upload")
    db.add(vs)
    db.flush()
    return vs


def _evidence(db, site, tmp, days_ago, zone_id=None, frame_t=None):
    data = uuid.uuid4().bytes
    path = pathlib.Path(tmp) / f"{uuid.uuid4().hex}.png"
    path.write_bytes(data)
    e = Evidence(site_id=site.id, kind="frame", object_uri=f"file://{path}", sha256=hashlib.sha256(data).hexdigest(),
                 captured_at=datetime.now(UTC) - timedelta(days=days_ago))
    db.add(e)
    db.flush()
    if zone_id:
        vs = _source(db, site)
        db.add(Observation(site_id=site.id, video_source_id=vs.id, frame_t=frame_t or e.captured_at, cls="person",
                           confidence=0.9, bbox_px=[0, 0, 1, 1], zone_id=zone_id, model_id="m", model_version="1",
                           evidence_id=e.id))
    db.commit()
    return e, path


def test_retention_needs_a_policy_and_keeps_held_evidence(client, make, db, tmp_path):
    site, cfg, trek, gid, alert = _critical_alert(client, make, db)
    assert retention.run(db, site.id)["skipped"] == "no retention policy"
    s = db.get(Site, site.id)
    s.retention_policy = POLICY
    db.commit()
    old, old_path = _evidence(db, site, tmp_path, 40)
    fresh, _ = _evidence(db, site, tmp_path, 3)
    held, held_path = _evidence(db, site, tmp_path, 400)
    from tt_server.models.operations import Alert
    a = db.get(Alert, uuid.UUID(alert["id"]))
    a.evidence_ids = [str(held.id)]
    db.commit()
    client.post(f"/app/v1/sites/{site.id}/alerts/{alert['id']}/escalate")
    db.add(PositionFix(site_id=site.id, group_id=gid, source="tracker_app", accuracy_m=5,
                       fixed_at=datetime.now(UTC) - timedelta(days=100),
                       geom=func.ST_SetSRID(func.ST_MakePoint(75.7, 13.2), 4326)))
    db.commit()
    counts = retention.run(db, site.id)
    assert counts == {"evidence": 1, "position_fixes": 1, "raw_video_files": 0, "recording_pieces": 0}
    assert gone(db, old) and not old_path.exists()
    assert not gone(db, fresh) and not gone(db, held) and held_path.exists()  # open incident holds it
    # Deletions are local: nothing about them goes into the outbox.
    assert db.scalar(select(func.count()).select_from(Outbox).where(Outbox.record_id == old.id,
                                                                    Outbox.op == "delete")) == 0
    from tt_server.models.operations import AuditEvent
    ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "retention.run")
                    .order_by(AuditEvent.seq.desc())).first()
    assert ev.site_id == site.id and ev.entity is None  # counts only


def test_retention_uses_the_minors_minimum(client, make, db, tmp_path):  # T-MIN-2
    from tt_server.models.people import Trek
    from tt_server.models.site_config import RouteZone

    from .test_booking_checkin import book, partner_key, setup

    site, cfg, trek = setup(client, make, db)
    acct, h = partner_key(make, db, site)
    r = book(client, site, cfg, h, ref="KIDS-1", count=4, minors_present=True, guardian_consent_confirmed=True)
    assert r.status_code == 201, r.text
    t = db.get(Trek, uuid.UUID(trek["trek_id"]))
    day = datetime.now(UTC) - timedelta(days=10)
    t.start_date = t.end_date = day.date()
    s = db.get(Site, site.id)
    s.retention_policy = POLICY
    db.commit()
    zone_id = db.scalar(select(RouteZone.zone_id).where(RouteZone.route_id == t.route_id))
    kids, _ = _evidence(db, site, tmp_path, 10, zone_id=zone_id, frame_t=day)
    elsewhere, _ = _evidence(db, site, tmp_path, 10)  # same age, no group with minors: routine 30 days
    assert retention.run(db, site.id)["evidence"] == 1
    assert gone(db, kids) and not gone(db, elsewhere)


def test_field_station_prunes_only_what_the_cloud_has(client, make, db, tmp_path, monkeypatch):
    site = make.site("Prune site")
    site.retention_policy = POLICY
    db.commit()
    monkeypatch.setattr(get_settings(), "cloud_url", "https://cloud.example.test")
    e, _ = _evidence(db, site, tmp_path, 40)
    assert retention.run(db, site.id)["evidence"] == 0  # not uploaded yet
    e.uploaded_at = datetime.now(UTC)
    db.commit()
    assert retention.run(db, site.id)["evidence"] == 0  # its outbox rows aren't acknowledged yet
    db.execute(text("UPDATE sync.outbox SET pushed_at = now() WHERE record_id = :i"), {"i": e.id})
    db.commit()
    assert retention.run(db, site.id)["evidence"] == 1
