"""Bookings and check-in (R1 step 5)."""
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from tt_server.auth.security import token_hash
from tt_server.models.platform import ApiKey, OperatorSite

from .conftest import build_published_site, login_as

DATE = "2026-12-14"


def partner_key(make, db, site, name="Trek Co"):
    acct = make.account(name)
    db.add(OperatorSite(operator_account_id=acct.id, site_id=site.id))
    prefix = secrets.token_hex(4)
    key = f"tt_{prefix}_{secrets.token_urlsafe(24)}"
    db.add(ApiKey(operator_account_id=acct.id, prefix=prefix, key_hash=token_hash(key)))
    db.commit()
    return acct, {"Authorization": f"Bearer {key}"}


def setup(client, make, db):
    site = make.site()
    login_as(client, make, "site_lead", site)
    cfg = build_published_site(client, site.id)
    route = cfg["routes"][0]
    trek = client.post(f"/app/v1/sites/{site.id}/treks", json={"route_id": route["stable_id"], "start_date": DATE,
                                                              "start_time": "07:30", "expected_duration_min": 240})
    assert trek.status_code == 201, trek.text
    return site, cfg, trek.json()


def book(client, site, cfg, headers, ref="BK-1", count=6, key=None, **extra):
    body = {"booking_ref": ref, "site_id": str(site.id), "route_id": str(cfg["routes"][0]["stable_id"]),
            "trek_date": DATE, "start_time": "07:30", "participant_count": count, "minors_present": False, **extra}
    return client.post("/api/v1/registrations", json=body,
                       headers={**headers, "Idempotency-Key": key or f"key-{uuid.uuid4()}"})


def test_booking_create_retry_and_update(client, make, db):
    site, cfg, _ = setup(client, make, db)
    _, h = partner_key(make, db, site)
    r = book(client, site, cfg, h, key="same-key-123")
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "booked" and r.json()["route_id"] == str(cfg["routes"][0]["stable_id"])
    again = book(client, site, cfg, h, key="same-key-123")
    assert again.status_code == 201 and again.json()["registration_id"] == r.json()["registration_id"]
    clash = book(client, site, cfg, h, count=7, key="same-key-123")
    assert clash.status_code == 409 and clash.json()["code"] == "idempotency_mismatch"
    upd = book(client, site, cfg, h, count=7)
    assert upd.status_code == 200 and upd.json()["participant_count"] == 7


def test_booking_rejects_personal_data_and_unknown_fields(client, make, db):
    site, cfg, _ = setup(client, make, db)
    _, h = partner_key(make, db, site)
    r = book(client, site, cfg, h, groups=[{"label": "Ravi Kumar", "size": 6}])
    assert r.status_code == 422
    assert r.json()["errors"] == [{"field": "groups[0].label", "code": "pii_detected",
                                   "message": "Looks like a person's name"}]
    r = book(client, site, cfg, h, customer_phone="9876543210")
    assert r.status_code == 422 and r.json()["errors"][0]["code"] == "unknown_field"
    r = book(client, site, cfg, h, ref="9876543210")
    assert r.status_code == 422 and r.json()["errors"][0]["code"] == "pii_detected"


def test_booking_rules(client, make, db):
    site, cfg, _ = setup(client, make, db)
    _, h = partner_key(make, db, site)
    assert book(client, site, cfg, h, minors_present=True).json()["errors"][0]["code"] == "consent_required"
    assert book(client, site, cfg, h, minors_present=True, guardian_consent_confirmed=True).status_code == 201
    r = book(client, site, cfg, h, ref="BK-2", groups=[{"size": 2}, {"size": 3}])
    assert r.json()["errors"][0]["code"] == "sum_mismatch"
    r = client.post("/api/v1/registrations", json={"booking_ref": "BK-3", "site_id": str(site.id),
                    "route_id": str(cfg["routes"][0]["stable_id"]), "trek_date": "2026-12-15", "start_time": "07:30",
                    "participant_count": 4, "minors_present": False}, headers={**h, "Idempotency-Key": "k-unknown-trek"})
    assert r.status_code == 422 and r.json()["code"] == "unknown_trek"
    other = make.site("Not yours")
    r = client.post("/api/v1/registrations", json={"booking_ref": "BK-4", "site_id": str(other.id),
                    "route_id": str(uuid.uuid4()), "trek_date": DATE, "start_time": "07:30",
                    "participant_count": 4, "minors_present": False}, headers={**h, "Idempotency-Key": "k-not-yours"})
    assert r.status_code == 403
    assert client.post("/api/v1/registrations", json={}, headers={"Authorization": "Bearer nope",
                                                                   "Idempotency-Key": "k-bad-key"}).status_code == 401


def _checkin(client, site, cfg, reg_id, n_trekkers, staff=(), override=None, group_id=None):
    gid = group_id or str(uuid.uuid4())
    trekkers = [{"id": str(uuid.uuid4()), "group_id": gid} for _ in range(n_trekkers)]
    trekkers += [{"id": str(uuid.uuid4()), "group_id": gid, "role": r} for r in staff]
    creds = [{"id": str(uuid.uuid4()), "trekker_id": t["id"], "kind": "qr", "token": secrets.token_urlsafe(16)}
             for t in trekkers]
    entry = next(p["id"] for p in cfg["routes"][0]["points"] if p["kind"] == "entry")
    scans = [{"id": str(uuid.uuid4()), "trekker_id": t["id"], "point_id": entry,
              "scanned_at": datetime.now(UTC).isoformat()} for t in trekkers]
    body = {"groups": [{"id": gid, "registration_id": reg_id, "size": n_trekkers}], "trekkers": trekkers,
            "credentials": creds, "scans": scans}
    if override:
        body["override_token"] = override
    r = client.post(f"/app/v1/sites/{site.id}/checkin/batch", json=body)
    return r, gid, trekkers, creds


def test_two_companies_share_a_trek_with_unique_group_codes(client, make, db):  # S1, T-SITE-11
    site, cfg, _ = setup(client, make, db)
    _, h1 = partner_key(make, db, site, "Company A")
    _, h2 = partner_key(make, db, site, "Company B")
    a = book(client, site, cfg, h1, ref="A-1", count=3).json()
    b = book(client, site, cfg, h2, ref="B-1", count=2).json()
    assert a["trek_id"] == b["trek_id"]
    login_as(client, make, "guide", site)
    ra, ga, *_ = _checkin(client, site, cfg, a["registration_id"], 3, staff=("guide", "porter"))
    rb, gb, *_ = _checkin(client, site, cfg, b["registration_id"], 2)
    assert ra.json()["rejected"] == [] and rb.json()["rejected"] == []
    assert {ra.json()["assigned_group_codes"][ga], rb.json()["assigned_group_codes"][gb]} == {"G-1", "G-2"}
    status_a = client.get("/api/v1/registrations/A-1", headers=h1).json()
    assert status_a["status"] == "checked_in" and status_a["checked_in_count"] == 3  # staff not counted


def test_extra_people_need_supervisor_override(client, make, db):  # D28
    site, cfg, _ = setup(client, make, db)
    _, h = partner_key(make, db, site)
    reg = book(client, site, cfg, h, count=2).json()
    lead, _ = make.user(pin="246810")
    make.grant(lead, "site_lead", "site", site)
    login_as(client, make, "guide", site)
    r, *_ = _checkin(client, site, cfg, reg["registration_id"], 3)
    assert [x["code"] for x in r.json()["rejected"]].count("override_required") == 1
    bad = client.post(f"/app/v1/sites/{site.id}/session/supervisor-check", json={"username": lead.username, "pin": "000000"})
    assert bad.status_code == 403
    tok = client.post(f"/app/v1/sites/{site.id}/session/supervisor-check",
                      json={"username": lead.username, "pin": "246810"}).json()["override_token"]
    r2, *_ = _checkin(client, site, cfg, reg["registration_id"], 3, override=tok)
    assert not [x for x in r2.json()["rejected"] if x["code"] == "override_required"]


def test_company_guide_only_handles_own_groups(client, make, db):  # T-ROLE-6
    site, cfg, _ = setup(client, make, db)
    acct_a, h1 = partner_key(make, db, site, "Company A")
    _, h2 = partner_key(make, db, site, "Company B")
    a = book(client, site, cfg, h1, ref="A-1", count=2).json()
    b = book(client, site, cfg, h2, ref="B-1", count=2).json()
    login_as(client, make, "company_guide", site, scope="company_site", account=acct_a)
    ok, *_ = _checkin(client, site, cfg, a["registration_id"], 2)
    assert ok.json()["rejected"] == []
    no, *_ = _checkin(client, site, cfg, b["registration_id"], 2)
    assert {x["code"] for x in no.json()["rejected"]} == {"not_your_group", "unknown_group", "unknown_trekker"}


def test_trail_scans_dedup_checkout_and_revocation(client, make, db):
    site, cfg, _ = setup(client, make, db)
    _, h = partner_key(make, db, site)
    reg = book(client, site, cfg, h, count=1).json()
    login_as(client, make, "guide", site)
    _, _, trekkers, creds = _checkin(client, site, cfg, reg["registration_id"], 1)
    cp = cfg["routes"][0]["checkpoints"][0]["id"]
    t0 = datetime.now(UTC)
    scan = lambda when: {"id": str(uuid.uuid4()), "credential_token": creds[0]["token"],  # noqa: E731
                         "checkpoint_id": cp, "scanned_at": when.isoformat()}
    r = client.post(f"/app/v1/sites/{site.id}/checkpoint/batch", json={"scans": [scan(t0), scan(t0 + timedelta(seconds=20))]})
    assert len(r.json()["accepted"]) == 1 and len(r.json()["merged"]) == 1
    assert client.get("/api/v1/registrations/BK-1", headers=h).json()["status"] == "on_trail"
    exit_id = next(p["id"] for p in cfg["routes"][0]["points"] if p["kind"] == "exit")
    out = client.post(f"/app/v1/sites/{site.id}/checkin/checkout/batch", json={"scans": [
        {"id": str(uuid.uuid4()), "credential_token": creds[0]["token"], "point_id": exit_id,
         "scanned_at": datetime.now(UTC).isoformat()}]})
    assert out.json()["rejected"] == []
    assert client.get("/api/v1/registrations/BK-1", headers=h).json()["status"] == "checked_out"
    again = client.post(f"/app/v1/sites/{site.id}/checkpoint/batch", json={"scans": [scan(t0 + timedelta(hours=1))]})
    assert again.json()["rejected"][0]["code"] == "credential_expired"  # E-ID-9


def test_checkin_is_safe_to_retry(client, make, db):
    site, cfg, _ = setup(client, make, db)
    _, h = partner_key(make, db, site)
    reg = book(client, site, cfg, h, count=2).json()
    login_as(client, make, "guide", site)
    gid = str(uuid.uuid4())
    first, *_ = _checkin(client, site, cfg, reg["registration_id"], 2, group_id=gid)
    body_ids = first.json()["accepted"]
    second = client.post(f"/app/v1/sites/{site.id}/checkin/batch",
                         json={"groups": [{"id": gid, "registration_id": reg["registration_id"], "size": 2}]})
    assert second.json()["assigned_group_codes"][gid] == first.json()["assigned_group_codes"][gid]
    assert body_ids


def test_onsite_and_provisional_registration(client, make, db):  # D38, D48
    site, cfg, trek = setup(client, make, db)
    login_as(client, make, "guide", site)
    rid, pid = str(uuid.uuid4()), str(uuid.uuid4())
    r = client.post(f"/app/v1/sites/{site.id}/checkin/batch", json={
        "onsite_registrations": [{"id": rid, "trek_id": trek["trek_id"], "participant_count": 3, "minors_present": False}],
        "provisional_registrations": [{"id": pid, "trek_id": trek["trek_id"], "participant_count": 2,
                                       "minors_present": True}]})
    assert rid in r.json()["accepted"]
    assert r.json()["rejected"] == [{"id": pid, "code": "consent_required"}]


def test_cancel_after_checkin_needs_reconciliation(client, make, db):  # E-BK-3
    site, cfg, _ = setup(client, make, db)
    _, h = partner_key(make, db, site)
    book(client, site, cfg, h, ref="C-1", count=1)
    r = client.post("/api/v1/registrations/C-1/cancel", headers={**h, "Idempotency-Key": "cancel-c1-1"})
    assert r.json()["status"] == "cancelled"
    reg = book(client, site, cfg, h, ref="C-2", count=1).json()
    login_as(client, make, "guide", site)
    _checkin(client, site, cfg, reg["registration_id"], 1)
    r = client.post("/api/v1/registrations/C-2/cancel", headers={**h, "Idempotency-Key": "cancel-c2-1"})
    assert r.json()["status"] == "checked_in" and r.json()["cancellation"] == "pending_reconciliation"


def test_tracker_app_shares_group_gps_until_checkout(client, make, db):
    site, cfg, _ = setup(client, make, db)
    _, h = partner_key(make, db, site)
    reg = book(client, site, cfg, h, count=1).json()
    login_as(client, make, "guide", site)
    _, _, _, creds = _checkin(client, site, cfg, reg["registration_id"], 1)
    s = client.post("/app/v1/tracker/sessions", json={"credential_token": creds[0]["token"]})
    assert s.status_code == 201
    th = {"Authorization": f"Bearer {s.json()['session_token']}"}
    fix = {"id": str(uuid.uuid4()), "t": datetime.now(UTC).isoformat(), "lon": 75.71, "lat": 13.2, "accuracy_m": 8}
    assert client.post("/app/v1/tracker/fixes", json={"fixes": [fix, fix]}, headers=th).json()["accepted"] == 1
    exit_id = next(p["id"] for p in cfg["routes"][0]["points"] if p["kind"] == "exit")
    client.post(f"/app/v1/sites/{site.id}/checkin/checkout/batch", json={"scans": [
        {"id": str(uuid.uuid4()), "credential_token": creds[0]["token"], "point_id": exit_id,
         "scanned_at": datetime.now(UTC).isoformat()}]})
    assert client.post("/app/v1/tracker/fixes", json={"fixes": []}, headers=th).status_code == 401


def test_lost_wristband_is_replaced_and_the_old_one_stops(client, make, db):  # E-ID-3
    site, cfg, _ = setup(client, make, db)
    _, h = partner_key(make, db, site)
    reg = book(client, site, cfg, h, count=1).json()
    login_as(client, make, "guide", site)
    _, _, trekkers, creds = _checkin(client, site, cfg, reg["registration_id"], 1)
    from tt_server.models.people import Trekker
    code = db.get(Trekker, uuid.UUID(trekkers[0]["id"])).short_code
    new = secrets.token_urlsafe(16)
    body = {"id": str(uuid.uuid4()), "short_code": code, "token": new}
    r = client.post(f"/app/v1/sites/{site.id}/credentials/replace", json=body)
    assert r.status_code == 200 and r.json()["revoked"] == 1
    assert client.post(f"/app/v1/sites/{site.id}/credentials/replace", json=body).status_code == 200  # retry
    cp = cfg["routes"][0]["checkpoints"][0]["id"]
    scan = lambda tok: {"scans": [{"id": str(uuid.uuid4()), "credential_token": tok, "checkpoint_id": cp,  # noqa: E731
                                   "scanned_at": datetime.now(UTC).isoformat()}]}
    assert client.post(f"/app/v1/sites/{site.id}/checkpoint/batch", json=scan(creds[0]["token"])
                       ).json()["rejected"][0]["code"] == "credential_expired"
    assert len(client.post(f"/app/v1/sites/{site.id}/checkpoint/batch", json=scan(new)).json()["accepted"]) == 1
    assert client.post(f"/app/v1/sites/{site.id}/credentials/replace",
                       json={**body, "id": str(uuid.uuid4()), "short_code": "T-999"}).status_code == 404
