"""One interface for every detection model (TRD §7.1, D26/O4), the model registry (T-AI-1) and the licence gate
(T-AI-2, D39).

The production person model is not chosen yet. Until it is, the field station can run:
- an ONNX model from the registry manifest, permissive licence only: a YOLO-style detector, or a DETR-style one such
  as D-FINE or RT-DETR (`format: "detr"`), which looks at the frame in overlapping tiles so small, distant people
  are found (see `tt-admin model install`), or
- the `test-marker` detector, which finds bright red marker boards. It is for pipeline tests and the ground-marker
  georeferencing check (T-GEO-4). It is not a person detector and a release build refuses it.

No face detection, face crops or re-identification embeddings anywhere (T-AI-8).
"""
import hashlib
import json
import math
import os
import pathlib
from dataclasses import dataclass, field
from typing import Literal, Protocol

APPROVED_LICENCES = frozenset({"Apache-2.0", "MIT", "BSD-2-Clause", "BSD-3-Clause"})


@dataclass
class Frame:
    """One decoded RGB frame (rgb24, row-major). `t` is the capture time in seconds since the epoch."""
    width: int
    height: int
    rgb: bytes
    t: float
    arrived: float = 0.0  # when the station received it, for latency


@dataclass
class Detection:
    cls: str
    confidence: float
    bbox: tuple[float, float, float, float]  # pixels: x1, y1, x2, y2
    track_id: int | None = None
    model: tuple[str, str] | None = None  # (id, version) when several models run side by side
    confirmed: bool = False  # seen in enough frames to count (tracker.py); one frame never is


class Detector(Protocol):
    model_id: str
    model_version: str
    modality: Literal["rgb", "thermal"]
    classes: list[str]
    licence: str

    def infer(self, frames: list[Frame]) -> list[list[Detection]]: ...


class ModelError(RuntimeError):
    pass


@dataclass
class ModelEntry:
    id: str
    version: str
    file: str
    input_size: int
    classes: list[str]
    licence: str
    sha256: str
    modality: str = "rgb"
    dataset_licence: str | None = None
    extra: dict = field(default_factory=dict)
    # "yolo": one output [1, 4 + C, N] on a letterboxed input. "detr": outputs `logits` [1, Q, K] and `pred_boxes`
    # [1, Q, 4] (centre x, y, width, height as fractions of the input), as D-FINE and RT-DETR export them.
    format: str = "yolo"
    # Where each class in `classes` sits in the model's own outputs, when the model knows more classes (COCO has 80).
    class_index: dict[str, int] | None = None
    # Split each frame into a columns x rows grid of overlapping tiles and analyse each one: people far below the
    # drone are a few pixels tall, and a whole frame squeezed into the model's input loses them (D74).
    tiles: tuple[int, int] = (1, 1)
    overlap: float = 0.2
    normalize: bool = False  # ImageNet mean/std on the input (some exports expect it)
    source: str = ""  # where the file came from, for the record


def load_registry(path: str | pathlib.Path) -> list[ModelEntry]:
    data = json.loads(pathlib.Path(path).read_text())
    out = []
    for m in data["models"]:
        if "tiles" in m:
            m = {**m, "tiles": tuple(m["tiles"])}
        out.append(ModelEntry(**m))
    return out


def check_release(entries: list, release: bool) -> list[str]:
    """Problems that stop a release build: unapproved licence, unapproved dataset licence, or a test-only model."""
    problems = []
    if not release:
        return problems
    for m in entries:
        if m.licence not in APPROVED_LICENCES:
            problems.append(f"{m.id}: licence {m.licence} is not on the approved list")
        if m.dataset_licence is not None and m.dataset_licence not in APPROVED_LICENCES | {"CC-BY-4.0", "CC0-1.0"}:
            problems.append(f"{m.id}: training data licence {m.dataset_licence} does not allow commercial use")
        if m.id.startswith("test-"):
            problems.append(f"{m.id}: test-only detector")
    return problems


class MarkerDetector:
    """Finds saturated red blobs. Pipeline tests and ground-marker checks only (see module docstring)."""
    model_id = "test-marker"
    model_version = "1"
    modality = "rgb"
    licence = "MIT"

    def __init__(self, cls: str = "person", step: int = 2, min_px: int = 6):
        self.classes = [cls]
        self.cls, self.step, self.min_px = cls, step, min_px

    def _is_marker(self, rgb: bytes, i: int) -> bool:
        r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
        return r > 170 and g < 90 and b < 90

    def infer(self, frames: list[Frame]) -> list[list[Detection]]:
        return [self._one(f) for f in frames]

    def _one(self, f: Frame) -> list[Detection]:
        s, w, h = self.step, f.width, f.height
        gw, gh = (w + s - 1) // s, (h + s - 1) // s
        hit = bytearray(gw * gh)
        for gy in range(gh):
            row = gy * s * w
            for gx in range(gw):
                if self._is_marker(f.rgb, (row + gx * s) * 3):
                    hit[gy * gw + gx] = 1
        seen = bytearray(gw * gh)
        out = []
        for start in range(gw * gh):
            if not hit[start] or seen[start]:
                continue
            stack, seen[start] = [start], 1
            x1 = y1 = 10**9
            x2 = y2 = n = 0
            while stack:
                c = stack.pop()
                n += 1
                cx, cy = c % gw, c // gw
                x1, y1, x2, y2 = min(x1, cx), min(y1, cy), max(x2, cx), max(y2, cy)
                for nb in (c - 1 if cx else -1, c + 1 if cx < gw - 1 else -1, c - gw, c + gw):
                    if 0 <= nb < gw * gh and hit[nb] and not seen[nb]:
                        seen[nb] = 1
                        stack.append(nb)
            if n * s * s >= self.min_px:
                fill = n / ((x2 - x1 + 1) * (y2 - y1 + 1))
                out.append(Detection(self.cls, round(0.5 + 0.5 * fill, 3),
                                     (x1 * s, y1 * s, min(w, (x2 + 1) * s), min(h, (y2 + 1) * s))))
        return out


class ScriptedDetector:
    """Returns pre-set detections in order; for unit tests."""
    model_id = "test-scripted"
    model_version = "1"
    modality = "rgb"
    licence = "MIT"
    classes = ["person"]

    def __init__(self, script: list[list[Detection]]):
        self.script = list(script)

    def infer(self, frames: list[Frame]) -> list[list[Detection]]:
        return [[Detection(d.cls, d.confidence, d.bbox) for d in (self.script.pop(0) if self.script else [])]
                for _ in frames]


class OnnxDetector:
    """A YOLO-style ONNX detector (output [1, 4 + C, N] or [1, N, 4 + C], boxes as centre x, y, width, height on the
    letterboxed input). Needs `numpy` and `onnxruntime` installed on the field station (`uv sync --extra vision`)."""

    def __init__(self, entry: ModelEntry, model_dir: pathlib.Path, conf: float = 0.25, iou: float = 0.5,
                 threads: int = 0):
        path = model_dir / entry.file
        if file_digest(path) != entry.sha256:
            raise ModelError(f"{entry.id}: file checksum does not match the registry")
        try:
            import onnxruntime as ort  # noqa: PLC0415
        except ImportError as e:
            raise ModelError("onnxruntime is not installed on this station") from e
        self.session = new_session(ort, path, threads)
        self.input_name = self.session.get_inputs()[0].name
        self.entry, self.conf, self.iou = entry, conf, iou
        self.model_id, self.model_version, self.licence = entry.id, entry.version, entry.licence
        self.modality, self.classes = entry.modality, entry.classes

    def infer(self, frames: list[Frame]) -> list[list[Detection]]:
        import numpy as np  # noqa: PLC0415
        out = []
        for f in frames:
            img = np.frombuffer(f.rgb, dtype=np.uint8).reshape(f.height, f.width, 3)
            x, scale, pad = letterbox(img, self.entry.input_size)
            raw = self.session.run(None, {self.input_name: x})[0]
            out.append(postprocess(raw, scale, pad, self.classes, self.conf, self.iou))
        return out


class DetrOnnxDetector:
    """A DETR-style ONNX detector (D-FINE, RT-DETR) run over overlapping tiles of each frame. Scores are sigmoids of
    the logits; boxes are centre x, y, width, height as fractions of the tile. Duplicates where tiles overlap are
    merged. Needs `numpy` and `onnxruntime` (both in the station image)."""

    def __init__(self, entry: ModelEntry, model_dir: pathlib.Path, conf: float = 0.3, iou: float = 0.5,
                 session=None, contain: float = 0.7, threads: int = 0):
        if session is None:
            path = model_dir / entry.file
            if file_digest(path) != entry.sha256:
                raise ModelError(f"{entry.id}: file checksum does not match the registry")
            try:
                import onnxruntime as ort  # noqa: PLC0415
            except ImportError as e:
                raise ModelError("onnxruntime is not installed on this station") from e
            session = new_session(ort, path, threads)
        self.session = session
        names = [o.name for o in session.get_outputs()]
        if "logits" not in names or "pred_boxes" not in names:
            raise ModelError(f"{entry.id}: expected outputs 'logits' and 'pred_boxes', found {names}")
        self.input_name = session.get_inputs()[0].name
        # A named or missing first dimension means any batch size; a fixed 1 means one tile per call.
        shape = getattr(session.get_inputs()[0], "shape", None) or [1]
        self.batched = not isinstance(shape[0], int)
        self.out_names = names
        self.class_index = entry.class_index or {c: i for i, c in enumerate(entry.classes)}
        self.entry, self.conf, self.iou = entry, conf, iou
        # A person cut by a tile edge also gets a box for the part in that tile. Such a part box lies mostly
        # inside the whole-person box from the next tile but overlaps it too little for `iou`, so it would be
        # counted twice. Drop a smaller box when this share of it is inside a stronger one (1.0 or more: off).
        self.contain = contain
        self.model_id, self.model_version, self.licence = entry.id, entry.version, entry.licence
        self.modality, self.classes = entry.modality, entry.classes

    # Search detail (D81): when set, tiles are about this many frame pixels wide, so a small far-away person fills
    # more of the model's input. 0 keeps the registry's fixed grid (live view).
    tile_px: int = 0
    whole: bool = False  # one tile, the whole frame (a close-up already cut out, search.second_opinion)

    def grid(self, w: int, h: int) -> tuple[int, int]:
        if self.whole:
            return 1, 1
        nx, ny = self.entry.tiles
        if self.tile_px > 0:
            ov = self.entry.overlap
            need = lambda size: max(1, math.ceil((size / self.tile_px - ov) / (1 - ov)))  # noqa: E731
            nx, ny = max(nx, need(w)), max(ny, need(h))
        return nx, ny

    def tile_boxes(self, w: int, h: int) -> list[tuple[int, int, int, int]]:
        nx, ny = self.grid(w, h)
        ov = self.entry.overlap
        tw = w if nx == 1 else min(w, math.ceil(w / (nx - (nx - 1) * ov)))
        th = h if ny == 1 else min(h, math.ceil(h / (ny - (ny - 1) * ov)))
        out = []
        for j in range(ny):
            for i in range(nx):
                x0 = min(int(i * tw * (1 - ov)), w - tw)
                y0 = min(int(j * th * (1 - ov)), h - th)
                out.append((x0, y0, tw, th))
        return out

    def _pixels(self, img, x0: int, y0: int, tw: int, th: int):
        import numpy as np  # noqa: PLC0415
        from PIL import Image  # noqa: PLC0415
        size = self.entry.input_size
        crop = Image.fromarray(img[y0:y0 + th, x0:x0 + tw]).resize((size, size), Image.BILINEAR)
        x = np.asarray(crop, dtype=np.float32) / 255.0
        if self.entry.normalize:
            x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
        return x.transpose(2, 0, 1)

    def _run(self, tiles) -> list[tuple]:
        """(logits, boxes) per tile. All tiles go in one call when the model takes any batch size: the same
        results; on a laptop processor no faster (the model's own work is 96 % of the time), on a GPU the usual
        gain of batching (docs/qa/detection-check-2.md)."""
        import numpy as np  # noqa: PLC0415
        batches = [np.stack(tiles)] if self.batched else [t[None] for t in tiles]
        out = []
        for x in batches:
            res = dict(zip(self.out_names, self.session.run(None, {self.input_name: x})))
            out += list(zip(np.asarray(res["logits"]), np.asarray(res["pred_boxes"]), strict=True))
        return out

    def _found(self, logits, boxes, x0: int, y0: int, tw: int, th: int) -> list[Detection]:
        import numpy as np  # noqa: PLC0415
        out = []
        for cls, k in self.class_index.items():
            scores = 1 / (1 + np.exp(-logits[:, k]))
            for q in np.nonzero(scores >= self.conf)[0]:
                cx, cy, bw, bh = boxes[q]
                out.append(Detection(cls, round(float(scores[q]), 4),
                                     (float(x0 + (cx - bw / 2) * tw), float(y0 + (cy - bh / 2) * th),
                                      float(x0 + (cx + bw / 2) * tw), float(y0 + (cy + bh / 2) * th))))
        return out

    def _part_of(self, a, b) -> bool:
        """a is a smaller box mostly inside the (stronger) box b: the same person cut by a tile edge."""
        area = lambda x: (x[2] - x[0]) * (x[3] - x[1])  # noqa: E731
        # A head or half a body is 5–60 % of the whole box; a far-away person inside a big wrong box is less.
        return self.contain < 1 and 0.05 * area(b) <= area(a) < 0.6 * area(b) and share_inside(a, b) >= self.contain

    @staticmethod
    def _cuts(b, tile, w: int, h: int) -> set[tuple[str, float]]:
        """The inner tile edges (not the frame's own edges) that box b runs into: there the tile cut the person."""
        x0, y0, tw, th = tile
        mx, my = max(2.0, 0.02 * tw), max(2.0, 0.02 * th)
        out = set()
        if x0 > 0 and b[0] <= x0 + mx:
            out.add(("l", x0))
        if x0 + tw < w and b[2] >= x0 + tw - mx:
            out.add(("r", x0 + tw))
        if y0 > 0 and b[1] <= y0 + my:
            out.add(("t", y0))
        if y0 + th < h and b[3] >= y0 + th - my:
            out.add(("b", y0 + th))
        return out

    @staticmethod
    def _halves_meet(a, ca, b, cb) -> str | None:
        """a's far side and b's near side were both cut on the same seam (b's tile starts inside a's), and the two
        boxes line up across it: two halves of one person, neither tile seeing them whole. Returns the seam."""
        # far/near side; the axis the boxes must line up along (lo, hi); a's far edge and b's near edge (must touch)
        for far, near, (lo, hi), (a_end, b_start) in (("b", "t", (0, 2), (3, 1)), ("r", "l", (1, 3), (2, 0))):
            for side, edge in ca:
                if side != far or not any(s == near and e < edge for s, e in cb):
                    continue
                along = min(a[hi], b[hi]) - max(a[lo], b[lo])
                if along >= 0.5 * min(a[hi] - a[lo], b[hi] - b[lo]) and a[a_end] >= b[b_start]:
                    return far
        return None

    def _join_halves(self, found: list[tuple[Detection, tuple]], w: int, h: int) -> list[Detection]:
        """A person on a tile seam whom neither tile sees whole comes back as two part boxes (say head and chest
        from the upper tile, legs from the lower one). Neither lies mostly inside the other, so `_part_of` can't
        catch it; join such pairs into one box with the stronger score."""
        items = [(d, self._cuts(d.bbox, t, w, h)) for d, t in found]
        joined = True
        while joined:
            joined = False
            for i in range(len(items)):
                for j in range(len(items)):
                    if i == j or items[i][0].cls != items[j][0].cls:
                        continue
                    (a, ca), (b, cb) = items[i], items[j]
                    seam = self._halves_meet(a.bbox, ca, b.bbox, cb)
                    if seam is None:
                        continue
                    box = (min(a.bbox[0], b.bbox[0]), min(a.bbox[1], b.bbox[1]),
                           max(a.bbox[2], b.bbox[2]), max(a.bbox[3], b.bbox[3]))
                    near = "t" if seam == "b" else "l"
                    cuts = {c for c in ca if c[0] != seam} | {c for c in cb if c[0] != near}
                    items = [x for k, x in enumerate(items) if k not in (i, j)]
                    items.append((Detection(a.cls, max(a.confidence, b.confidence), box), cuts))
                    joined = True
                    break
                if joined:
                    break
        return [d for d, _ in items]

    def infer(self, frames: list[Frame]) -> list[list[Detection]]:
        import numpy as np  # noqa: PLC0415
        out = []
        for f in frames:
            img = np.frombuffer(f.rgb, dtype=np.uint8).reshape(f.height, f.width, 3)
            tiles = self.tile_boxes(f.width, f.height)
            found = [(d, t) for t, (lg, bx) in zip(tiles, self._run([self._pixels(img, *t) for t in tiles]),
                                                    strict=True)
                     for d in self._found(lg, bx, *t)]
            found = self._join_halves(found, f.width, f.height) if self.contain < 1 else [d for d, _ in found]
            kept: list[Detection] = []
            for d in sorted(found, key=lambda d: -d.confidence):
                if not any(k.cls == d.cls and (iou_of(k.bbox, d.bbox) > self.iou or self._part_of(d.bbox, k.bbox))
                           for k in kept):
                    kept.append(d)
            out.append(kept)
        return out


def share_inside(a, b) -> float:
    """How much of box a (x1, y1, x2, y2) lies inside box b, from 0 to 1."""
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    area = (a[2] - a[0]) * (a[3] - a[1])
    return w * h / area if w > 0 and h > 0 and area > 0 else 0.0


def local_providers(ort) -> list[str]:
    """Every execution provider on this machine (GPU first, CPU last), never a remote one: video stays on the
    station (Azure's provider would send frames to a cloud endpoint if it were ever configured)."""
    return [p for p in ort.get_available_providers() if p != "AzureExecutionProvider"]


def new_session(ort, path: pathlib.Path, threads: int = 0):
    """`threads` caps the processor threads this model uses (0: onnxruntime's default, every core)."""
    providers = local_providers(ort)
    if "CUDAExecutionProvider" in providers and hasattr(ort, "preload_dlls"):
        ort.preload_dlls()  # the GPU image's CUDA and cuDNN come as Python packages; load them before the session
    if not threads:
        return ort.InferenceSession(str(path), providers=providers)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads, opts.inter_op_num_threads = threads, 1
    return ort.InferenceSession(str(path), sess_options=opts, providers=providers)


def split_threads(cores: int | None = None) -> tuple[int, int]:
    """Processor threads for (person model, hazard model) when both run at once. Each model left to itself takes
    every core, so on the owner's Mac they fought: person frames went from 1.3 s to 4–6 s during each fall look, with
    4 or 8 cores alike. The hazard model gets a quarter (at least 1); its look takes longer but it is not urgent."""
    if cores is None:
        try:
            cores = len(os.sched_getaffinity(0))
        except AttributeError:  # macOS and Windows have no affinity call
            cores = os.cpu_count() or 1
    hazard = max(1, cores // 4)
    return max(1, cores - hazard), hazard


def letterbox(img, size: int):
    import numpy as np  # noqa: PLC0415
    h, w = img.shape[:2]
    scale = min(size / w, size / h)
    nw, nh = int(round(w * scale)), int(round(h * scale))
    ys = (np.arange(nh) / scale).astype(int).clip(0, h - 1)
    xs = (np.arange(nw) / scale).astype(int).clip(0, w - 1)
    resized = img[ys][:, xs]
    canvas = np.full((size, size, 3), 114, dtype=np.uint8)
    px, py = (size - nw) // 2, (size - nh) // 2
    canvas[py:py + nh, px:px + nw] = resized
    x = canvas.astype(np.float32).transpose(2, 0, 1)[None] / 255.0
    return x, scale, (px, py)


def postprocess(raw, scale: float, pad: tuple[int, int], classes: list[str], conf: float, iou: float):
    import numpy as np  # noqa: PLC0415
    a = np.asarray(raw)[0]
    if a.shape[0] == 4 + len(classes):
        a = a.T
    scores = a[:, 4:]
    cls_idx = scores.argmax(axis=1)
    best = scores[np.arange(len(a)), cls_idx]
    keep = best >= conf
    a, cls_idx, best = a[keep], cls_idx[keep], best[keep]
    cx, cy, bw, bh = a[:, 0], a[:, 1], a[:, 2], a[:, 3]
    boxes = np.stack([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], axis=1)
    boxes[:, [0, 2]] = (boxes[:, [0, 2]] - pad[0]) / scale
    boxes[:, [1, 3]] = (boxes[:, [1, 3]] - pad[1]) / scale
    dets = []
    for i in np.argsort(-best):
        b = boxes[i]
        if any(d.cls == classes[cls_idx[i]] and iou_of(d.bbox, b) > iou for d in dets):
            continue
        dets.append(Detection(classes[cls_idx[i]], float(best[i]), tuple(float(v) for v in b)))
    return dets


def iou_of(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


_DIGESTS: dict[tuple[str, int, int], str] = {}


def file_digest(path: pathlib.Path) -> str:
    """sha256 of a model file, remembered while the file's size and modification time stay the same."""
    st = path.stat()
    key = (str(path), st.st_size, st.st_mtime_ns)
    if key not in _DIGESTS:
        h = hashlib.sha256()
        with path.open("rb") as f:
            while chunk := f.read(1 << 20):
                h.update(chunk)
        _DIGESTS[key] = h.hexdigest()
    return _DIGESTS[key]


def resolve_model(name: str, registry: str = "", model_dir: str = "", release: bool = False) -> ModelEntry:
    """The registry entry for `name`, after checking the licence, that the file is there and its checksum (E-AI-5).
    Raises ModelError with a plain reason. Doesn't load the model, so the readiness check can call it."""
    if not registry:
        raise ModelError("No model registry configured (TT_MODEL_REGISTRY)")
    try:
        entries = load_registry(registry)
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise ModelError(f"The model registry can't be read ({type(e).__name__})") from e
    problems = check_release(entries, release)
    if problems:
        raise ModelError("; ".join(problems))
    entry = next((e for e in entries if e.id == name), None)
    if entry is None:
        raise ModelError(f"Model {name} is not in the registry")
    path = pathlib.Path(model_dir or pathlib.Path(registry).parent) / entry.file
    if not path.is_file():
        raise ModelError(f"{entry.id}: the model file is missing")
    if file_digest(path) != entry.sha256:
        raise ModelError(f"{entry.id}: file checksum does not match the registry")
    return entry


def get_detector(name: str, registry: str = "", model_dir: str = "", release: bool = False, hazard: str = "",
                 hazard_every_s: float = 10.0) -> Detector:
    """`test-marker`, or a model id from the registry manifest. With `hazard`, that model also looks at one frame
    every `hazard_every_s` seconds for falls and smoke (see grounding.py)."""
    if not hazard:
        return _one_detector(name, registry, model_dir, release)
    from .grounding import WithHazards  # noqa: PLC0415
    person_threads, hazard_threads = split_threads()
    return WithHazards(_one_detector(name, registry, model_dir, release, person_threads),
                       _one_detector(hazard, registry, model_dir, release, hazard_threads), hazard_every_s)


def _one_detector(name: str, registry: str, model_dir: str, release: bool, threads: int = 0) -> Detector:
    if name == "test-marker":
        if release:
            raise ModelError("test-marker is test-only and cannot run in a release build")
        return MarkerDetector()
    entry = resolve_model(name, registry, model_dir, release)
    where = pathlib.Path(model_dir or pathlib.Path(registry).parent)
    if entry.format == "detr":
        return DetrOnnxDetector(entry, where, threads=threads)
    if entry.format == "grounding":
        from .grounding import GroundingDetector  # noqa: PLC0415
        return GroundingDetector(entry, where, threads=threads)
    if entry.format != "yolo":
        raise ModelError(f"{entry.id}: unknown model format {entry.format}")
    return OnnxDetector(entry, where, threads=threads)
