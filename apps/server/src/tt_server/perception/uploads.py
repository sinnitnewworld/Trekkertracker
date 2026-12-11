"""Uploaded footage and sidecar files (T-VID-6, T-DRN-3, T-TD-4, T-TD-5).

- `.SRT` on its own re-places the patrol's live detections from that flight (Avata 360: the live RTMP stream has no
  telemetry). Earlier placements are kept in `placement_history`. Zone checks for the affected scans are recounted.
- A video (with its `.SRT` if uploaded under the same base name) is analysed frame by frame like a live stream, with
  telemetry placement where the `.SRT` allows. Its counts replace the live counts for the same scans.
- An image is analysed as a one-frame video.
- `.OSV` 360° files wait for a conversion method (TQ8); until then the Avata 360 flies in single-lens mode.
"""
import pathlib
import subprocess
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from ..config import get_settings
from ..models.operations import Drone, Observation, Patrol, PlannerInstruction, Upload, VideoSource
from ..models.platform import Site
from . import srt
from .checks import a1_conf, count_people, count_tracked, not_rejected, sure_tracks, zone_check_for_instruction
from .detector import Detector, get_detector
from .frames import file_frames
from .georef import Pose, place
from .pipeline import Pipeline, zone_at
from .search import LookHere, detail, frame_at, native_size, opinion_models, search_size, second_opinion

UPLOAD_FPS = 2.0


def upload_dir(site_id) -> pathlib.Path:
    d = pathlib.Path(get_settings().data_dir) / "uploads" / str(site_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def pose_of(p: srt.TelemetryPoint | None) -> Pose | None:
    if p is None or p.lat is None or p.lon is None or p.alt_rel is None:
        return None
    yaw = p.gimbal_yaw if p.gimbal_yaw is not None else p.yaw
    return Pose(p.lat, p.lon, p.alt_rel, yaw, p.gimbal_pitch)


def _srt_for(db: Session, up: Upload) -> Upload | None:
    stem = pathlib.Path(up.filename).stem.lower()
    for other in db.scalars(select(Upload).where(Upload.patrol_id == up.patrol_id, Upload.kind == "srt",
                                                 Upload.status.in_(["queued", "analysing", "done"]))).all():
        if pathlib.Path(other.filename).stem.lower() == stem:
            return other
    return None


def _recount(db: Session, patrol_id, start: datetime, end: datetime) -> int:
    n = 0
    for ins in db.scalars(select(PlannerInstruction).where(
            PlannerInstruction.patrol_id == patrol_id, PlannerInstruction.status == "done",
            PlannerInstruction.scan_started_at <= end, PlannerInstruction.done_at >= start)).all():
        if zone_check_for_instruction(db, ins):
            n += 1
    return n


def replace_live(db: Session, patrol: Patrol, points: list[srt.TelemetryPoint]) -> dict:
    anchored = [p for p in points if p.t is not None]
    if not anchored:
        return {"replaced": 0, "note": "The .SRT has no clock lines, so live detections cannot be matched to it"}
    start = anchored[0].t - timedelta(seconds=anchored[0].offset_s)
    end = start + timedelta(seconds=points[-1].offset_s)
    drone = db.get(Drone, patrol.drone_id)
    lens = (drone.capability_profile or {}).get("lens", {"hfov_deg": 80.0})
    live_ids = db.scalars(select(VideoSource.id).where(VideoSource.patrol_id == patrol.id,
                                                       VideoSource.kind.like("live_%"))).all()
    obs = db.scalars(select(Observation).where(Observation.video_source_id.in_(live_ids),
                                               Observation.frame_t >= start, Observation.frame_t <= end)).all() \
        if live_ids else []
    replaced = 0
    for o in obs:
        pose = pose_of(srt.at_time(points, o.frame_t))
        if pose is None or not o.frame_w:
            continue
        p = place(tuple(o.bbox_px), o.frame_w, o.frame_h, pose=pose, lens=lens)
        if p is None:
            continue
        old = db.execute(select(func.ST_X(Observation.geom), func.ST_Y(Observation.geom)).where(
            Observation.id == o.id)).one()
        o.placement_history = [*o.placement_history, {
            "lon": old[0], "lat": old[1], "geo_quality": o.geo_quality, "error_radius_m": o.error_radius_m,
            "placement": o.placement, "zone_id": str(o.zone_id) if o.zone_id else None,
            "replaced_at": datetime.now(UTC).isoformat()}]
        o.geom = func.ST_SetSRID(func.ST_MakePoint(p.lon, p.lat), 4326)
        o.geo_quality, o.error_radius_m, o.placement = p.quality, p.error_radius_m, p.method
        o.zone_id = zone_at(db, patrol.site_id, p.lat, p.lon)
        replaced += 1
    db.flush()
    return {"replaced": replaced, "zone_checks_updated": _recount(db, patrol.id, start, end)}


def process(db: Session, up: Upload, detector: Detector | None = None) -> None:
    """Runs one queued upload to done or failed."""
    up.status = "analysing"
    db.commit()
    try:
        patrol = db.get(Patrol, up.patrol_id)
        tz = db.get(Site, up.site_id).timezone
        if up.kind == "srt":
            points = srt.parse(pathlib.Path(up.path).read_text(errors="replace"), tz)
            up.result = {"samples": len(points), "missing_fields": srt.missing_fields(points),
                         **replace_live(db, patrol, points)}
        elif up.kind == "video_360_osv":
            raise RuntimeError("360° .OSV files can't be analysed yet (conversion method open, TQ8). Record in "
                               "single-lens mode, or export a standard video from DJI's software and upload that.")
        elif up.kind in ("video", "image"):
            up.result = _analyse_video(db, up, patrol, tz, detector)
        else:
            raise RuntimeError(f"Uploads of kind {up.kind} are stored but not analysed")
        up.status = "done"
    except Exception as e:  # noqa: BLE001 - the error is shown to the pilot
        db.rollback()
        up = db.get(Upload, up.id)
        up.status, up.error = "failed", str(e)[:500]
    db.commit()
    if up.status == "done" and up.kind in ("video", "image"):
        try:
            add_second_opinions(db, up)
        except Exception:  # noqa: BLE001 - optional: the places are already on the Review page
            db.rollback()


def _probe_creation(path: str) -> datetime | None:
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags=creation_time", "-of",
                              "default=nw=1:nk=1", path], capture_output=True, text=True, timeout=30).stdout.strip()
        return datetime.fromisoformat(out.replace("Z", "+00:00")) if out else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _analyse_video(db: Session, up: Upload, patrol: Patrol, tz: str, detector: Detector | None) -> dict:
    side = _srt_for(db, up)
    points = srt.parse(pathlib.Path(side.path).read_text(errors="replace"), tz) if side else []
    anchored = [p for p in points if p.t is not None]
    if anchored:
        start = anchored[0].t - timedelta(seconds=anchored[0].offset_s)
    else:
        start = up.captured_at or _probe_creation(up.path) or up.created_at
    drone = db.get(Drone, patrol.drone_id)
    vs = VideoSource(patrol_id=patrol.id, kind="upload", relay_mask=None, has_telemetry=bool(points),
                     camera="perspective", status="ended")
    db.add(vs)
    db.flush()
    up.video_source_id = vs.id
    s = get_settings()
    det = detector or get_detector(s.detector, s.model_registry, s.model_dir, s.release_build, s.hazard_detector,
                       s.hazard_every_s)
    pipe = Pipeline(db, vs.id, det, pose_at=lambda f: pose_of(srt.at_offset(points, f.t - start.timestamp())),
                    live=False)
    n = 0
    # Full detail (D81): a drone's own recording is often 4K; there is no live deadline here.
    live_size = (s.analysis_width, s.analysis_height)
    w, h = search_size(native_size(up.path), s.upload_search_width, live_size)
    spots = LookHere(limit=s.look_here_max)
    with detail(det, s.upload_tile_px if (w, h) != live_size else 0):
        for _, frame in file_frames(up.path, 1.0 if up.kind == "image" else UPLOAD_FPS, start.timestamp(), w=w, h=h):
            spots.add(frame, pipe.process([frame])[0]["boxes"])
            n += 1
    end = start + timedelta(seconds=max(n - 1, 0) / UPLOAD_FPS)
    db.flush()
    people = sure_tracks(not_rejected(db, list(db.scalars(select(Observation).where(
        Observation.video_source_id == vs.id, Observation.cls == "person")).all())), a1_conf(db, patrol.site_id))
    # D82: people, not sightings. "observations" is every stored box over every frame (one person seen for a minute
    # is about 60), so it is kept for the record but never shown as a count of people.
    return {"frames": n, "observations": pipe.stats["observations"], "telemetry": bool(points),
            "people_tracked": count_tracked(people), "people_together": count_people(people) if people else 0,
            "missing_fields": srt.missing_fields(points) if points else ["all (no .SRT uploaded)"],
            "zone_checks_updated": _recount(db, patrol.id, start, end), "drone": drone.label,
            "size": f"{w}×{h}", "frame_size": [w, h], "start": start.isoformat(),
            "duration_s": round(max(n - 1, 0) / UPLOAD_FPS, 1), "model": det.model_id, "look_here": spots.finish()}


def add_second_opinions(db: Session, up: Upload) -> None:
    """After the upload is done (D81): a second opinion on each look-here place, from a close-up. Minutes on a
    laptop, so it runs after the result is saved; the Review page shows the places straight away."""
    r = up.result or {}
    places = r.get("look_here") or []
    if not places or "start" not in r:
        return
    start = datetime.fromisoformat(r["start"]).timestamp()
    size = tuple(r["frame_size"])
    models = opinion_models(r.get("model", ""))
    took = second_opinion(places, lambda sp: frame_at(up.path, sp["t"] - start, sp["t"], size), models)
    db.refresh(up)
    up.result = {**up.result, "look_here": places, "second_opinion_s": took if models else None}
    flag_modified(up, "result")
    db.commit()


def process_queued(db: Session, limit: int = 1) -> int:
    done = 0
    # Sidecars first, so a video finds its .SRT.
    for up in db.scalars(select(Upload).where(Upload.status == "queued")
                         .order_by((Upload.kind != "srt"), Upload.created_at).limit(limit)).all():
        process(db, up)
        done += 1
    return done
