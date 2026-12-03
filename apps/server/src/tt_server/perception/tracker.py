"""IoU tracker (T-AI-4): gives each detection a track id within one video source so the same person seen in
consecutive frames is counted once (A1). Ids are never linked across sources or to any identity."""
from dataclasses import dataclass

from .detector import Detection, iou_of


@dataclass
class _Track:
    id: int
    cls: str
    bbox: tuple
    misses: int = 0
    hits: int = 1


class IouTracker:
    def __init__(self, iou: float = 0.3, max_misses: int = 10):
        self.iou, self.max_misses = iou, max_misses
        self.tracks: list[_Track] = []
        self.next_id = 1

    def update(self, dets: list[Detection]) -> list[Detection]:
        pairs = sorted(((iou_of(t.bbox, d.bbox), ti, di) for ti, t in enumerate(self.tracks)
                        for di, d in enumerate(dets) if t.cls == d.cls), reverse=True)
        used_t, used_d = set(), set()
        for score, ti, di in pairs:
            if score < self.iou or ti in used_t or di in used_d:
                continue
            used_t.add(ti)
            used_d.add(di)
            t = self.tracks[ti]
            t.bbox, t.misses, t.hits = dets[di].bbox, 0, t.hits + 1
            dets[di].track_id = t.id
        for di, d in enumerate(dets):
            if di not in used_d:
                t = _Track(self.next_id, d.cls, d.bbox)
                self.next_id += 1
                self.tracks.append(t)
                d.track_id = t.id
        for ti, t in enumerate(self.tracks):
            if ti not in used_t and t.bbox not in [d.bbox for d in dets]:
                t.misses += 1
        self.tracks = [t for t in self.tracks if t.misses <= self.max_misses]
        return dets
