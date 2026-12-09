"""Read models behind the screens: overview, incident list, check-in day pack."""
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from .conftest import build_published_site, login_as
from .test_booking_checkin import _checkin, partner_key


def _today_trek(client, make, db):
    site = make.site()
    login_as(client, make, "site_lead", site)
    cfg = build_published_site(client, site.id)
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    trek = client.post(f"/app/v1/sites/{site.id}/treks", json={"route_id": cfg["routes"][0]["stable_id"],
                       "start_date": today, "start_time": "06:00", "expected_duration_min": 300}).json()
    return site, cfg, trek, today


def _book(client, site, cfg, h, ref, count, today):
    return client.post("/api/v1/registrations", json={
        "booking_ref": ref, "site_id": str(site.id), "route_id": str(cfg["routes"][0]["stable_id"]),
        "trek_date": today, "start_time": "06:00", "participant_count": count, "minors_present": False},
        headers={**h, "Idempotency-Key": f"k-{uuid.uuid4()}"}).json()


def test_overview_counts_today(client, make, db):
    site, cfg, trek, today = _today_trek(client, make, db)
    _, h = partner_key(make, db, site)
    reg = _book(client, site, cfg, h, "OV-1", 3, today)
    login_as(client, make, "guide", site)
    _checkin(client, site, cfg, reg["registration_id"], 3, staff=("guide",))
    login_as(client, make, "operator", site)
    ov = client.get(f"/app/v1/sites/{site.id}/overview").json()
    assert ov["treks"][0]["route"] == "Route A"
    assert ov["people"]["checked_in"] == 3  # staff not counted as trekkers
    assert ov["groups"][0]["code"] == "G-1" and ov["groups"][0]["staff"] == 1
    # The "on the trail" card and the groups table count the same people (staff included)
    assert sum(g["on_trail"] for g in ov["groups"]) == ov["people"]["on_trail"] + ov["people"]["staff_on_trail"]
    assert client.get(f"/app/v1/sites/{site.id}/incidents").json() == []


def test_day_pack_is_company_scoped(client, make, db):
    site, cfg, trek, today = _today_trek(client, make, db)
    acct_a, ha = partner_key(make, db, site, "Company A")
    _, hb = partner_key(make, db, site, "Company B")
    a = _book(client, site, cfg, ha, "A-1", 2, today)
    b = _book(client, site, cfg, hb, "B-1", 2, today)
    login_as(client, make, "guide", site)
    _checkin(client, site, cfg, a["registration_id"], 2)
    _checkin(client, site, cfg, b["registration_id"], 2)
    full = client.get(f"/app/v1/sites/{site.id}/checkin/day-pack").json()
    assert len(full["groups"]) == 2 and len(full["credentials"]) == 4
    assert {p["kind"] for p in full["treks"][0]["points"]} == {"entry", "exit"}
    login_as(client, make, "company_guide", site, scope="company_site", account=acct_a)
    mine = client.get(f"/app/v1/sites/{site.id}/checkin/day-pack").json()
    assert [r["booking_ref"] for r in mine["treks"][0]["registrations"]] == ["A-1"]
    assert len(mine["groups"]) == 1 and len(mine["credentials"]) == 2
    assert client.get(f"/app/v1/sites/{site.id}/overview").status_code == 403  # guides don't get the dashboard


def test_zones_are_listed_in_number_order():
    from tt_server.perception.zones import label_order
    names = ["Zone 10", "zone 2", "Zone 1", "Camp A", "Zone 11", "", "Zone 2b"]
    assert sorted(names, key=label_order) == ["", "Camp A", "Zone 1", "zone 2", "Zone 2b", "Zone 10", "Zone 11"]
