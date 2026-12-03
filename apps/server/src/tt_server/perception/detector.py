"""One interface for every detection model (TRD §7.1, D26/O4), the model registry (T-AI-1) and the licence gate
(T-AI-2, D39).

The production person model is not chosen yet. Until it is, the field station can run:
- an ONNX model from the registry manifest (any YOLO-style detector exported to ONNX, permissive licence only), or
- the `test-marker` detector, which finds bright red marker boards. It is for pipeline tests and the ground-marker
  georeferencing check (T-GEO-4). It is not a person detector and a release build refuses it.

No face detection, face crops or re-identification embeddings anywhere (T-AI-8).
"""
import hashlib
import json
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


def load_registry(path: str | pathlib.Path) -> list[ModelEntry]:
    data = json.loads(pathlib.Path(path).read_text())
    return [ModelEntry(**m) for m in data["models"]]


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

    def __init__(self, entry: ModelEntry, model_dir: pathlib.Path, conf: float = 0.25, iou: float = 0.5):
        path = model_dir / entry.file
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != entry.sha256:
            raise ModelError(f"{entry.id}: file checksum does not match the registry")
        try:
            import onnxruntime as ort  # noqa: PLC0415
        except ImportError as e:
            raise ModelError("onnxruntime is not installed on this station") from e
        self.session = ort.InferenceSession(str(path), providers=ort.get_available_providers())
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


def get_detector(name: str, registry: str = "", model_dir: str = "", release: bool = False) -> Detector:
    """`test-marker`, or a model id from the registry manifest."""
    if name == "test-marker":
        if release:
            raise ModelError("test-marker is test-only and cannot run in a release build")
        return MarkerDetector()
    if not registry:
        raise ModelError("No model registry configured (TT_MODEL_REGISTRY)")
    entries = load_registry(registry)
    problems = check_release(entries, release)
    if problems:
        raise ModelError("; ".join(problems))
    entry = next((e for e in entries if e.id == name), None)
    if entry is None:
        raise ModelError(f"Model {name} is not in the registry")
    return OnnxDetector(entry, pathlib.Path(model_dir or pathlib.Path(registry).parent))
