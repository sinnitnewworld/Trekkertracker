"""Drones and video (R1 step 7): profiles, patrol start checks, stream keys, planner, video pipeline, placement,
.SRT re-placement, uploads, zone checks and drone-based rules."""
import base64
import shutil
import subprocess
import time
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select

from tt_server.aerial.profiles import profile_for
from tt_server.models.operations import Alert, Drone, Observation, Upload, VideoSource
from tt_server.models.platform import Site
from tt_server.perception import srt
from tt_server.perception.detector import (
    Detection, Frame, MarkerDetector, ModelEntry, ModelError, ScriptedDetector, check_release, get_detector)
from tt_server.perception.georef import Pose, distance_m, footprint, place
from tt_server.perception.pipeline import Pipeline
from tt_server.perception.tracker import IouTracker
from tt_server.perception.uploads import process_queued

from .conftest import build_published_site, login_as

FFMPEG = shutil.which("ffmpeg") is not None


@pytest.fixture(autouse=True)
def daylight(monkeypatch):
    """Zone status uses the real clock for the night rule; these tests run at any hour, so it is always day here.
    The night rule has its own test (test_night_blocks_drone_without_thermal, test_operations)."""
    import tt_server.perception.zones as zones
    monkeypatch.setattr(zones, "is_night", lambda *a, **k: False)
W, H = 960, 540


def blank(t: float) -> Frame:
    return Frame(W, H, bytes(W * H * 3), t=t, arrived=time.time())


def twice(dets: list[Detection]) -> ScriptedDetector:
    """The same detections in two frames: one frame never counts (tracker.py), two a second apart do."""
    return ScriptedDetector([dets, dets])


def seen_at(t: float) -> list[Frame]:
    return [blank(t - 1.1), blank(t)]


def flyable_site(client, make, db, model="Potensic Atom 2", **drone):
    site = make.site()
    site.settings = {"area_permission": {"ref": "AP-1", "valid_until": (datetime.now(UTC) + timedelta(days=30))
                                         .isoformat()}}
    db.commit()
    login_as(client, make, "site_lead", site)
    cfg = build_published_site(client, site.id)
    d = Drone(site_id=site.id, label="Drone 1", model=model,
              capability_profile=profile_for(model), **drone)
    db.add(d)
    db.commit()
    login_as(client, make, "pilot", site)
    return site, cfg, d


GOOD = {"rain": "none", "wind_ms": 3, "temp_c": 22}


def start(client, site, d, **kw):
    body = {"drone_id": str(d.id), "battery_pct": 90, "conditions": GOOD, **kw}
    return client.post(f"/app/v1/sites/{site.id}/patrols", json=body)


# ------------------------------------------------------------------ pure parts

SRT_NEW = """1
00:00:00,000 --> 00:00:00,033
<font size="28">FrameCnt: 1, DiffTime: 33ms
2026-12-03 10:00:00.000
[iso: 100] [shutter: 1/1000.0] [fnum: 2.8] [ev: 0] [focal_len: 24.00] [latitude: 13.200000] [longitude: 75.716000] [rel_alt: 50.000 abs_alt: 950.000] [gb_yaw: 90.0 gb_pitch: -90.0 gb_roll: 0.0] </font>

2
00:00:01,000 --> 00:00:01,033
<font size="28">FrameCnt: 31, DiffTime: 33ms
2026-12-03 10:00:01.000
[latitude: 13.200100] [longitude: 75.716000] [rel_alt: 52.000 abs_alt: 952.000] [gb_yaw: 100.0 gb_pitch: -90.0 gb_roll: 0.0] </font>
"""

SRT_OLD = """1
00:00:00,000 --> 00:00:01,000
HOME(75.7000,13.2000) 2026.12.03 10:00:00
GPS(75.7160,13.2000,18) ISO:100 Shutter:60 EV:0 Fnum:F2.8 BAROMETER:48.5
"""


def test_srt_parses_both_formats_and_interpolates():
    pts = srt.parse(SRT_NEW, "Asia/Kolkata")
    assert len(pts) == 2 and pts[0].lat == 13.2 and pts[0].alt_rel == 50 and pts[0].gimbal_pitch == -90
    assert pts[0].t == datetime(2026, 12, 3, 4, 30, tzinfo=UTC)  # 10:00 IST
    mid = srt.at_offset(pts, 0.5)
    assert abs(mid.lat - 13.20005) < 1e-9 and abs(mid.alt_rel - 51) < 1e-9 and abs(mid.gimbal_yaw - 95) < 1e-9
    assert srt.at_time(pts, datetime(2026, 12, 3, 4, 30, 1, tzinfo=UTC)).lat == 13.2001
    assert srt.at_offset(pts, 9) is None  # beyond the file
    old = srt.parse(SRT_OLD, "Asia/Kolkata")
    assert old[0].lon == 75.716 and old[0].lat == 13.2 and old[0].alt_rel == 48.5
    assert srt.missing_fields(old) == ["yaw", "gimbal_pitch"]


def test_placement_methods_and_error_radius():
    lens = {"hfov_deg": 82}
    box = (470, 200, 490, 270)  # bottom-centre at (480, 270): the middle of the frame
    fine = place(box, W, H, pose=Pose(13.2, 75.716, 50, 0, -90), lens=lens)
    assert fine.quality == "fine" and fine.method == "telemetry" and fine.error_radius_m < 5
    assert distance_m(13.2, 75.716, fine.lat, fine.lon) < 0.5
    oblique = place(box, W, H, pose=Pose(13.2, 75.716, 50, 90, -45), lens=lens)
    assert abs(distance_m(13.2, 75.716, oblique.lat, oblique.lon) - 50) < 1  # 45° down from 50 m: 50 m east
    nadir = place(box, W, H, pose=Pose(13.2, 75.716, 50, None, None), lens=lens)
    assert nadir.quality == "coarse" and nadir.method == "nadir" and nadir.error_radius_m > 40
    ins = place(box, W, H, pose=None, lens=lens, instruction={"alt_m": 60, "pitch_deg": -45, "lat": 13.2,
                                                             "lon": 75.716})
    assert ins.method == "instruction" and ins.quality == "coarse" and ins.error_radius_m > 100
    assert place(box, W, H, pose=None, lens=lens) is None
    poly = footprint(Pose(13.2, 75.716, 50, 0, -30), W, H, lens, 150)
    assert poly[0] == poly[-1] and max(distance_m(13.2, 75.716, la, lo) for lo, la in poly) <= 150.5


def test_marker_detector_and_tracker_keep_ids():
    def frame_with_box(x):
        rgb = bytearray(W * H * 3)
        for y in range(200, 260):
            for xx in range(x, x + 30):
                rgb[(y * W + xx) * 3] = 230
        return Frame(W, H, bytes(rgb), t=0)
    det = MarkerDetector()
    tr = IouTracker()
    ids = []
    for x in (100, 104, 108):
        found = tr.update(det.infer([frame_with_box(x)])[0])
        assert len(found) == 1 and abs(found[0].bbox[0] - x) <= 2
        ids.append(found[0].track_id)
    assert len(set(ids)) == 1


def test_licence_gate_for_release_builds(tmp_path):
    good = ModelEntry("person-a", "1", "a.onnx", 640, ["person"], "Apache-2.0", "0" * 64)
    bad = ModelEntry("person-b", "1", "b.onnx", 640, ["person"], "AGPL-3.0", "0" * 64)
    test = ModelEntry("test-marker", "1", "-", 0, ["person"], "MIT", "0" * 64)
    assert check_release([good], release=True) == []
    problems = check_release([good, bad, test], release=True)
    assert any("AGPL-3.0" in p for p in problems) and any("test-only" in p for p in problems)
    assert check_release([bad], release=False) == []
    with pytest.raises(ModelError):
        get_detector("test-marker", release=True)


# ------------------------------------------------------------------ patrol start (T-DRN-7, T-TD-8, T-WX-1, D34)


def test_patrol_start_checks(client, make, db):
    site, cfg, atom = flyable_site(client, make, db)
    r = start(client, site, atom, conditions={"rain": "none", "wind_ms": 12, "temp_c": 20})
    assert r.status_code == 423 and r.json()["code"] == "patrol_start_blocked" and "Wind 12" in r.json()["detail"]
    assert start(client, site, atom, conditions=None).status_code == 423  # no weather, no fresh forecast
    assert start(client, site, atom, battery_pct=None).json()["title"].startswith("Enter the battery")
    # Avata (micro): needs UIN and pilot certificate; with goggles also an observer.
    avata = Drone(site_id=site.id, label="Avata", model="DJI Avata 360",
                  capability_profile=profile_for("DJI Avata 360"))
    db.add(avata)
    db.commit()
    assert "registration" in start(client, site, avata).json()["title"]
    avata.registration_ref, avata.permission_valid_until = "UIN-1", datetime.now(UTC) + timedelta(days=90)
    db.commit()
    assert "certificate" in start(client, site, avata).json()["title"]
    client.put(f"/app/v1/sites/{site.id}/pilots/me", json={"rpc_ref": "RPC-9",
                                                          "valid_until": (datetime.now(UTC) + timedelta(days=90)).isoformat()})
    assert "observer" in start(client, site, avata, goggles=True).json()["title"]
    ok = start(client, site, avata, goggles=True, observer_name="Observer A")
    assert ok.status_code == 201, ok.text
    body = ok.json()
    assert body["rtmp_url"].startswith("rtmp://") and f"live/{body['video_source_id']}" in body["rtmp_url"]
    assert body["qr_svg"].startswith("data:image/svg+xml") and body["stream_key"] in body["srt_url"]
    assert any("cautious defaults" in w for w in body["warnings"])
    assert start(client, site, avata, goggles=True, observer_name="A").json()["code"] == "drone_busy"
    # No-fly blocks; area permission expiry blocks.
    login_as(client, make, "operator", site)
    client.post(f"/app/v1/sites/{site.id}/no-fly", json={"reason": "weather", "note": "Storm"})
    login_as(client, make, "pilot", site)
    assert start(client, site, atom).json()["detail"] == "Storm"
    s = db.get(Site, site.id)
    s.settings = {"area_permission": {"ref": "AP-1", "valid_until": "2020-01-01T00:00:00+00:00"}}
    db.commit()
    assert "permission to fly" in start(client, site, atom).json()["title"]


def test_night_blocks_drone_without_thermal(client, make, db):
    site, cfg, atom = flyable_site(client, make, db)
    now = datetime.now(UTC)
    lon = ((-(now.hour + now.minute / 60) * 15 + 180) % 360) - 180  # local solar midnight
    s = db.get(Site, site.id)
    s.settings = {**s.settings, "base": {"lat": 0.0, "lon": lon}}
    db.commit()
    r = start(client, site, atom)
    assert r.status_code == 423 and "after dusk" in r.json()["title"]


def test_media_auth_hook_publish_and_read(client, make, db):
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    path = f"live/{body['video_source_id']}"

    def auth(**kw):
        return client.post("/media/auth", json={"ip": "192.168.1.20", "protocol": "rtmp", **kw}).status_code
    assert auth(action="publish", path=path, user="pilot", password=body["stream_key"]) == 200
    assert auth(action="publish", path=path, user="pilot", password="wrong") == 401
    # Junk is refused cleanly (VAPT 2026-12: a JSON list or string was a server error).
    assert [client.post("/media/auth", json=j).status_code for j in ([], "x", 1)] == [400, 400, 400]
    from tt_server.config import get_settings
    tok = get_settings().media_read_token
    assert auth(action="read", path=path, user="station", password=tok) == 401  # not from this machine
    assert client.post("/media/auth", json={"action": "read", "path": path, "user": "station", "password": tok,
                                            "ip": "127.0.0.1"}).status_code == 200
    # The installer's container network counts as this machine only when configured.
    s = get_settings()
    s.media_reader_networks = "127.0.0.0/8,172.31.250.0/24"
    try:
        assert client.post("/media/auth", json={"action": "read", "path": path, "user": "station", "password": tok,
                                                "ip": "172.31.250.7"}).status_code == 200
        assert auth(action="read", path=path, user="station", password=tok) == 401
    finally:
        s.media_reader_networks = "127.0.0.0/8,::1/128"
    # The drone's short address: no password, works only while this drone's patrol is active.
    short = body["short_rtmp_url"]
    code = short.rsplit("/", 1)[-1]
    assert len(code) == 8 and len(short) < 50 and ":1935" not in short
    assert auth(action="publish", path=f"live/{code}") == 200
    assert auth(action="publish", path="live/abcdefgh") == 401  # not a drone's code
    # A pilot page that lost the start response can ask for it again.
    got = client.get(f"/app/v1/sites/{site.id}/patrols/{body['patrol_id']}/short-address").json()
    assert got["short_rtmp_url"] == short and got["qr_svg"].startswith("data:image/svg+xml")
    client.post(f"/app/v1/sites/{site.id}/patrols/{body['patrol_id']}/end")
    assert auth(action="publish", path=path, user="pilot", password=body["stream_key"]) == 401  # key revoked
    assert auth(action="publish", path=f"live/{code}") == 401  # no active patrol
    # The same drone keeps the same short address on its next flight.
    again = start(client, site, atom).json()
    assert again["short_rtmp_url"] == short
    assert auth(action="publish", path=f"live/{code}") == 200


def test_whep_playback_calls_media_server_off_the_event_loop(client, make, db, monkeypatch):
    """The media server checks each viewer by calling back into this app (`/media/auth`). The playback request must
    not block the event loop while it waits, or that check times out and the dashboard gets 502 (seen on a Mac)."""
    import asyncio

    import tt_server.api.aerial as aerial
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    code = body["short_rtmp_url"].rsplit("/", 1)[-1]
    calls = []

    def fake_whep_post(url, offer, auth):
        try:
            asyncio.get_running_loop()
            on_loop = True
        except RuntimeError:
            on_loop = False
        calls.append((url.split("/live/", 1)[1].removesuffix("/whep"), on_loop, offer))
        return b"v=0 answer" if url.endswith(f"live/{code}/whep") else None  # only the short address is live
    monkeypatch.setattr(aerial, "_whep_post", fake_whep_post)
    login_as(client, make, "site_lead", site)
    url = f"/app/v1/sites/{site.id}/video-sources/{body['video_source_id']}/whep"
    r = client.post(url, content=b"v=0 offer", headers={"Content-Type": "application/sdp"})
    assert r.status_code == 201 and r.content == b"v=0 answer"
    assert [c[0] for c in calls] == [body["video_source_id"], code]  # long address first, then the drone's short one
    assert not any(c[1] for c in calls), "the media server was called on the event loop"
    assert all(c[2] == b"v=0 offer" for c in calls)
    monkeypatch.setattr(aerial, "_whep_post", lambda *a: None)
    assert client.post(url, content=b"v=0 offer", headers={"Content-Type": "application/sdp"}).status_code == 502


def test_media_server_offers_webrtc_over_tcp_too():
    """Browsers that can't reach the station over UDP (Docker Desktop on a Mac) still get the video, over TCP."""
    from tt_server.vision import mediamtx_config
    cfg = mediamtx_config()
    assert "webrtcLocalUDPAddress: :8189" in cfg and "webrtcLocalTCPAddress: :8189" in cfg


# ------------------------------------------------------------------ planner, scans and zone checks


def _scan(client, site, patrol_id, at_point=True):
    nxt = client.get(f"/app/v1/sites/{site.id}/planner/next", params={"patrol_id": patrol_id}).json()
    ins = nxt["instruction"]
    r = client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ins['instruction_id']}/start",
                    json={"at_instructed_point": at_point})
    assert r.status_code == 200, r.text
    return ins


def test_planner_scan_counts_unique_tracks_and_writes_zone_check(client, make, db):
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    ins = _scan(client, site, body["patrol_id"])
    assert ins["alt_m"] == 60 and ins["pitch_deg"] == -45 and ins["battery"]["minutes_left"] > 20
    assert len(ins["target"]) == 2
    # Two people walking, seen over three frames: two tracks, not six detections.
    a, b = (100, 100, 140, 200), (600, 300, 640, 400)
    script = [[Detection("person", 0.9, a), Detection("person", 0.8, b)],
              [Detection("person", 0.9, (104, 100, 144, 200)), Detection("person", 0.8, (603, 300, 643, 400))],
              [Detection("person", 0.9, (108, 100, 148, 200)), Detection("person", 0.3, (606, 300, 646, 400))]]
    pipe = Pipeline(db, uuid.UUID(body["video_source_id"]), ScriptedDetector(script))
    now = time.time()
    msgs = pipe.process([blank(now), blank(now + 1.1), blank(now + 2.2)])
    time.sleep(max(0.0, now + 2.3 - time.time()))  # the scan ends after the last frame
    assert [len(m["boxes"]) for m in msgs] == [2, 2, 2] and all(b["approximate"] for b in msgs[0]["boxes"])
    obs = db.scalars(select(Observation).where(Observation.video_source_id == uuid.UUID(body["video_source_id"]))).all()
    assert {o.placement for o in obs} == {"instruction"} and all(o.geo_quality == "coarse" for o in obs)
    assert all(str(o.zone_id) == str(ins["zone_id"]) for o in obs) and obs[0].evidence_id is not None
    done = client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ins['instruction_id']}/done",
                       json={"coverage": "whole"}).json()
    assert done["zone_check"]["people_count"] == 2 and done["zone_check"]["coverage_fraction"] == 1.0
    zones = {z["zone_id"]: z for z in client.get(f"/app/v1/sites/{site.id}/zones").json()}
    assert zones[ins["zone_id"]]["last_count"] == 2
    # The next instruction goes to a zone that hasn't been checked.
    nxt = client.get(f"/app/v1/sites/{site.id}/planner/next", params={"patrol_id": body["patrol_id"]}).json()
    assert nxt["instruction"]["zone_id"] != ins["zone_id"]


def test_pilot_elsewhere_is_not_counted(client, make, db):
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    ins = _scan(client, site, body["patrol_id"], at_point=False)
    Pipeline(db, uuid.UUID(body["video_source_id"]), twice([Detection("person", 0.9, (400, 200, 440, 300))])
             ).process(seen_at(time.time()))
    o = db.scalars(select(Observation).where(Observation.video_source_id == uuid.UUID(body["video_source_id"]))).one()
    assert o.geo_quality == "none" and o.zone_id is None
    r = client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ins['instruction_id']}/done", json={}).json()
    assert r["zone_check"] is None and "Tag the zone" in r["note"]
    tag = client.post(f"/app/v1/sites/{site.id}/zones/{ins['zone_id']}/manual-check", json={
        "video_source_id": body["video_source_id"], "from": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
        "to": datetime.now(UTC).isoformat(), "coverage": "part"})
    assert tag.status_code == 201 and tag.json()["people_count"] == 1 and tag.json()["coverage_fraction"] == 0.5


def test_person_seen_in_restricted_area_raises_critical(client, make, db):
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    ins = _scan(client, site, body["patrol_id"])
    pose = Pose(13.203, 75.716, 50, 0, -90)  # straight above the cliff-edge restricted area
    box = (470, 200, 490, 270)
    Pipeline(db, uuid.UUID(body["video_source_id"]), twice([Detection("person", 0.9, box)]),
             pose_at=lambda f: pose).process(seen_at(time.time()))
    o = db.scalars(select(Observation).where(Observation.video_source_id == uuid.UUID(body["video_source_id"]))).one()
    assert o.geo_quality == "fine"
    o.zone_id = uuid.UUID(ins["zone_id"])  # the cliff edge sits beside this zone's trail
    db.commit()
    client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ins['instruction_id']}/done", json={})
    a = db.scalars(select(Alert).where(Alert.site_id == site.id, Alert.rule == "A7")).one()
    assert a.severity == "critical" and "Cliff edge" in a.title and "from drone" in a.title


def test_instruction_placement_never_raises_restricted_alert(client, make, db):
    """A wide 'approximate position' radius must not trip the restricted-area rule (T-GEO-3)."""
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    ins = _scan(client, site, body["patrol_id"])
    Pipeline(db, uuid.UUID(body["video_source_id"]), twice([Detection("person", 0.9, (400, 200, 440, 300))])
             ).process(seen_at(time.time()))
    client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ins['instruction_id']}/done", json={})
    assert db.scalars(select(Alert).where(Alert.site_id == site.id, Alert.rule.in_(["A7", "A2"]))).all() == []


# ------------------------------------------------------------------ uploads, .SRT re-placement (T-TD-4)


def tus_upload(client, site, patrol_id, name, data: bytes, chunk=7):
    meta = ",".join(f"{k} {base64.b64encode(v.encode()).decode()}" for k, v in
                    {"patrol_id": str(patrol_id), "filename": name}.items())
    r = client.post(f"/app/v1/sites/{site.id}/uploads", headers={"Upload-Length": str(len(data)),
                                                                  "Upload-Metadata": meta, "Tus-Resumable": "1.0.0"})
    assert r.status_code == 201, r.text
    loc = r.headers["Location"]
    off = 0
    while off < len(data):
        part = data[off:off + chunk]
        p = client.patch(loc, content=part, headers={"Upload-Offset": str(off), "Tus-Resumable": "1.0.0",
                                                     "Content-Type": "application/offset+octet-stream"})
        assert p.status_code == 204, p.text
        off = int(p.headers["Upload-Offset"])
        if off == chunk:  # resume check: the server reports where to continue
            assert client.head(loc).headers["Upload-Offset"] == str(chunk)
            bad = client.patch(loc, content=b"x", headers={"Upload-Offset": "0", "Tus-Resumable": "1.0.0",
                                                           "Content-Type": "application/offset+octet-stream"})
            assert bad.status_code == 409
    return loc.rsplit("/", 1)[-1]


def _srt_around(t: datetime, lat: float, lon: float, seconds=6) -> str:
    local = t.astimezone(ZoneInfo("Asia/Kolkata"))
    out = []
    for i in range(seconds + 1):
        ts = (local + timedelta(seconds=i)).strftime("%Y-%m-%d %H:%M:%S.000")
        out.append(f"{i + 1}\n00:00:{i:02d},000 --> 00:00:{i:02d},033\n<font size=\"28\">FrameCnt: {i * 30 + 1}\n"
                   f"{ts}\n[latitude: {lat}] [longitude: {lon}] [rel_alt: 40.000 abs_alt: 940.000] "
                   f"[gb_yaw: 0.0 gb_pitch: -90.0 gb_roll: 0.0] </font>\n")
    return "\n".join(out)


def test_srt_upload_replaces_live_detections_and_keeps_history(client, make, db):
    site, cfg, avata = flyable_site(client, make, db, model="DJI Avata 360", registration_ref="UIN-2",
                                    permission_valid_until=datetime.now(UTC) + timedelta(days=30))
    client.put(f"/app/v1/sites/{site.id}/pilots/me", json={
        "rpc_ref": "RPC-1", "valid_until": (datetime.now(UTC) + timedelta(days=30)).isoformat()})
    body = start(client, site, avata).json()
    ins = _scan(client, site, body["patrol_id"])
    t0 = datetime.now(UTC).replace(microsecond=0)
    box = (470, 200, 490, 270)
    Pipeline(db, uuid.UUID(body["video_source_id"]), twice([Detection("person", 0.9, box)])
             ).process(seen_at(t0.timestamp() + 2))
    client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ins['instruction_id']}/done", json={})
    lon, lat = ins["target"]
    uid = tus_upload(client, site, body["patrol_id"], "DJI_0001.SRT",
                     _srt_around(t0, round(lat, 6), round(lon, 6)).encode())
    assert process_queued(db) == 1
    st = client.get(f"/app/v1/sites/{site.id}/uploads/{uid}").json()
    assert st["status"] == "done" and st["result"]["replaced"] == 1 and st["result"]["zone_checks_updated"] == 1
    o = db.scalars(select(Observation).where(Observation.video_source_id == uuid.UUID(body["video_source_id"]))).one()
    db.refresh(o)
    assert o.geo_quality == "fine" and o.placement == "telemetry" and o.error_radius_m < 5
    assert o.placement_history[0]["placement"] == "instruction" and o.placement_history[0]["geo_quality"] == "coarse"
    x, y = db.execute(select(func.ST_X(Observation.geom), func.ST_Y(Observation.geom)).where(
        Observation.id == o.id)).one()
    assert distance_m(lat, lon, y, x) < 1  # nadir above the target: placed right under the drone


def test_osv_upload_explains_it_cannot_be_analysed_yet(client, make, db):
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    uid = tus_upload(client, site, body["patrol_id"], "CAM_0001.OSV", b"0" * 20)
    process_queued(db)
    st = client.get(f"/app/v1/sites/{site.id}/uploads/{uid}").json()
    assert st["status"] == "failed" and "TQ8" in st["error"]


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg not installed")
def test_uploaded_video_with_srt_is_analysed_with_telemetry(client, make, db, tmp_path):
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    ins = _scan(client, site, body["patrol_id"])
    video = tmp_path / "DJI_0002.MP4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0x2a6b2a:s=640x360:d=3:r=10",
                    "-vf", "drawbox=x=300:y=140:w=30:h=40:color=red:t=fill", "-pix_fmt", "yuv420p", str(video)],
                   check=True)
    t0 = datetime.now(UTC).replace(microsecond=0) - timedelta(seconds=1)
    lon, lat = ins["target"]
    tus_upload(client, site, body["patrol_id"], "DJI_0002.SRT", _srt_around(t0, round(lat, 6), round(lon, 6)).encode(),
               chunk=4096)
    vid = tus_upload(client, site, body["patrol_id"], video.name, video.read_bytes(), chunk=64 * 1024)
    import tt_server.perception.uploads as up_mod
    up_mod.get_detector = lambda *a, **k: MarkerDetector()
    assert process_queued(db, limit=5) == 2
    client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ins['instruction_id']}/done", json={})
    st = client.get(f"/app/v1/sites/{site.id}/uploads/{vid}").json()
    assert st["status"] == "done", st
    assert st["result"]["frames"] == 6 and st["result"]["telemetry"] is True
    up = db.get(Upload, uuid.UUID(vid))
    obs = db.scalars(select(Observation).where(Observation.video_source_id == up.video_source_id)).all()
    assert obs and all(o.geo_quality == "fine" for o in obs) and len({o.track_id for o in obs}) == 1


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg not installed")
def test_live_boxes_within_one_second_of_frame_arrival(client, make, db, monkeypatch):
    """Acceptance for step 7 on this machine: analysis keeps up with a 5 fps live feed (frames dropped, not queued).
    5 fps is the GPU station's rate; a laptop processor runs at 1 (D74)."""
    from tt_server.config import get_settings
    monkeypatch.setattr(get_settings(), "live_fps", 5.0)
    site, cfg, atom = flyable_site(client, make, db)
    r = start(client, site, atom, video="capture",
              capture_input="lavfi:color=c=0x2a6b2a:s=1280x720:r=30,drawbox=x=600:y=300:w=40:h=60:color=red:t=fill")
    assert r.status_code == 201, r.text
    from tt_server.perception.frames import capture_args
    from tt_server.vision import run
    import tt_server.vision as vis
    vis.get_detector = lambda *a, **k: MarkerDetector()
    out = run(uuid.UUID(r.json()["video_source_id"]), capture_args(db.get(VideoSource, uuid.UUID(
        r.json()["video_source_id"])).capture_input), max_seconds=4)
    assert out["frames"] >= 10 and out["observations"] >= 1
    print("live run", out)
    assert out["latency_ms_p95"] < 1000, out


def test_overlay_websocket_delivers_boxes(client, make, db):
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    login_as(client, make, "operator", site)
    url = f"/app/v1/sites/{site.id}/video-sources/{body['video_source_id']}/overlay"
    with client.websocket_connect(url) as ws:
        time.sleep(0.2)
        Pipeline(db, uuid.UUID(body["video_source_id"]),
                 twice([Detection("person", 0.77, (400, 200, 440, 290))])).process(seen_at(time.time()))
        msg = ws.receive_json()
    assert msg["type"] == "overlay.frame" and msg["boxes"][0]["conf"] == 0.77 and msg["boxes"][0]["track_id"] == 1
    assert 0 < msg["boxes"][0]["bbox"][2] < 1  # normalised to the frame


def test_overlay_websocket_refuses_without_permission(client, make, db):
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    login_as(client, make, "guide", site)
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(
            f"/app/v1/sites/{site.id}/video-sources/{body['video_source_id']}/overlay") as ws:
        ws.receive_json()
    # An operator of another site can't watch this site's boxes through their own site's URL.
    other = make.site("Other site")
    login_as(client, make, "operator", other)
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(
            f"/app/v1/sites/{other.id}/video-sources/{body['video_source_id']}/overlay") as ws:
        ws.receive_json()


def test_map_has_routes_zones_and_patrol_target(client, make, db):
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    _scan(client, site, body["patrol_id"])
    Pipeline(db, uuid.UUID(body["video_source_id"]), twice([Detection("person", 0.9, (400, 200, 440, 300))])
             ).process(seen_at(time.time()))
    m = client.get(f"/app/v1/sites/{site.id}/map").json()
    assert len(m["observations"]) == 1 and m["observations"][0]["geo_quality"] == "coarse", m["observations"]
    assert all(z["status"] for z in m["zones"]), [z["status"] for z in m["zones"]]
    assert m["routes"][0]["geometry"]["type"] == "LineString" and len(m["zones"]) >= 3
    assert {a["kind"] for a in m["areas"]} == {"restricted", "allowed"} and len(m["checkpoints"]) == 2
    assert m["patrols"][0]["status"] == "scanning"


def test_crop_mask_drops_detections_on_app_controls():
    from tt_server.aerial.profiles import RELAY_MASKS
    from tt_server.perception.pipeline import in_mask
    m = RELAY_MASKS["dji_fly"]
    assert in_mask(Detection("person", 0.9, (10, 5, 40, 30)), W, H, m)  # top status bar
    assert not in_mask(Detection("person", 0.9, (400, 200, 440, 300)), W, H, m)


# ------------------------------------------------------------------ search for missing people, "fly here" leads


def _expect_everywhere(monkeypatch, cfg, n=3):
    """Every zone expects n people of one group now (the planner test sites have no bookings)."""
    import tt_server.perception.zones as zones
    gid = uuid.uuid4()
    monkeypatch.setattr(zones, "expected_presence", lambda db, site_id, now=None: {
        uuid.UUID(z["id"]): {"expected": n, "groups": [{"group_id": gid, "code": "G-1", "people": n,
                                                        "basis": "schedule"}]} for z in cfg["zones"]})


def _two_walkers(db, vs_id):
    script = [[Detection("person", 0.9, (100, 100, 140, 200)), Detection("person", 0.8, (600, 300, 640, 400))],
              [Detection("person", 0.9, (104, 100, 144, 200)), Detection("person", 0.8, (603, 300, 643, 400))]]
    now = time.time()
    Pipeline(db, vs_id, ScriptedDetector(script)).process([blank(now), blank(now + 1.1)])
    time.sleep(max(0.0, now + 1.2 - time.time()))  # the scan ends after the last frame


def test_short_count_keeps_pilot_on_zone_with_widening_search(client, make, db, monkeypatch):
    site, cfg, atom = flyable_site(client, make, db)
    _expect_everywhere(monkeypatch, cfg)
    body = start(client, site, atom).json()
    pid, vs = body["patrol_id"], uuid.UUID(body["video_source_id"])
    ins = _scan(client, site, pid)
    assert ins["kind"] == "scan" and ins["fly"] is None  # no station point set and nothing flown yet
    _two_walkers(db, vs)
    done = client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ins['instruction_id']}/done", json={}).json()
    res = done["result"]
    assert (res["seen"], res["expected"], res["missing"]) == (2, 3, 1)
    assert res["last_known"][0]["group_label"] == "G-1" and res["last_known"][0]["lon"] is None  # no GPS fix
    ring1 = done["search"]
    assert ring1["kind"] == "search" and ring1["zone_id"] == ins["zone_id"] and ring1["target"] == ins["target"]
    assert ring1["search"]["ring"] == 1 and ring1["search"]["radius_m"] == 50 and ring1["search"]["missing"] == 1
    pts = ring1["search"]["points"]
    assert [p["compass"] for p in pts] == ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    assert all(abs(distance_m(ins["target"][1], ins["target"][0], p["lat"], p["lon"]) - 50) < 1 for p in pts)
    # The planner keeps the pilot here: the next instruction is the search, not another zone.
    nxt = client.get(f"/app/v1/sites/{site.id}/planner/next", params={"patrol_id": pid}).json()["instruction"]
    assert nxt["instruction_id"] == ring1["instruction_id"]
    # Ring 1: one person seen. Ring 2 is twice as wide and says what ring 1 saw.
    r = client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ring1['instruction_id']}/start", json={})
    assert r.status_code == 200, r.text
    Pipeline(db, vs, twice([Detection("person", 0.9, (300, 300, 340, 400))])).process(seen_at(time.time()))
    r = client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ring1['instruction_id']}/done", json={}).json()
    assert r["ring"] == {"ring": 1, "people_seen": 1, "missing": 1} and r["stopped"] is None
    ring2 = r["search"]
    assert ring2["search"]["ring"] == 2 and ring2["search"]["radius_m"] == 100
    assert ring2["search"]["previous_ring_seen"] == 1 and ring2["scan_s"] > ring1["scan_s"]
    # Found them: the search ends and the planner moves on to another zone.
    f = client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ring2['instruction_id']}/found")
    assert f.status_code == 200 and f.json() == {"status": "found"}
    assert client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ring2['instruction_id']}/found"
                       ).status_code == 409
    nxt = client.get(f"/app/v1/sites/{site.id}/planner/next", params={"patrol_id": pid}).json()["instruction"]
    assert nxt["kind"] == "scan" and nxt["zone_id"] != ins["zone_id"]
    assert db.scalars(select(Alert).where(Alert.site_id == site.id, Alert.dedup_key.like("search_unresolved:%"))
                      ).all() == []


def test_search_stopped_or_out_of_battery_warns_control_room(client, make, db, monkeypatch):
    site, cfg, atom = flyable_site(client, make, db)
    _expect_everywhere(monkeypatch, cfg)
    body = start(client, site, atom).json()
    pid = body["patrol_id"]
    ins = _scan(client, site, pid)
    ring1 = client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ins['instruction_id']}/done",
                        json={}).json()["search"]
    assert ring1["search"]["missing"] == 3  # nobody seen at all
    # Battery down to 15 %: after this ring there is no time for a wider one.
    client.post(f"/app/v1/sites/{site.id}/patrols/{pid}/battery", json={"pct": 15})
    client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ring1['instruction_id']}/start", json={})
    r = client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ring1['instruction_id']}/done", json={}).json()
    assert r["search"] is None and "return and land" in r["stopped"]
    a = db.scalars(select(Alert).where(Alert.site_id == site.id, Alert.dedup_key.like("search_unresolved:%"))).one()
    assert a.rule == "A5" and "battery low" in a.title and "3 people still not seen" in a.title and a.geom is not None
    # A pilot stopping a search by hand also warns (same zone: the same alert is refreshed, not duplicated).
    client.post(f"/app/v1/sites/{site.id}/patrols/{pid}/battery", json={"pct": 100})
    nxt = client.get(f"/app/v1/sites/{site.id}/planner/next", params={"patrol_id": pid}).json()["instruction"]
    client.post(f"/app/v1/sites/{site.id}/planner/instructions/{nxt['instruction_id']}/start", json={})
    ring = client.post(f"/app/v1/sites/{site.id}/planner/instructions/{nxt['instruction_id']}/done",
                       json={}).json()["search"]
    s = client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ring['instruction_id']}/skip",
                    json={"reason": "Cloud came down"})
    assert s.status_code == 200
    db.expire_all()
    titles = [x.title for x in db.scalars(select(Alert).where(Alert.dedup_key.like("search_unresolved:%"),
                                                               Alert.site_id == site.id)).all()]
    assert any("Cloud came down" in t for t in titles)


def test_leads_show_possible_falls_with_bearing_and_take_pilot_answers(client, make, db):
    from tt_server.models.operations import DetectionLabel
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    pid, vs = body["patrol_id"], uuid.UUID(body["video_source_id"])
    ins = _scan(client, site, pid)
    # Seen lying in two looks, where the person model also sees a person: a fall alert. The unsure one far off was
    # seen once, with no person there: a card for the pilot to check, never an alert.
    lying, person = Detection("person_lying", 0.8, (100, 100, 200, 140)), Detection("person", 0.9, (105, 98, 196, 142))
    t = time.time()
    Pipeline(db, vs, ScriptedDetector([[lying, person],
                                       [lying, person, Detection("person_lying", 0.35, (600, 100, 700, 140))]])
             ).process([blank(t - 10), blank(t)])
    got = client.get(f"/app/v1/sites/{site.id}/patrols/{pid}/leads").json()
    assert got["from"]["from"] == "scan_point"
    kinds = sorted((x["kind"], x["type"]) for x in got["leads"])
    # The confident one raised a fall alert; the unsure one (below the alert threshold) still gets a card.
    assert kinds == [("alert", "fall"), ("observation", "fall")]
    for x in got["leads"]:
        assert x["fly"] is not None and 0 <= x["fly"]["bearing_deg"] < 360 and x["fly"]["compass"]
    alert_lead = next(x for x in got["leads"] if x["kind"] == "alert")
    obs_lead = next(x for x in got["leads"] if x["kind"] == "observation")
    url = f"/app/v1/sites/{site.id}/patrols/{pid}/leads"
    r = client.post(f"{url}/{obs_lead['id']}/answer", json={"kind": "observation", "answer": "not_here"})
    assert r.status_code == 201 and r.json()["label"] == "unsure"
    r = client.post(f"{url}/{alert_lead['id']}/answer", json={"kind": "alert", "answer": "found"})
    assert r.status_code == 201 and r.json()["label"] == "correct"
    assert client.get(url).json()["leads"] == []
    labs = db.scalars(select(DetectionLabel).where(DetectionLabel.site_id == site.id)).all()
    assert sorted(lab.note for lab in labs) == ["pilot: found them here", "pilot: not at this spot"]
    assert client.post(f"{url}/{uuid.uuid4()}/answer", json={"kind": "alert", "answer": "found"}).status_code == 404
    # The alert stays open for the control room to close.
    assert db.get(Alert, uuid.UUID(alert_lead["id"])).status == "open"
    assert ins["kind"] == "scan"


def test_last_known_position_and_bearing(client, make, db):
    from tt_server.aerial import search
    from .test_rules import add_fix, at, started_group
    site, cfg, trek, gid, *_ = started_group(client, make, db)
    add_fix(db, site, gid, 10, 75.7050, 13.2002)
    origin = {"lat": 13.2002, "lon": 75.7000}
    got = search.last_known(db, [{"group_id": gid, "code": "G-1", "people": 2}], at(20), origin)
    assert got[0]["age_min"] == 10 and got[0]["fly"]["compass"] == "E"
    assert 530 < got[0]["fly"]["distance_m"] < 560 and 88 <= got[0]["fly"]["bearing_deg"] <= 91
    assert search.last_known(db, [{"group_id": gid, "code": "G-1", "people": 2}], at(200), origin)[0]["lon"] is None
    assert search.compass(359) == "N" and search.compass(200) == "S" and search.ring_radius_m(9) == 400


def test_a_scan_counts_people_seen_together_not_tracks(client, make, db):
    """Seen on the station: 2 people on a sofa, counted as more, because the tracker started new tracks each
    time it lost someone. The count is now the most people seen together in one frame (for two frames or more)."""
    from tt_server.perception.checks import count_people
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    vs = uuid.UUID(body["video_source_id"])
    a, b = (100, 100, 160, 220), (400, 100, 460, 220)
    moved = (250, 300, 310, 420)  # the camera turned: the same person far from their last box (a new track)
    script = [[Detection("person", 0.9, a), Detection("person", 0.9, b)],
              [Detection("person", 0.9, a), Detection("person", 0.9, b)],
              [Detection("person", 0.9, moved), Detection("person", 0.9, b)],
              [Detection("person", 0.9, a), Detection("person", 0.9, (700, 300, 760, 420))],
              [Detection("person", 0.9, a), Detection("person", 0.9, b), Detection("person", 0.5, (900, 10, 950, 60))]]
    pipe = Pipeline(db, vs, ScriptedDetector(script))
    t0 = time.time()
    for i in range(len(script)):
        pipe.process([blank(t0 + i * 1.4)])
    obs = db.scalars(select(Observation).where(Observation.video_source_id == vs)).all()
    # The tracker follows them through the turn and drops the boxes seen once (the camera-turn box, the stranger
    # at the edge): two people, two tracks.
    assert len({o.track_id for o in obs}) == 2
    assert count_people(obs) == 2
    # Five frames a second (a GPU): people are stored from whole frames about once a second, so every stored
    # frame has both of them and the count holds.
    fast = Pipeline(db, vs, ScriptedDetector([[Detection("person", 0.9, a), Detection("person", 0.9, b)]] * 10))
    t1 = t0 + 100
    for i in range(10):
        fast.process([blank(t1 + i * 0.2)])
    later = db.scalars(select(Observation).where(Observation.video_source_id == vs,
                                                 Observation.frame_t >= datetime.fromtimestamp(t1, UTC))).all()
    per_frame: dict = {}
    for o in later:
        per_frame.setdefault(o.frame_t, set()).add(o.track_id)
    assert len(per_frame) == 2 and all(len(ids) == 2 for ids in per_frame.values())
    assert count_people(later) == 2


def test_one_card_for_one_person_lying_down(client, make, db):
    """Each fall look gets its own track; the same person lying in the same place is one card, not one a look."""
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    pid, vs = body["patrol_id"], uuid.UUID(body["video_source_id"])
    _scan(client, site, pid)
    pipe = Pipeline(db, vs, ScriptedDetector([]))
    t0 = time.time()
    for i, box in enumerate([(600, 100, 700, 140), (604, 102, 702, 143), (598, 99, 699, 141)]):
        pipe._frame(blank(t0 + i * 10), [Detection("person_lying", 0.35, box)], late=True)
    pipe._frame(blank(t0 + 31), [Detection("person_lying", 0.35, (100, 250, 200, 290))], late=True)  # elsewhere
    db.commit()
    got = client.get(f"/app/v1/sites/{site.id}/patrols/{pid}/leads").json()["leads"]
    assert [x["type"] for x in got] == ["fall", "fall"]
