"""Searching recorded footage for people the live view can't see (D81).

Three things the second look and uploaded footage add to the live view:

1. **Full detail.** Live analysis shrinks every frame to 960×540 and cuts it into 6 tiles, so it keeps up. A person
   seen from high up is then a few pixels and the model misses them. Recorded footage has no deadline: it is read at
   up to `second_look_search_width` (uploads: `upload_search_width`) and cut into tiles about `*_tile_px` pixels wide,
   so a small person fills much more of what the model sees.
2. **Movement as a second clue.** A weak, unconfirmed "maybe a person" box is checked against the frames just before
   and after it: the drone's own motion is taken out (the surroundings of the box are lined up), and if what is in
   the box still changes much more than its surroundings, it is moving. A weak box that moves is worth a person's look.
   Movement alone is not used: sun on leaves and water moves too.
3. **Look here.** The best of these candidates, with their time and place in the frame, so an operator can replay the
   recording slowly and look where the station points (Review page).
4. **A second opinion.** Each look-here place is cut out of its frame as a close-up and shown to the slower models
   (D-FINE medium, and the Grounding DINO fall model when installed). A close-up fills the model's whole input, so a
   small person is seen much larger. Places where another model also sees a person are listed first. Only 20 close-ups
   per look, so even the slow model takes seconds, not the hours a whole recording would.

Nothing here counts people or raises alerts by itself: counts still need a confirmed person (tracker.py), and a
look-here spot only asks a person to look. An operator who sees someone marks it, which does raise an alert.
"""
import json
import math
import subprocess
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime

from .detector import Frame
from .hazards import FALL

MOVING = 2.5        # the box changes this many times more than its surroundings, against both neighbours
DEDUP_S = 2.0       # one spot per place every 2 s of footage
DEDUP_FRAC = 0.08   # "the same place": centres closer than 8 % of the frame
AGREE = 0.4         # a second model this sure of a person (or someone lying) at the place: "another model agrees"
CLOSE_UP = 3.0      # a close-up is this many times the place's box, at least MIN_CLOSE_UP pixels a side
MIN_CLOSE_UP = 160
MAX_AREA = 0.06     # a person seen from a drone is small: a box over 6 % of the frame is the model guessing at a shape


def native_size(path: str) -> tuple[int, int] | None:
    """The video's own width and height (ffprobe), or None."""
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=width,height", "-of", "json", path], capture_output=True, text=True, timeout=20)
        s = json.loads(out.stdout or "{}").get("streams") or []
        return (int(s[0]["width"]), int(s[0]["height"])) if s else None
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return None


def search_size(native: tuple[int, int] | None, max_width: int, fallback: tuple[int, int]) -> tuple[int, int]:
    """Analysis size for searching: the video's own size, no wider than max_width (even numbers, for ffmpeg).
    Never smaller than the live size, never enlarged beyond the video's own pixels."""
    if not native or max_width <= 0:
        return fallback
    w, h = native
    if w > max_width:
        w, h = max_width, round(h * max_width / w)
    w, h = w - w % 2, h - h % 2
    return (w, h) if w * h > fallback[0] * fallback[1] else fallback


def person_models(det) -> list:
    """The tiled person models inside a detector (also inside the person-plus-hazard pair)."""
    out = []
    for d in (det, getattr(det, "person", None)):
        if d is not None and hasattr(d, "tile_px") and d not in out:
            out.append(d)
    return out


class detail:  # noqa: N801 - used as `with detail(det, 400):`
    """Search detail for the length of a `with` block: tiles about tile_px wide."""

    def __init__(self, det, tile_px: int):
        self.models, self.tile_px, self.before = person_models(det), tile_px, []

    def __enter__(self):
        self.before = [m.tile_px for m in self.models]
        for m in self.models:
            m.tile_px = self.tile_px
        return self

    def __exit__(self, *exc):
        for m, b in zip(self.models, self.before, strict=True):
            m.tile_px = b
        return False


def _area(box) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def _gray(f: Frame):
    import numpy as np  # noqa: PLC0415
    img = np.frombuffer(f.rgb, dtype=np.uint8).reshape(f.height, f.width, 3).astype(np.float32)
    return img @ np.array([0.299, 0.587, 0.114], np.float32)


def _shift(a, b) -> tuple[int, int]:
    """How far b's content sits from a's (phase correlation): the drone's own motion around a spot."""
    import numpy as np  # noqa: PLC0415
    fa, fb = np.fft.fft2(a - a.mean()), np.fft.fft2(b - b.mean())
    r = fb * np.conj(fa)
    r /= np.abs(r) + 1e-6
    c = np.abs(np.fft.ifft2(r))
    dy, dx = np.unravel_index(int(np.argmax(c)), c.shape)
    h, w = a.shape
    return (dx - w if dx > w // 2 else dx), (dy - h if dy > h // 2 else dy)


def moving_score(cur, other, box: tuple[float, float, float, float]) -> float | None:
    """How much more the box's content changed than its surroundings, once the drone's motion is taken out.
    1 = like its surroundings; None = too near the edge to tell. Boxes are in pixels of `cur`."""
    import numpy as np  # noqa: PLC0415
    h, w = cur.shape
    x1, y1, x2, y2 = box
    bw, bh = max(4.0, x2 - x1), max(4.0, y2 - y1)
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    half = int(max(24, 1.5 * max(bw, bh)))
    wx0, wy0, wx1, wy1 = int(cx - half), int(cy - half), int(cx + half), int(cy + half)
    if wx0 < 0 or wy0 < 0 or wx1 > w or wy1 > h:
        return None
    a = cur[wy0:wy1, wx0:wx1]
    dx, dy = _shift(a, other[wy0:wy1, wx0:wx1])
    ox0, oy0 = wx0 + dx, wy0 + dy
    if ox0 < 0 or oy0 < 0 or ox0 + (wx1 - wx0) > w or oy0 + (wy1 - wy0) > h:
        return None
    diff = np.abs(a - other[oy0:oy0 + (wy1 - wy0), ox0:ox0 + (wx1 - wx0)])
    inner = np.zeros(diff.shape, bool)
    inner[int(y1 - wy0):int(math.ceil(y2 - wy0)), int(x1 - wx0):int(math.ceil(x2 - wx0))] = True
    if not inner.any() or inner.all():
        return None
    return float(diff[inner].mean() / (diff[~inner].mean() + 3.0))


@dataclass
class LookHere:
    """Collects spots worth a person's look from the frames of one search, in order."""
    limit: int = 20
    spots: list = field(default_factory=list)
    sure: set = field(default_factory=set)  # track ids the tracker confirmed: already counted, no look needed
    _recent: deque = field(default_factory=lambda: deque(maxlen=3))  # (frame time, gray, size, candidates)

    def add(self, f: Frame, boxes: list[dict]) -> None:
        """boxes: the pipeline's overlay boxes for this frame (fractions of the frame, confirmed or not)."""
        self.sure.update(b["track_id"] for b in boxes if b.get("confirmed") and b.get("track_id") is not None)
        cands = [b for b in boxes if not b.get("held") and _area(b["bbox"]) <= MAX_AREA and (
            (b["class"] == "person" and not b.get("confirmed")) or (b["class"] in FALL and not b.get("confirmed")))]
        self._recent.append((f.t, _gray(f), (f.width, f.height), cands))
        if len(self._recent) >= 2:  # a frame is judged once the next one is here (and the one before, if any)
            self._judge(len(self._recent) - 2)

    def finish(self) -> list[dict]:
        if self._recent:
            self._judge(len(self._recent) - 1)
        spots = sorted((s for s in self.spots if s["track_id"] is None or s["track_id"] not in self.sure),
                       key=lambda s: -s["score"])
        kept: list[dict] = []
        for s in spots:
            cx, cy = (s["box"][0] + s["box"][2]) / 2, (s["box"][1] + s["box"][3]) / 2
            if any(abs(k["t"] - s["t"]) < DEDUP_S and math.hypot((k["box"][0] + k["box"][2]) / 2 - cx,
                                                                (k["box"][1] + k["box"][3]) / 2 - cy) < DEDUP_FRAC
                   for k in kept):
                continue
            kept.append(s)
            if len(kept) >= self.limit:
                break
        return sorted(kept, key=lambda s: s["t"])

    def _judge(self, i: int) -> None:
        t, gray, (w, h), cands = self._recent[i]
        if not cands or gray is None:
            return
        others = [self._recent[j][1] for j in (i - 1, i + 1) if 0 <= j < len(self._recent)
                  and self._recent[j][1] is not None and self._recent[j][2] == (w, h)]
        for b in cands:
            px = (b["bbox"][0] * w, b["bbox"][1] * h, b["bbox"][2] * w, b["bbox"][3] * h)
            scores = [s for s in (moving_score(gray, o, px) for o in others) if s is not None]
            moving = bool(scores) and min(scores) >= MOVING
            lying = b["class"] in FALL
            self.spots.append({
                "t": t, "at": datetime.fromtimestamp(t, UTC).isoformat(), "box": [round(v, 4) for v in b["bbox"]],
                "kind": "lying" if lying else "person", "conf": b["conf"], "moving": moving,
                "track_id": b.get("track_id"),
                "movement": round(min(scores), 1) if scores else None,
                # Moving weak boxes and possible falls first; then the model's own score.
                "score": round(b["conf"] + (0.3 if moving else 0) + (0.2 if lying else 0), 3)})


def frame_at(path: str, offset_s: float, t: float, size: tuple[int, int]) -> Frame | None:
    """The frame `offset_s` seconds into a recording, at `size` (its time is `t`)."""
    from .frames import file_frames  # noqa: PLC0415
    try:
        for _o, f in file_frames(path, 10.0, t, w=size[0], h=size[1], seek_s=max(0.0, offset_s), duration_s=0.3):
            return f
    except RuntimeError:
        return None
    return None


def close_up(f: Frame, box: list[float]) -> tuple[Frame, tuple[float, float, float, float]]:
    """A square cut around the place (box in fractions), and the place's box in pixels of the cut."""
    x1, y1, x2, y2 = box[0] * f.width, box[1] * f.height, box[2] * f.width, box[3] * f.height
    side = int(min(max(MIN_CLOSE_UP, CLOSE_UP * max(x2 - x1, y2 - y1)), f.width, f.height))
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    left = int(min(max(0, cx - side / 2), f.width - side))
    top = int(min(max(0, cy - side / 2), f.height - side))
    stride, rows = f.width * 3, []
    for y in range(top, top + side):
        rows.append(f.rgb[y * stride + left * 3:y * stride + (left + side) * 3])
    return Frame(side, side, b"".join(rows), t=f.t), (x1 - left, y1 - top, x2 - left, y2 - top)


def _at_place(d, place) -> bool:
    """A detection is "at the place" if its centre is inside the place's box, grown by half on each side."""
    x1, y1, x2, y2 = place
    gx, gy = (x2 - x1) / 2, (y2 - y1) / 2
    cx, cy = (d.bbox[0] + d.bbox[2]) / 2, (d.bbox[1] + d.bbox[3]) / 2
    return x1 - gx <= cx <= x2 + gx and y1 - gy <= cy <= y2 + gy


def second_opinion(spots: list[dict], frame_for, models: list) -> float:
    """Adds `opinions` [{model, conf}] and `agree` to each spot (the Review page lists agreed places first).
    `frame_for(spot)` gives the spot's frame or None. Returns seconds taken."""
    import time  # noqa: PLC0415
    began = time.time()
    for sp in spots:
        sp["opinions"], sp["agree"] = [], False
        if not models:
            continue
        f = frame_for(sp)
        if f is None:
            continue
        crop, place = close_up(f, sp["box"])
        for m in models:
            m.whole = True
            try:
                dets = m.infer([crop])[0]
            except Exception:  # noqa: BLE001 - a second opinion is optional; the place stays on the list
                continue
            finally:
                m.whole = False
            conf = max((d.confidence for d in dets if (d.cls == "person" or d.cls in FALL) and _at_place(d, place)),
                       default=0.0)
            sp["opinions"].append({"model": m.model_id, "conf": round(conf, 3)})
            sp["agree"] = sp["agree"] or conf >= AGREE
    return round(time.time() - began, 1)


_models: dict = {}


def opinion_models(own_model_id: str) -> list:
    """The slower models that give second opinions (`second_opinion_models`; "auto": D-FINE medium and the fall
    model, whichever are installed), leaving out the model that made the look. Loaded once."""
    import logging  # noqa: PLC0415

    from ..config import get_settings  # noqa: PLC0415
    from .detector import ModelError, get_detector  # noqa: PLC0415
    s = get_settings()
    names = (["dfine-m", s.hazard_detector] if s.second_opinion_models == "auto"
             else s.second_opinion_models.split(","))
    out = []
    for name in dict.fromkeys(n.strip() for n in names if n and n.strip()):
        if name == own_model_id or name == "test-marker":
            continue
        if name not in _models:
            try:
                _models[name] = get_detector(name, s.model_registry, s.model_dir, s.release_build)
            except (ModelError, OSError, ValueError) as e:
                logging.getLogger("tt.search").info("second opinion: %s not available (%s)", name, e)
                _models[name] = None
        if _models[name] is not None:
            out.append(_models[name])
    return out
