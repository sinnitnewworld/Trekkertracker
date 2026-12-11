"""D81: searching recorded footage in full detail, movement as a second clue, and people marking what they see."""
import subprocess
import uuid
from datetime import UTC, datetime, timedelta

import numpy as np
from sqlalchemy import select

from tt_server.models.operations import Alert, SecondLook
from tt_server.perception import search
from tt_server.perception.detector import DetrOnnxDetector, Frame

from .conftest import login_as
from .test_detr import FakeSession, entry
from .test_second_look import _patrol, _piece


def test_search_reads_more_pixels_and_cuts_smaller_tiles(tmp_path):
    live = (960, 540)
    assert search.search_size((3840, 2160), 1920, live) == (1920, 1080)
    assert search.search_size((1280, 720), 1920, live) == (1280, 720)  # never enlarged
    assert search.search_size((640, 360), 1920, live) == live  # never below the live size
    assert search.search_size(None, 1920, live) == live and search.search_size((3840, 2160), 0, live) == live
    v = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=green:s=1280x720:r=5", "-t", "1",
                    "-pix_fmt", "yuv420p", str(v)], check=True)
    assert search.native_size(str(v)) == (1280, 720) and search.native_size(str(tmp_path / "none.mp4")) is None
    det = DetrOnnxDetector(entry(), None, session=FakeSession())
    assert det.grid(1920, 1080) == (3, 2)  # live: the model's own tiles
    with search.detail(det, 480):
        nx, ny = det.grid(1920, 1080)
        assert (nx, ny) == (5, 3)
        assert all(tw <= 480 and th <= 480 for _x, _y, tw, th in det.tile_boxes(1920, 1080))
        xs = {x for x, *_ in det.tile_boxes(1920, 1080)}
        assert min(xs) == 0 and max(x + tw for x, _y, tw, _h in det.tile_boxes(1920, 1080)) == 1920
    assert det.tile_px == 0 and det.grid(1920, 1080) == (3, 2)  # back to live afterwards


def _textured(w, h, seed=1):
    return np.random.default_rng(seed).integers(0, 255, (h, w), dtype=np.uint8).astype(np.float32)


def _frame(gray, t):
    g = gray.astype(np.uint8)
    return Frame(g.shape[1], g.shape[0], np.repeat(g[:, :, None], 3, axis=2).tobytes(), t=t)


def _scene(i, walker=True):
    """Textured ground the drone drifts over (3 px a frame), and a dark 10×20 px figure that walks (or stands)."""
    ground = _textured(400, 300)
    img = np.roll(ground, 3 * i, axis=1)
    x = 200 + (4 * i if walker else 0) + 3 * i  # moves with the ground, plus its own walk
    img[140:160, x:x + 10] = 20.0
    return img, (x, 140, x + 10, 160)


def test_movement_is_measured_against_the_drones_own_motion():
    a, box = _scene(1)
    b, _ = _scene(2)
    assert search.moving_score(a, b, box) >= search.MOVING  # it walks
    a, box = _scene(1, walker=False)
    b, _ = _scene(2, walker=False)
    assert search.moving_score(a, b, box) < search.MOVING  # it only drifts with the ground: still
    assert search.moving_score(a, b, (0, 0, 10, 20)) is None  # at the edge: can't tell


def test_look_here_keeps_weak_unconfirmed_sightings_moving_ones_first():
    spots = search.LookHere(limit=5)
    for i in range(4):
        img, box = _scene(i)
        w, h = img.shape[1], img.shape[0]
        frac = [box[0] / w, box[1] / h, box[2] / w, box[3] / h]
        boxes = [{"bbox": frac, "class": "person", "conf": 0.35, "track_id": 1, "confirmed": False},
                 # a confident person the tracker confirmed: already counted, never a look-here spot
                 {"bbox": [0.1, 0.1, 0.15, 0.2], "class": "person", "conf": 0.9, "track_id": 2,
                  "confirmed": i > 0},
                 {"bbox": [0.1, 0.1, 0.15, 0.2], "class": "person", "conf": 0.9, "track_id": 2, "confirmed": True,
                  "held": True},
                 # a quarter of the frame "maybe a person": the model guessing at a shape
                 {"bbox": [0.0, 0.0, 0.4, 0.5], "class": "person", "conf": 0.4, "track_id": 3, "confirmed": False}]
        spots.add(_frame(img, 1000.0 + i * 0.5), boxes)
    got = spots.finish()
    assert got and all(s["track_id"] == 1 for s in got)
    assert all(s["moving"] for s in got) and got[0]["score"] == 0.65
    assert [s["t"] for s in got] == sorted(s["t"] for s in got)
    assert len(got) == 1  # the same place within 2 s: one spot


def _done_look(db, pt, now, spots):
    look = SecondLook(site_id=pt.site_id, patrol_id=pt.id, window_start=now - timedelta(minutes=1), window_end=now,
                      reason="asked", status="done", result={"look_here": spots, "verdict": {"kind": "clear",
                                                                                             "text": "x"}})
    db.add(look)
    db.commit()
    return look


def test_a_person_marked_on_the_replay_raises_an_alert(client, make, db):
    site, _cfg, _body, pt = _patrol(client, make, db)
    now = datetime.now(UTC)
    t = (now - timedelta(seconds=30)).timestamp()
    spot = {"t": t, "at": "", "box": [0.4, 0.4, 0.45, 0.5], "kind": "person", "conf": 0.35, "moving": True,
            "movement": 4.0, "score": 0.65, "track_id": 3}
    look = _done_look(db, pt, now, [spot])
    url = f"/app/v1/sites/{site.id}/second-looks/{look.id}/marks"
    login_as(client, make, "pilot", site)
    assert client.post(url, json={"answer": "person", "spot": 0, "t": t}).status_code == 403  # the pilot flies
    login_as(client, make, "operator", site)
    got = client.get(f"/app/v1/sites/{site.id}/second-looks", params={"patrol_id": str(pt.id)}).json()[0]
    assert got["look_here"][0]["moving"] is True and got["marks"] == []
    assert client.post(url, json={"answer": "person", "spot": 5, "t": t}).status_code == 422
    assert client.post(url, json={"answer": "person", "t": t - 3600}).status_code == 422
    assert client.post(url, json={"answer": "person", "t": t, "box": [0.5, 0.5, 0.4, 0.6]}).status_code == 422
    assert client.post(url, json={"answer": "maybe", "t": t}).status_code == 422
    r = client.post(url, json={"answer": "nobody", "spot": 0, "t": t, "box": spot["box"]})
    assert r.status_code == 201 and r.json()["marks"][0]["answer"] == "nobody"
    assert db.scalars(select(Alert).where(Alert.site_id == site.id, Alert.rule == "person_marked")).first() is None
    r = client.post(url, json={"answer": "person", "t": t + 5})  # someone elsewhere in the picture
    assert r.status_code == 201
    mark = r.json()["marks"][1]
    alert = db.get(Alert, uuid.UUID(mark["alert_id"]))
    assert alert.rule == "person_marked" and alert.status == "open" and "replay" in alert.title
    assert client.post(f"/app/v1/sites/{uuid.uuid4()}/second-looks/{look.id}/marks",
                       json={"answer": "person", "t": t}).status_code in (403, 404)


def test_a_scan_look_reads_the_recording_in_full_detail(client, make, db):
    site, _cfg, body, pt = _patrol(client, make, db)
    now = datetime.now(UTC)
    p = _piece(body["video_source_id"], now - timedelta(seconds=20), 4)  # recorded at 1280×720, above live
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x3d6b35:s=1280x720:r=10", "-t", "4",
                    "-pix_fmt", "yuv420p", str(p)], check=True)
    from tt_server.perception import second_look
    look = second_look.queue(db, pt, now - timedelta(seconds=30), now, "asked")
    timed = second_look.queue(db, pt, now - timedelta(seconds=30), now, "timed")
    db.commit()
    second_look.process_next(db, look_id=look.id)
    second_look.process_next(db, look_id=timed.id)
    got = {x["reason"]: x for x in client.get(f"/app/v1/sites/{site.id}/second-looks",
                                              params={"patrol_id": str(pt.id)}).json()}
    assert got["asked"]["status"] == "done" and got["asked"]["size"] == "1280×720"
    assert got["timed"]["size"] == "960×540"  # timed looks keep up with the flight: the live size
    assert isinstance(got["asked"]["look_here"], list)


class _Fixed:
    """A stand-in second-opinion model: finds a person at fixed pixels of whatever it is shown."""

    def __init__(self, name, box, conf=0.8, fail=False):
        self.model_id, self.box, self.conf, self.fail, self.whole, self.seen = name, box, conf, fail, False, []

    def infer(self, frames):
        from tt_server.perception.detector import Detection
        self.seen.append((frames[0].width, frames[0].height, self.whole))
        if self.fail:
            raise RuntimeError("model broke")
        return [[Detection("person", self.conf, self.box)] for _ in frames]


def test_a_second_opinion_looks_at_a_close_up_of_each_place():
    f = _frame(_textured(400, 300), 1000.0)
    crop, place = search.close_up(f, [0.5, 0.5, 0.525, 0.5667])  # a 10×20 px place at (200, 150)
    assert (crop.width, crop.height) == (160, 160) and len(crop.rgb) == 160 * 160 * 3
    assert [round(v) for v in place] == [75, 70, 85, 90]  # the cut is centred on the place: (205, 160)
    edge, _ = search.close_up(f, [0.0, 0.0, 0.02, 0.05])
    assert (edge.width, edge.height) == (160, 160)  # kept inside the frame at its edge
    spots = [{"t": 1000.0, "box": [0.5, 0.5, 0.525, 0.5667]}, {"t": 1001.0, "box": [0.1, 0.1, 0.125, 0.1667]},
             {"t": 1002.0, "box": [0.5, 0.5, 0.525, 0.5667]}]
    agrees = _Fixed("dfine-m", (75, 70, 85, 90))  # right on the place in the close-up
    elsewhere = _Fixed("gdino-tiny", (0, 0, 10, 10), conf=0.9)  # a person, but not at the place
    broken = _Fixed("broken", (75, 70, 85, 90), fail=True)
    took = search.second_opinion(spots, lambda sp: None if sp["t"] == 1002.0 else f, [agrees, elsewhere, broken])
    assert took >= 0
    assert spots[0]["agree"] and spots[0]["opinions"] == [{"model": "dfine-m", "conf": 0.8},
                                                          {"model": "gdino-tiny", "conf": 0.0}]
    assert spots[2] == {**spots[2], "opinions": [], "agree": False}  # frame gone: no opinion, still listed
    assert agrees.seen[0] == (160, 160, True) and not agrees.whole and not broken.whole  # one tile, then back
    weak = [{"t": 1000.0, "box": [0.5, 0.5, 0.525, 0.5667]}]
    search.second_opinion(weak, lambda sp: f, [_Fixed("dfine-m", (75, 70, 85, 90), conf=0.35)])
    assert weak[0]["agree"] is False and weak[0]["opinions"][0]["conf"] == 0.35
    det = DetrOnnxDetector(entry(), None, session=FakeSession())
    det.whole = True
    assert det.grid(1920, 1080) == (1, 1) and det.tile_boxes(640, 360) == [(0, 0, 640, 360)]


def test_second_opinion_models_are_only_those_installed(monkeypatch):
    from tt_server.config import get_settings
    monkeypatch.setattr(get_settings(), "second_opinion_models", "test-marker, not-a-model, ")
    search._models.clear()
    assert search.opinion_models("dfine-s") == []
    monkeypatch.setattr(get_settings(), "second_opinion_models", "")
    assert search.opinion_models("dfine-s") == []


def test_a_person_boxed_on_the_replay_becomes_a_training_example(client, make, db, tmp_path):
    from tt_server.models.operations import Evidence
    from tt_server.perception import learning
    from tt_server.perception.detector import MarkerDetector
    site, _cfg, body, pt = _patrol(client, make, db)
    now = datetime.now(UTC).replace(microsecond=0)
    _piece(body["video_source_id"], now - timedelta(seconds=20), 10)  # 640×360, red marker at (300, 150, 20×40)
    look = _done_look(db, pt, now, [])
    login_as(client, make, "operator", site)
    t = (now - timedelta(seconds=15)).timestamp()
    box = [300 / 640, 150 / 360, 320 / 640, 190 / 360]
    r = client.post(f"/app/v1/sites/{site.id}/second-looks/{look.id}/marks", json={"answer": "person", "t": t,
                                                                                    "box": box})
    assert r.status_code == 201
    mark = r.json()["marks"][0]
    assert mark["box"] == box and mark["evidence_id"]
    ev = db.get(Evidence, uuid.UUID(mark["evidence_id"]))
    assert ev.kind == "frame"
    # Without a box, or after the recording is gone, the alert still goes out; there is just no example.
    r = client.post(f"/app/v1/sites/{site.id}/second-looks/{look.id}/marks", json={"answer": "person", "t": t + 2})
    assert r.json()["marks"][1]["evidence_id"] is None and r.json()["marks"][1]["alert_id"]
    db.expire_all()  # the marks were written by the API's own session
    got = learning.export(db, site.id, tmp_path)
    assert got == {"images": 1, "confirmed": 0, "missed_by_ai": 1, "rejected": 0}
    import json
    doc = json.loads((tmp_path / "labels.json").read_text())
    im, a = doc["images"][0], doc["annotations"][0]
    assert (im["width"], im["height"]) == (960, 540)  # read at the station's analysis size at least, never smaller
    assert a["missed_by_ai"] and a["category_id"] == 1
    assert [round(v) for v in a["bbox"]] == [450, 225, 30, 60]
    scored = learning.score(MarkerDetector(), tmp_path, conf=0.3)
    assert (scored["missed_by_ai"], scored["missed_found"]) == (1, 1)  # the marker model does see it


def test_uploaded_recordings_can_be_replayed_and_marked(client, make, db, tmp_path):
    """The drone's own recording (D81): analysed in full detail, its unsure places listed on the Review page,
    played with byte ranges, and "Person here" with a box raises an alert and keeps a training example."""
    from tt_server.models.operations import Upload
    from tt_server.perception import learning
    from tt_server.perception.uploads import process_queued

    from .test_aerial import tus_upload
    site, _cfg, body, pt = _patrol(client, make, db)
    v = tmp_path / "DJI_0002.MP4"  # 1280×720; a red marker (the test "person") seen for a moment only, at 2 s
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=0x3d6b35:s=1280x720:r=10,drawbox=x=600:y=300:w=24:h=48:color=red:t=fill:"
                    "enable='between(t,1.95,2.2)'", "-t", "5", "-pix_fmt", "yuv420p", str(v)], check=True)
    uid = tus_upload(client, site, pt.id, "DJI_0002.MP4", v.read_bytes(), chunk=1 << 20)
    assert process_queued(db) == 1
    up = db.get(Upload, uuid.UUID(uid))
    db.refresh(up)
    assert up.status == "done", up.error
    assert up.result["size"] == "1280×720"  # full detail: more than the live 960×540
    login_as(client, make, "operator", site)
    got = client.get(f"/app/v1/sites/{site.id}/patrols/{pt.id}/uploaded-footage").json()
    assert len(got) == 1 and got[0]["filename"] == "DJI_0002.MP4" and got[0]["from"] and got[0]["to"]
    # D82: people, not sightings; the most seen together is never more than the different people tracked
    assert got[0]["people_together"] <= got[0]["people_tracked"] == up.result["people_tracked"]
    spots = got[0]["look_here"]
    assert len(spots) == 1 and "opinions" in spots[0]  # seen once: not confirmed, so a place to look at
    url = f"/app/v1/sites/{site.id}/uploads/{uid}"
    whole = client.get(f"{url}/video")
    part = client.get(f"{url}/video", headers={"Range": "bytes=0-99"})
    assert whole.status_code == 200 and part.status_code == 206 and part.content == whole.content[:100]
    sp = spots[0]
    r = client.post(f"{url}/marks", json={"answer": "person", "spot": 0, "t": sp["t"], "box": sp["box"]})
    assert r.status_code == 201, r.text
    mark = r.json()["marks"][0]
    assert mark["alert_id"] and mark["evidence_id"]
    assert client.post(f"{url}/marks", json={"answer": "person", "t": sp["t"] + 3600}).status_code == 422
    login_as(client, make, "pilot", site)
    assert client.post(f"{url}/marks", json={"answer": "nobody", "spot": 0, "t": sp["t"]}).status_code == 403
    db.expire_all()
    got = learning.export(db, site.id, tmp_path / "out")
    assert got["missed_by_ai"] == 1
