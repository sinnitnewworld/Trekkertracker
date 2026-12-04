"""Offline map packs (PRD D72, TRD T-UI-3, T-UI-6): cutting the site's area out of a world base map, terrain tiles,
serving them from the station with no internet, and placing drone sightings on the terrain."""
import gzip
import io
import json
import uuid

import numpy as np
from PIL import Image
from pmtiles.reader import MmapSource, Reader
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer

from tt_server import maps
from tt_server.perception.georef import Pose, place

from .conftest import build_published_site, login_as

BBOX = (75.68, 13.18, 75.75, 13.22)


def world(path, bbox=(75.0, 12.5, 76.5, 14.0), zooms=range(0, 15)):
    """A small stand-in for the Protomaps world build: gzip'd 'tiles' that say which tile they are."""
    tiles = []
    for z in zooms:
        for x, y in maps.tiles_in(bbox, z):
            tiles.append((zxy_to_tileid(z, x, y), gzip.compress(f"{z}/{x}/{y}".encode())))
    with open(path, "wb") as f:
        w = Writer(f)
        for tid, data in sorted(tiles):
            w.write_tile(tid, data)
        w.finalize({"tile_type": TileType.MVT, "tile_compression": Compression.GZIP, "min_lon_e7": 750000000,
                    "min_lat_e7": 125000000, "max_lon_e7": 765000000, "max_lat_e7": 140000000, "center_zoom": 10,
                    "center_lon_e7": 757000000, "center_lat_e7": 132000000},
                   {"vector_layers": [{"id": "roads"}], "name": "test world"})
    return len(tiles)


def test_extract_keeps_only_the_area_and_zooms(tmp_path):
    src = tmp_path / "world.pmtiles"
    world(src)
    with open(src, "rb") as f:
        info = maps.extract(MmapSource(f), tmp_path / "out.pmtiles", BBOX, minzoom=9, maxzoom=14)
    assert info["tiles"] == maps.count_tiles(BBOX, 9, 14) and info["maxzoom"] == 14
    with open(tmp_path / "out.pmtiles", "rb") as f:
        r = Reader(MmapSource(f))
        h = r.header()
        assert (h["min_zoom"], h["max_zoom"], h["tile_compression"]) == (9, 14, Compression.GZIP)
        x, y = maps.lonlat_to_tile(75.715, 13.2, 12)
        assert gzip.decompress(r.get(12, x, y)) == f"12/{x}/{y}".encode()
        assert r.get(8, *maps.lonlat_to_tile(75.715, 13.2, 8)) is None  # no country-level zooms
        assert r.get(12, x + 20, y) is None  # nothing outside the area
        assert r.metadata()["attribution"] == maps.ATTRIBUTION_OSM


def test_extract_refuses_an_area_too_big(tmp_path):
    src = tmp_path / "world.pmtiles"
    world(src, zooms=range(0, 3))
    with open(src, "rb") as f:
        try:
            maps.extract(MmapSource(f), tmp_path / "o.pmtiles", (70.0, 10.0, 80.0, 20.0), minzoom=9, maxzoom=15)
            raise AssertionError("should refuse")
        except maps.PackError as e:
            assert "tiles" in str(e)


def test_terrarium_round_trip_and_dem_sampling(tmp_path):
    h = np.array([[1234.5, 0.0], [-20.25, 8848.0]])
    img = np.asarray(Image.open(io.BytesIO(maps.terrarium_png(h)))).astype(float)
    back = img[..., 0] * 256 + img[..., 1] + img[..., 2] / 256 - 32768
    assert np.allclose(back, h, atol=0.01)
    maps.write_dem(tmp_path / "d.tif", maps.sample_heights(BBOX, 200), BBOX)
    dem = maps.Dem.load(tmp_path / "d.tif")
    assert 300 < dem.at(75.715, 13.2) < 2000
    assert dem.at(80.0, 13.2) is None  # outside


def test_copernicus_tile_names():
    urls = maps.copernicus_tiles((75.9, 12.9, 76.1, 13.1))
    assert len(urls) == 4
    assert urls[0].endswith("Copernicus_DSM_COG_10_N12_00_E075_00_DEM.tif")
    assert maps.copernicus_tiles((-0.5, -0.5, -0.4, -0.4))[0].endswith("_S01_00_W001_00_DEM.tif")


def test_newest_basemap_build_is_found():
    from datetime import UTC, datetime
    tried = []

    def probe(u):
        tried.append(u)
        if "20261204" in u:
            raise OSError("not yet")
    assert maps.latest_basemap_url(datetime(2026, 12, 4, tzinfo=UTC), probe).endswith("/20261203.pmtiles")
    assert len(tried) == 2


def test_pack_build_serve_and_readiness(client, make, db, tmp_path):
    site = make.site()
    login_as(client, make, "site_lead", site)
    base = f"/app/v1/sites/{site.id}/map-pack"
    assert client.post(f"{base}/build", json={}).status_code == 422  # no published map yet
    build_published_site(client, site.id)
    assert client.get(base).json() == {"status": {"state": "none"}, "manifest": None, "base": None}

    src = tmp_path / "world.pmtiles"
    world(src)
    dem = tmp_path / "dem.tif"
    bbox = maps.site_bbox(db, site.id)
    maps.write_dem(dem, maps.sample_heights(bbox, 200), bbox)
    man = maps.build(db, site.id, basemap_url=str(src), dem_from=dem, assets=False, maxzoom=14)
    assert man["has_basemap"] and man["has_terrain"] and man["size_bytes"] > 0
    assert maps.ATTRIBUTION_OSM in man["attribution"] and "Copernicus" in man["attribution"]
    assert {p.name for p in maps.pack_dir(site.id).iterdir()} >= {"basemap.pmtiles", "terrain.pmtiles", "dem.tif",
                                                                   "manifest.json", "status.json"}
    got = client.get(base).json()
    assert got["status"]["state"] == "ready" and got["manifest"]["bbox"] == list(bbox)

    x, y = maps.lonlat_to_tile(75.715, 13.2, 13)
    t = client.get(f"{base}/tiles/basemap/13/{x}/{y}")
    assert t.status_code == 200 and t.headers["content-encoding"] == "gzip"
    assert t.content == f"13/{x}/{y}".encode()  # the test client undoes the gzip, as a browser does
    assert client.get(f"{base}/tiles/basemap/13/{x + 50}/{y}").status_code == 204
    assert client.get(f"{base}/tiles/basemap/5/0/0").status_code == 204
    terr = client.get(f"{base}/tiles/terrain/12/{maps.lonlat_to_tile(75.715, 13.2, 12)[0]}/"
                      f"{maps.lonlat_to_tile(75.715, 13.2, 12)[1]}")
    assert terr.status_code == 200 and terr.headers["content-type"] == "image/png"
    x0, y0 = maps.lonlat_to_tile(bbox[0], bbox[3], 12)  # just outside the area: drawn from the elevation file
    assert client.get(f"{base}/tiles/terrain/12/{x0 - 1}/{y0 - 1}").headers["content-type"] == "image/png"
    assert client.get(f"{base}/tiles/terrain/12/{x0 - 40}/{y0}").status_code == 204  # far away: nothing
    assert client.get(f"{base}/tiles/other/1/0/0").status_code == 404
    assert client.get(f"{base}/fonts/Noto Sans Regular/0-255.pbf").content == b""  # not packed: empty, map still draws
    assert client.get(f"{base}/fonts/..%2F..%2Fetc/0-255.pbf").content in (b"", b'{"detail":"Not Found"}')
    assert client.get(f"{base}/fonts/Noto Sans Regular/..%2F..%2Fmanifest.pbf").content in (b"", b'{"detail":"Not Found"}')
    assert client.get(f"{base}/sprites/../../manifest.json").status_code == 404

    # another site's staff can't read this pack
    other = make.site("Other")
    login_as(client, make, "operator", other)
    assert client.get(base).status_code == 403
    assert client.get(f"{base}/tiles/basemap/13/{x}/{y}").status_code == 403


def test_build_request_goes_to_the_background_process(client, make, db, monkeypatch):
    site = make.site()
    login_as(client, make, "site_lead", site)
    build_published_site(client, site.id)
    r = client.post(f"/app/v1/sites/{site.id}/map-pack/build", json={"basemap": False})
    assert r.status_code == 202 and r.json()["state"] == "requested"
    assert client.post(f"/app/v1/sites/{site.id}/map-pack/build", json={}).status_code == 409
    calls = []
    monkeypatch.setattr(maps, "build", lambda db_, sid, **kw: calls.append((sid, kw)))
    maps.process_requests(db)
    assert calls == [(site.id, {"basemap": False, "terrain": True, "bbox": None})]
    login_as(client, make, "operator", site)
    assert client.post(f"/app/v1/sites/{site.id}/map-pack/build", json={}).status_code == 403


def test_failed_build_keeps_the_old_pack_and_says_why(client, make, db, tmp_path):
    site = make.site()
    login_as(client, make, "site_lead", site)
    build_published_site(client, site.id)
    maps.build_sample(db, site.id)
    first = maps.manifest(site.id)
    assert first["sample"] and not first["has_basemap"]
    try:
        maps.build(db, site.id, basemap_url=str(tmp_path / "missing.pmtiles"), terrain=False)
    except OSError:
        pass
    assert maps.manifest(site.id) == first
    st = maps.status(site.id)
    assert st["state"] == "failed" and "missing.pmtiles" in st["error"]


def test_sightings_on_a_hillside_land_on_the_terrain(tmp_path):
    """A camera 45° down at 100 m above take-off, looking east at a slope rising 1 m per 10 m: the flat-ground
    answer is 100 m away; on the slope the ray meets the ground sooner."""
    lat, lon = 13.2, 75.716
    bbox = (lon - 0.01, lat - 0.01, lon + 0.01, lat + 0.01)
    lons = np.linspace(bbox[0], bbox[2], 400)
    east_m = (lons - lon) * 111_320 * np.cos(np.radians(lat))
    heights = np.tile(np.maximum(east_m, 0) * 0.1 + 500, (400, 1))
    maps.write_dem(tmp_path / "d.tif", heights, bbox)
    terrain = maps.DemTerrain(maps.Dem.load(tmp_path / "d.tif"), lat, lon)
    box = (470, 200, 490, 270)
    pose = Pose(lat, lon, 100, 90, -45)
    flat = place(box, 960, 540, pose=pose, lens={"hfov_deg": 82})
    hill = place(box, 960, 540, pose=pose, lens={"hfov_deg": 82}, terrain=terrain)
    from tt_server.perception.georef import distance_m
    assert abs(distance_m(lat, lon, flat.lat, flat.lon) - 100) < 1
    assert abs(distance_m(lat, lon, hill.lat, hill.lon) - 100 / 1.1) < 3  # s = 100 - 0.1 s


def test_manifest_is_plain_json(client, make, db):
    site = make.site()
    login_as(client, make, "site_lead", site)
    build_published_site(client, site.id)
    maps.build_sample(db, site.id)
    raw = json.loads((maps.pack_dir(site.id) / "manifest.json").read_text())
    assert raw["sources"][0]["source"].startswith("sample")


# ------------------------------------------------------------------ trail catalogue (D73)

def test_catalogue_is_sound():
    from tt_server import catalogue
    d = catalogue.data()
    orgs = {o["id"] for o in d["organisers"]}
    assert len(d["trails"]) >= 30 and len(orgs) >= 15 and len(orgs) == len(d["organisers"])
    assert len({t["id"] for t in d["trails"]}) == len(d["trails"])
    for o in d["organisers"]:
        assert o.get("website") or o.get("listing"), o["id"]  # where the list came from
        assert any(o["id"] in t["organisers"] for t in d["trails"]), o["id"]  # every organiser runs a listed trail
    for t in d["trails"]:
        assert t["organisers"] and set(t["organisers"]) <= orgs, t["id"]
        assert t["sources"], t["id"]
        for p in t["points"]:
            assert 6 < p["lat"] < 37 and 68 < p["lon"] < 98, (t["id"], p)  # inside India's extent
            assert p["source"], (t["id"], p)
        if t["points"]:
            w, s, e, n = catalogue.bbox(t)
            assert e - w < 1 and n - s < 1  # a trail's pack stays small


def test_plan_a_trek_from_the_catalogue(client, make, db, tmp_path):
    site = make.site()
    login_as(client, make, "site_lead", site)
    cfg = build_published_site(client, site.id)
    base = f"/app/v1/sites/{site.id}/catalogue"
    cat = client.get(base).json()
    kud = next(t for t in cat["trails"] if t["id"] == "kudremukh")
    assert kud["route"] is None and kud["map_pack"]["manifest"] is None and "bikat" in kud["organisers"]

    # link the trail to a route on this site's map
    rid = cfg["routes"][0]["stable_id"]
    assert client.put(f"{base}/trails/kudremukh/route", json={"route_id": str(uuid.uuid4())}).status_code == 422
    assert client.put(f"{base}/trails/kudremukh/route", json={"route_id": rid}).status_code == 200
    kud = next(t for t in client.get(base).json()["trails"] if t["id"] == "kudremukh")
    assert kud["route"]["route_id"] == rid

    # schedule from the list: organiser, trail, group size
    body = {"route_id": rid, "start_date": "2027-01-10", "start_time": "06:30", "expected_duration_min": 480}
    bad = client.post(f"/app/v1/sites/{site.id}/treks", json={**body, "plan": {"organiser_id": "indiahikes",
                                                                              "trail_id": "kudremukh", "group_size": 12}})
    assert bad.status_code == 422  # that organiser doesn't list that trail
    ok = client.post(f"/app/v1/sites/{site.id}/treks", json={**body, "plan": {"organiser_id": "bikat",
                                                                             "trail_id": "kudremukh", "group_size": 12}})
    assert ok.status_code == 201 and ok.json()["plan"]["group_size"] == 12
    assert client.post(f"/app/v1/sites/{site.id}/treks", json={**body, "plan": {"organiser_id": "bikat",
                       "trail_id": "kudremukh", "group_size": 0}}).status_code == 422

    # the trail's own map pack
    assert client.post(f"{base}/trails/hampta-pass/map-pack/build", json={}).status_code == 422  # no known points
    assert client.post(f"{base}/trails/../../x/map-pack/build", json={}).status_code == 404
    r = client.post(f"{base}/trails/kudremukh/map-pack/build", json={})
    assert r.status_code == 202 and r.json()["state"] == "requested"
    from tt_server import catalogue
    maps.build_sample(db, maps.trail_key("kudremukh"), bbox=catalogue.bbox(catalogue.trail("kudremukh")))
    info = client.get(f"{base}/trails/kudremukh/map-pack").json()
    assert info["manifest"]["sample"] and info["base"].endswith("/catalogue/trails/kudremukh/map-pack")
    x, y = maps.lonlat_to_tile(75.26855, 13.12951, 12)
    t = client.get(f"{base}/trails/kudremukh/map-pack/tiles/terrain/12/{x}/{y}")
    assert t.status_code == 200 and t.headers["content-type"] == "image/png"
    assert client.get(f"{base}/trails/nowhere/map-pack/tiles/terrain/12/{x}/{y}").status_code == 404

    login_as(client, make, "operator", site)  # operators can plan but not link routes or make packs
    assert client.get(base).status_code == 200
    assert client.put(f"{base}/trails/kudremukh/route", json={"route_id": rid}).status_code == 403
    assert client.post(f"{base}/trails/kudremukh/map-pack/build", json={}).status_code == 403
