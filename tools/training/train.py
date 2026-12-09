"""Fine-tunes D-FINE (Apache-2.0) on a set made by prepare.py, and exports it for the station (D81).

Starts from the same model the station runs (`ustc-community/dfine-small-obj2coco`, or `-medium-`), keeps its
"person" class (number 0), and teaches it what people look like from a drone. Pictures go in exactly as the station
feeds them: each tile squashed to 640×640, values 0–1, no other normalising (detector.py, DetrOnnxDetector).

After each pass over the data (epoch) it measures, on the held-out flights, how many people it finds (recall) and how
many boxes it draws on nothing, at the station's own "sure enough" level (0.4). It keeps the best and exports it as
`model.onnx` with the station's input and output names (`pixel_values` → `logits`, `pred_boxes`).

    python train.py --data /path/dataset --out /path/run1 --epochs 40 --batch 8

A graphics card (CUDA) is used when there is one. Without one it works but is far too slow for real training: use it
only for `--smoke` (a two-step check that everything is wired up).
Needs the versions in requirements.txt (all permissive licences). The export check runs the file in the same
onnxruntime the station uses (1.22.1), so a model that passes here behaves the same on the station.
"""
import argparse
import json
import math
import pathlib
import random
import time

import numpy as np
from PIL import Image, ImageEnhance

SIZE = 640
CONF = 0.4          # the station's "sure enough" for a person it shows (tracker.py MIN_CONFIRM_CONF is 0.55; boxes 0.4)
MATCH_IOU = 0.3


def load(folder: pathlib.Path) -> list[dict]:
    doc = json.loads((folder / "labels.json").read_text())
    items = {im["id"]: {"path": folder / im["file_name"], "w": im["width"], "h": im["height"], "boxes": []}
             for im in doc["images"]}
    for a in doc["annotations"]:
        items[a["image_id"]]["boxes"].append(a["bbox"])
    return list(items.values())


def pixels(img: Image.Image) -> np.ndarray:
    """As the station does it: squash to 640×640, 0–1, channels first."""
    x = np.asarray(img.convert("RGB").resize((SIZE, SIZE), Image.BILINEAR), dtype=np.float32) / 255.0
    return x.transpose(2, 0, 1)


def example(it: dict, augment: bool, rnd: random.Random):
    img = Image.open(it["path"]).convert("RGB")
    boxes = [list(b) for b in it["boxes"]]
    if augment:
        if rnd.random() < 0.5:  # mirror
            img = img.transpose(Image.FLIP_LEFT_RIGHT)
            boxes = [[it["w"] - x - w, y, w, h] for x, y, w, h in boxes]
        img = ImageEnhance.Brightness(img).enhance(rnd.uniform(0.7, 1.3))  # shade, haze, evening
        img = ImageEnhance.Contrast(img).enhance(rnd.uniform(0.7, 1.3))
    # D-FINE's targets: centre x, centre y, width, height as fractions; class 0 = person.
    target = [[(x + w / 2) / it["w"], (y + h / 2) / it["h"], w / it["w"], h / it["h"]] for x, y, w, h in boxes]
    return pixels(img), target


def iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def evaluate(model, items: list[dict], device, batch: int) -> dict:
    """Recall and false boxes at CONF on held-out tiles, matching at IoU ≥ MATCH_IOU (as `model compare`)."""
    import torch  # noqa: PLC0415
    model.eval()
    people = found = false = 0
    with torch.no_grad():
        for i in range(0, len(items), batch):
            part = items[i:i + batch]
            x = torch.from_numpy(np.stack([pixels(Image.open(it["path"])) for it in part])).to(device)
            out = model(pixel_values=x)
            scores = out.logits[..., 0].sigmoid().cpu().numpy()
            boxes = out.pred_boxes.cpu().numpy()
            for it, sc, bx in zip(part, scores, boxes, strict=True):
                pred = [((cx - w / 2) * it["w"], (cy - h / 2) * it["h"], (cx + w / 2) * it["w"], (cy + h / 2) * it["h"])
                        for (cx, cy, w, h), s in zip(bx, sc, strict=True) if s >= CONF]
                truth = [(x, y, x + w, y + h) for x, y, w, h in it["boxes"]]
                used = set()
                for t in truth:
                    best = max(((iou(t, p), k) for k, p in enumerate(pred) if k not in used), default=(0, -1))
                    if best[0] >= MATCH_IOU:
                        used.add(best[1])
                        found += 1
                people += len(truth)
                false += len(pred) - len(used)
    model.train()
    return {"people": people, "found": found, "recall": round(found / people, 3) if people else None,
            "false_boxes": false, "tiles": len(items)}


class _Export:
    """Wraps the model so the ONNX file has the station's names: pixel_values → logits, pred_boxes."""

    def __new__(cls, model):
        import torch  # noqa: PLC0415

        class Wrap(torch.nn.Module):
            def __init__(self, m):
                super().__init__()
                self.m = m

            def forward(self, pixel_values):
                out = self.m(pixel_values=pixel_values)
                return out.logits, out.pred_boxes
        return Wrap(model)


def _station_compatible(path: pathlib.Path) -> dict:
    """Two rewrites so the station's onnxruntime (1.22) runs the file correctly and at full speed:
    - the base model works out its position pattern in double precision, and 1.22 has no double Sin/Cos: wrap each
      in casts to float and back;
    - CastLike steps (one per scaling constant) can't be pre-computed by 1.22, which then can't merge the scaling into
      the convolutions: turn each into a plain Cast to the type it copies.
    Returns how many of each were changed."""
    import onnx  # noqa: PLC0415
    from onnx import TensorProto, helper  # noqa: PLC0415
    m = onnx.load(str(path))
    inferred = onnx.shape_inference.infer_shapes(m).graph
    types = {v.name: v.type.tensor_type.elem_type for v in [*inferred.value_info, *inferred.input, *inferred.output]}
    types.update({i.name: i.data_type for i in m.graph.initializer})
    nodes, trig, castlike = [], 0, 0
    for n in m.graph.node:
        if n.op_type in ("Sin", "Cos") and types.get(n.input[0]) == TensorProto.DOUBLE:
            f_in, f_out = f"{n.name}/in_f32", f"{n.name}/out_f32"
            nodes.append(helper.make_node("Cast", [n.input[0]], [f_in], to=TensorProto.FLOAT, name=f_in))
            nodes.append(helper.make_node(n.op_type, [f_in], [f_out], name=n.name))
            nodes.append(helper.make_node("Cast", [f_out], [n.output[0]], to=TensorProto.DOUBLE, name=f_out))
            trig += 1
        elif n.op_type == "CastLike" and types.get(n.input[1]):
            nodes.append(helper.make_node("Cast", [n.input[0]], [n.output[0]], to=types[n.input[1]], name=n.name))
            castlike += 1
        else:
            nodes.append(n)
    if trig or castlike:
        del m.graph.node[:]
        m.graph.node.extend(nodes)
        onnx.checker.check_model(m)
        onnx.save(m, str(path))
    return {"float_sin_cos": trig, "castlike_to_cast": castlike}


def _fold_batchnorm(model) -> int:
    """Merge each batch-norm into the convolution before it (exact maths, fewer steps). Without this the station's
    runtime can't use its fast convolution layout and the model runs about 60% slower. Returns how many merged."""
    import torch  # noqa: PLC0415
    from torch.nn.utils.fusion import fuse_conv_bn_eval  # noqa: PLC0415
    merged = 0
    for mod in list(model.modules()):
        kids = list(mod.named_children())
        for (cn, c), (bn, b) in zip(kids, kids[1:], strict=False):
            if isinstance(c, torch.nn.Conv2d) and isinstance(b, torch.nn.BatchNorm2d):
                setattr(mod, cn, fuse_conv_bn_eval(c, b))
                setattr(mod, bn, torch.nn.Identity())
                merged += 1
    return merged


def export(model, path: pathlib.Path) -> dict:
    """Write the ONNX file and check it finds the same things as the trained model.

    Uses the newer exporter (torch.export): the older tracer gives a model whose answers differ for D-FINE. The
    300 answers can come out in a different order when two are nearly tied, so the check compares them as sets:
    the sorted scores, and that each of the 20 strongest boxes is also in the file's answer."""
    import numpy as np  # noqa: PLC0415
    import onnxruntime as ort  # noqa: PLC0415
    import torch  # noqa: PLC0415
    import transformers.models.d_fine.modeling_d_fine as md  # noqa: PLC0415
    import copy  # noqa: PLC0415
    model = model.to("cpu").eval()
    lean = copy.deepcopy(model)
    merged = _fold_batchnorm(lean)
    if hasattr(md, "torch_compilable_check"):  # a shape check the exporter can't translate; not needed in the file
        md.torch_compilable_check = lambda *a, **k: None
    # An example batch of 2: with 1 the exporter fixes the batch size at 1. optimize=False: the exporter's own
    # tidy-up gives a graph that onnxruntime 1.22 (the station's) then computes differently (scores off by ~0.02).
    torch.onnx.export(_Export(lean), (torch.zeros(2, 3, SIZE, SIZE),), str(path), dynamo=True, opset_version=18,
                      input_names=["pixel_values"], output_names=["logits", "pred_boxes"], optimize=False,
                      dynamic_shapes=({0: torch.export.Dim.DYNAMIC},), external_data=False)
    fixed = _station_compatible(path)
    ort.set_default_logger_severity(3)  # quiet notes about steps it can't pre-compute
    sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    score_diff = box_diff = 0.0
    for seed, batch in ((0, 1), (1, 3), (2, 1)):
        probe = torch.rand(batch, 3, SIZE, SIZE, generator=torch.Generator().manual_seed(seed))
        with torch.no_grad():
            wl, wb = (v.numpy() for v in _Export(model)(probe))
        gl, gb = sess.run(["logits", "pred_boxes"], {"pixel_values": probe.numpy()})
        for i in range(batch):
            ws, gs = wl[i].max(-1), gl[i].max(-1)
            score_diff = max(score_diff, float(np.abs(np.sort(ws) - np.sort(gs)).max()))
            box_diff = max(box_diff, *(float(np.abs(gb[i] - wb[i][q]).sum(-1).min()) for q in np.argsort(-ws)[:20]))
    if score_diff > 0.01 or box_diff > 0.01:
        raise SystemExit(f"The exported model does not match the trained one (scores differ by {score_diff:.4f}, "
                         f"boxes by {box_diff:.4f}); not usable. Try the versions in requirements.txt.")
    return {"onnxruntime": ort.__version__, "rewrites": fixed, "batchnorms_merged": merged,
            "score_difference": round(score_diff, 5), "box_difference": round(box_diff, 5)}


def main() -> None:
    import torch  # noqa: PLC0415
    from transformers import DFineForObjectDetection  # noqa: PLC0415
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, help="a folder made by prepare.py")
    ap.add_argument("--out", required=True)
    ap.add_argument("--base", default="ustc-community/dfine-small-obj2coco",
                    help="the model to start from (Apache-2.0); -medium- for the bigger one")
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--smoke", action="store_true", help="two steps and an export: checks the setup, trains nothing")
    a = ap.parse_args()
    data, out = pathlib.Path(a.data), pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    train, val = load(data / "train"), load(data / "val")
    if not train:
        raise SystemExit("The training set is empty.")
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = DFineForObjectDetection.from_pretrained(a.base).to(device)
    if model.config.id2label.get(0) != "person":
        raise SystemExit(f"{a.base}: class 0 is not 'person'; the station expects it there")
    backbone = [p for n, p in model.named_parameters() if "backbone" in n]
    rest = [p for n, p in model.named_parameters() if "backbone" not in n]
    opt = torch.optim.AdamW([{"params": backbone, "lr": a.lr / 10}, {"params": rest, "lr": a.lr}], weight_decay=1e-4)
    steps = 2 if a.smoke else a.epochs * math.ceil(len(train) / a.batch)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: 0.5 * (1 + math.cos(math.pi * min(s, steps) / steps)))
    rnd = random.Random(7)
    report = {"base": a.base, "device": str(device), "train_tiles": len(train), "val_tiles": len(val),
              "before": evaluate(model, val, device, a.batch) if val and not a.smoke else None, "epochs": []}
    print(json.dumps({"before": report["before"]}))
    best, step, began = None, 0, time.time()
    model.train()
    for epoch in range(1 if a.smoke else a.epochs):
        rnd.shuffle(train)
        total = 0.0
        for i in range(0, len(train), a.batch):
            xs, labels = [], []
            for it in train[i:i + a.batch]:
                x, tgt = example(it, True, rnd)
                xs.append(x)
                labels.append({"class_labels": torch.zeros(len(tgt), dtype=torch.long, device=device),
                               "boxes": torch.tensor(tgt, dtype=torch.float32, device=device).reshape(-1, 4)})
            loss = model(pixel_values=torch.from_numpy(np.stack(xs)).to(device), labels=labels).loss
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 0.1)
            opt.step()
            sched.step()
            total += loss.item()
            step += 1
            if step >= steps:
                break
        score = evaluate(model, val, device, a.batch) if val and not a.smoke else None
        row = {"epoch": epoch + 1, "loss": round(total / max(1, step), 4), "val": score,
               "minutes": round((time.time() - began) / 60, 1)}
        report["epochs"].append(row)
        print(json.dumps(row))
        better = score is None or best is None or (score["recall"] or 0, -score["false_boxes"]) > (
            best["recall"] or 0, -best["false_boxes"])
        if better:
            best = score
            model.save_pretrained(out / "best")
        if step >= steps:
            break
    best_model = DFineForObjectDetection.from_pretrained(out / "best")
    report["export_check"] = export(best_model, out / "model.onnx")
    report["best"] = best
    (out / "report.json").write_text(json.dumps(report, indent=1))
    print(json.dumps({"model": str(out / "model.onnx"), "best": best, "export_check": report["export_check"]}))


if __name__ == "__main__":
    main()
