"""Hazard looks from a text-prompted detector: Grounding DINO tiny (Apache-2.0), run on CPU with onnxruntime.

The station's person model only knows people. Grounding DINO finds whatever a short English phrase describes, so it
covers hazards no permissively licensed trained model exists for yet. In use: a person lying on the ground (A4).
Smoke (A9) was tested and left out: on a race clip it called an inflatable arch "smoke" more confidently than it
scored real smoke photos (docs/qa/detection-check-2.md). It is slow (about 4–5 s per look on 4 processor cores), so the station runs it on one frame every
`hazard_every_s` seconds, beside the person model, never on every frame (see `WithHazards`).

Each phrase gets its own pass. In this ONNX export, several phrases in one prompt give wrong labels (the first
phrase takes the score of the others), so one-phrase passes are slower but labelled correctly.

The registry entry (`format: "grounding"`) names the vocabulary file and, per class, the phrase and the score it
must reach, for example::

    "extra": {"vocab": "gdino-vocab.txt", "vocab_sha256": "...",
              "prompts": {"person_lying": ["person lying on the ground", 0.5]}}
"""
import pathlib

from .detector import Detection, Detector, Frame, ModelEntry, ModelError, file_digest, iou_of, new_session

SIZE = 800
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)


class WordPiece:
    """BERT lower-case WordPiece tokens, enough for the fixed short English prompts in the registry."""

    def __init__(self, vocab_path: pathlib.Path):
        self.v = {w.rstrip("\n"): i for i, w in enumerate(vocab_path.read_text(encoding="utf-8").splitlines(True))}

    def pieces(self, text: str) -> list[str]:
        out = []
        for w in text.lower().replace(".", " . ").split():
            s, parts = 0, []
            while s < len(w):
                e = len(w)
                while e > s and (w[s:e] if s == 0 else "##" + w[s:e]) not in self.v:
                    e -= 1
                if e == s:
                    parts = ["[UNK]"]
                    break
                parts.append(w[s:e] if s == 0 else "##" + w[s:e])
                s = e
            out += parts
        return out

    def ids(self, phrase: str) -> list[int]:
        return [self.v[t] for t in ["[CLS]", *self.pieces(phrase), ".", "[SEP]"]]


class GroundingDetector:
    def __init__(self, entry: ModelEntry, model_dir: pathlib.Path, session=None, vocab: WordPiece | None = None,
                 iou: float = 0.5, threads: int = 0):
        prompts = (entry.extra or {}).get("prompts") or {}
        if not prompts:
            raise ModelError(f"{entry.id}: no prompts in the registry entry")
        if session is None:
            path = model_dir / entry.file
            if file_digest(path) != entry.sha256:
                raise ModelError(f"{entry.id}: file checksum does not match the registry")
            vpath = model_dir / entry.extra.get("vocab", "")
            if not vpath.is_file() or file_digest(vpath) != entry.extra.get("vocab_sha256"):
                raise ModelError(f"{entry.id}: the vocabulary file is missing or its checksum does not match")
            try:
                import onnxruntime as ort  # noqa: PLC0415
            except ImportError as e:
                raise ModelError("onnxruntime is not installed on this station") from e
            session, vocab = new_session(ort, path, threads), WordPiece(vpath)
        self.session, self.iou = session, iou
        # class -> (token ids, positions of the phrase's own tokens, minimum score)
        self.prompts = {}
        for cls, (phrase, th) in prompts.items():
            ids = vocab.ids(phrase)
            self.prompts[cls] = (ids, list(range(1, len(ids) - 2)), float(th))
        self.model_id, self.model_version, self.licence = entry.id, entry.version, entry.licence
        self.modality, self.classes = entry.modality, list(prompts)

    def _pixels(self, f: Frame):
        import numpy as np  # noqa: PLC0415
        from PIL import Image  # noqa: PLC0415
        img = Image.frombytes("RGB", (f.width, f.height), f.rgb).resize((SIZE, SIZE), Image.BILINEAR)
        x = (np.asarray(img, np.float32) / 255.0 - np.array(MEAN, np.float32)) / np.array(STD, np.float32)
        return x.transpose(2, 0, 1)[None].astype(np.float32)

    def _one(self, f: Frame) -> list[Detection]:
        import numpy as np  # noqa: PLC0415
        px, out = self._pixels(f), []
        for cls, (ids, span, th) in self.prompts.items():
            t = np.array([ids], np.int64)
            logits, boxes = self.session.run(None, {
                "pixel_values": px, "input_ids": t, "token_type_ids": np.zeros_like(t),
                "attention_mask": np.ones_like(t), "pixel_mask": np.ones((1, SIZE, SIZE), np.int64)})
            score = (1 / (1 + np.exp(-np.asarray(logits)[0][:, span]))).max(axis=1)
            found = []
            for q in np.argsort(-score):
                if score[q] < th:
                    break
                cx, cy, w, h = np.asarray(boxes)[0][q]
                # A box covering almost the whole frame is the scene, not a thing in it.
                if w * h > 0.9:
                    continue
                box = (float((cx - w / 2) * f.width), float((cy - h / 2) * f.height),
                       float((cx + w / 2) * f.width), float((cy + h / 2) * f.height))
                if not any(iou_of(box, d.bbox) > self.iou for d in found):
                    found.append(Detection(cls, round(float(score[q]), 4), box))
            out += found
        return out

    def infer(self, frames: list[Frame]) -> list[list[Detection]]:
        return [self._one(f) for f in frames]


class WithHazards:
    """The person model on every frame, plus a slow hazard model on one frame every `every_s` seconds of footage.
    Each detection keeps the id of the model that made it, for the record (T-AI-1).

    Live video (`background=True`): the hazard look runs on its own thread, so the person model never waits for it
    (one look takes ~5–10 s on a laptop). Its result comes back later with the frame it was made on, through
    `take_late()`, so the pipeline places it with that frame's time and drone position, not the current one. A new
    look starts only when the last one has finished. Uploads run in order (`background=False`), as nothing is live.
    """

    def __init__(self, person: Detector, hazard: Detector, every_s: float = 10.0, background: bool = False):
        self.person, self.hazard, self.every_s, self.background = person, hazard, every_s, background
        self.model_id, self.model_version, self.licence = person.model_id, person.model_version, person.licence
        self.modality, self.classes = person.modality, [*person.classes, *hazard.classes]
        self._last: float | None = None
        self._pool = None
        self._pending = None  # (frame, future) of the look running now

    def _look(self, f: Frame) -> list[Detection]:
        dets = self.hazard.infer([f])[0]
        for d in dets:
            d.model = (self.hazard.model_id, self.hazard.model_version)
        return dets

    def infer(self, frames: list[Frame]) -> list[list[Detection]]:
        out = self.person.infer(frames)
        for f, dets in zip(frames, out, strict=True):
            for d in dets:
                d.model = (self.person.model_id, self.person.model_version)
            if not (self._last is None or f.t - self._last >= self.every_s) or self._pending is not None:
                continue
            self._last = f.t
            if not self.background:
                dets += self._look(f)
                continue
            if self._pool is None:
                from concurrent.futures import ThreadPoolExecutor  # noqa: PLC0415
                self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hazard")
            self._pending = (f, self._pool.submit(self._look, f))
        return out

    def take_late(self) -> list[tuple[Frame, list[Detection]]]:
        """A finished background look, with the frame it was made on (empty while none is ready)."""
        if self._pending is None or not self._pending[1].done():
            return []
        f, fut = self._pending
        self._pending = None
        try:
            return [(f, fut.result())]
        except Exception:  # noqa: BLE001 — a failed look must never stop person detection
            import logging  # noqa: PLC0415
            logging.getLogger("tt.vision").exception("hazard look failed")
            return []
