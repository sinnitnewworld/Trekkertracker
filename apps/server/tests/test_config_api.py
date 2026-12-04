"""Site configuration: drafts, shared zones, validation and publishing (R1 step 4)."""
import uuid

from .conftest import ROUTE, build_published_site, login_as, point, square


def test_full_site_setup_and_publish(client, make):
    site = make.site()
    login_as(client, make, "site_lead", site)
    cfg = build_published_site(client, site.id)
    assert cfg["status"] == "published" and cfg["number"] == 1
    route = cfg["routes"][0]
    assert len(cfg["zones"]) == 4  # ~3.2 km at 1 km per zone
    assert route["zone_ids"] == [z["id"] for z in cfg["zones"]] or len(route["zone_ids"]) == 4
    assert {p["kind"] for p in route["points"]} == {"entry", "exit"}
    assert [c["label"] for c in route["checkpoints"]] == ["Checkpoint 1", "Checkpoint 2"]
    assert {a["kind"] for a in cfg["areas"]} == {"restricted", "allowed"}


def test_second_route_reuses_shared_zones(client, make):  # D40
    site = make.site()
    login_as(client, make, "site_lead", site)
    build_published_site(client, site.id)
    base = f"/app/v1/sites/{site.id}/config"
    draft = client.post(f"{base}/drafts").json()["draft_id"]
    short = {"type": "LineString", "coordinates": [[75.700, 13.200], [75.715, 13.2005]]}  # first half of Route A
    rid = str(uuid.uuid4())
    client.put(f"{base}/drafts/{draft}/routes/{rid}", json={"name": "Short loop", "geometry": short})
    r = client.post(f"{base}/drafts/{draft}/zones/auto-split", json={"route_id": rid, "zone_length_m": 800})
    assert r.status_code == 201
    assert r.json()["created"] == 0 and r.json()["reused"] >= 1


def test_new_draft_copies_published_version(client, make):
    site = make.site()
    login_as(client, make, "site_lead", site)
    pub = build_published_site(client, site.id)
    base = f"/app/v1/sites/{site.id}/config"
    draft = client.post(f"{base}/drafts").json()
    assert draft["reused"] is False
    d = client.get(f"{base}/drafts/{draft['draft_id']}").json()
    assert len(d["zones"]) == len(pub["zones"]) and d["number"] == 2
    assert client.post(f"{base}/drafts").json()["draft_id"] == draft["draft_id"]  # one draft at a time


def test_publish_lists_what_to_fix(client, make):
    site = make.site()
    login_as(client, make, "site_lead", site)
    base = f"/app/v1/sites/{site.id}/config"
    draft = client.post(f"{base}/drafts").json()["draft_id"]
    rid = str(uuid.uuid4())
    client.put(f"{base}/drafts/{draft}/routes/{rid}", json={"name": "Route A", "geometry": ROUTE})
    client.put(f"{base}/drafts/{draft}/routes/{rid}/points/{uuid.uuid4()}",
               json={"kind": "entry", "label": "Gate", "geometry": point(75.700, 13.200)})
    client.put(f"{base}/drafts/{draft}/routes/{rid}/checkpoints/{uuid.uuid4()}",
               json={"seq": 1, "label": "Far away", "geometry": point(75.710, 13.220), "expected_offset_min": 30})
    r = client.post(f"{base}/drafts/{draft}/publish")
    assert r.status_code == 422
    codes = {e["code"] for e in r.json()["errors"]}
    assert {"required", "off_route"} <= codes  # no exit, no zones, checkpoint 2 km off the trail


def test_zones_must_cover_the_route(client, make):
    site = make.site()
    login_as(client, make, "site_lead", site)
    base = f"/app/v1/sites/{site.id}/config"
    draft = client.post(f"{base}/drafts").json()["draft_id"]
    rid, zid = str(uuid.uuid4()), str(uuid.uuid4())
    client.put(f"{base}/drafts/{draft}/routes/{rid}", json={"name": "Route A", "geometry": ROUTE})
    client.put(f"{base}/drafts/{draft}/zones/{zid}", json={"label": "Only start", "geometry": square(75.701, 13.200, 0.001)})
    client.put(f"{base}/drafts/{draft}/routes/{rid}/zones", json={"zone_ids": [zid]})
    for kind, lon in (("entry", 75.700), ("exit", 75.730)):
        client.put(f"{base}/drafts/{draft}/routes/{rid}/points/{uuid.uuid4()}",
                   json={"kind": kind, "label": kind, "geometry": point(lon, 13.2)})
    r = client.post(f"{base}/drafts/{draft}/publish")
    assert r.status_code == 422
    assert any(e["code"] == "zones_incomplete" for e in r.json()["errors"])


def test_allowed_area_needs_time_limit_and_camp_needs_area(client, make):
    site = make.site()
    login_as(client, make, "site_lead", site)
    base = f"/app/v1/sites/{site.id}/config"
    draft = client.post(f"{base}/drafts").json()["draft_id"]
    r = client.put(f"{base}/drafts/{draft}/areas/{uuid.uuid4()}",
                   json={"kind": "allowed", "label": "Toilets", "geometry": square(75.71, 13.2)})
    assert r.status_code == 422
    rid = str(uuid.uuid4())
    client.put(f"{base}/drafts/{draft}/routes/{rid}", json={"name": "R", "geometry": ROUTE})
    r = client.put(f"{base}/drafts/{draft}/routes/{rid}/points/{uuid.uuid4()}",
                   json={"kind": "camp", "label": "Camp 1", "geometry": point(75.72, 13.2)})
    assert r.status_code == 422


def test_bad_geometry_and_unknown_fields_rejected(client, make):
    site = make.site()
    login_as(client, make, "site_lead", site)
    base = f"/app/v1/sites/{site.id}/config"
    draft = client.post(f"{base}/drafts").json()["draft_id"]
    r = client.put(f"{base}/drafts/{draft}/zones/{uuid.uuid4()}", json={"label": "Z", "geometry": point(75.7, 13.2)})
    assert r.status_code == 422 and r.json()["code"] == "invalid_geometry"
    r = client.put(f"{base}/drafts/{draft}/zones/{uuid.uuid4()}",
                   json={"label": "Z", "geometry": square(75.7, 13.2), "colour": "red"})
    assert r.status_code == 422


def test_gpx_import(client, make):
    site = make.site()
    login_as(client, make, "site_lead", site)
    base = f"/app/v1/sites/{site.id}/config"
    draft = client.post(f"{base}/drafts").json()["draft_id"]
    gpx = ('<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>'
           '<trkpt lat="13.2" lon="75.70"/><trkpt lat="13.2005" lon="75.715"/><trkpt lat="13.2" lon="75.73"/>'
           '</trkseg></trk></gpx>')
    r = client.post(f"{base}/drafts/{draft}/routes/import", json={"name": "From GPX", "format": "gpx", "data": gpx})
    assert r.status_code == 201
    d = client.get(f"{base}/drafts/{draft}").json()
    assert d["routes"][0]["geometry"]["type"] == "LineString"
    assert len(d["routes"][0]["geometry"]["coordinates"]) == 3


def test_kml_import(client, make):
    site = make.site()
    login_as(client, make, "site_lead", site)
    base = f"/app/v1/sites/{site.id}/config"
    draft = client.post(f"{base}/drafts").json()["draft_id"]
    kml = ('<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>Trail</name><LineString>'
           '<coordinates>75.70,13.2,900 75.715,13.2005,950\n 75.73,13.2,1000</coordinates>'
           '</LineString></Placemark></Document></kml>')
    r = client.post(f"{base}/drafts/{draft}/routes/import", json={"name": "From KML", "format": "kml", "data": kml})
    assert r.status_code == 201, r.text
    d = client.get(f"{base}/drafts/{draft}").json()
    assert d["routes"][0]["geometry"]["coordinates"][1] == [75.715, 13.2005]
    bad = client.post(f"{base}/drafts/{draft}/routes/import", json={"name": "x", "format": "kml", "data": "<kml/>"})
    assert bad.status_code == 422


def test_operator_can_draft_but_not_publish(client, make):  # doc 11: config.publish is site lead only
    site = make.site()
    login_as(client, make, "operator", site)
    base = f"/app/v1/sites/{site.id}/config"
    draft = client.post(f"{base}/drafts")
    assert draft.status_code == 201
    assert client.post(f"{base}/drafts/{draft.json()['draft_id']}/publish").status_code == 403


def test_guide_cannot_touch_the_map(client, make):
    site = make.site()
    login_as(client, make, "guide", site)
    assert client.post(f"/app/v1/sites/{site.id}/config/drafts").status_code == 403
