"""D80: live recordings (replay, retention), the second look at each scan, and the review panel."""
import pathlib
import subprocess
import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from tt_server.aerial import recordings
from tt_server.models.operations import Observation, Patrol, SecondLook, VideoSource, ZoneCheck
from tt_server.models.platform import Site
from tt_server.perception import second_look
from tt_server.perception.detector import Detection

from .conftest import login_as
from .test_aerial import _expect_everywhere, _scan, daylight, flyable_site, seen_at, start, twice  # noqa: F401
from tt_server.perception.pipeline import Pipeline


def _piece(folder: str, at: datetime, seconds: int = 20, box: bool = True) -> pathlib.Path:
    """A recorded piece like the media server writes: green ground, and a red marker the test detector sees as a
    person (test-marker)."""
    d = recordings.root() / folder
    d.mkdir(parents=True, exist_ok=True)
    p = d / (at.strftime("%Y-%m-%d_%H-%M-%S-") + f"{at.microsecond:06d}.mp4")
    src = "color=c=0x3d6b35:s=640x360:r=10" + (",drawbox=x=300:y=150:w=20:h=40:color=red:t=fill" if box else "")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", src, "-t", str(seconds), "-pix_fmt", "yuv420p",
                    str(p)], check=True)
    return p


def _patrol(client, make, db):
    site, cfg, atom = flyable_site(client, make, db)
    body = start(client, site, atom).json()
    return site, cfg, body, db.get(Patrol, uuid.UUID(body["patrol_id"]))


def test_recordings_belong_to_their_patrol_and_are_replayed_and_deleted_in_time(client, make, db):
    site, _cfg, body, pt = _patrol(client, make, db)
    vs = body["video_source_id"]
    now = datetime.now(UTC).replace(microsecond=0)
    mine = _piece(vs, now, 2)
    _piece(str(uuid.uuid4()), now, 2)  # another stream's piece: not this patrol's
    old = _piece(vs, now - timedelta(minutes=30), 2)  # before the patrol started: not this patrol's either
    got = client.get(f"/app/v1/sites/{site.id}/patrols/{pt.id}/recordings").json()
    assert [g["name"] for g in got] == [f"{vs}/{mine.name}"]
    r = client.get(f"/app/v1/sites/{site.id}/patrols/{pt.id}/recordings/{vs}/{mine.name}")
    assert r.status_code == 200 and r.headers["content-type"] == "video/mp4" and len(r.content) > 100
    # Seeking (the half-speed replay jumps to a moment) needs byte ranges.
    part = client.get(f"/app/v1/sites/{site.id}/patrols/{pt.id}/recordings/{vs}/{mine.name}",
                      headers={"Range": "bytes=10-19"})
    assert part.status_code == 206 and part.content == r.content[10:20]
    assert client.get(f"/app/v1/sites/{site.id}/patrols/{pt.id}/recordings/{vs}/{old.name}").status_code == 404
    assert client.get(f"/app/v1/sites/{site.id}/patrols/{pt.id}/recordings/..%2F..%2Fx/y.mp4").status_code == 404
    # Retention: raw video goes after the site's raw_video_days, recordings too.
    pt.started_at = now - timedelta(days=10)
    db.commit()
    assert recordings.prune(db, site.id, now - timedelta(minutes=10)) == 1  # the old piece only
    assert mine.exists() and not old.exists()
    from tt_server import retention
    s = db.get(Site, site.id)
    s.retention_policy = {"routine_evidence_days": 30, "incident_evidence_days": 90, "raw_video_days": 1,
                          "position_fix_days": 30}
    db.commit()
    assert retention.run(db, site.id, now + timedelta(days=2))["recording_pieces"] == 1
    assert not mine.exists()


def test_second_look_recounts_the_scan_and_says_what_to_do(client, make, db, monkeypatch):
    site, cfg, body, pt = _patrol(client, make, db)
    _expect_everywhere(monkeypatch, cfg, n=3)
    ins = _scan(client, site, pt.id)
    started = datetime.now(UTC)
    _piece(body["video_source_id"], started - timedelta(seconds=2), 20)
    time.sleep(1.2)
    done = client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ins['instruction_id']}/done",
                       json={"coverage": "whole"}).json()
    assert done["result"]["seen"] == 0  # live saw nothing (no live analysis ran in this test)
    look = db.scalars(select(SecondLook).where(SecondLook.patrol_id == pt.id)).one()
    assert look.reason == "scan" and look.status == "queued"
    second_look.process_next(db, look_id=look.id)
    db.refresh(look)
    assert look.status == "done", look.error
    vs = db.get(VideoSource, look.video_source_id)
    assert vs.kind == "second_look"
    assert db.scalars(select(Observation).where(Observation.video_source_id == vs.id)).first() is not None
    # The zone check now uses the second look: 1 person, where live saw none.
    zc = db.scalars(select(ZoneCheck).where(ZoneCheck.patrol_id == pt.id)).one()
    assert zc.people_count == 1
    got = client.get(f"/app/v1/sites/{site.id}/second-looks", params={"patrol_id": str(pt.id)}).json()[0]
    assert got["verdict"]["kind"] == "recheck" and "saw 1 of 3 expected" in got["verdict"]["text"]
    assert got["people"] == 1 and got["people_live"] == 0 and got["frames"] >= 2  # 2 a second, live 1
    assert got["people_tracked"] == 1  # D82: one person, however many frames they were in


def test_second_look_says_clear_or_no_footage(client, make, db):
    site, _cfg, body, pt = _patrol(client, make, db)
    now = datetime.now(UTC)
    nothing = second_look.queue(db, pt, now - timedelta(minutes=2), now, "asked")
    db.commit()
    second_look.process_next(db, look_id=nothing.id)
    db.refresh(nothing)
    assert nothing.status == "no_footage" and nothing.result["verdict"]["kind"] == "no_footage"
    _piece(body["video_source_id"], now - timedelta(seconds=30), 10, box=False)
    r = client.post(f"/app/v1/sites/{site.id}/patrols/{pt.id}/second-looks", json={"minutes": 1})
    assert r.status_code == 201
    second_look.process_next(db, look_id=uuid.UUID(r.json()["id"]))
    got = client.get(f"/app/v1/sites/{site.id}/second-looks", params={"patrol_id": str(pt.id)}).json()[0]
    assert got["status"] == "done" and got["verdict"]["kind"] == "clear" and "can move on" in got["verdict"]["text"]


def test_timed_looks_skip_while_one_is_waiting(db, client, make):
    site, _cfg, _body, pt = _patrol(client, make, db)
    now = datetime.now(UTC)
    pt.started_at = now - timedelta(minutes=10)
    db.commit()
    mine = select(SecondLook).where(SecondLook.patrol_id == pt.id)
    second_look.queue_timed(db, now)
    second_look.queue_timed(db, now + timedelta(minutes=5))
    first = db.scalars(mine).one()  # the second time, the first one hadn't run yet: skipped
    assert first.window_end - first.window_start == timedelta(minutes=6)  # behind: only the latest minutes


def test_review_panel_answers_change_the_count(client, make, db):
    site, cfg, body, pt = _patrol(client, make, db)
    ins = _scan(client, site, pt.id)
    vs = uuid.UUID(body["video_source_id"])
    Pipeline(db, vs, twice([Detection("person", 0.9, (400, 200, 440, 300)),
                            Detection("person", 0.9, (100, 100, 140, 200))])).process(seen_at(time.time()))
    done = client.post(f"/app/v1/sites/{site.id}/planner/instructions/{ins['instruction_id']}/done", json={}).json()
    assert done["zone_check"]["people_count"] == 2
    login_as(client, make, "operator", site)
    q = client.get(f"/app/v1/sites/{site.id}/review/queue").json()
    assert q["waiting"] == 2 and {x["source"] for x in q["items"]} == {"live"}
    first = q["items"][0]
    crop = client.get(f"/app/v1/sites/{site.id}/observations/{first['observation_id']}/crop")
    assert crop.status_code == 200 and crop.headers["content-type"] == "image/jpeg"
    r = client.post(f"/app/v1/sites/{site.id}/labels", json={"observation_id": first["observation_id"],
                                                             "label": "incorrect", "correct_class": "rock"})
    assert r.status_code == 201 and r.json()["scans_recounted"] == 1
    zc = db.scalars(select(ZoneCheck).where(ZoneCheck.patrol_id == pt.id)).one()
    db.refresh(zc)
    assert zc.people_count == 1  # "not a person": that one no longer counts
    q = client.get(f"/app/v1/sites/{site.id}/review/queue").json()
    assert q["waiting"] == 1 and q["items"][0]["observation_id"] != first["observation_id"]
    login_as(client, make, "pilot", site)
    assert client.get(f"/app/v1/sites/{site.id}/review/queue").status_code == 403  # the pilot flies


def test_answers_export_as_an_evaluation_set_and_compare_models(client, make, db, tmp_path):
    from tt_server.perception import learning
    site, cfg, body, pt = _patrol(client, make, db)
    vs = uuid.UUID(body["video_source_id"])
    real, rock = (400, 200, 440, 300), (100, 100, 140, 200)
    Pipeline(db, vs, twice([Detection("person", 0.9, real), Detection("person", 0.9, rock)])).process(
        seen_at(time.time()))
    login_as(client, make, "operator", site)
    items = client.get(f"/app/v1/sites/{site.id}/review/queue").json()["items"]
    by_box = {tuple(db.get(Observation, uuid.UUID(x["observation_id"])).bbox_px): x["observation_id"] for x in items}
    client.post(f"/app/v1/sites/{site.id}/labels", json={"observation_id": by_box[real], "label": "correct"})
    client.post(f"/app/v1/sites/{site.id}/labels", json={"observation_id": by_box[rock], "label": "incorrect",
                                                         "correct_class": "rock"})
    got = learning.export(db, site.id, tmp_path)
    assert got == {"images": 1, "confirmed": 1, "missed_by_ai": 0, "rejected": 1}
    assert (tmp_path / "labels.json").exists() and len(list((tmp_path / "images").iterdir())) == 1

    class Fixed:
        def __init__(self, name, boxes):
            self.model_id, self.boxes = name, boxes

        def infer(self, frames):
            return [[Detection("person", 0.9, b) for b in self.boxes] for _ in frames]
    old = learning.score(Fixed("old", [real, rock]), tmp_path)
    new = learning.score(Fixed("new", [real]), tmp_path)
    assert (old["found"], old["still_called_person"]) == (1, 1)
    assert (new["found"], new["still_called_person"]) == (1, 0)
    assert learning.compare(old, new).startswith("new is better")
    assert learning.compare(new, old).startswith("old is not better")


def test_a_look_cut_off_by_a_restart_does_not_block_timed_looks(db, client, make):
    _site, _cfg, _body, pt = _patrol(client, make, db)
    now = datetime.now(UTC)
    look = second_look.queue(db, pt, now - timedelta(minutes=3), now, "timed")
    look.status = "running"
    db.commit()
    assert second_look.recover(db) >= 1
    db.refresh(look)
    assert look.status == "failed" and "stopped" in look.error
