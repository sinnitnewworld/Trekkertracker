"""Builds a training set for an aerial person model (D81) from:

- the station's own answers (`trekker-station admin labels export`): people confirmed on the Review page, and people
  operators boxed on the replay because the AI had missed them (`missed_by_ai`);
- a public aerial dataset in Pascal VOC form (images plus one .xml per image), such as HERIDAL. Check its licence
  first (HERIDAL: CC BY 3.0 per the AIR project; confirm on its own page).

Big drone photos are cut into square tiles about the size the station analyses (`--tile`, 640 by default), because
the station also looks at tiles: a small person in a 4000-pixel photo is the same small person in a tile. Each tile
keeps the people mostly inside it. Tiles with nobody are kept at a lower rate (`--empty-share`), from the public
dataset only: the station's frames are only partly labelled, so an "empty" tile from them may hide a person.

The validation set is held out by flight, not by frame: neighbouring frames look alike, so a random split would
flatter the model. Station frames are grouped by day; public images by their own train/test folders when they have
them, otherwise by file name.

    python prepare.py --station /path/labels-2026-12 --voc /path/heridal --out /path/dataset

Writes `dataset/train` and `dataset/val`, each with `images/` and a COCO `labels.json` (one class: person).
Needs: Pillow (MIT-CMU licence).
"""
import argparse
import hashlib
import json
import pathlib
import random
import xml.etree.ElementTree as ET

from PIL import Image

KEEP_INSIDE = 0.6   # a person is kept in a tile when at least this share of their box is inside it
MIN_SIDE = 4        # pixels: smaller boxes (after cutting) are left out


def tiles(w: int, h: int, size: int, overlap: float = 0.2) -> list[tuple[int, int, int, int]]:
    """Square tiles of `size` covering the image with overlap; one tile (the whole image) if it is small."""
    if w <= size and h <= size:
        return [(0, 0, w, h)]
    step = max(1, int(size * (1 - overlap)))
    xs = list(range(0, max(w - size, 0) + 1, step)) or [0]
    ys = list(range(0, max(h - size, 0) + 1, step)) or [0]
    if xs[-1] + size < w:
        xs.append(w - size)
    if ys[-1] + size < h:
        ys.append(h - size)
    return [(x, y, min(size, w), min(size, h)) for y in ys for x in xs]


def cut(boxes: list[list[float]], t: tuple[int, int, int, int]) -> list[list[float]]:
    """The boxes (x, y, w, h in image pixels) mostly inside tile t, in tile pixels."""
    x0, y0, tw, th = t
    out = []
    for x, y, w, h in boxes:
        ix1, iy1 = max(x, x0), max(y, y0)
        ix2, iy2 = min(x + w, x0 + tw), min(y + h, y0 + th)
        if ix2 <= ix1 or iy2 <= iy1 or w * h <= 0:
            continue
        if (ix2 - ix1) * (iy2 - iy1) / (w * h) < KEEP_INSIDE:
            continue
        if ix2 - ix1 < MIN_SIDE or iy2 - iy1 < MIN_SIDE:
            continue
        out.append([round(ix1 - x0, 1), round(iy1 - y0, 1), round(ix2 - ix1, 1), round(iy2 - iy1, 1)])
    return out


def station_images(folder: pathlib.Path) -> list[dict]:
    """People confirmed or boxed by operators, from a station labels export."""
    doc = json.loads((folder / "labels.json").read_text())
    by_id = {im["id"]: {"path": folder / im["file_name"], "boxes": [], "group": "station:" + im.get(
        "captured_at", "")[:10], "partial": True} for im in doc["images"]}
    for a in doc["annotations"]:
        if a.get("category_id") == 1:
            by_id[a["image_id"]]["boxes"].append(a["bbox"])
    return [x for x in by_id.values() if x["boxes"]]


def voc_images(folder: pathlib.Path, names: set[str]) -> list[dict]:
    """Images with Pascal VOC .xml files beside them (or in a sibling `labels`/`Annotations` folder)."""
    out = []
    for xml in sorted(folder.rglob("*.xml")):
        root = ET.parse(xml).getroot()
        fname = root.findtext("filename") or ""
        candidates = [xml.with_suffix(s) for s in (".jpg", ".JPG", ".jpeg", ".png", ".PNG")]
        for sib in (xml.parent.parent, xml.parent.parent / "images"):
            candidates += [sib / fname] if fname else []
        img = next((c for c in candidates if c.is_file()), None)
        if img is None:
            continue
        boxes = []
        for obj in root.iter("object"):
            if (obj.findtext("name") or "").strip().lower() not in names:
                continue
            b = obj.find("bndbox")
            x1, y1, x2, y2 = (float(b.findtext(k)) for k in ("xmin", "ymin", "xmax", "ymax"))
            boxes.append([x1, y1, x2 - x1, y2 - y1])
        parts = {p.lower() for p in img.relative_to(folder).parts[:-1]}
        group = ("voc:test" if parts & {"test", "testimages", "val", "valid"} else
                 "voc:train" if parts & {"train", "trainimages"} else "voc:" + img.stem)
        out.append({"path": img, "boxes": boxes, "group": group, "partial": False})
    return out


def is_val(group: str, share: float) -> bool:
    if group == "voc:test":
        return True
    if group == "voc:train":
        return False
    return int(hashlib.sha256(group.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF < share


def build(items: list[dict], out: pathlib.Path, size: int, empty_share: float, val_share: float,
          seed: int = 7) -> dict:
    rnd = random.Random(seed)
    sets = {"train": {"images": [], "annotations": []}, "val": {"images": [], "annotations": []}}
    for name in sets:
        (out / name / "images").mkdir(parents=True, exist_ok=True)
    for it in items:
        split = "val" if is_val(it["group"], val_share) else "train"
        doc = sets[split]
        with Image.open(it["path"]) as im:
            im = im.convert("RGB")
            for t in tiles(im.width, im.height, size):
                kept = cut(it["boxes"], t)
                if not kept and (it["partial"] or rnd.random() >= empty_share):
                    continue
                name = f"{hashlib.sha256(str(it['path']).encode()).hexdigest()[:12]}_{t[0]}_{t[1]}.jpg"
                im.crop((t[0], t[1], t[0] + t[2], t[1] + t[3])).save(out / split / "images" / name, quality=92)
                iid = len(doc["images"]) + 1
                doc["images"].append({"id": iid, "file_name": f"images/{name}", "width": t[2], "height": t[3],
                                      "group": it["group"]})
                for b in kept:
                    doc["annotations"].append({"id": len(doc["annotations"]) + 1, "image_id": iid, "category_id": 1,
                                               "bbox": b, "area": round(b[2] * b[3], 1), "iscrowd": 0})
    counts = {}
    for name, doc in sets.items():
        doc["categories"] = [{"id": 1, "name": "person"}]
        (out / name / "labels.json").write_text(json.dumps(doc))
        counts[name] = {"tiles": len(doc["images"]), "people": len(doc["annotations"])}
    return counts


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--station", action="append", default=[], help="a folder made by `labels export` (repeatable)")
    ap.add_argument("--voc", action="append", default=[], help="a Pascal VOC dataset folder, e.g. HERIDAL")
    ap.add_argument("--voc-class", action="append", default=None, help="VOC class names meaning person "
                    "(default: person, human, people, pedestrian)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tile", type=int, default=640)
    ap.add_argument("--empty-share", type=float, default=0.25, help="share of empty public tiles kept")
    ap.add_argument("--val-share", type=float, default=0.15)
    a = ap.parse_args()
    names = {n.lower() for n in (a.voc_class or ["person", "human", "people", "pedestrian"])}
    items = [x for f in a.station for x in station_images(pathlib.Path(f))]
    items += [x for f in a.voc for x in voc_images(pathlib.Path(f), names)]
    if not items:
        raise SystemExit("No labelled images found. Check the folders.")
    print(json.dumps(build(items, pathlib.Path(a.out), a.tile, a.empty_share, a.val_share)))


if __name__ == "__main__":
    main()
