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
    pipe = Pipeline(db, uuid.UUID(body["video_source_id"]), ScriptedDetector([dets]))
    pipe.process([blank(time.time())])
    return site, ins, body, pipe


def _alerts(db, site):
    return {a.rule: a for a in db.scalars(select(Alert).where(Alert.site_id == site.id)).all()}


def test_hazards_from_drone_video_raise_alerts_at_once(client, make, db):
    site, ins, _, pipe = _scan_with(client, make, db, [
        Detection("person_lying", 0.8, (100, 100, 200, 140)),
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
    Pipeline(db, pipe.source.id, ScriptedDetector([[Detection("fire", 0.9, (300, 50, 500, 200))]])).process(
        [blank(time.time())])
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
    Pipeline(db, uuid.UUID(body["video_source_id"]), ScriptedDetector([[
        Detection("deer", 0.9, (700, 300, 760, 340)), Detection("leopard", 0.9, (100, 300, 160, 340))]])).process(
        [blank(time.time())])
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
