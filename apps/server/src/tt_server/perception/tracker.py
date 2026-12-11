"""Tracker (T-AI-4): gives each detection a track id within one video source, so the same person seen in
consecutive frames is one person, and says which people are confirmed. Ids are never linked across sources or to
any identity.

Why it is built this way (D79, docs/qa/detection-check-3.md):
- Live analysis runs at about 1 frame a second. Between two frames a drone that drifts, climbs or turns moves the
  whole picture by tens of pixels, so a person's box can fail to overlap their own box from the last frame. Plain
  box overlap then starts a new track for the same person over and over, and anything that counts tracks counts
  one person several times. So the camera's own movement is measured first (`camera_shift`) and taken away.
- Distant people are a few pixels tall: their boxes barely overlap even when matched correctly. Matching also
  accepts a nearby box of a similar size (centre distance measured in the box's own size).
- One frame is never enough. A track is *tentative* until it is seen in two frames close together; only
  confirmed people go into counts, onto the map and into alerts. A box the model saw once (a post, a shadow, a
  rock) never becomes a person.
- One person, one box. The model sometimes draws a second, weaker box on part of a person (their rucksack, their
  legs, the person plus their shadow). A person box lying mostly inside a surer person box is dropped before
  tracking, so it can't become a second "person".
- One person, one id, even after a gap. When someone is lost for a few seconds (the camera turned, a tree hid
  them, the model missed them) and found again near where they were heading, the new track takes their old id
  (`rejoin`). Counting different ids then counts different people, not the number of times each was found
  (D82, measured on 8 trek videos: docs/qa/detection-check-4.md).
"""
from dataclasses import dataclass, field

from .detector import Detection, iou_of, share_inside

CONFIRM_HITS = 2  # frames a person must be seen in to count
CONFIRM_WITHIN = 3  # ... within this many frames of first being seen
# ... and at least once this sure. Measured on 11 real drone clips (docs/qa/detection-check-3.md): at 0.4 the model
# confirmed rocks and bushes on ridges in 3 of 7 empty scenes, each held for many frames; at 0.55 none, while every
# real hiker in the clips still reached it. In a dense crowd it confirms about a quarter fewer (the least clear).
MIN_CONFIRM_CONF = 0.55
MAX_MISSES = 5  # frames a confirmed person may go unseen (hidden, missed) before the track ends
DUPLICATE_INSIDE = 0.7  # a person box this much inside a surer person box is the same person
# A small, roughly square "person" (a few pixels; not tall like someone standing seen from the side) must be surer
# before it counts: on the trek videos these were stones beside a trail (D82). Distant people seen from the side
# are tall and thin and keep the normal bar; people seen from straight above are bigger than this.
SMALL_SHARE = 0.03  # box height under this share of the frame height ...
SMALL_UPRIGHT = 1.8  # ... and less than this many times taller than wide ...
SMALL_CONFIRM_CONF = 0.65  # ... needs this to be confirmed
REJOIN_S = 10.0  # a confirmed person lost for up to this long can be found again under their old id ...
REJOIN_NEAR = 4.0  # ... when found within this many of their own box sizes of where they were heading ...
REJOIN_RATIO = 2.0  # ... at a similar size (at most this factor taller or shorter)


@dataclass
class _Track:
    id: int
    cls: str
    bbox: tuple
    first_frame: int
    hits: int = 1
    misses: int = 0
    best_conf: float = 0.0
    confirmed: bool = False
    velocity: tuple = (0.0, 0.0)  # pixels a frame, after taking away the camera's movement
    first_t: float = 0.0  # time first seen (seconds), for rejoining


@dataclass
class _Lost:
    """A confirmed person whose track ended: where they were last, in first-frame coordinates (camera movement
    taken away), and how they were moving, so someone found again nearby a little later can take this id."""
    id: int
    cls: str
    world: tuple
    velocity: tuple
    t: float
    frame_no: int


GIANT_SHARE = 0.4  # a "person" taller than this share of the frame ...
GIANT_SURE = 0.6  # ... is believed only if the model is at least this sure


def implausible(d: Detection, frame_h: int) -> bool:
    """Boxes no drone patrol should believe: a faint "person" covering much of the frame was, in every clip we
    measured, a hillside or a cloud. Close-up people are seen clearly and pass."""
    return d.cls == "person" and (d.bbox[3] - d.bbox[1]) > GIANT_SHARE * frame_h and d.confidence < GIANT_SURE


def _centre(b):
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def _size(b):
    return max(b[2] - b[0], b[3] - b[1], 1.0)


def _shifted(b, dx, dy):
    return (b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy)


def drop_duplicates(dets: list[Detection]) -> list[Detection]:
    """Person boxes lying mostly inside a surer person box (a rucksack, legs, a shadow beside the same person)."""
    people = sorted((d for d in dets if d.cls == "person"), key=lambda d: -d.confidence)
    keep: list[Detection] = []
    for d in people:
        if not any(share_inside(d.bbox, k.bbox) >= DUPLICATE_INSIDE for k in keep):
            keep.append(d)
    kept = {id(d) for d in keep}
    return [d for d in dets if d.cls != "person" or id(d) in kept]


def rejoin_cost(lost: "_Lost", world, gap_frames: int) -> float | None:
    """How well a newly confirmed person (box in first-frame coordinates) fits a lost one; None if they can't be
    the same. Their predicted place is where they were heading when lost."""
    lx, ly = _centre(lost.world)
    px, py = lx + lost.velocity[0] * gap_frames, ly + lost.velocity[1] * gap_frames
    nx, ny = _centre(world)
    s = max(_size(lost.world), _size(world))
    hl, hn = max(lost.world[3] - lost.world[1], 1.0), max(world[3] - world[1], 1.0)
    if not 1 / REJOIN_RATIO <= hl / hn <= REJOIN_RATIO:
        return None
    d = ((nx - px) ** 2 + (ny - py) ** 2) ** 0.5 / s
    return d if d <= REJOIN_NEAR else None


def match_cost(pred, det) -> float | None:
    """How well a detection fits a track's predicted box: lower is better; None if it can't be the same person.
    Overlap for big boxes; for small ones, centre distance in box sizes and a similar size."""
    iou = iou_of(pred, det)
    (px, py), (dx, dy) = _centre(pred), _centre(det)
    s = max(_size(pred), _size(det))
    dist = ((px - dx) ** 2 + (py - dy) ** 2) ** 0.5 / s
    ratio = _size(pred) / _size(det)
    if iou < 0.1 and (dist > 1.5 or not 0.5 <= ratio <= 2.0):
        return None
    return (1 - iou) + 0.5 * min(dist, 3.0)


@dataclass
class IouTracker:
    """Name kept for the callers; it no longer relies on overlap alone (see the module text)."""
    max_misses: int = MAX_MISSES
    tracks: list[_Track] = field(default_factory=list)
    next_id: int = 1
    frame_no: int = 0
    _prev_gray: object = None
    offset: tuple = (0.0, 0.0)  # the camera's total movement since the first frame, in pixels
    lost: list[_Lost] = field(default_factory=list)  # confirmed people whose tracks ended recently
    t: float = 0.0  # time of the current frame (seconds), or the frame number when frames carry no time
    rejoined: int = 0  # how many times someone lost was found again under their old id

    def update(self, dets: list[Detection], frame=None) -> list[Detection]:
        """Matches this frame's detections to tracks. `frame` (a Frame) lets the camera's movement be measured;
        without it the camera is taken as still. Sets `track_id` and `confirmed` on each detection."""
        self.frame_no += 1
        self.t = float(frame.t) if frame is not None and getattr(frame, "t", None) else float(self.frame_no)
        dets = drop_duplicates(dets)
        dx, dy = self._camera(frame)
        preds = [_shifted(t.bbox, dx + t.velocity[0], dy + t.velocity[1]) for t in self.tracks]
        pairs = sorted((c, ti, di) for ti, t in enumerate(self.tracks) for di, d in enumerate(dets)
                       if t.cls == d.cls and (c := match_cost(preds[ti], d.bbox)) is not None)
        used_t, used_d = set(), set()
        for _c, ti, di in pairs:
            if ti in used_t or di in used_d:
                continue
            used_t.add(ti)
            used_d.add(di)
            t, d = self.tracks[ti], dets[di]
            (ox, oy), (nx, ny) = _centre(_shifted(t.bbox, dx, dy)), _centre(d.bbox)
            # own movement, smoothed; capped so one bad match can't fling the prediction away
            cap = _size(d.bbox)
            vx = max(-cap, min(cap, 0.5 * t.velocity[0] + 0.5 * (nx - ox)))
            vy = max(-cap, min(cap, 0.5 * t.velocity[1] + 0.5 * (ny - oy)))
            t.bbox, t.misses, t.hits, t.velocity = d.bbox, 0, t.hits + 1, (vx, vy)
            t.best_conf = max(t.best_conf, d.confidence)
            if not t.confirmed and t.hits >= CONFIRM_HITS and t.best_conf >= self._bar(d, frame) \
                    and self.frame_no - t.first_frame < CONFIRM_WITHIN:
                t.confirmed = True
                self._rejoin(t)
            d.track_id = t.id
        for di, d in enumerate(dets):
            if di not in used_d:
                t = _Track(self.next_id, d.cls, d.bbox, self.frame_no, best_conf=d.confidence, first_t=self.t)
                self.next_id += 1
                self.tracks.append(t)
                d.track_id = t.id
        for ti, t in enumerate(self.tracks):
            if ti not in used_t and t.first_frame != self.frame_no:
                t.misses += 1
                t.bbox = preds[ti]  # keep following where they should be
        # A tentative track that wasn't confirmed in time is dropped: it was most likely nothing. A confirmed one
        # that ends is remembered for a while, so the same person found again keeps their id.
        keep = []
        for t in self.tracks:
            if t.misses <= (self.max_misses if t.confirmed else 1) and (
                    t.confirmed or self.frame_no - t.first_frame < CONFIRM_WITHIN):
                keep.append(t)
            elif t.confirmed:
                ox, oy = self.offset
                self.lost.append(_Lost(t.id, t.cls, _shifted(t.bbox, -ox, -oy), t.velocity,
                                       self.t, self.frame_no - t.misses))
        self.tracks = keep
        self.lost = [lt for lt in self.lost if self.t - lt.t <= REJOIN_S]
        confirmed = {t.id for t in self.tracks if t.confirmed}
        for d in dets:
            d.confirmed = d.track_id in confirmed
        return dets

    @staticmethod
    def _bar(d: Detection, frame) -> float:
        """How sure the model must have been for this person to be confirmed."""
        h, w = d.bbox[3] - d.bbox[1], max(d.bbox[2] - d.bbox[0], 1e-6)
        if frame is not None and getattr(frame, "height", 0) and h < SMALL_SHARE * frame.height \
                and h / w < SMALL_UPRIGHT:
            return SMALL_CONFIRM_CONF
        return MIN_CONFIRM_CONF

    def _rejoin(self, t: _Track) -> None:
        """A newly confirmed person who fits someone lost a little earlier takes that person's id."""
        ox, oy = self.offset
        world = _shifted(t.bbox, -ox, -oy)
        best = None
        for i, lt in enumerate(self.lost):
            if lt.cls != t.cls or lt.t >= t.first_t:  # lost before this person was first seen, not while
                continue
            c = rejoin_cost(lt, world, max(t.first_frame - lt.frame_no, 1))
            if c is not None and (best is None or c < best[0]):
                best = (c, i)
        if best is not None:
            t.id = self.lost.pop(best[1]).id
            self.rejoined += 1

    def _camera(self, frame) -> tuple[float, float]:
        if frame is None:
            return 0.0, 0.0
        gray = small_gray(frame)
        prev, self._prev_gray = self._prev_gray, gray
        if prev is None or prev.shape != gray.shape:
            return 0.0, 0.0
        sx, sy = camera_shift(prev, gray)
        k = frame.width / gray.shape[1]
        self.offset = (self.offset[0] + sx * k, self.offset[1] + sy * k)
        return sx * k, sy * k


GRAY_W = 240  # width of the small grey copy used to measure the camera's movement


def small_gray(frame):
    import numpy as np  # noqa: PLC0415
    from PIL import Image  # noqa: PLC0415
    h = max(1, round(GRAY_W * frame.height / frame.width))
    img = Image.frombytes("RGB", (frame.width, frame.height), frame.rgb).convert("L").resize((GRAY_W, h))
    return np.asarray(img, np.float32)


def camera_shift(a, b) -> tuple[float, float]:
    """How far the picture moved from grey image a to b, in a's pixels (phase correlation). People are a tiny part
    of a drone frame, so this is the camera's movement, not theirs. Returns (0, 0) when the match is unclear
    (fog, a blank sky): better no correction than a wrong one."""
    import numpy as np  # noqa: PLC0415
    win = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
    fa, fb = np.fft.fft2((a - a.mean()) * win), np.fft.fft2((b - b.mean()) * win)
    r = fa.conj() * fb
    r /= np.abs(r) + 1e-9
    corr = np.fft.ifft2(r).real
    y, x = np.unravel_index(np.argmax(corr), corr.shape)
    if corr[y, x] < 5 * corr.std():  # no clear peak
        return 0.0, 0.0
    h, w = a.shape
    dy = y - h if y > h // 2 else y
    dx = x - w if x > w // 2 else x
    return float(dx), float(dy)
