"""Control-room operations (R1 step 8): attention paging, SMS delivery, no-fly, zone status, shift handover,
clock check, readiness and paper pack."""
import hashlib
import json
import pathlib
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from tt_server.config import get_settings
from tt_server.models.operations import AttentionPage, Notification, ZoneCheck
from tt_server.models.platform import DutyRoster
from tt_server.perception.sun import civil_twilight, is_night
from tt_server.perception.zones import expected_presence, zone_statuses
from tt_server.rules.engine import evaluate
from tt_server.safety.attention import page_unacknowledged, state
from tt_server.safety.delivery import deliver_queued
from tt_server.worker import run_once

from .conftest import login_as
from .test_booking_checkin import _checkin, book, partner_key, setup
from .test_rules import add_fix, at, started_group

SRC = pathlib.Path(__file__).resolve().parents[1] / "src" / "tt_server"
DAY = at(0) + timedelta(hours=2)  # 09:30 IST, daylight


def _roster(db, make, site, duty, phone="+910000000009"):
    u, _ = make.user()
    r = DutyRoster(site_id=site.id, user_id=u.id, duty=duty, phone=phone, starts_at=at(-600))
    db.add(r)
    db.commit()
    return u, r


def test_attention_module_cannot_create_incidents_or_notifications():  # T-EDGE-5 / T-ALT-5
    text = (SRC / "safety" / "attention.py").read_text()
    assert "Incident" not in text and "Notification" not in text and "open_incident" not in text
    assert "Notification(" not in (SRC / "safety" / "delivery.py").read_text()


def test_unacknowledged_alert_sounds_then_banners_then_pages_backup_once(client, make, db):
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    backup, _ = _roster(db, make, site, "backup")
    other, _ = _roster(db, make, site, "ground_team")
    evaluate(db, site.id, at(60))  # late at checkpoint 1
    assert [s["stage"] for s in state(db, site.id, at(60))] == ["sound"]
    assert [s["stage"] for s in state(db, site.id, at(61.5))] == ["banner"]
    assert page_unacknowledged(db, site.id, at(62)) == []  # not yet 3 min
    pages = page_unacknowledged(db, site.id, at(63.5))
    db.commit()
    assert {p.staff_user_id for p in pages} == {backup.id} and {p.channel for p in pages} == {"lan_push", "sms"}
    assert page_unacknowledged(db, site.id, at(70)) == []  # once per alert per person
    assert [s["stage"] for s in state(db, site.id, at(70))] == ["paged"]
    login_as(client, make, "operator", site)
    alert_id = client.get(f"/app/v1/sites/{site.id}/alerts").json()[0]["id"]
    client.post(f"/app/v1/sites/{site.id}/alerts/{alert_id}/ack")
    db.expire_all()
    assert all(p.acked_at for p in db.scalars(select(AttentionPage)).all())


def test_queued_sms_retries_with_backoff_then_sends(client, make, db, monkeypatch):
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    _, roster = _roster(db, make, site, "ground_team")
    evaluate(db, site.id, at(60))
    login_as(client, make, "operator", site)
    a = client.get(f"/app/v1/sites/{site.id}/alerts").json()[0]
    inc = client.post(f"/app/v1/sites/{site.id}/alerts/{a['id']}/escalate").json()
    assert client.post(f"/app/v1/sites/{site.id}/incidents/{inc['id']}/notifications/sms",
                       json={"roster_ids": [str(roster.id)]}).status_code == 202
    monkeypatch.setattr(get_settings(), "sms_provider", "failing")
    now = datetime.now(UTC)
    assert deliver_queued(db, site.id, now) == {"sent": 0, "retrying": 1}
    n = db.scalars(select(Notification).where(Notification.channel == "sms", Notification.incident_id == uuid.UUID(inc["id"]))).one()
    assert n.attempts == 1 and n.next_attempt_at == now + timedelta(minutes=1) and n.last_error == "No signal"
    assert deliver_queued(db, site.id, now + timedelta(seconds=30)) == {"sent": 0, "retrying": 0}  # waiting
    monkeypatch.setattr(get_settings(), "sms_provider", "log")
    assert deliver_queued(db, site.id, now + timedelta(minutes=2)) == {"sent": 1, "retrying": 0}
    db.commit()
    assert db.scalars(select(Notification).where(Notification.channel == "sms", Notification.incident_id == uuid.UUID(inc["id"]))).one().status == "sent"


def test_worker_pass_runs_rules_paging_and_delivery(client, make, db):
    site, *_ = started_group(client, make, db)
    out = run_once(db, at(60), [site.id])
    assert out[str(site.id)]["alerts"] == 1


def test_expected_presence_follows_plan_scan_and_gps(client, make, db):
    site, cfg, trek, gid, trekkers, creds, _ = started_group(client, make, db)
    zones = {z["label"]: z for z in zone_statuses(db, site.id, DAY)}
    labels = sorted(zones)
    early = expected_presence(db, site.id, at(5))
    assert sum(v["expected"] for v in early.values()) == 2
    assert next(iter(early.values()))["groups"][0]["basis"] == "plan"
    first_zone = next(iter(early))
    add_fix(db, site, gid, 100, 75.729, 13.200)  # GPS near the end of the trail
    late = expected_presence(db, site.id, at(101))
    (zid, info), = late.items()
    assert info["groups"][0]["basis"] == "gps" and zid != first_zone and len(labels) >= 3


def test_zone_status_unknown_clear_stale_mismatch_and_no_fly(client, make, db):
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    pres = expected_presence(db, site.id, at(5))
    zid = next(iter(pres))
    st = {z["zone_id"]: z for z in zone_statuses(db, site.id, at(5) + timedelta(hours=2))}
    assert st[zid]["status"] == "unknown"
    now = at(5)
    db.add(ZoneCheck(site_id=site.id, zone_id=zid, checked_at=now, people_count=2, coverage_fraction=0.9))
    db.commit()
    assert {z["zone_id"]: z for z in zone_statuses(db, site.id, now)}[zid]["status"] == "clear"
    db.add(ZoneCheck(site_id=site.id, zone_id=zid, checked_at=now + timedelta(seconds=30), people_count=1,
                     coverage_fraction=0.9))
    db.commit()
    z = {z["zone_id"]: z for z in zone_statuses(db, site.id, now + timedelta(minutes=1))}[zid]
    assert (z["status"], z["reason"]) == ("warning", "count_mismatch")  # T-EDGE-9: not an alert
    assert {z["zone_id"]: z for z in zone_statuses(db, site.id, now + timedelta(minutes=20))}[zid]["status"] == "stale"
    login_as(client, make, "operator", site)
    assert client.post(f"/app/v1/sites/{site.id}/no-fly", json={"reason": "weather", "note": "Gusts"}).status_code == 201
    z = {z["zone_id"]: z for z in zone_statuses(db, site.id)}[zid]
    assert (z["status"], z["reason"]) == ("aerial_unavailable", "weather")
    assert client.get(f"/app/v1/sites/{site.id}/no-fly").json()["active"]["reason"] == "weather"
    assert client.post(f"/app/v1/sites/{site.id}/no-fly/end").json() == {"active": None}


def test_night_rule_uses_civil_twilight():  # T-MD-9
    dawn, dusk = civil_twilight(datetime(2026, 12, 3).date(), 13.2, 75.7)
    assert dawn.strftime("%H:%M") == "00:42" and dusk.strftime("%H:%M") == "12:52"  # 06:12 and 18:22 IST
    assert is_night(datetime(2026, 12, 3, 14, 0, tzinfo=UTC), 13.2, 75.7)
    assert not is_night(datetime(2026, 12, 3, 6, 0, tzinfo=UTC), 13.2, 75.7)


def test_shift_handover_must_be_reviewed_as_is(client, make, db):
    site, *_ = started_group(client, make, db)
    login_as(client, make, "operator", site)
    h = client.get(f"/app/v1/sites/{site.id}/shift").json()
    assert h["current"] is None and "open_alerts" in h["handover"]
    evaluate(db, site.id, datetime.now(UTC) + timedelta(days=30))  # something changes: a late alert
    r = client.post(f"/app/v1/sites/{site.id}/shift/take", json={"summary_hash": h["handover"]["hash"]})
    assert r.status_code == 409 and r.json()["code"] == "handover_changed"
    h2 = client.get(f"/app/v1/sites/{site.id}/shift").json()["handover"]
    assert len(h2["open_alerts"]) == 1
    assert client.post(f"/app/v1/sites/{site.id}/shift/take", json={"summary_hash": h2["hash"]}).status_code == 201
    assert client.get(f"/app/v1/sites/{site.id}/shift").json()["current"]["since"]


def test_trek_cannot_start_on_an_unchecked_clock(client, make, db, monkeypatch):  # T-EDGE-8
    monkeypatch.setattr(get_settings(), "require_clock_check", True)
    site, cfg, trek = setup(client, make, db)
    _, h = partner_key(make, db, site)
    reg = book(client, site, cfg, h, count=4).json()
    login_as(client, make, "guide", site)
    r, *_ = _checkin(client, site, cfg, reg["registration_id"], 2)
    assert {x["code"] for x in r.json()["rejected"]} == {"clock_unchecked"}
    login_as(client, make, "operator", site)
    far = datetime.now(UTC) - timedelta(minutes=5)
    bad = client.post(f"/app/v1/sites/{site.id}/clock/check", json={"source": "gps", "reference_time": far.isoformat()})
    assert bad.status_code == 409 and "ahead" in bad.json()["title"]
    ok = client.post(f"/app/v1/sites/{site.id}/clock/check",
                     json={"source": "gps", "reference_time": datetime.now(UTC).isoformat()})
    assert ok.status_code == 200 and abs(ok.json()["offset_s"]) < 5
    login_as(client, make, "guide", site)
    r, *_ = _checkin(client, site, cfg, reg["registration_id"], 2, group_id=str(uuid.uuid4()))
    assert r.json()["rejected"] == []


def test_readiness_and_paper_pack(client, make, db):
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    login_as(client, make, "operator", site)
    r = client.get(f"/app/v1/sites/{site.id}/treks/{trek['trek_id']}/readiness").json()
    items = {i["key"]: i for i in r["items"]}
    assert items["map"]["state"] == "ok" and items["bookings"]["state"] == "ok"
    assert items["roster"]["state"] == "fail" and r["overall"] == "fail"
    assert items["model"]["state"] == "warn" and "model install dfine-s" in items["model"]["detail"]
    _roster(db, make, site, "backup")
    _roster(db, make, site, "ground_team")
    assert {i["key"]: i for i in client.get(f"/app/v1/sites/{site.id}/treks/{trek['trek_id']}/readiness").json()["items"]
            }["roster"]["state"] == "ok"
    pack = client.get(f"/app/v1/sites/{site.id}/treks/{trek['trek_id']}/paper-pack")
    assert pack.status_code == 200 and pack.headers["content-type"].startswith("text/html")
    body = pack.text
    assert "Checkpoint 1" in body and "BK-1" in body and "Group G-1" in body and "Radio log" in body
    assert body.count("<svg") >= 25  # one QR per booking plus 24 spare wristband codes
    assert "Cliff edge" in body


def test_readiness_checks_the_person_model_file(client, make, db, tmp_path, monkeypatch):
    """E-AI-5: a missing or changed model file marks the trek not ready, with the command that fixes it."""
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    login_as(client, make, "operator", site)
    blob = b"stand-in model file"
    model_file = tmp_path / "dfine-s-f69c4ca9.onnx"
    model_file.write_bytes(blob)
    reg = tmp_path / "registry.json"
    reg.write_text(json.dumps({"models": [{
        "id": "dfine-s", "version": "f69c4ca9", "file": model_file.name, "input_size": 640,
        "classes": ["person"], "licence": "Apache-2.0", "sha256": hashlib.sha256(blob).hexdigest(), "format": "detr"}]}))
    s = get_settings()
    monkeypatch.setattr(s, "detector", "dfine-s")
    monkeypatch.setattr(s, "model_registry", str(reg))
    monkeypatch.setattr(s, "model_dir", "")

    def model():
        r = client.get(f"/app/v1/sites/{site.id}/treks/{trek['trek_id']}/readiness").json()
        return {i["key"]: i for i in r["items"]}["model"]

    m = model()
    assert m["state"] == "ok" and m["detail"] == "dfine-s, version f69c4ca9"
    model_file.write_bytes(b"changed")
    m = model()
    assert m["state"] == "fail" and "checksum" in m["detail"] and "model install dfine-s" in m["detail"]
    model_file.unlink()
    m = model()
    assert m["state"] == "fail" and "missing" in m["detail"]
    monkeypatch.setattr(s, "model_registry", str(tmp_path / "nothing.json"))
    m = model()
    assert m["state"] == "fail" and "registry" in m["detail"]
