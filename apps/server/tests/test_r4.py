"""R4: hazard detections (A4, A8, A9, A10), group separation by GPS (A5), automatic re-inspection, detection
feedback labels, the wildlife list and zone reference pictures."""
import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select

from tt_server.aerial.planner import priorities
from tt_server.models.operations import Alert, DetectionLabel, Observation
from tt_server.models.people import PositionFix
from tt_server.perception.detector import Detection, ScriptedDetector
from tt_server.perception.pipeline import Pipeline
from tt_server.rules.alerts import Candidate, upsert
from tt_server.rules.engine import evaluate

from .conftest import login_as
from .test_aerial import _scan, blank, daylight, flyable_site, start  # noqa: F401  (daylight is a fixture)
from .test_rules import at, started_group

PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00"
       b"\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82")


def _scan_with(client, make, db, dets):
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    ins = _scan(client, site, body["patrol_id"])
    # Seen in two looks ten seconds apart: one look never raises an alert (pipeline._hazard_confirmed).
    pipe = Pipeline(db, uuid.UUID(body["video_source_id"]), ScriptedDetector([dets, dets]))
    t = time.time()
    pipe.process([blank(t - 10), blank(t)])
    return site, ins, body, pipe


def _alerts(db, site):
    return {a.rule: a for a in db.scalars(select(Alert).where(Alert.site_id == site.id)).all()}


def test_hazards_from_drone_video_raise_alerts_at_once(client, make, db):
    site, ins, _, pipe = _scan_with(client, make, db, [
        Detection("person_lying", 0.8, (100, 100, 200, 140)),
        Detection("person", 0.9, (105, 98, 196, 142)),  # a fall counts only where the person model sees a person
        Detection("smoke", 0.7, (300, 50, 500, 200)),
        Detection("leopard", 0.6, (600, 300, 660, 340)),
        Detection("deer", 0.9, (700, 300, 760, 340)),  # not on the site's list: ignored (D44)
        Detection("landslide", 0.3, (10, 10, 50, 50)),  # below the confidence threshold
    ])
    a = _alerts(db, site)
    assert set(a) == {"A4", "A8", "A9"} and pipe.stats["hazards"] == 3
    assert a["A4"].severity == "critical" and a["A4"].title.startswith("Possible fall, Zone")
    assert a["A9"].severity == "warning" and "smoke" in a["A9"].title
    assert a["A8"].title.startswith("Leopard 0 m from the trail") and a["A8"].evidence_ids
    assert all(str(x.zone_id) == ins["zone_id"] for x in a.values())
    # The same fire seen again refreshes its alert; fire itself is critical.
    fire = [Detection("fire", 0.9, (300, 50, 500, 200))]
    Pipeline(db, pipe.source.id, ScriptedDetector([fire, fire])).process([blank(time.time() - 10), blank(time.time())])
    fires = db.scalars(select(Alert).where(Alert.site_id == site.id, Alert.rule == "A9")).all()
    assert sorted(f.severity for f in fires) == ["critical", "warning"]


def test_wildlife_list_is_per_site(client, make, db):
    site, ins, body, _ = _scan_with(client, make, db, [])
    url = f"/app/v1/sites/{site.id}/wildlife"
    got = client.get(url).json()
    assert got["is_default"] and "elephant" in got["animals"]
    login_as(client, make, "operator", site)
    assert client.put(url, json={"animals": ["deer"]}).status_code == 403
    login_as(client, make, "site_lead", site)
    assert client.put(url, json={"animals": [" "]}).status_code == 422
    r = client.put(url, json={"animals": ["Sloth bear", "deer"]})
    assert r.status_code == 200 and r.json()["animals"] == ["deer", "sloth_bear"]
    seen = [Detection("deer", 0.9, (700, 300, 760, 340)), Detection("leopard", 0.9, (100, 300, 160, 340))]
    Pipeline(db, uuid.UUID(body["video_source_id"]), ScriptedDetector([seen, seen])).process(
        [blank(time.time() - 10), blank(time.time())])
    a8 = db.scalars(select(Alert).where(Alert.site_id == site.id, Alert.rule == "A8")).all()
    assert [x.title.split(" ")[0] for x in a8] == ["Deer"]  # leopard is not on this site's list


def test_alert_zone_is_re_inspected_first(client, make, db):
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    first = _scan(client, site, body["patrol_id"])
    client.post(f"/app/v1/sites/{site.id}/planner/instructions/{first['instruction_id']}/done",
                json={"coverage": "whole"})
    now = datetime.now(UTC)
    # Just checked, so normally it would be last in the queue.
    assert priorities(db, site.id, now)[-1]["zone_id"] == uuid.UUID(first["zone_id"])
    upsert(db, site.id, Candidate("A9", "warning", "smoke:x", "Possible smoke", zone_id=uuid.UUID(first["zone_id"])),
           datetime.now(UTC))
    db.commit()
    top = priorities(db, site.id, datetime.now(UTC))[0]
    assert top["zone_id"] == uuid.UUID(first["zone_id"]) and top["reinspect"]
    nxt = client.get(f"/app/v1/sites/{site.id}/planner/next", params={"patrol_id": body["patrol_id"]}).json()
    assert nxt["instruction"]["zone_id"] == first["zone_id"]


def test_feedback_labels_build_an_evaluation_set(client, make, db):
    site, ins, body, _ = _scan_with(client, make, db, [Detection("person", 0.9, (100, 100, 140, 200)),
                                                       Detection("fire", 0.8, (300, 50, 500, 200))])
    person = db.scalars(select(Observation).where(Observation.site_id == site.id, Observation.cls == "person")).one()
    fire = db.scalars(select(Alert).where(Alert.site_id == site.id, Alert.rule == "A9")).one()
    login_as(client, make, "operator", site)
    url = f"/app/v1/sites/{site.id}/labels"
    assert client.post(url, json={"label": "correct"}).status_code == 422
    assert client.post(url, json={"observation_id": str(person.id), "label": "correct"}).status_code == 201
    r = client.post(url, json={"alert_id": str(fire.id), "label": "incorrect", "correct_class": "sunlight",
                               "note": "Sun on a tin roof"})
    assert r.status_code == 201
    lab = db.get(DetectionLabel, uuid.UUID(r.json()["id"]))
    assert lab.model_id == "test-scripted"  # taken from the observation behind the alert
    summary = client.get(url).json()
    by = {x["class"]: x for x in summary["by_model_and_class"]}
    assert summary["total"] == 2 and by["person"]["precision"] == 1.0
    csv = client.get(url, params={"format": "csv"})
    assert csv.status_code == 200 and "incorrect" in csv.text and "sunlight" in csv.text
    other = make.site("Other")
    login_as(client, make, "operator", other)
    assert client.post(f"/app/v1/sites/{other.id}/labels",
                       json={"observation_id": str(person.id), "label": "correct"}).status_code == 404


def test_zone_reference_pictures(client, make, db):
    site, cfg, atom = flyable_site(client, make, db)
    zone = cfg["zones"][0]["id"]
    login_as(client, make, "site_lead", site)
    url = f"/app/v1/sites/{site.id}/zones/{zone}/references"
    assert client.post(url, content=b"not a picture").status_code == 415
    r = client.post(url, content=PNG, params={"note": "Dry season, clear path"})
    assert r.status_code == 201, r.text
    refs = client.get(url).json()
    assert len(refs) == 1 and refs[0]["note"] == "Dry season, clear path"
    img = client.get(f"/app/v1/sites/{site.id}/evidence/{refs[0]['evidence_id']}")
    assert img.status_code == 200 and img.content == PNG
    assert client.get(f"/app/v1/sites/{site.id}/zones/references/count").json() == {zone: 1}
    assert client.delete(f"{url}/{refs[0]['id']}").status_code == 200
    assert client.get(url).json() == []


def _own_fix(db, site, trekker_id, minutes, lon, lat):
    db.add(PositionFix(site_id=site.id, trekker_id=trekker_id, source="tracker_app", accuracy_m=8,
                       fixed_at=at(minutes), geom=func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)))
    db.commit()


def test_group_spread_out_along_the_trail_by_gps(client, make, db):
    site, cfg, trek, gid, trekkers, creds, _ = started_group(client, make, db, n=3)
    ids = [uuid.UUID(t["id"]) for t in trekkers]
    for tid, lon in zip(ids, (75.7050, 75.7055, 75.7060), strict=True):
        _own_fix(db, site, tid, 20, lon, 13.2002)
    assert [x for x in evaluate(db, site.id, at(25)) if x["rule"] == "A5"] == []  # about 100 m: together
    _own_fix(db, site, ids[2], 28, 75.7135, 13.2005)  # one walker 900 m ahead of the other two
    r = [x for x in evaluate(db, site.id, at(30)) if x["rule"] == "A5"]
    assert len(r) == 1 and r[0]["title"].startswith("G-1 is spread over 9")
    assert r[0]["title"].endswith("1 person ahead of the rest")


# ------------------------------------------------------------------ weather forecast (F-OPS-2) and flight plan

def _open_meteo_answer(wind=3.0, rain_mm=0.0, temp=22.0):
    hours = [f"2026-12-03T{h:02d}:00" for h in range(12)]
    return {"current": {"temperature_2m": temp, "wind_speed_10m": wind, "wind_gusts_10m": wind * 1.3,
                        "precipitation": rain_mm},
            "hourly": {"time": hours, "temperature_2m": [temp] * 12, "wind_speed_10m": [wind] * 12,
                       "precipitation": [rain_mm] * 12, "precipitation_probability": [10] * 12}}


def test_forecast_is_cached_and_used_to_start_a_patrol(client, make, db, monkeypatch):
    from tt_server import weather
    from tt_server.config import get_settings
    from tt_server.models.platform import Site

    monkeypatch.setattr(get_settings(), "weather", "open-meteo")
    monkeypatch.setattr("tt_server.aerial.patrols.is_night", lambda *a: False)
    site, cfg, atom = flyable_site(client, make, db)
    site = db.get(Site, site.id)
    site.settings = {**site.settings, "base": {"lat": 13.2, "lon": 75.7}}
    db.commit()
    asked = []
    windy = lambda url: asked.append(url) or _open_meteo_answer(wind=12.0)  # noqa: E731
    assert weather.refresh(db, site, get=windy)["refreshed"]
    db.commit()
    assert "latitude=13.2000" in asked[0] and "wind_speed_unit=ms" in asked[0]
    wx = client.get(f"/app/v1/sites/{site.id}/weather").json()
    assert wx["state"] == "fresh" and wx["wind_ms"] == 12.0 and len(wx["hours"]) == 12
    assert "Wind 12 m/s" in wx["drones"][0]["problems"][0]
    # No conditions typed in: the fresh forecast is used, and it's too windy.
    r = client.post(f"/app/v1/sites/{site.id}/patrols", json={"drone_id": str(atom.id), "battery_pct": 90})
    assert r.status_code == 423 and "outside this drone's limits" in r.json()["title"], r.text
    assert "Wind 12 m/s" in r.json()["detail"]
    # Offline: the fetch fails and the cached forecast stays.
    def offline(url):
        raise OSError("Network is unreachable")
    assert weather.refresh(db, site, get=offline, force=True)["reason"] == "offline"
    db.commit()
    wx = client.get(f"/app/v1/sites/{site.id}/weather").json()
    assert wx["wind_ms"] == 12.0 and "unreachable" in wx["error"]
    calm = lambda url: _open_meteo_answer(wind=3.0)  # noqa: E731
    weather.refresh(db, site, get=calm, force=True)
    db.commit()
    r = client.post(f"/app/v1/sites/{site.id}/patrols", json={"drone_id": str(atom.id), "battery_pct": 90})
    assert r.status_code == 201, r.text


def test_rain_levels():
    from tt_server.weather import rain_level
    assert [rain_level(x) for x in (None, 0.0, 0.5, 3.0)] == ["none", "none", "light", "heavy"]


def test_flight_plan_fits_zones_to_the_battery(client, make, db):
    from tt_server.models.platform import Site

    site, cfg, atom = flyable_site(client, make, db)
    s = db.get(Site, site.id)
    s.settings = {**s.settings, "base": {"lat": 13.2, "lon": 75.7}}
    db.commit()
    url = f"/app/v1/sites/{site.id}/planner/flight-plan"
    full = client.get(url, params={"drone_id": str(atom.id), "battery_pct": 100}).json()
    assert full["flight_min"] == 32 and len(full["zones"]) == len(cfg["zones"]) and full["spare_min"] > 0
    low = client.get(url, params={"drone_id": str(atom.id), "battery_pct": 22}).json()
    assert low["zones"] == [] and "Not enough battery" in low["note"]
    cold = client.get(url, params={"drone_id": str(atom.id), "battery_pct": 100, "temp_c": 2}).json()
    assert cold["cold"] and cold["flight_min"] < full["flight_min"]
    assert client.get(url, params={"drone_id": str(atom.id), "battery_pct": 0}).status_code == 422


# ------------------------------------------------------------------ booking imports (F-REG-3, F-SITE-9)

def test_csv_import_checks_every_row_like_the_api(client, make, db):
    from tt_server.models.people import Registration

    from .test_booking_checkin import DATE, partner_key, setup

    site, cfg, _ = setup(client, make, db)
    acct, _h = partner_key(make, db, site)
    csv = ("booking_ref,route,trek_date,start_time,participant_count,minors_present,guardian_consent_confirmed\n"
           f"BK-501,Route A,{DATE},07:30,6,no,\n"
           f"BK-502,route a,{DATE},07:30,3,yes,\n"            # minors without consent
           f"BK-503,Nowhere,{DATE},07:30,2,no,\n"            # unknown route
           f"9876543210,Route A,{DATE},07:30,2,no,\n"  # a phone number as the reference
           f"BK-504,Route A,{DATE},09:00,2,no,\n")            # no trek at that time
    url = f"/app/v1/sites/{site.id}/imports/bookings"
    dry = client.post(url, params={"operator_account_id": str(acct.id)}, content=csv)
    assert dry.status_code == 200, dry.text
    d = dry.json()
    assert d["dry_run"] and d["created"] == 1 and d["failed"] == 4 and d["rows"] == 5
    why = {r["booking_ref"]: r["errors"][0]["message"] for r in d["results"] if r["errors"]}
    assert "consent" in why["BK-502"] and "Nowhere" in why["BK-503"] and "phone" in why["9876543210"]
    assert "No trek" in why["BK-504"]
    assert db.scalar(select(func.count()).select_from(Registration).where(Registration.site_id == site.id)) == 0
    real = client.post(url, params={"operator_account_id": str(acct.id), "dry_run": "false"}, content=csv).json()
    assert real["created"] == 1
    reg = db.scalars(select(Registration).where(Registration.booking_ref == "BK-501")).one()
    assert reg.source == "import" and reg.participant_count == 6
    # Again: the same booking is updated, not duplicated.
    again = client.post(url, params={"operator_account_id": str(acct.id), "dry_run": "false"},
                        content=csv.replace(",6,no", ",7,no")).json()
    assert again["updated"] == 1 and again["created"] == 0
    assert client.post(url, params={"operator_account_id": str(acct.id)}, content="ref,date\nx,y\n").status_code == 422
    # The company uploads its own file from the company page.
    login_as(client, make, "company_manager", scope="company", account=acct)
    own = client.post("/app/v1/company/imports/bookings", params={"site_id": str(site.id)},
                      content=f"booking_ref,route,trek_date,start_time,participant_count\nBK-600,Route A,{DATE},07:30,4\n")
    assert own.status_code == 200 and own.json()["created"] == 1, own.text


def test_permit_portal_export_is_read_through_the_saved_mapping(client, make, db):
    from tt_server.models.people import Registration

    from .test_booking_checkin import setup

    site, cfg, _ = setup(client, make, db)
    walkin = make.account("Walk-in (permit portal)")
    login_as(client, make, "site_lead", site)
    url = f"/app/v1/sites/{site.id}/imports"
    assert client.post(f"{url}/permits", content="x").status_code == 409  # no mapping yet
    m = client.put(f"{url}/permit-mapping", json={
        "operator_account_id": str(walkin.id), "date_format": "%d/%m/%Y",
        "columns": {"booking_ref": "Permit No", "trek_date": "Date of Visit", "participant_count": "No. of Persons",
                    "route": "Trek"},
        "defaults": {"start_time": "07:30", "minors_present": "no"}})
    assert m.status_code == 200, m.text
    export = ("Permit No,Visitor Name,Mobile,ID Proof No,Date of Visit,No. of Persons,Trek\n"
              "KFD-2026-0091,Asha Rao,9876543210,XXXX1234,14/12/2026,3,Route A\n")
    r = client.post(f"{url}/permits", params={"dry_run": "false"}, content=export).json()
    assert r["created"] == 1 and sorted(r["ignored_columns"]) == ["ID Proof No", "Mobile", "Visitor Name"]
    reg = db.scalars(select(Registration).where(Registration.booking_ref == "KFD-2026-0091")).one()
    assert reg.operator_account_id == walkin.id and reg.participant_count == 3
    # Nothing from the ignored columns is stored anywhere.
    from sqlalchemy import text
    hit = db.scalar(text("SELECT count(*) FROM sync.outbox WHERE payload::text LIKE '%Asha Rao%' "
                         "OR payload::text LIKE '%9876543210%' OR payload::text LIKE '%XXXX1234%'"))
    assert hit == 0


# ------------------------------------------------------------------ break-glass (F-ROLE-7, T-ROLE-10)

def test_break_glass_is_asked_approved_time_limited_and_audited(client, make, db):
    from tt_server.models.operations import AuditEvent

    from .conftest import totp_now

    site = make.site()
    support, secret = make.user(username=f"support-{uuid.uuid4().hex[:6]}")
    make.grant(support, "support_engineer", "site", site)

    def as_support():
        r = client.post("/app/v1/session/login", json={"username": support.username, "password": "correct horse",
                                                       "totp": totp_now(secret)})
        assert r.status_code == 200

    as_support()
    base = f"/app/v1/sites/{site.id}"
    assert client.get(f"{base}/overview").status_code == 403  # no access to site data by default
    assert client.post(f"{base}/break-glass", json={"reason": "short", "hours": 2}).status_code == 422
    assert client.post(f"{base}/break-glass", json={"reason": "Rule A6 fires twice", "hours": 5}).status_code == 422
    ask = client.post(f"{base}/break-glass", json={"reason": "Rule A6 fires twice for one group", "hours": 2})
    assert ask.status_code == 201 and ask.json()["status"] == "pending"
    gid = ask.json()["id"]
    assert client.post(f"{base}/break-glass/{gid}/approve").status_code == 403  # can't approve your own
    # An operator sees the request but can't approve; the site lead can.
    login_as(client, make, "operator", site)
    assert client.get(f"{base}/break-glass").json()[0]["status"] == "pending"
    assert client.post(f"{base}/break-glass/{gid}/approve").status_code == 403
    login_as(client, make, "site_lead", site)
    ok = client.post(f"{base}/break-glass/{gid}/approve", json={"note": "Until the fix"})
    assert ok.status_code == 200 and ok.json()["status"] == "active"
    ends = datetime.fromisoformat(ok.json()["ends_at"])
    assert 7190 <= (ends - datetime.fromisoformat(ok.json()["starts_at"])).total_seconds() <= 7210
    assert client.post(f"{base}/break-glass/{gid}/approve").status_code == 409
    # Now the engineer can read the site, read-only, and every request is logged.
    as_support()
    assert client.get(f"{base}/overview").status_code == 200
    assert client.post(f"{base}/no-fly", json={"reason": "weather"}).status_code == 403
    logged = db.scalars(select(AuditEvent).where(AuditEvent.action == "breakglass.access",
                                                 AuditEvent.site_id == site.id)).all()
    assert len(logged) == 1 and logged[0].entity_id.endswith("/overview")
    mine = client.get("/app/v1/break-glass/mine").json()
    assert mine[0]["status"] == "active" and mine[0]["site"] == site.name
    # The site lead ends it early; access stops at once.
    login_as(client, make, "site_lead", site)
    assert client.post(f"{base}/break-glass/{gid}/end").json()["status"] == "ended"
    as_support()
    assert client.get(f"{base}/overview").status_code == 403
    actions = {a.action for a in db.scalars(select(AuditEvent).where(AuditEvent.entity_id == gid)).all()}
    assert {"breakglass.requested", "breakglass.approved", "breakglass.ended"} <= actions
    # Only support engineers can ask.
    login_as(client, make, "operator", site)
    assert client.post(f"{base}/break-glass", json={"reason": "I want to look around"}).status_code == 403


def test_a_slow_fall_look_never_holds_up_people_and_still_raises_its_alert(client, make, db):  # D78
    import threading

    from tt_server.perception.grounding import WithHazards

    class SlowFall:
        model_id, model_version, licence, modality, classes = "gdino-tiny", "ff690b0a", "Apache-2.0", "rgb", [
            "person_lying"]

        def __init__(self):
            self.go = threading.Event()

        def infer(self, frames):
            self.go.wait(5)  # the look takes a while; people must keep being found meanwhile
            return [[Detection("person_lying", 0.8, (100, 100, 200, 140))]]

    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    _scan(client, site, body["patrol_id"])
    fall = SlowFall()
    person = ScriptedDetector([[Detection("person", 0.9, (105, 98, 196, 142))]] * 10)  # the person model agrees
    both = WithHazards(person, fall, every_s=10, background=True)
    pipe = Pipeline(db, uuid.UUID(body["video_source_id"]), both)

    def finish_look():
        fall.go.set()
        for _ in range(50):
            if both._pending is None or both._pending[1].done():
                break
            time.sleep(0.05)

    t0 = time.time() - 20
    first = blank(t0)
    for i in range(3):
        pipe.process([first if i == 0 else blank(t0 + i)])
    assert pipe.stats["frames"] == 3 and time.time() - t0 < 22  # three frames analysed while the look still ran
    assert "A4" not in _alerts(db, site)
    finish_look()
    pipe.process([blank(t0 + 3)])
    lying = db.scalars(select(Observation).where(Observation.cls == "person_lying",
                                             Observation.video_source_id == pipe.source.id)).one()
    assert lying.frame_t == datetime.fromtimestamp(first.t, UTC) and lying.model_id == "gdino-tiny"
    assert "A4" not in _alerts(db, site)  # one look is a card for the pilot, not an alarm
    pipe.process([blank(t0 + 10)])  # ten seconds on: the second look
    finish_look()
    pipe.process([blank(t0 + 11)])
    a = _alerts(db, site)["A4"]
    assert a.severity == "critical" and pipe.stats["frames"] == 6  # late frames are not counted or drawn again
