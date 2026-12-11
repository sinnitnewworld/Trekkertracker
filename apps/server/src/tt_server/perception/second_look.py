"""Second look (D80): the station analyses what the drone just flew again, from its own recording, more slowly and
more thoroughly than live, and says what to do next.

Live analysis must keep up with the video, so on a laptop it sees about 1 frame a second with the small model.
The second look has no such limit: it reads the recording (aerial/recordings.py) at `second_look_fps` (2 by default),
with `second_look_detector` if set (D-FINE medium is more accurate), and runs the fall check every
`second_look_hazard_every_s` seconds instead of every 10–15. More frames also make tracking steadier.

It runs after every finished scan, and every `second_look_every_min` minutes of flight while a patrol is active.
Its sightings go into a video source of kind `second_look`, which the zone check prefers to the live one (an upload
of the drone's own recording still wins, T-TD-4). Then it gives one verdict, in the workflow's words:

- **go_to**   a possible fall confirmed (seen again at the same place, with a person there): fly there, with the
  point when it could be placed;
- **recheck** fewer people than expected, or a possible fall seen once, or live and second look disagree a lot;
- **clear**   everyone expected was seen and nothing needs a look: the drone can move on;
- **no_footage** nothing was recorded for that time.

Timed looks are skipped while another look is still queued or running, so a slow machine falls behind by skipping,
never by piling up work; a finished scan is always looked at. Each result says how long the look took.
"""
import logging
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from ..aerial import recordings
from ..config import get_settings
from ..models.operations import Observation, Patrol, PlannerInstruction, SecondLook, VideoSource
from .checks import a1_conf, count_people, count_tracked, not_rejected, sure_tracks, zone_check_for_instruction
from .detector import Detector, get_detector
from .frames import file_frames
from .hazards import FALL
from .pipeline import Pipeline
from .search import LookHere, detail, frame_at, native_size, opinion_models, search_size, second_opinion

log = logging.getLogger("tt.second_look")
KIND = "second_look"
_detector: dict = {}


def queue(db: Session, patrol: Patrol, start: datetime, end: datetime, reason: str,
          instruction: PlannerInstruction | None = None) -> SecondLook:
    look = SecondLook(site_id=patrol.site_id, patrol_id=patrol.id, instruction_id=instruction.id if instruction else None,
                      window_start=start, window_end=end, reason=reason, status="queued", result={})
    db.add(look)
    db.flush()
    return look


def queue_timed(db: Session, now: datetime) -> int:
    """Every `second_look_every_min` minutes of an active patrol, a look at the minutes just flown."""
    every = get_settings().second_look_every_min
    if every <= 0:
        return 0
    n = 0
    for pt in db.scalars(select(Patrol).where(Patrol.status == "active")).all():
        busy = db.scalar(select(func.count()).select_from(SecondLook).where(
            SecondLook.patrol_id == pt.id, SecondLook.status.in_(["queued", "running"])))
        if busy:
            continue
        last = db.scalar(select(func.max(SecondLook.window_end)).where(SecondLook.patrol_id == pt.id,
                                                                     SecondLook.reason == "timed"))
        start = max(last or pt.started_at, now - timedelta(minutes=every * 2))  # behind: look at the latest only
        if now - start >= timedelta(minutes=every):
            queue(db, pt, start, now, "timed")
            n += 1
    db.commit()
    return n


def process_next(db: Session, detector: Detector | None = None, look_id=None) -> SecondLook | None:
    """Runs the oldest queued look (scans first), or the queued look `look_id`."""
    q = select(SecondLook).where(SecondLook.status == "queued")
    if look_id is not None:
        q = q.where(SecondLook.id == look_id)
    look = db.scalars(q.order_by(SecondLook.reason != "scan", SecondLook.created_at).limit(1)).first()
    if look is None:
        return None
    look.status = "running"
    db.commit()
    try:
        run(db, look, detector)
    except Exception as e:  # noqa: BLE001 - shown on the review page
        log.exception("second look failed")
        db.rollback()
        look = db.get(SecondLook, look.id)
        look.status, look.error, look.finished_at = "failed", str(e)[:500], datetime.now(UTC)
        db.commit()
    return look


def recover(db: Session) -> int:
    """At start-up: a look left "running" by a stopped service would block timed looks for its patrol for ever.
    Marks it failed (the next timed look covers the same minutes)."""
    stuck = db.scalars(select(SecondLook).where(SecondLook.status == "running")).all()
    for look in stuck:
        look.status, look.error = "failed", "The second-look service stopped during this look"
        look.finished_at = datetime.now(UTC)
    db.commit()
    return len(stuck)


def _model() -> Detector:
    s = get_settings()
    name = s.second_look_detector or s.detector
    key = (name, s.hazard_detector, s.second_look_hazard_every_s)
    if key not in _detector:
        _detector.clear()
        _detector[key] = get_detector(name, s.model_registry, s.model_dir, s.release_build, s.hazard_detector,
                                      s.second_look_hazard_every_s)
    return _detector[key]


def run(db: Session, look: SecondLook, detector: Detector | None = None) -> None:
    began = time.time()
    s = get_settings()
    patrol = db.get(Patrol, look.patrol_id)
    pieces = recordings.for_patrol(db, patrol, look.window_start, look.window_end)
    if not pieces:
        look.status, look.finished_at = "no_footage", datetime.now(UTC)
        look.result = {"verdict": {"kind": "no_footage", "text": "Nothing was recorded for this time. Rely on the live "
                                   "view, or upload the drone's own recording."}}
        db.commit()
        return
    live = db.scalars(select(VideoSource).where(VideoSource.patrol_id == patrol.id, VideoSource.kind.like("live_%"))
                      .order_by(VideoSource.created_at)).first()
    vs = VideoSource(patrol_id=patrol.id, kind=KIND, relay_mask=live.relay_mask if live else None,
                     has_telemetry=False, camera="perspective", status="ended")
    db.add(vs)
    db.flush()
    look.video_source_id = vs.id
    det = detector or _model()
    pipe = Pipeline(db, vs.id, det, live=False, relay=True)
    fps, frames = s.second_look_fps, 0
    spots = LookHere(limit=s.look_here_max)
    live_size = (s.analysis_width, s.analysis_height)
    sizes, piece_size = set(), {}
    for piece in pieces:
        start = max(piece.start, look.window_start)
        end = min(piece.end, look.window_end)
        if end <= start:
            continue
        seek = (start - piece.start).total_seconds()
        # Full detail (D81): the recording's own pixels, not the live view's shrunk copy. Scans and looks someone
        # asked for only: timed looks must keep up with the flight, so they stay at the live size.
        w, h = live_size if look.reason == "timed" else search_size(native_size(str(piece.path)),
                                                                     s.second_look_search_width, live_size)
        sizes.add(f"{w}×{h}")
        piece_size[piece.path] = (w, h)
        with detail(det, s.second_look_tile_px if (w, h) != live_size else 0):
            for _o, f in file_frames(str(piece.path), fps, start.timestamp(), w=w, h=h, seek_s=seek,
                                     duration_s=(end - start).total_seconds()):
                spots.add(f, pipe.process([f])[0]["boxes"])
                frames += 1
    ins = db.get(PlannerInstruction, look.instruction_id) if look.instruction_id else None
    if ins is not None and ins.status == "done":
        zone_check_for_instruction(db, ins)  # its count now comes from this look (checks.best_observations)
    look.result = summarise(db, look, patrol, vs, live, frames, det, round(time.time() - began, 1), pipe)
    places = spots.finish()

    def frame_for(sp):  # the place's frame again, from its piece, at the size it was searched at
        at = datetime.fromtimestamp(sp["t"], UTC)
        piece = next((p for p in pieces if p.start <= at < p.end and p.path in piece_size), None)
        return frame_at(str(piece.path), (at - piece.start).total_seconds(), sp["t"], piece_size[piece.path]) \
            if piece else None

    look.result.update({"look_here": places, "size": ", ".join(sorted(sizes))})
    look.status, look.finished_at = "done", datetime.now(UTC)
    db.commit()  # the verdict first: the second opinions can take minutes on a laptop (about 15 s a place)
    if places:
        models = opinion_models(det.model_id)
        took = second_opinion(places, frame_for, models)
        db.refresh(look)
        look.result = {**look.result, "look_here": places, "second_opinion_s": took if models else None}
        flag_modified(look, "result")
        db.commit()


def _sure(db: Session, site_id, source_ids: list, start: datetime, end: datetime) -> list:
    if not source_ids:
        return []
    obs = db.scalars(select(Observation).where(Observation.video_source_id.in_(source_ids),
                                               Observation.cls == "person", Observation.frame_t >= start,
                                               Observation.frame_t <= end)).all()
    return sure_tracks(not_rejected(db, list(obs)), a1_conf(db, site_id))


def _people(db: Session, site_id, source_ids: list, start: datetime, end: datetime) -> int:
    obs = _sure(db, site_id, source_ids, start, end)
    return count_people(obs) if obs else 0


def summarise(db: Session, look: SecondLook, patrol: Patrol, vs: VideoSource, live: VideoSource | None,
              frames: int, det: Detector, seconds: float, pipe: Pipeline) -> dict:
    deep_obs = _sure(db, patrol.site_id, [vs.id], look.window_start, look.window_end)
    deep = count_people(deep_obs) if deep_obs else 0
    tracked = count_tracked(deep_obs)  # D82: about how many different people; shown, never used for the verdict
    live_n = _people(db, patrol.site_id, [live.id] if live else [], look.window_start, look.window_end)
    # The pipeline confirms a fall only when it is seen again at the same place, with a person there (D79).
    db.flush()
    falls = [(o, ok) for o, ok in pipe.hazards_stored if o.cls in FALL]
    confirmed = [o for o, ok in falls if ok]
    once = [o for o, ok in falls if not ok]
    places = {o.id: (lon, lat) for o, lon, lat in db.execute(
        select(Observation, func.ST_X(Observation.geom), func.ST_Y(Observation.geom)).where(
            Observation.id.in_([o.id for o in confirmed]))).all()} if confirmed else {}
    expected = zone_label = None
    if look.instruction_id:
        from .zones import zone_statuses  # noqa: PLC0415
        ins = db.get(PlannerInstruction, look.instruction_id)
        status = next((z for z in zone_statuses(db, patrol.site_id) if z["zone_id"] == ins.zone_id), None) or {}
        expected, zone_label = status.get("expected"), status.get("label")
    where = f"{zone_label}: " if zone_label else ""
    points = [{"lat": places.get(o.id, (None, None))[1], "lon": places.get(o.id, (None, None))[0],
               "confidence": round(o.confidence, 2), "evidence_id": str(o.evidence_id) if o.evidence_id else None}
              for o in confirmed]
    if confirmed:
        verdict = {"kind": "go_to", "text": f"{where}a possible person lying down, seen in more than one look with "
                   "a person there. Fly there and look." + ("" if any(p["lat"] for p in points) else
                                                             " No map position: it is in the area just flown.")}
    elif expected is not None and deep < expected:
        verdict = {"kind": "recheck", "text": f"{where}saw {deep} of {expected} expected. Fly the zone again, lower "
                   "and slower."}
    elif once:
        verdict = {"kind": "recheck", "text": f"{where}a possible person lying down was seen once. Look again before "
                   "moving on."}
    elif abs(deep - live_n) >= 2:
        verdict = {"kind": "recheck", "text": f"{where}the live view counted {live_n}, the second look {deep}. "
                   "Look again before moving on."}
    else:
        seen = (f"{deep} of {expected} expected seen" if expected else
                f"{deep} seen, nobody expected here now" if expected == 0 else f"{deep} people seen")
        verdict = {"kind": "clear", "text": f"{where}{seen}, nothing needing a look. The drone can move on."}
    return {"frames": frames, "fps": get_settings().second_look_fps, "model": det.model_id,
            "seconds_taken": seconds, "people": deep, "people_tracked": tracked, "people_live": live_n,
            "expected": expected,
            "zone": zone_label, "falls_confirmed": len(confirmed), "falls_once": len(once), "points": points,
            "verdict": verdict}


def as_dict(look: SecondLook) -> dict:
    r = look.result or {}
    return {"id": look.id, "patrol_id": look.patrol_id, "instruction_id": look.instruction_id, "reason": look.reason,
            "status": look.status, "from": look.window_start, "to": look.window_end, "created_at": look.created_at,
            "finished_at": look.finished_at, "error": look.error, "verdict": r.get("verdict"),
            "people": r.get("people"), "people_tracked": r.get("people_tracked"), "people_live": r.get("people_live"),
            "expected": r.get("expected"),
            "points": r.get("points", []), "frames": r.get("frames"), "model": r.get("model"),
            "seconds_taken": r.get("seconds_taken"), "look_here": r.get("look_here", []), "size": r.get("size"),
            "marks": [{k: m.get(k) for k in ("answer", "spot", "t", "at", "box", "alert_id", "evidence_id")}
                      for m in r.get("marks", [])],
            "second_opinion_s": r.get("second_opinion_s")}


def save_marked_frame(db: Session, look: SecondLook, t: float):
    """The frame a person marked "Person here" on, saved full size as evidence: with the box they drew it is a
    training example of a person the AI missed (learning.export). None when the recording is gone."""
    from .evidence import save_frame  # noqa: PLC0415
    s = get_settings()
    patrol = db.get(Patrol, look.patrol_id)
    at = datetime.fromtimestamp(t, UTC)
    piece = next((p for p in recordings.for_patrol(db, patrol, at - timedelta(seconds=2), at + timedelta(seconds=2))
                  if p.start <= at < p.end and p.path.exists()), None)
    if piece is None:
        return None
    size = search_size(native_size(str(piece.path)), max(s.second_look_search_width, s.analysis_width),
                       (s.analysis_width, s.analysis_height))
    f = frame_at(str(piece.path), (at - piece.start).total_seconds(), t, size)
    return save_frame(db, look.site_id, f, scale=1) if f else None
