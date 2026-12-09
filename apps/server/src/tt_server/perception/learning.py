"""Learning from the review panel, under control (D80).

People answer "person / not a person / can't tell" on snapshots of what the AI found (api/review.py). Those answers
are the station's own evaluation set: real footage from our trails, checked by a person. This module never changes
the model by itself. It does two things:

1. `export(...)` (`tt-admin labels export`): the answered snapshots as full frames plus a COCO-style file. Boxes
   people confirmed are annotations; boxes they rejected are listed as `rejected` (with what it really was).
   People an operator found on the replay and boxed ("Person here", D81) are annotations too, marked
   `missed_by_ai`: the examples a model learns most from, and the ones the comparison should be judged on. The
   frames are only *partly* labelled (other people in the same frame may not have been answered), so before training,
   finish labelling them in a labelling tool that imports COCO (for example Label Studio, Apache-2.0). Training a
   new model itself needs a graphics card and is done off the station (D-FINE's training code is Apache-2.0).
2. `compare(...)` (`tt-admin model compare`): runs the current model and a candidate on the exported frames and
   reports, for each, how many confirmed people it finds and how many rejected boxes it still calls a person.
   A candidate replaces the current model only if a person decides so after seeing it is better on both, on frames it
   was **not** trained on, and installs it with `tt-admin model install` (the licence gate applies, D39).

Snapshots show people. The export stays on the station (or an encrypted drive), is covered by the site's evidence
retention, and is never used to identify anyone (PRD §3.2).
"""
import json
import pathlib
import shutil
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.operations import DetectionLabel, Evidence, Observation, SecondLook, Upload
from .detector import Detector, Frame, iou_of
from .tracker import MIN_CONFIRM_CONF

MATCH_IOU = 0.3


def export(db: Session, site_id: uuid.UUID, out: pathlib.Path) -> dict:
    """Writes `out/images/<sha256>.png` and `out/labels.json`. Returns counts."""
    rows = db.execute(
        select(DetectionLabel, Observation, Evidence)
        .join(Observation, Observation.id == DetectionLabel.observation_id)
        .join(Evidence, Evidence.id == Observation.evidence_id)
        .where(DetectionLabel.site_id == site_id, DetectionLabel.label.in_(["correct", "incorrect"]))
        .order_by(DetectionLabel.at)).all()
    (out / "images").mkdir(parents=True, exist_ok=True)
    images: dict[str, dict] = {}
    annotations, rejected = [], []
    for lab, o, e in rows:
        src = pathlib.Path(e.object_uri.removeprefix("file://"))
        if not src.exists():
            continue  # deleted by retention
        name = f"{e.sha256}.png"
        if name not in images:
            shutil.copyfile(src, out / "images" / name)
            images[name] = {"id": len(images) + 1, "file_name": f"images/{name}", "width": o.frame_w,
                            "height": o.frame_h, "captured_at": e.captured_at.isoformat()}
        x1, y1, x2, y2 = o.bbox_px
        item = {"image_id": images[name]["id"], "bbox": [x1, y1, x2 - x1, y2 - y1], "detected_class": o.cls,
                "model": f"{o.model_id}@{o.model_version}", "confidence": round(o.confidence, 3)}
        if lab.label == "correct":
            annotations.append({**item, "id": len(annotations) + 1,
                                "category_id": 1 if o.cls == "person" else 2})
        else:
            rejected.append({**item, "really": lab.correct_class or "not a person"})
    missed = 0
    owners = [*db.scalars(select(SecondLook).where(SecondLook.site_id == site_id).order_by(SecondLook.created_at)),
              *db.scalars(select(Upload).where(Upload.site_id == site_id, Upload.kind == "video")
                          .order_by(Upload.created_at))]
    for owner in owners:
        for m in (owner.result or {}).get("marks", []):
            if m.get("answer") != "person" or not m.get("box") or not m.get("evidence_id"):
                continue
            e = db.get(Evidence, uuid.UUID(m["evidence_id"]))
            src = pathlib.Path(e.object_uri.removeprefix("file://")) if e else None
            if src is None or not src.exists():
                continue
            name = f"{e.sha256}.png"
            if name not in images:
                shutil.copyfile(src, out / "images" / name)
                w, h = _png_size(src)
                images[name] = {"id": len(images) + 1, "file_name": f"images/{name}", "width": w, "height": h,
                                "captured_at": e.captured_at.isoformat()}
            w, h = images[name]["width"], images[name]["height"]
            x1, y1, x2, y2 = m["box"]
            annotations.append({"id": len(annotations) + 1, "image_id": images[name]["id"], "category_id": 1,
                                "bbox": [round(x1 * w, 1), round(y1 * h, 1), round((x2 - x1) * w, 1),
                                         round((y2 - y1) * h, 1)], "missed_by_ai": True,
                                "source": "marked on the replay"})
            missed += 1
    doc = {"info": {"description": "Trekker Tracker review answers (D80). Partly labelled: finish labelling before "
                                   "training.", "exported_at": datetime.now(UTC).isoformat(), "site_id": str(site_id)},
           "categories": [{"id": 1, "name": "person"}, {"id": 2, "name": "hazard"}],
           "images": list(images.values()), "annotations": annotations, "rejected": rejected}
    (out / "labels.json").write_text(json.dumps(doc, indent=1))
    return {"images": len(images), "confirmed": len(annotations) - missed, "missed_by_ai": missed,
            "rejected": len(rejected)}


def _png_size(path: pathlib.Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def _frame(path: pathlib.Path) -> Frame:
    from PIL import Image  # noqa: PLC0415
    img = Image.open(path).convert("RGB")
    return Frame(img.width, img.height, img.tobytes(), t=0.0)


def score(det: Detector, folder: pathlib.Path, conf: float = MIN_CONFIRM_CONF) -> dict:
    """How one model does on an exported set: confirmed people found, rejected boxes it still calls a person."""
    doc = json.loads((folder / "labels.json").read_text())
    by_image: dict[int, dict] = {im["id"]: {"im": im, "yes": [], "no": [], "missed": []} for im in doc["images"]}
    for a in doc["annotations"]:
        if a["category_id"] == 1:
            by_image[a["image_id"]]["yes"].append(a["bbox"])
            if a.get("missed_by_ai"):
                by_image[a["image_id"]]["missed"].append(a["bbox"])
    for r in doc.get("rejected", []):
        if r["detected_class"] == "person":
            by_image[r["image_id"]]["no"].append(r["bbox"])
    found = total = fooled = rejected = missed = missed_found = 0
    for item in by_image.values():
        if not item["yes"] and not item["no"]:
            continue
        f = _frame(folder / item["im"]["file_name"])
        boxes = [d.bbox for d in det.infer([f])[0] if d.cls == "person" and d.confidence >= conf]

        def hit(b):
            x, y, w, h = b
            return any(iou_of((x, y, x + w, y + h), d) >= MATCH_IOU for d in boxes)
        total += len(item["yes"])
        found += sum(hit(b) for b in item["yes"])
        rejected += len(item["no"])
        fooled += sum(hit(b) for b in item["no"])
        missed += len(item["missed"])
        missed_found += sum(hit(b) for b in item["missed"])
    return {"model": det.model_id, "people": total, "found": found, "rejected_boxes": rejected,
            "still_called_person": fooled, "missed_by_ai": missed, "missed_found": missed_found}


def compare(current: dict, candidate: dict) -> str:
    """A plain verdict. "Better" only when it finds at least as many people *and* is fooled no more often."""
    if not current["people"] and not current["rejected_boxes"]:
        return "No answered snapshots yet: nothing to compare on."
    more = candidate["found"] - current["found"]
    fewer_wrong = current["still_called_person"] - candidate["still_called_person"]
    if more >= 0 and fewer_wrong >= 0 and (more or fewer_wrong):
        return (f"{candidate['model']} is better: finds {more} more people and is fooled {fewer_wrong} fewer times. "
                "Check these frames were not in its training set before switching.")
    if more <= 0 and fewer_wrong <= 0:
        return f"{candidate['model']} is not better. Keep {current['model']}."
    return (f"Mixed: {candidate['model']} finds {more:+d} people but is fooled {-fewer_wrong:+d} times more. "
            f"Keep {current['model']} unless missing people is the bigger problem at this site.")
