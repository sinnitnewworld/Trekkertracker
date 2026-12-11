"""The review page (D80): recordings to replay, the second look's verdicts, and snapshots of what the AI found for a
person to confirm. Not the pilot's screen: the pilot flies (only possible falls reach them, as leads)."""
import io
import pathlib
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from .. import audit
from ..aerial import recordings
from ..auth.principal import Principal
from ..db import get_session
from ..models.operations import (
    DetectionLabel,
    Evidence,
    Observation,
    Patrol,
    PlannerInstruction,
    SecondLook,
    Upload,
    VideoSource,
)
from ..perception import second_look
from ..perception.evidence import save_frame
from ..perception.search import frame_at
from ..rules.alerts import Candidate, upsert
from .deps import problem, require

router = APIRouter(prefix="/app/v1/sites/{site_id}", tags=["review"])
QUEUE_HOURS = 24


def _patrol(db: Session, site_id: uuid.UUID, patrol_id: uuid.UUID) -> Patrol:
    pt = db.get(Patrol, patrol_id)
    if pt is None or pt.site_id != site_id:
        raise problem(404, "not_found", "Patrol not found")
    return pt


@router.get("/patrols/{patrol_id}/recordings")
def list_recordings(site_id: uuid.UUID, patrol_id: uuid.UUID, db: Session = Depends(get_session),
                    _: Principal = Depends(require("video.view"))):
    """The patrol's recorded video, in one-minute pieces, oldest first."""
    pt = _patrol(db, site_id, patrol_id)
    return [{"name": s.name, "from": s.start, "to": s.end, "bytes": s.path.stat().st_size}
            for s in recordings.for_patrol(db, pt) if s.path.exists()]


@router.get("/patrols/{patrol_id}/recordings/{folder}/{file}")
def recording_file(site_id: uuid.UUID, patrol_id: uuid.UUID, folder: str, file: str,
                   db: Session = Depends(get_session), p: Principal = Depends(require("video.view"))):
    pt = _patrol(db, site_id, patrol_id)
    seg = recordings.find(db, pt, f"{folder}/{file}")
    if seg is None or not seg.path.exists():
        raise problem(404, "not_found", "Recording not found (deleted after the site's video retention period?)")
    audit.record(db, action="recording.view", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="patrol", entity_id=str(pt.id), payload={"piece": seg.name})
    db.commit()
    return FileResponse(seg.path, media_type="video/mp4", headers={"Cache-Control": "private, no-store"})


@router.get("/second-looks")
def list_second_looks(site_id: uuid.UUID, patrol_id: uuid.UUID | None = None, limit: int = 20,
                      db: Session = Depends(get_session), _: Principal = Depends(require("dashboard.view"))):
    q = select(SecondLook).where(SecondLook.site_id == site_id)
    if patrol_id:
        q = q.where(SecondLook.patrol_id == patrol_id)
    return [second_look.as_dict(x) for x in db.scalars(q.order_by(SecondLook.created_at.desc())
                                                         .limit(min(max(limit, 1), 100))).all()]


class LookIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    minutes: float = Field(3, gt=0, le=30, description="Look again at this many minutes just flown")


@router.post("/patrols/{patrol_id}/second-looks", status_code=201)
def ask_second_look(site_id: uuid.UUID, patrol_id: uuid.UUID, body: LookIn, db: Session = Depends(get_session),
                    p: Principal = Depends(require("dashboard.view"))):
    """"Look again": a second look at the last few minutes, now."""
    pt = _patrol(db, site_id, patrol_id)
    now = datetime.now(UTC)
    end = min(now, pt.ended_at) if pt.ended_at else now
    look = second_look.queue(db, pt, max(pt.started_at, end - timedelta(minutes=body.minutes)), end, "asked")
    audit.record(db, action="second_look.ask", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="patrol", entity_id=str(pt.id), payload={"minutes": body.minutes})
    db.commit()
    return second_look.as_dict(look)


class MarkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(pattern="^(person|nobody)$", description="person = someone is there; nobody = looked, no one")
    spot: int | None = Field(None, ge=0, description="Which look-here spot (its place in the list); none: elsewhere")
    t: float = Field(description="Time in the recording, seconds since 1970 (UTC)")
    box: list[float] | None = Field(None, min_length=4, max_length=4, description="Where in the frame, as fractions")


@router.post("/second-looks/{look_id}/marks", status_code=201)
def mark_spot(site_id: uuid.UUID, look_id: uuid.UUID, body: MarkIn, db: Session = Depends(get_session),
              p: Principal = Depends(require("alert.handle"))):
    """A person watched the replay (D81). "person" raises an alert: someone is in this footage that the AI could
    not confirm on its own. With the box they drew, the frame is saved as evidence and exported as a training
    example of a person the AI missed (learning.export). "nobody" is kept so the place shows as looked at."""
    look = db.get(SecondLook, look_id)
    if look is None or look.site_id != site_id:
        raise problem(404, "not_found", "Second look not found")
    ins = db.get(PlannerInstruction, look.instruction_id) if look.instruction_id else None
    _add_mark(db, site_id, p, look, "second_look", body, look.window_start.timestamp(), look.window_end.timestamp(),
              lambda: second_look.save_marked_frame(db, look, body.t), ins.zone_id if ins else None)
    return second_look.as_dict(look)


def _add_mark(db: Session, site_id: uuid.UUID, p: Principal, owner, entity: str, body: MarkIn, t_from: float,
              t_to: float, save, zone_id) -> dict:
    if not t_from - 1 <= body.t <= t_to + 1:
        raise problem(422, "outside_look", "That time is not in this footage")
    spots = (owner.result or {}).get("look_here", [])
    if body.spot is not None and body.spot >= len(spots):
        raise problem(422, "no_such_spot", "No such look-here spot")
    if body.box is not None and not (0 <= body.box[0] < body.box[2] <= 1 and 0 <= body.box[1] < body.box[3] <= 1):
        raise problem(422, "bad_box", "box must be [x1, y1, x2, y2] fractions of the frame")
    now = datetime.now(UTC)
    at = datetime.fromtimestamp(body.t, UTC)
    mark = {"answer": body.answer, "spot": body.spot, "t": body.t, "at": at.isoformat(), "box": body.box,
            "by": str(p.user_id), "marked_at": now.isoformat(), "alert_id": None, "evidence_id": None}
    if body.answer == "person" and body.box is not None:
        ev = save()
        if ev is not None:
            mark["evidence_id"] = str(ev.id)
    if body.answer == "person":
        alert, _ = upsert(db, site_id, Candidate(
            "person_marked", "warning", f"mark:{owner.id}:{round(body.t)}",
            f"Person seen on the replay at {at:%H:%M:%S} UTC (marked by the operator): send someone or fly there",
            zone_id=zone_id, confidence=1.0), now)
        mark["alert_id"] = str(alert.id)
    owner.result = {**(owner.result or {}), "marks": [*(owner.result or {}).get("marks", []), mark]}
    flag_modified(owner, "result")
    audit.record(db, action=f"{entity}.mark", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity=entity, entity_id=str(owner.id), payload={k: mark[k] for k in ("answer", "spot", "at")})
    db.commit()
    return mark


def _footage(up: Upload) -> dict:
    r = up.result or {}
    start = datetime.fromisoformat(r["start"]) if r.get("start") else None
    return {"id": up.id, "patrol_id": up.patrol_id, "filename": up.filename, "status": up.status,
            "created_at": up.created_at, "from": start,
            "to": start + timedelta(seconds=r.get("duration_s") or 0) if start else None,
            "size": r.get("size"), "frames": r.get("frames"), "look_here": r.get("look_here", []),
            "people_tracked": r.get("people_tracked"), "people_together": r.get("people_together"),
            "second_opinion_s": r.get("second_opinion_s"),
            "marks": [{k: m.get(k) for k in ("answer", "spot", "t", "at", "box", "alert_id", "evidence_id")}
                      for m in r.get("marks", [])]}


def _upload(db: Session, site_id: uuid.UUID, upload_id: uuid.UUID) -> Upload:
    up = db.get(Upload, upload_id)
    if up is None or up.site_id != site_id or up.kind != "video":
        raise problem(404, "not_found", "Uploaded video not found")
    return up


@router.get("/patrols/{patrol_id}/uploaded-footage")
def list_uploaded_footage(site_id: uuid.UUID, patrol_id: uuid.UUID, db: Session = Depends(get_session),
                          _: Principal = Depends(require("dashboard.view"))):
    """The drone's own recordings uploaded for this patrol (D81), with their look-here places, newest first."""
    pt = _patrol(db, site_id, patrol_id)
    ups = db.scalars(select(Upload).where(Upload.patrol_id == pt.id, Upload.kind == "video")
                     .order_by(Upload.created_at.desc()).limit(20)).all()
    return [_footage(u) for u in ups]


@router.get("/uploads/{upload_id}/video")
def uploaded_video(site_id: uuid.UUID, upload_id: uuid.UUID, db: Session = Depends(get_session),
                   p: Principal = Depends(require("video.view"))):
    """The uploaded file itself, for the replay (byte ranges, so the player can jump to a place). Audited."""
    up = _upload(db, site_id, upload_id)
    path = pathlib.Path(up.path)
    if up.status != "done" or not path.exists():
        raise problem(404, "not_found", "Video not available (deleted after the site's video retention period?)")
    audit.record(db, action="upload.view", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="upload", entity_id=str(up.id), payload={"file": up.filename})
    db.commit()
    return FileResponse(path, media_type="video/mp4", headers={"Cache-Control": "private, no-store"})


@router.post("/uploads/{upload_id}/marks", status_code=201)
def mark_upload_spot(site_id: uuid.UUID, upload_id: uuid.UUID, body: MarkIn, db: Session = Depends(get_session),
                     p: Principal = Depends(require("alert.handle"))):
    """As for a second look's replay: "Person here" on an uploaded recording."""
    up = _upload(db, site_id, upload_id)
    r = up.result or {}
    if up.status != "done" or not r.get("start"):
        raise problem(409, "not_ready", "This upload has not been analysed yet")
    t0 = datetime.fromisoformat(r["start"]).timestamp()

    def save():
        f = frame_at(up.path, body.t - t0, body.t, tuple(r["frame_size"]))
        return save_frame(db, site_id, f, scale=1) if f else None
    _add_mark(db, site_id, p, up, "upload", body, t0, t0 + (r.get("duration_s") or 0), save, None)
    return _footage(up)


@router.get("/review/queue")
def review_queue(site_id: uuid.UUID, patrol_id: uuid.UUID | None = None, limit: int = 30,
                 db: Session = Depends(get_session), _: Principal = Depends(require("alert.handle"))):
    """One snapshot per person or hazard the AI followed in the last day that nobody has answered yet: hazards
    first, then newest. Answer with POST /labels (correct = it is a person, incorrect = not a person)."""
    since = datetime.now(UTC) - timedelta(hours=QUEUE_HOURS)
    q = (select(Observation, VideoSource.kind, VideoSource.patrol_id)
         .join(VideoSource, VideoSource.id == Observation.video_source_id)
         .join(Patrol, Patrol.id == VideoSource.patrol_id)
         .where(Observation.site_id == site_id, Observation.evidence_id.is_not(None), Observation.frame_t >= since))
    if patrol_id:
        q = q.where(VideoSource.patrol_id == patrol_id)
    rows = db.execute(q.order_by(Observation.frame_t.desc()).limit(2000)).all()
    answered = set(db.execute(select(Observation.video_source_id, Observation.track_id)
                              .join(DetectionLabel, DetectionLabel.observation_id == Observation.id)
                              .where(Observation.site_id == site_id, Observation.frame_t >= since)).all())
    seen, items = set(), []
    for o, kind, pid in rows:
        key = (o.video_source_id, o.track_id)
        if key in answered or key in seen:
            continue
        seen.add(key)
        items.append({"observation_id": o.id, "class": o.cls, "confidence": round(o.confidence, 2), "at": o.frame_t,
                      "patrol_id": pid, "source": "second look" if kind == second_look.KIND else
                      "upload" if kind.startswith("upload") else "live", "zone_id": o.zone_id,
                      "evidence_id": o.evidence_id})
    items.sort(key=lambda x: (x["class"] == "person", -x["at"].timestamp()))
    return {"items": items[:min(max(limit, 1), 100)], "waiting": len(items)}


@router.get("/observations/{observation_id}/crop")
def observation_crop(site_id: uuid.UUID, observation_id: uuid.UUID, db: Session = Depends(get_session),
                     p: Principal = Depends(require("evidence.view"))):
    """A close-up of one detection from its evidence frame, with the box drawn, for the review panel."""
    from PIL import Image, ImageDraw  # noqa: PLC0415
    o = db.get(Observation, observation_id)
    e = db.get(Evidence, o.evidence_id) if o is not None and o.evidence_id else None
    if o is None or o.site_id != site_id or e is None or not e.object_uri.startswith("file://"):
        raise problem(404, "not_found", "No snapshot for this detection")
    try:
        img = Image.open(e.object_uri.removeprefix("file://")).convert("RGB")
    except OSError:
        raise problem(404, "not_found", "Snapshot deleted after the site's retention period") from None
    x1, y1, x2, y2 = o.bbox_px
    if o.frame_w and o.frame_w != img.width:  # the frame was stored at another size
        k = img.width / o.frame_w
        x1, y1, x2, y2 = x1 * k, y1 * k, x2 * k, y2 * k
    side = max(x2 - x1, y2 - y1, 24) * 2.5  # some ground around the person shows what it is
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    box = (max(0, cx - side / 2), max(0, cy - side / 2), min(img.width, cx + side / 2), min(img.height, cy + side / 2))
    crop = img.crop(tuple(int(v) for v in box))
    d = ImageDraw.Draw(crop)
    d.rectangle((x1 - box[0], y1 - box[1], x2 - box[0], y2 - box[1]), outline=(255, 212, 0), width=2)
    if crop.width < 240:
        k = 240 / crop.width
        crop = crop.resize((240, max(1, round(crop.height * k))), Image.LANCZOS)
    buf = io.BytesIO()
    crop.save(buf, "JPEG", quality=85)
    audit.record(db, action="evidence.view", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="evidence", entity_id=str(e.id), payload={"crop_of": str(o.id)})
    db.commit()
    return Response(buf.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})
