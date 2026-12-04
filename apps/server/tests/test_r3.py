"""R3: multi-day treks (D54–D56, T-MD-1…10).

A 3-day trek: entry → Camp 1 (night 1) → Camp 2 (night 2) → exit. Trek starts 14 Dec 2026; each stage departs
02:00–03:00 UTC and arrives 08:00–10:00 UTC on its day.
"""
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from tt_server import links
from tt_server.config import get_settings
from tt_server.models.operations import Alert, AuditEvent, ControlPoint, LinkMessage, Outbox
from tt_server.models.people import PositionFix, ScanEvent, TrekGroup, Trekker
from tt_server.rules.engine import evaluate

from .conftest import ROUTE, login_as, point, square
from .test_booking_checkin import _checkin, book, partner_key

DATE = "2026-12-14"
D1 = datetime(2026, 12, 14, tzinfo=UTC)


def t(day: int, h: int, m: int = 0) -> datetime:
    return D1 + timedelta(days=day - 1, hours=h, minutes=m)


@pytest.fixture(autouse=True)
def daylight(monkeypatch):
    monkeypatch.setattr("tt_server.perception.zones.is_night", lambda *a: False)


def multiday_site(client, site_id) -> dict:
    """Route with entry, two camps (with camp areas) and exit, auto zones of 800 m, published."""
    base = f"/app/v1/sites/{site_id}/config"
    draft = client.post(f"{base}/drafts").json()["draft_id"]
    rid = str(uuid.uuid4())
    assert client.put(f"{base}/drafts/{draft}/routes/{rid}", json={"name": "Long route", "geometry": ROUTE,
                                                                  "corridor_width_m": 30}).status_code == 200
    assert client.post(f"{base}/drafts/{draft}/zones/auto-split",
                       json={"route_id": rid, "zone_length_m": 800}).status_code == 201
    for kind, label, lon, area in (("entry", "Entry", 75.700, None), ("camp", "Camp 1", 75.710, True),
                                   ("camp", "Camp 2", 75.722, True), ("exit", "Exit", 75.730, None)):
        body = {"kind": kind, "label": label, "geometry": point(lon, 13.2003)}
        if area:
            body["area"] = square(lon, 13.2003, 0.0008)
        r = client.put(f"{base}/drafts/{draft}/routes/{rid}/points/{uuid.uuid4()}", json=body)
        assert r.status_code == 200, r.text
    assert client.post(f"{base}/drafts/{draft}/publish").status_code == 200
    cfg = client.get(base).json()
    cfg["pt"] = {p["label"]: p["id"] for p in cfg["routes"][0]["points"]}
    return cfg


def itinerary(cfg) -> dict:
    pt = cfg["pt"]
    legs = [("Entry", "Camp 1"), ("Camp 1", "Camp 2"), ("Camp 2", "Exit")]
    return {"stages": [{"seq": i, "day": i, "from_point_id": pt[a], "to_point_id": pt[b],
                        "depart_from": t(i, 2).isoformat(), "depart_to": t(i, 3).isoformat(),
                        "arrive_from": t(i, 8).isoformat(), "arrive_to": t(i, 10).isoformat()}
                       for i, (a, b) in enumerate(legs, start=1)]}


def three_day_trek(client, make, db, people=3):
    site = make.site("Long trail")
    login_as(client, make, "site_lead", site)
    cfg = multiday_site(client, site.id)
    trek = client.post(f"/app/v1/sites/{site.id}/treks", json={
        "route_id": cfg["routes"][0]["stable_id"], "start_date": DATE, "start_time": "07:30",
        "expected_duration_min": 3 * 24 * 60, "end_date": "2026-12-16"}).json()
    r = client.put(f"/app/v1/sites/{site.id}/treks/{trek['trek_id']}/stages", json=itinerary(cfg))
    assert r.status_code == 200, r.text
    _, h = partner_key(make, db, site)
    reg = book(client, site, cfg, h, count=people).json()
    login_as(client, make, "guide", site)
    res, gid, trekkers, creds = _checkin(client, site, cfg, reg["registration_id"], people, staff=("guide",))
    assert res.json()["rejected"] == [], res.text
    return site, cfg, trek, uuid.UUID(gid), trekkers, creds


def roll_call(client, site, cfg, creds, camp: str, kind: str, when: datetime, only=None):
    scans = [{"id": str(uuid.uuid4()), "credential_token": c["token"], "kind": kind, "point_id": cfg["pt"][camp],
              "scanned_at": when.isoformat()} for c in (creds if only is None else creds[:only])]
    r = client.post(f"/app/v1/sites/{site.id}/checkpoint/batch", json={"scans": scans})
    assert r.status_code == 200 and r.json()["rejected"] == [], r.text
    return r.json()


def a6(db, site):
    return sorted((a.title, a.severity) for a in db.scalars(select(Alert).where(
        Alert.site_id == site.id, Alert.rule == "A6", Alert.status == "open")).all())


def test_itinerary_must_chain_from_entry_to_exit(client, make, db):
    site = make.site()
    login_as(client, make, "site_lead", site)
    cfg = multiday_site(client, site.id)
    trek = client.post(f"/app/v1/sites/{site.id}/treks", json={
        "route_id": cfg["routes"][0]["stable_id"], "start_date": DATE, "start_time": "07:30",
        "expected_duration_min": 4320, "end_date": "2026-12-16"}).json()
    url = f"/app/v1/sites/{site.id}/treks/{trek['trek_id']}/stages"
    bad = itinerary(cfg)
    bad["stages"][1]["from_point_id"] = cfg["pt"]["Entry"]  # doesn't start where stage 1 ended
    bad["stages"][2]["arrive_to"] = t(3, 1).isoformat()  # arrives before it leaves
    r = client.put(url, json=bad)
    assert r.status_code == 422
    assert "Stage 2 must start where stage 1 ends" in r.json()["detail"] and "times are out of order" in \
        r.json()["detail"]
    assert client.put(url, json=itinerary(cfg)).status_code == 200
    got = client.get(url).json()
    assert [(s["from"], s["to"]) for s in got["stages"]] == [("Entry", "Camp 1"), ("Camp 1", "Camp 2"),
                                                            ("Camp 2", "Exit")]


def test_roll_calls_overdue_and_weather_hold(client, make, db):  # T-MD-2, T-MD-3, T-MD-4
    site, cfg, trek, gid, trekkers, creds = three_day_trek(client, make, db)
    # Day 1, 07:00: walking. The route's checkpoint offsets don't apply to a staged trek, so nothing is late.
    assert evaluate(db, site.id, t(1, 7)) == [] or a6(db, site) == []
    # 10:20: the arrival window at Camp 1 closed with no roll call.
    evaluate(db, site.id, t(1, 10, 20))
    assert a6(db, site) == [("G-1 is 20 min late at Camp 1", "warning")]
    # Three of four answer the roll call: the alert names how many are missing.
    roll_call(client, site, cfg, creds, "Camp 1", "camp_in", t(1, 10, 35), only=3)
    evaluate(db, site.id, t(1, 10, 40))
    assert ("1 of 4 in G-1 missed the roll call at Camp 1", "critical") in a6(db, site)  # 40 min after
    roll_call(client, site, cfg, creds[3:], "Camp 1", "camp_in", t(1, 10, 45))
    # Night at camp: GPS fixes that don't move inside the camp area are not "not moving" (T-MD-3).
    for m in range(0, 60, 10):
        db.add(PositionFix(site_id=site.id, group_id=gid, source="tracker_app", accuracy_m=8,
                           fixed_at=t(1, 20, m), geom=func.ST_SetSRID(func.ST_MakePoint(75.7101, 13.2003), 4326)))
    db.commit()
    before = {a.id for a in db.scalars(select(Alert).where(Alert.site_id == site.id)).all()}
    evaluate(db, site.id, t(1, 20, 55))
    new = db.scalars(select(Alert).where(Alert.site_id == site.id, Alert.id.not_in(before))).all()
    assert [a.rule for a in new] == []
    # Day 2, 03:30: departure window closed, nobody has left Camp 1.
    evaluate(db, site.id, t(2, 3, 30))
    assert ("G-1 has not left Camp 1 (departure roll call missing)", "warning") in a6(db, site)
    # Weather hold: the operator moves stage 2 onward by 4 hours. The rules follow the new times.
    login_as(client, make, "operator", site)
    r = client.post(f"/app/v1/sites/{site.id}/treks/{trek['trek_id']}/stages/2/shift",
                    json={"minutes": 240, "reason": "Rain on the pass"})
    assert r.status_code == 200 and r.json()["shifted"] == {"G-1": 2}
    stages = client.get(f"/app/v1/sites/{site.id}/treks/{trek['trek_id']}/stages").json()["groups"][0]["stages"]
    assert stages[0]["state"] == "at_camp" and stages[1]["shift_reason"] == "Rain on the pass"
    assert stages[1]["depart_to"].startswith("2026-12-15T07:00")
    db.execute(Alert.__table__.update().where(Alert.site_id == site.id).values(status="resolved"))
    db.commit()
    evaluate(db, site.id, t(2, 4))
    assert a6(db, site) == []
    assert db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action == "stage.shifted")) == 1


def _camp_points(client, make, site, cfg, cps=("base", "Camp 1", "Camp 2")) -> dict:
    """Base owns the first zone; each camp kit owns the zones nearest its camp."""
    zones = sorted(cfg["zones"], key=lambda z: z["label"])
    login_as(client, make, "site_lead", site)
    ids = {}
    plan = {"base": (zones[:1], None), "Camp 1": (zones[1:2], cfg["pt"]["Camp 1"]),
            "Camp 2": (zones[2:], cfg["pt"]["Camp 2"])}
    for name in cps:
        zs, pt = plan[name]
        ids[name] = str(uuid.uuid4())
        r = client.put(f"/app/v1/sites/{site.id}/control-points/{ids[name]}", json={
            "kind": "base" if name == "base" else "camp", "label": "Base station" if name == "base" else name,
            "point_id": pt, "zone_ids": [z["id"] for z in zs], "report_interval_s": 1800})
        assert r.status_code == 200, r.text
    return ids



def test_camp_kits_own_zones_and_take_over_groups(client, make, db):  # T-MD-5, T-MD-10
    site, cfg, trek, gid, trekkers, creds = three_day_trek(client, make, db)
    ids = _camp_points(client, make, site, cfg)
    url = f"/app/v1/sites/{site.id}/control-points"
    # A zone belongs to one control point only; a camp kit must sit at a camp.
    zone1 = sorted(cfg["zones"], key=lambda z: z["label"])[1]["id"]
    clash = client.put(f"{url}/{uuid.uuid4()}", json={"kind": "camp", "label": "Spare", "point_id":
                                                       cfg["pt"]["Camp 2"], "zone_ids": [zone1]})
    assert clash.status_code == 409 and "already belongs to Camp 1" in clash.json()["title"]
    nowhere = client.put(f"{url}/{uuid.uuid4()}", json={"kind": "camp", "label": "Spare", "zone_ids": []})
    assert nowhere.status_code == 422
    enrol = client.post(f"{url}/{ids['Camp 1']}/enrol")
    assert enrol.status_code == 201 and enrol.json()["settings"]["TT_ROLE"] == "camp"
    # Group arrives at Camp 1: Camp 1's kit is now responsible for it (an audited hand-over).
    login_as(client, make, "guide", site)
    roll_call(client, site, cfg, creds, "Camp 1", "camp_in", t(1, 9))
    evaluate(db, site.id, t(1, 9, 5))
    g = db.get(TrekGroup, gid)
    db.refresh(g)
    assert str(g.owner_control_point_id) == ids["Camp 1"]
    assert db.scalar(select(func.count()).select_from(AuditEvent).where(
        AuditEvent.action == "group.handover", AuditEvent.entity_id == str(gid))) >= 1
    login_as(client, make, "operator", site)
    cards = {c["label"]: c for c in client.get(url).json()}
    assert cards["Camp 1"]["groups_present"] == [{"group_id": str(gid), "code": "G-1", "people": 4}]
    assert cards["Camp 1"]["state"] == "never" and cards["Camp 2"]["groups_expected"] == []
    # Day 2, 11:00: the group is late at Camp 2, but it belongs to Camp 1's kit... the base doesn't raise it.
    roll_call(client, site, cfg, creds, "Camp 1", "camp_out", t(2, 2, 30))
    get_settings().control_point_id = ""
    evaluate(db, site.id, t(2, 11))
    owner = str(db.get(TrekGroup, gid).owner_control_point_id)
    assert owner in (ids["Camp 1"], ids["Camp 2"]) and a6(db, site) == []
    # …the camp kit that owns it does (the same code, run with TT_CONTROL_POINT_ID).
    get_settings().control_point_id = owner
    try:
        evaluate(db, site.id, t(2, 11))
    finally:
        get_settings().control_point_id = ""
    assert a6(db, site) == [("G-1 is 60 min late at Camp 2", "critical")]


def test_lora_messages_fit_relay_once_and_satellite_counts_only(client, make, db, monkeypatch):  # T-MD-7, T-MD-8
    site, cfg, trek, gid, trekkers, creds = three_day_trek(client, make, db, people=11)
    ids = _camp_points(client, make, site, cfg)
    s = get_settings()
    camp1, camp2 = f"camp-{ids['Camp 1'][-6:]}", f"camp-{ids['Camp 2'][-6:]}"
    # Camp 2 records a roll call of 12 people; split into radio-sized messages.
    monkeypatch.setattr(s, "node_id", camp2)
    monkeypatch.setattr(s, "control_point_id", ids["Camp 2"])
    links._cursor(db, "lora").pull_cursor = db.scalar(select(func.max(Outbox.seq)))  # only what happens next
    db.commit()
    roll_call(client, site, cfg, creds, "Camp 2", "camp_in", t(2, 9))
    assert links.queue_changes(db, t(2, 9)) >= 2
    out = db.scalars(select(LinkMessage).where(LinkMessage.direction == "out")).all()
    rc = [m for m in out if m.kind == "roll_call"]
    assert len(rc) >= 2 and all(m.size_bytes <= s.lora_max_bytes for m in out)
    assert sum(len(m.body["d"]["r"]) for m in rc) == 12
    assert {m.kind for m in out} >= {"roll_call", "heartbeat"}
    # Camp 2 can't reach the base, only Camp 1 can: Camp 1 relays. The base keeps each message once.
    air = links.MemoryAir()
    air.link(camp2, camp1)
    air.link(camp1, "base")
    t2, t1, tb = (links.MemoryTransport(air, n) for n in (camp2, camp1, "base"))
    sent = links.send_due(db, t2, limit=50)
    assert sent == len(out)
    frames = list(air.inbox.get(camp1, []))
    # At Camp 1 (role camp): received and queued to pass on with one more hop.
    monkeypatch.setattr(s, "node_id", camp1)
    monkeypatch.setattr(s, "role", "camp")
    db.execute(LinkMessage.__table__.delete())
    db.commit()
    assert links.receive(db, t1) == len(out)
    relay = db.scalars(select(LinkMessage).where(LinkMessage.direction == "out")).all()
    assert len(relay) == len(out) and all(m.hops == 1 for m in relay)
    links.send_due(db, t1, limit=50)
    # At the base: the relayed copies arrive; the same frames arriving again directly are ignored.
    monkeypatch.setattr(s, "node_id", "base")
    monkeypatch.setattr(s, "role", "field")
    db.execute(LinkMessage.__table__.delete())
    db.commit()
    assert links.receive(db, tb) == len(out)
    air.inbox["base"] = frames
    assert links.receive(db, tb) == 0
    camp2_cp = db.get(ControlPoint, uuid.UUID(ids["Camp 2"]))
    db.refresh(camp2_cp)
    assert camp2_cp.last_heard_via == "lora"
    login_as(client, make, "operator", site)
    msgs = client.get(f"/app/v1/sites/{site.id}/links/messages?direction=in").json()
    assert any(m["from"] == "Camp 2" and m["summary"].startswith("Roll call arriving") for m in msgs)
    # Satellite: counts only, short enough for one message; pasted at the base.
    monkeypatch.setattr(s, "node_id", camp2)
    monkeypatch.setattr(s, "control_point_id", ids["Camp 2"])
    txt = links.satellite_status_text(db, ids["Camp 2"], t(2, 9, 30))
    assert txt.startswith(f"TT1 S {camp2} 140930Z") or txt.startswith(f"TT1 S {camp2} 150930Z")
    assert len(txt) <= 160 and "T-" not in txt and "G-1" not in txt
    monkeypatch.setattr(s, "node_id", "base")
    monkeypatch.setattr(s, "control_point_id", "")
    r = client.post(f"/app/v1/sites/{site.id}/links/inbound", json={"text": txt})
    assert r.status_code == 201 and r.json()["channel"] == "satellite" and "Status:" in r.json()["summary"]
    assert client.post(f"/app/v1/sites/{site.id}/links/inbound", json={"text": txt}).json() == {"duplicate": True}
    assert client.post(f"/app/v1/sites/{site.id}/links/inbound", json={"text": "hello there"}).status_code == 422
    # Another site's operator can't post this camp's message into their own site (QA security review).
    other = make.site("Other site")
    login_as(client, make, "operator", other)
    txt2 = txt.replace(" G", " G9", 1)
    assert client.post(f"/app/v1/sites/{other.id}/links/inbound", json={"text": txt2}).status_code == 422
    login_as(client, make, "operator", site)
    db.refresh(camp2_cp)
    assert camp2_cp.last_heard_via == "satellite"
    # The base already has the scans from the radio, with their real ids (the full sync later finds them).
    scanned = db.scalar(select(func.count()).select_from(ScanEvent).join(Trekker, Trekker.id == ScanEvent.trekker_id)
                        .where(Trekker.group_id == gid, ScanEvent.kind == "camp_in"))
    assert scanned == 12
