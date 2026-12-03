"""R2: company view and isolation, authority view, evidence export, open trail, billing policy, reports, group split
and merge, several drones."""
import hashlib
import io
import json
import pathlib
import uuid
import zipfile
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from tt_server.models.operations import Alert, Evidence
from tt_server.models.people import TrekGroup, Trekker
from tt_server.models.platform import Site
from tt_server.rules.engine import evaluate

from .conftest import login_as
from .test_aerial import _scan, flyable_site, start
from .test_booking_checkin import _checkin, book, partner_key, setup
from .test_incidents import _critical_alert
from .test_rules import add_fix, at


@pytest.fixture(autouse=True)
def daylight(monkeypatch):
    import tt_server.perception.zones as zones
    monkeypatch.setattr(zones, "is_night", lambda *a, **k: False)


def two_companies(client, make, db):
    """One trek, two companies, each with a group on the trail; company B's group is off the trail and escalated."""
    site, cfg, trek = setup(client, make, db)
    acct_a, ha = partner_key(make, db, site, "Company A")
    acct_b, hb = partner_key(make, db, site, "Company B")
    ra = book(client, site, cfg, ha, ref="A-1", count=3).json()
    rb = book(client, site, cfg, hb, ref="B-1", count=2).json()
    login_as(client, make, "guide", site)
    _, ga, *_ = _checkin(client, site, cfg, ra["registration_id"], 3)
    _, gb, *_ = _checkin(client, site, cfg, rb["registration_id"], 2, staff=("guide",))
    for m in range(0, 12, 2):
        add_fix(db, site, uuid.UUID(gb), 10 + m, 75.705, 13.2040)
    evaluate(db, site.id, at(22))
    login_as(client, make, "operator", site)
    alert = next(a for a in client.get(f"/app/v1/sites/{site.id}/alerts").json() if "off the trail" in a["title"])
    inc = client.post(f"/app/v1/sites/{site.id}/alerts/{alert['id']}/escalate").json()
    return site, cfg, trek, (acct_a, ga), (acct_b, gb), inc


def test_company_a_never_sees_company_b(client, make, db):  # R2 acceptance: automated isolation test
    site, cfg, trek, (acct_a, ga), (acct_b, gb), inc = two_companies(client, make, db)
    login_as(client, make, "company_viewer", scope="company", account=acct_a)
    regs = client.get(f"/app/v1/company/registrations?trek_id={trek['trek_id']}").json()
    assert [r["booking_ref"] for r in regs] == ["A-1"]
    assert {g["code"] for r in regs for g in r["groups"]} == {"G-1"}
    assert regs[0]["groups"][0]["progress_pct"] >= 0 and "zone" in regs[0]["groups"][0]
    assert client.get(f"/app/v1/company/groups/{gb}").status_code == 404  # B's group: as if it didn't exist
    assert client.get(f"/app/v1/company/groups/{ga}").json()["code"] == "G-1"
    assert client.get("/app/v1/company/incidents").json() == []  # B's incident isn't A's business
    rep = client.get(f"/app/v1/company/reports/trek/{trek['trek_id']}").json()
    assert [b["booking_ref"] for b in rep["bookings"]] == ["A-1"] and rep["incidents"] == []
    body = json.dumps([regs, rep])
    assert "B-1" not in body and "Company B" not in body and str(gb) not in body
    # Nothing operational is reachable with a company login.
    for path in ("alerts", "zones", "observations", "map", "overview", "incidents"):
        assert client.get(f"/app/v1/sites/{site.id}/{path}").status_code == 403, path

    login_as(client, make, "company_manager", scope="company", account=acct_b)
    notices = client.get("/app/v1/company/incidents").json()
    # The alert was off the trail, so it has no zone of its own: the nearest zone is named.
    assert notices == [{"trek_id": trek["trek_id"], "incident_code": inc["code"], "booking_ref": "B-1",
                        "group_code": "G-2", "zone": "Zone 1", "status": "open", "opened_at": notices[0]["opened_at"],
                        "possible_involvement": False}]
    assert [r["booking_ref"] for r in client.get(f"/app/v1/company/registrations?trek_id={trek['trek_id']}").json()] \
        == ["B-1"]
    login_as(client, make, "operator", site)
    assert client.get("/app/v1/company/registrations").status_code == 403  # staff use their own views


def test_authority_view_counts_only(client, make, db):
    site, cfg, trek, a, b, inc = two_companies(client, make, db)
    login_as(client, make, "authority_viewer", site)
    ov = client.get(f"/app/v1/sites/{site.id}/authority/overview").json()
    assert ov["open_incidents"] == 1 and set(ov["zones"][0]) == {"zone", "people"}
    incs = client.get(f"/app/v1/sites/{site.id}/authority/incidents").json()
    assert incs[0]["code"] == inc["code"] and "group" not in json.dumps(incs).lower()
    # The unescalated late alert never shows; there are no hazards yet.
    assert client.get(f"/app/v1/sites/{site.id}/authority/events").json() == []
    day = trek["start_date"]
    rep = client.get(f"/app/v1/sites/{site.id}/authority/reports?from={day}&to={day}").json()
    assert rep["totals"]["incidents"] >= 0 and len(rep["days"]) == 1
    for path in ("alerts", "observations", "overview", "map"):
        assert client.get(f"/app/v1/sites/{site.id}/{path}").status_code == 403, path
    assert "Company" not in json.dumps([ov, incs, rep])


def _frame(db, site, tmp_path) -> Evidence:
    data = b"\x89PNG-test-" + uuid.uuid4().bytes
    p = pathlib.Path(tmp_path) / f"{uuid.uuid4().hex}.png"
    p.write_bytes(data)
    e = Evidence(site_id=site.id, kind="frame", object_uri=f"file://{p}", sha256=hashlib.sha256(data).hexdigest(),
                 captured_at=datetime.now(UTC))
    db.add(e)
    db.commit()
    return e


def test_evidence_export_request_approve_execute(client, make, db, tmp_path):
    site, cfg, trek, gid, alert = _critical_alert(client, make, db)
    inc = client.post(f"/app/v1/sites/{site.id}/alerts/{alert['id']}/escalate").json()
    e1, e2 = _frame(db, site, tmp_path), _frame(db, site, tmp_path)
    a = db.get(Alert, uuid.UUID(alert["id"]))
    a.evidence_ids = [str(e1.id), str(e2.id)]
    db.commit()
    base = f"/app/v1/sites/{site.id}/exports"
    requester = login_as(client, make, "authority_viewer", site)
    assert client.post(base, json={"reason": "too short", "recipient": "x"}).status_code == 422
    r = client.post(base, json={"incident_id": inc["id"], "reason": "Range office inquiry into the incident",
                                "recipient": "Forest range office, case 12/2026"})
    assert r.status_code == 201 and r.json()["status"] == "requested", r.text
    eid = r.json()["id"]
    assert client.post(f"{base}/{eid}/approve", json={}).status_code == 403  # a viewer can't approve
    assert client.post(f"{base}/{eid}/execute").status_code == 403
    login_as(client, make, "site_lead", site)
    assert client.post(f"{base}/{eid}/refuse", json={}).status_code == 422  # refusing needs a reason
    ok = client.post(f"{base}/{eid}/approve", json={"note": "Approved for the inquiry"}).json()
    assert ok["status"] == "approved" and ok["decided_by"] == "Test user"
    assert client.post(f"{base}/{eid}/approve", json={}).status_code == 409
    assert client.post(f"{base}/{eid}/execute").status_code == 403  # only compliance executes
    login_as(client, make, "compliance_officer", scope="platform")
    done = client.post(f"{base}/{eid}/execute").json()
    assert done["status"] == "executed" and done["files"] == 2 and len(done["package_sha256"]) == 64
    pkg = client.get(f"{base}/{eid}/package")
    assert hashlib.sha256(pkg.content).hexdigest() == done["package_sha256"]
    z = zipfile.ZipFile(io.BytesIO(pkg.content))
    manifest = json.loads(z.read("manifest.json"))
    for f in manifest["files"]:
        assert hashlib.sha256(z.read(f["name"])).hexdigest() == f["sha256"]
    assert [c["action"] for c in manifest["custody"]] == ["export.requested", "export.approved"]
    assert requester is not None


def test_export_refuses_same_person_and_tampered_files(client, make, db, tmp_path):
    site, cfg, trek, gid, alert = _critical_alert(client, make, db)
    e = _frame(db, site, tmp_path)
    base = f"/app/v1/sites/{site.id}/exports"
    login_as(client, make, "site_lead", site)
    span = {"from_at": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
            "to_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat()}
    assert client.post(base, json={"reason": "A whole month please", "recipient": "Range office",
                                   "from_at": span["from_at"],
                                   "to_at": (datetime.now(UTC) + timedelta(days=30)).isoformat()}).status_code == 422
    eid = client.post(base, json={"reason": "Wildlife sighting review", "recipient": "Range office", **span}).json()["id"]
    assert client.post(f"{base}/{eid}/approve", json={}).json()["code"] == "same_person"
    login_as(client, make, "site_lead", site)
    client.post(f"{base}/{eid}/approve", json={})
    pathlib.Path(e.object_uri.removeprefix("file://")).write_bytes(b"changed")
    login_as(client, make, "compliance_officer", scope="platform")
    r = client.post(f"{base}/{eid}/execute")
    assert r.status_code == 422 and "does not match its recorded hash" in r.json()["detail"]


def test_open_trail_turns_off_drone_off_trail_alerts_until_a_search(client, make, db):
    from tt_server.perception.checks import run_rules
    from tt_server.models.operations import Observation

    site, cfg, drone = flyable_site(client, make, db)
    login_as(client, make, "site_lead", site)
    assert client.put(f"/app/v1/sites/{site.id}/trail-mode", json={"mode": "open"}).json()["mode"] == "open"
    body = start(client, site, drone)
    assert body.status_code == 201 or body.status_code == 200, body.text
    from tt_server.models.operations import VideoSource
    vs = db.scalars(select(VideoSource).where(VideoSource.patrol_id == uuid.UUID(body.json()["patrol_id"]))).first()
    zone_id = uuid.UUID(cfg["zones"][0]["id"]) if "id" in cfg["zones"][0] else uuid.UUID(cfg["zones"][0]["stable_id"])
    from sqlalchemy import func
    o = Observation(site_id=site.id, video_source_id=vs.id, frame_t=datetime.now(UTC), cls="person", confidence=0.9,
                    bbox_px=[0, 0, 1, 1], track_id=1, geo_quality="fine", error_radius_m=5, zone_id=zone_id,
                    model_id="m", model_version="1", geom=func.ST_SetSRID(func.ST_MakePoint(75.705, 13.2040), 4326))
    db.add(o)
    db.commit()
    db.refresh(o)
    db.expire_all()
    assert [x for x in run_rules(db, site.id, zone_id, [o], 1, datetime.now(UTC)) if x["rule"] == "A2"] == []
    r = client.post(f"/app/v1/sites/{site.id}/zones/{zone_id}/search", json={"minutes": 30, "reason": "Missing walker"})
    assert r.status_code == 201
    db.expire_all()
    hits = [x for x in run_rules(db, site.id, zone_id, [o], 1, datetime.now(UTC)) if x["rule"] == "A2"]
    assert hits and hits[0]["created"]
    assert client.get(f"/app/v1/sites/{site.id}/trail-mode").json()["searches"][0]["zone_id"] == str(zone_id)
    assert client.delete(f"/app/v1/sites/{site.id}/zones/{zone_id}/search").status_code == 204
    assert client.get(f"/app/v1/sites/{site.id}/trail-mode").json()["searches"] == []
    login_as(client, make, "operator", site)
    assert client.put(f"/app/v1/sites/{site.id}/trail-mode", json={"mode": "closed"}).status_code == 403


def test_billing_policy_sets_payer_for_on_site_bookings(client, make, db):
    site, cfg, trek = setup(client, make, db)
    assert client.put(f"/app/v1/sites/{site.id}/billing-policy",
                      json={"payer": "site_authority", "account_ref": "Range office"}).status_code == 200
    db.expire_all()
    assert db.get(Site, site.id).billing_policy["payer"] == "site_authority"
    assert client.put(f"/app/v1/sites/{site.id}/billing-policy", json={"payer": "me"}).status_code == 422


def test_reports_json_csv_and_printable(client, make, db):
    site, cfg, trek, a, b, inc = two_companies(client, make, db)
    login_as(client, make, "site_lead", site)
    base = f"/app/v1/sites/{site.id}/reports"
    r = client.get(f"{base}/trek/{trek['trek_id']}").json()
    assert [g["group"] for g in r["groups"]] == ["G-1", "G-2"] and r["totals"]["trekkers"] == 5
    assert r["totals"]["staff"] == 1 and r["incidents"][0]["code"] == inc["code"]
    csv_ = client.get(f"{base}/trek/{trek['trek_id']}?format=csv")
    assert csv_.headers["content-type"].startswith("text/csv") and csv_.text.splitlines()[0].startswith("group,")
    page = client.get(f"{base}/trek/{trek['trek_id']}?format=html").text
    assert "Print or save as PDF" in page and "G-2" in page
    day = client.get(f"{base}/daily?date={trek['start_date']}").json()
    assert day["trek_summaries"][0]["trekkers"] == 5
    login_as(client, make, "guide", site)
    assert client.get(f"{base}/daily").status_code == 403


def test_group_split_tracks_each_part_and_merges_back(client, make, db):
    site, cfg, trek = setup(client, make, db)
    acct, h = partner_key(make, db, site)
    reg = book(client, site, cfg, h, count=4).json()
    login_as(client, make, "guide", site)
    r, gid, trekkers, creds = _checkin(client, site, cfg, reg["registration_id"], 4)
    base = f"/app/v1/sites/{site.id}/groups"
    new_id = str(uuid.uuid4())
    body = {"id": new_id, "trekker_ids": [trekkers[0]["id"], trekkers[1]["id"]], "reason": "Two walk slower"}
    s = client.post(f"{base}/{gid}/split", json=body)
    assert s.status_code == 201 and s.json()["code"] == "G-2" and s.json()["people"] == 2, s.text
    assert client.post(f"{base}/{gid}/split", json=body).json()["group_id"] == new_id  # retry is safe
    assert db.get(TrekGroup, uuid.UUID(new_id)).parent_group_id == uuid.UUID(gid)
    everyone = [t["id"] for t in trekkers[2:]]
    assert client.post(f"{base}/{gid}/split", json={"id": str(uuid.uuid4()), "trekker_ids": everyone,
                                                    "reason": "all of them"}).status_code == 422
    from tt_server.perception.zones import expected_presence
    groups = [g for z in expected_presence(db, site.id).values() for g in z["groups"]]
    assert sorted((g["code"], g["people"]) for g in groups) == [("G-1", 2), ("G-2", 2)]
    m = client.post(f"{base}/{new_id}/merge", json={"into_group_id": gid}).json()
    assert m["people"] == 4 and m["merged"] == "G-2"
    db.expire_all()
    assert {t.group_id for t in db.scalars(select(Trekker).where(Trekker.id.in_(
        [uuid.UUID(t["id"]) for t in trekkers]))).all()} == {uuid.UUID(gid)}
    # A company guide can't split another company's group.
    other, _ = partner_key(make, db, site, "Other Co")
    login_as(client, make, "company_guide", site, scope="company_site", account=other)
    assert client.post(f"{base}/{gid}/split", json={"id": str(uuid.uuid4()), "trekker_ids": [trekkers[0]["id"]],
                                                    "reason": "test"}).status_code == 403


def test_two_drones_get_different_zones(client, make, db):  # T-DRN-8
    from tt_server.aerial.profiles import profile_for
    from tt_server.models.operations import Drone

    site, cfg, d1 = flyable_site(client, make, db)
    d2 = Drone(site_id=site.id, label="Drone 2", model="Potensic Atom 2", capability_profile=profile_for(
        "Potensic Atom 2"))
    db.add(d2)
    db.commit()
    p1 = start(client, site, d1).json()
    ins1 = _scan(client, site, p1["patrol_id"])
    login_as(client, make, "pilot", site)
    p2 = start(client, site, d2).json()
    assert p2["patrol_id"] != p1["patrol_id"]
    ins2 = _scan(client, site, p2["patrol_id"])
    assert ins1["zone_id"] != ins2["zone_id"]
