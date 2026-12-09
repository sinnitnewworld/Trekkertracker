"""Detection feedback, the wildlife list and zone reference pictures (R4: F-AI-9, F-SITE-5, F-MAP-6)."""
import csv
import hashlib
import io
import pathlib
import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..auth.principal import Principal
from ..config import get_settings
from ..db import get_session
from ..hardening import safe_cell
from ..models.operations import Alert, DetectionLabel, Evidence, Observation, ZoneReference
from ..models.platform import Site
from ..models.site_config import Zone
from ..perception.hazards import DEFAULT_WILDLIFE, wildlife
from .deps import problem, require

router = APIRouter(prefix="/app/v1/sites/{site_id}", tags=["detections"])
MAX_IMAGE = 10 * 1024 * 1024


class LabelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    observation_id: uuid.UUID | None = None
    alert_id: uuid.UUID | None = None
    label: Literal["correct", "incorrect", "unsure"]
    correct_class: str | None = Field(None, max_length=32, description="What it really was, if not what the model said")
    note: str | None = Field(None, max_length=500)


@router.post("/labels", status_code=201)
def add_label(site_id: uuid.UUID, body: LabelIn, db: Session = Depends(get_session),
              p: Principal = Depends(require("alert.handle"))):
    """Marks a detection (or the detection behind a drone alert) as correct or wrong. Builds the evaluation set
    (F-AI-9); nothing is retrained automatically."""
    if (body.observation_id is None) == (body.alert_id is None):
        raise problem(422, "validation_failed", "Give either an observation or an alert")
    obs = db.get(Observation, body.observation_id) if body.observation_id else None
    alert = db.get(Alert, body.alert_id) if body.alert_id else None
    target = obs or alert
    if target is None or target.site_id != site_id:
        raise problem(404, "not_found", "Detection not found")
    if alert is not None and obs is None and alert.evidence_ids:
        # The alert's first evidence frame names the model that raised it.
        obs = db.scalars(select(Observation).where(Observation.evidence_id == uuid.UUID(alert.evidence_ids[0]))).first()
    lab = DetectionLabel(site_id=site_id, observation_id=body.observation_id, alert_id=body.alert_id,
                         label=body.label, correct_class=body.correct_class, note=body.note, user_id=p.user_id,
                         model_id=obs.model_id if obs else None, model_version=obs.model_version if obs else None)
    db.add(lab)
    db.flush()
    recounted = 0
    if obs is not None and obs.cls == "person" and body.observation_id is not None:
        # D80: someone said what the AI followed is (or isn't) a person: scans that counted it are counted again.
        from ..models.operations import PlannerInstruction  # noqa: PLC0415
        from ..perception.checks import zone_check_for_instruction  # noqa: PLC0415
        ids = set(db.scalars(select(Observation.instruction_id).where(
            Observation.video_source_id == obs.video_source_id, Observation.track_id == obs.track_id,
            Observation.instruction_id.is_not(None))).all())
        for ins in db.scalars(select(PlannerInstruction).where(PlannerInstruction.id.in_(ids))).all():
            if zone_check_for_instruction(db, ins):
                recounted += 1
    db.commit()
    return {"id": lab.id, "label": lab.label, "scans_recounted": recounted}


@router.get("/labels")
def labels(site_id: uuid.UUID, format: str = "json", db: Session = Depends(get_session),
           _: Principal = Depends(require("report.view"))):
    """Counts per model and class (how often the model was right), or every label as CSV for the evaluation set.
    No personal data: detection class, confidence, time, model and evidence hash only."""
    rows = db.execute(
        select(DetectionLabel, Observation.cls, Observation.confidence, Observation.frame_t, Evidence.sha256,
               Alert.rule)
        .outerjoin(Observation, Observation.id == DetectionLabel.observation_id)
        .outerjoin(Evidence, Evidence.id == Observation.evidence_id)
        .outerjoin(Alert, Alert.id == DetectionLabel.alert_id)
        .where(DetectionLabel.site_id == site_id).order_by(DetectionLabel.at)).all()
    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["labelled_at", "label", "detected_class", "correct_class", "confidence", "frame_time",
                    "alert_rule", "model_id", "model_version", "evidence_sha256"])
        for lab, cls, conf, t, sha, rule in rows:
            w.writerow([safe_cell(c) for c in (
                lab.at.isoformat(), lab.label, cls or "", lab.correct_class or "",
                f"{conf:.3f}" if conf is not None else "", t.isoformat() if t else "", rule or "",
                lab.model_id or "", lab.model_version or "", sha or "")])
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="detection-labels.csv"'})
    summary: dict[tuple, dict] = {}
    for lab, cls, _conf, _t, _sha, rule in rows:
        key = (lab.model_id or "unknown", cls or rule or "alert")
        s = summary.setdefault(key, {"model": key[0], "class": key[1], "correct": 0, "incorrect": 0, "unsure": 0})
        s[lab.label] += 1
    out = []
    for s in summary.values():
        judged = s["correct"] + s["incorrect"]
        out.append({**s, "precision": round(s["correct"] / judged, 3) if judged else None})
    return {"total": len(rows), "by_model_and_class": sorted(out, key=lambda x: (x["model"], x["class"]))}


# ---------------------------------------------------------------- wildlife list (D44)

class WildlifeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    animals: list[str] = Field(max_length=40)


@router.get("/wildlife")
def get_wildlife(site_id: uuid.UUID, db: Session = Depends(get_session),
                 _: Principal = Depends(require("dashboard.view"))):
    site = db.get(Site, site_id)
    custom = bool((site.settings or {}).get("wildlife"))
    return {"animals": wildlife(site.settings), "is_default": not custom, "default": DEFAULT_WILDLIFE}


@router.put("/wildlife")
def put_wildlife(site_id: uuid.UUID, body: WildlifeIn, db: Session = Depends(get_session),
                 p: Principal = Depends(require("site.settings"))):
    """Only these animals raise an alert near the trail (A8); every other animal is ignored."""
    animals = sorted({a.strip().lower().replace(" ", "_") for a in body.animals if a.strip()})
    if not animals:
        raise problem(422, "validation_failed", "List at least one animal",
                      "With no animals, wildlife alerts would be off. Ask for that explicitly by turning rule A8 off.")
    site = db.get(Site, site_id)
    site.settings = {**(site.settings or {}), "wildlife": animals}
    audit.record(db, action="site.wildlife", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="site", entity_id=str(site_id), payload={"animals": animals})
    db.commit()
    return {"animals": animals, "is_default": False, "default": DEFAULT_WILDLIFE}


# ---------------------------------------------------------------- zone reference pictures (A10)

def _sniff(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    return None


@router.post("/zones/{zone_id}/references", status_code=201)
async def add_reference(site_id: uuid.UUID, zone_id: uuid.UUID, request: Request, note: str | None = None,
                        db: Session = Depends(get_session), p: Principal = Depends(require("site.settings"))):
    """Uploads a picture of the zone in normal conditions (PNG or JPEG body). Operators compare it with the live view
    when the trail may be blocked; an automatic comparison needs a change-detection model (not chosen yet)."""
    zone = db.get(Zone, zone_id)
    if zone is None or zone.site_id != site_id:
        raise problem(404, "not_found", "Zone not found")
    data = await request.body()
    if len(data) > MAX_IMAGE:
        raise problem(413, "too_large", "Picture is larger than 10 MB")
    ext = _sniff(data)
    if ext is None:
        raise problem(415, "unsupported_media", "Upload a PNG or JPEG picture")
    digest = hashlib.sha256(data).hexdigest()
    folder = pathlib.Path(get_settings().data_dir) / "evidence" / str(site_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{digest}.{ext}"
    if not path.exists():
        path.write_bytes(data)
    now = datetime.now(UTC)
    e = Evidence(site_id=site_id, kind="frame", object_uri=f"file://{path.resolve()}", sha256=digest, captured_at=now,
                 retention_class="reference")
    db.add(e)
    db.flush()
    ref = ZoneReference(site_id=site_id, zone_id=zone_id, evidence_id=e.id, note=(note or "")[:300] or None,
                        added_by=p.user_id)
    db.add(ref)
    audit.record(db, action="zone.reference_added", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="zone", entity_id=str(zone_id))
    db.commit()
    return {"id": ref.id, "evidence_id": e.id, "sha256": digest}


@router.get("/zones/{zone_id}/references")
def list_references(site_id: uuid.UUID, zone_id: uuid.UUID, db: Session = Depends(get_session),
                    _: Principal = Depends(require("dashboard.view"))):
    rows = db.scalars(select(ZoneReference).where(ZoneReference.site_id == site_id, ZoneReference.zone_id == zone_id,
                                                  ZoneReference.retired_at.is_(None))
                      .order_by(ZoneReference.added_at.desc())).all()
    return [{"id": r.id, "evidence_id": r.evidence_id, "note": r.note, "added_at": r.added_at} for r in rows]


@router.delete("/zones/{zone_id}/references/{ref_id}")
def retire_reference(site_id: uuid.UUID, zone_id: uuid.UUID, ref_id: uuid.UUID, db: Session = Depends(get_session),
                     p: Principal = Depends(require("site.settings"))):
    """Retires an out-of-date picture (e.g. after the trail was rerouted). It then expires like routine evidence."""
    r = db.get(ZoneReference, ref_id)
    if r is None or r.site_id != site_id or r.zone_id != zone_id:
        raise problem(404, "not_found", "Picture not found")
    r.retired_at = datetime.now(UTC)
    e = db.get(Evidence, r.evidence_id)
    if e is not None:
        e.retention_class = "routine"
    audit.record(db, action="zone.reference_retired", actor_kind="user", actor_id=str(p.user_id), site_id=site_id,
                 entity="zone", entity_id=str(zone_id))
    db.commit()
    return {"retired": True}


@router.get("/zones/references/count")
def reference_counts(site_id: uuid.UUID, db: Session = Depends(get_session),
                     _: Principal = Depends(require("dashboard.view"))):
    rows = db.execute(select(ZoneReference.zone_id, func.count()).where(
        ZoneReference.site_id == site_id, ZoneReference.retired_at.is_(None)).group_by(ZoneReference.zone_id)).all()
    return {str(z): n for z, n in rows}
