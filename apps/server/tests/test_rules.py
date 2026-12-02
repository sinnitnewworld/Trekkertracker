"""Expected presence and GPS/scan rules on a scripted day trek (R1 step 6).

Trek: 14 Dec 2026, 07:30 IST (02:00 UTC). Checkpoint 1 due at +40 min, tolerance 15 → late after 08:25 IST.
"""
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from tt_server.models.operations import Alert, BillingCount
from tt_server.models.people import PositionFix
from tt_server.rules.engine import evaluate

from .conftest import login_as
from .test_booking_checkin import _checkin, book, partner_key, setup

IST_0730 = datetime(2026, 12, 14, 2, 0, tzinfo=UTC)


def at(minutes: float) -> datetime:
    return IST_0730 + timedelta(minutes=minutes)


def started_group(client, make, db, n=2, staff=()):
    site, cfg, trek = setup(client, make, db)
    acct, h = partner_key(make, db, site)
    reg = book(client, site, cfg, h, count=n).json()
    login_as(client, make, "guide", site)
    r, gid, trekkers, creds = _checkin(client, site, cfg, reg["registration_id"], n, staff=staff)
    assert r.json()["rejected"] == []
    return site, cfg, trek, uuid.UUID(gid), trekkers, creds, h


def add_fix(db, site, gid, minutes, lon, lat, acc=8.0):
    db.add(PositionFix(site_id=site.id, group_id=gid, source="tracker_app", accuracy_m=acc, fixed_at=at(minutes),
                       geom=func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)))
    db.commit()


def alerts(db, site):
    return {a.rule: a for a in db.scalars(select(Alert).where(Alert.site_id == site.id)).all()}


def test_overdue_at_checkpoint_rises_and_deduplicates(client, make, db):
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    assert evaluate(db, site.id, at(50)) == []  # 08:20, not due yet
    r = evaluate(db, site.id, at(60))  # 08:30, 5 min late
    assert [x["rule"] for x in r] == ["A6"] and r[0]["severity"] == "warning" and r[0]["created"]
    assert "5 min late at Checkpoint 1" in r[0]["title"]
    r2 = evaluate(db, site.id, at(90))  # 09:00, 35 min late: same alert, now critical
    assert r2[0]["alert_id"] == r[0]["alert_id"] and r2[0]["severity"] == "critical" and not r2[0]["created"]
    assert db.scalar(select(func.count()).select_from(Alert).where(Alert.site_id == site.id)) == 1


def test_late_alert_carries_last_known_position(client, make, db):
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    evaluate(db, site.id, at(60))
    login_as(client, make, "operator", site)
    loc = client.get(f"/app/v1/sites/{site.id}/alerts").json()[0]["location"]
    assert loc["landmark"]["label"] == "Entry" and loc["landmark"]["distance_m"] == 0  # last scan: the entry point
    add_fix(db, site, gid, 62, 75.705, 13.2001)  # GPS before Checkpoint 1
    evaluate(db, site.id, at(63))
    loc = client.get(f"/app/v1/sites/{site.id}/alerts").json()[0]["location"]
    assert loc["coords"] == "13.20010, 75.70500"


def test_partial_scan_names_how_many_are_missing(client, make, db):
    site, cfg, trek, gid, trekkers, creds, _ = started_group(client, make, db, n=2)
    cp = cfg["routes"][0]["checkpoints"][0]["id"]
    client.post(f"/app/v1/sites/{site.id}/checkpoint/batch", json={"scans": [
        {"id": str(uuid.uuid4()), "credential_token": creds[0]["token"], "checkpoint_id": cp,
         "scanned_at": at(45).isoformat()}]})
    r = evaluate(db, site.id, at(60))
    assert r[0]["title"].startswith("1 of 2 in G-1 not scanned at Checkpoint 1")


def test_recent_gps_beyond_checkpoint_counts_as_reached(client, make, db):
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    add_fix(db, site, gid, 55, 75.7125, 13.2004)  # on the trail, past checkpoint 1 (75.710)
    assert [x for x in evaluate(db, site.id, at(60)) if x["rule"] == "A6"] == []


def test_off_route_and_allowed_viewpoint(client, make, db):
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    add_fix(db, site, gid, 20, 75.705, 13.2040)  # ~440 m north of the trail
    r = evaluate(db, site.id, at(21))
    assert [x["rule"] for x in r] == ["A2"] and "off the trail" in r[0]["title"]
    site2, cfg2, trek2, gid2, *_ = started_group(client, make, db)
    add_fix(db, site2, gid2, 20, 75.724, 13.2015)  # inside the viewpoint (allowed area)
    assert evaluate(db, site2.id, at(21)) == []


def test_off_route_and_not_moving_is_critical(client, make, db):
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    for m in range(0, 12, 2):
        add_fix(db, site, gid, 10 + m, 75.705, 13.2040)
    r = evaluate(db, site.id, at(22))
    assert [x["rule"] for x in r] == ["A2+A3"] and r[0]["severity"] == "critical"


def test_stationary_in_viewpoint_only_after_its_time_limit(client, make, db):  # D30: 20 min limit
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    for m in range(0, 16, 3):
        add_fix(db, site, gid, 10 + m, 75.724, 13.2015)
    assert evaluate(db, site.id, at(26)) == []  # 15 min at the viewpoint: fine
    for m in range(18, 31, 3):
        add_fix(db, site, gid, 10 + m, 75.724, 13.2015)
    r = evaluate(db, site.id, at(40))
    assert [x["rule"] for x in r] == ["A3"] and "Viewpoint" in r[0]["title"]


def test_restricted_area(client, make, db):
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    add_fix(db, site, gid, 20, 75.716, 13.203)  # inside the cliff edge square
    r = evaluate(db, site.id, at(21))
    assert "A7" in {x["rule"] for x in r}
    assert alerts(db, site)["A7"].severity == "critical"


def test_turn_back_without_escort_needs_approval_and_health_alert(client, make, db):  # D51, D52
    site, cfg, trek, gid, trekkers, *_ = started_group(client, make, db, n=3)
    r = client.post(f"/app/v1/sites/{site.id}/groups/{gid}/turn-back", json={
        "id": str(uuid.uuid4()), "trekker_ids": [trekkers[0]["id"], trekkers[1]["id"]], "reason": "unwell"})
    assert r.status_code == 202 and r.json()["approval"] == "pending" and r.json()["new_group_code"] == "G-1-R"
    a = alerts(db, site)
    assert {"turn_back_no_escort", "turn_back_health"} <= set(a)
    assert client.post(f"/app/v1/sites/{site.id}/turn-backs/{r.json()['turn_back_id']}/approve").status_code == 403
    login_as(client, make, "operator", site)
    listed = {x["rule"]: x for x in client.get(f"/app/v1/sites/{site.id}/alerts").json()}
    assert listed["turn_back_no_escort"]["turn_back_id"] == r.json()["turn_back_id"]
    assert client.post(f"/app/v1/sites/{site.id}/turn-backs/{r.json()['turn_back_id']}/approve").json()["approval"] \
        == "approved"
    # The decision answers the approval alert; the health alert stays for the operator.
    still_open = {x["rule"] for x in client.get(f"/app/v1/sites/{site.id}/alerts").json()}
    assert "turn_back_no_escort" not in still_open and "turn_back_health" in still_open


def test_turn_back_with_escort_and_return_leg_overdue(client, make, db):
    site, cfg, trek, gid, trekkers, *_ = started_group(client, make, db, n=2, staff=("guide", "porter"))
    porter = trekkers[3]["id"]
    r = client.post(f"/app/v1/sites/{site.id}/groups/{gid}/turn-back", json={
        "id": str(uuid.uuid4()), "trekker_ids": [trekkers[0]["id"]], "reason": "tired", "escort_trekker_id": porter})
    assert r.status_code == 200 and r.json()["approval"] == "not_needed" and r.json()["warnings"] == []
    assert "turn_back_health" not in alerts(db, site)
    # Returning group is expected at the exit; much later with no check-out → late on the return leg.
    late = [x for x in evaluate(db, site.id, datetime.now(UTC) + timedelta(hours=6)) if "returning" in x["title"]]
    assert late and late[0]["severity"] == "critical"


def test_trek_close_blocked_until_everyone_accounted_for_then_billed(client, make, db):  # D31, D17
    site, cfg, trek, gid, trekkers, creds, h = started_group(client, make, db, n=2, staff=("guide",))
    login_as(client, make, "site_lead", site)
    blocked = client.post(f"/app/v1/sites/{site.id}/treks/{trek['trek_id']}/close")
    assert blocked.status_code == 409 and len(blocked.json()["unresolved_trekkers"]) == 3
    exit_id = next(p["id"] for p in cfg["routes"][0]["points"] if p["kind"] == "exit")
    client.post(f"/app/v1/sites/{site.id}/checkin/checkout/batch", json={"scans": [
        {"id": str(uuid.uuid4()), "credential_token": c["token"], "point_id": exit_id,
         "scanned_at": datetime.now(UTC).isoformat()} for c in creds[:2]]})
    still = client.post(f"/app/v1/sites/{site.id}/treks/{trek['trek_id']}/close")
    assert still.status_code == 409 and len(still.json()["unresolved_trekkers"]) == 1
    client.post(f"/app/v1/sites/{site.id}/treks/{trek['trek_id']}/trekkers/{trekkers[2]['id']}/close-manual",
                json={"reason": "confirmed_by_leader", "note": "Guide went back to the road head with the van"})
    done = client.post(f"/app/v1/sites/{site.id}/treks/{trek['trek_id']}/close")
    assert done.status_code == 200 and done.json()["status"] == "closed"
    bc = db.scalars(select(BillingCount)).all()[-1]
    assert bc.payer == "company" and bc.billable_trekkers == 2  # the guide isn't billed (D43)
