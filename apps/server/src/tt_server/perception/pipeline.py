"""Frames → detections → tracks → placement → observations + live overlay (TRD §6.2, §7, DF-10).

Live and uploaded footage take the same path (D8), so rules see one kind of observation either way.
"""
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .. import maps
from ..aerial.profiles import RELAY_MASKS, profile_for
from ..models.operations import Drone, Observation, Patrol, PlannerInstruction, VideoSource
from . import hazards, overlay
from .detector import Detection, Detector, Frame
from .evidence import save_frame
from .georef import Placement, Pose, place
from .tracker import IouTracker

STORE_EVERY_S = 1.0  # people are stored from one frame a second (all of that frame); the overlay gets every frame


def in_mask(det: Detection, w: int, h: int, rects: list[list[float]]) -> bool:
    cx, cy = (det.bbox[0] + det.bbox[2]) / 2 / w, (det.bbox[1] + det.bbox[3]) / 2 / h
    return any(r[0] <= cx <= r[2] and r[1] <= cy <= r[3] for r in rects)


def instruction_context(db: Session, patrol_id: uuid.UUID, at: datetime) -> dict | None:
    """The scan running at `at` for this patrol, if the pilot said they were at the instructed point (T-TD-3)."""
    ins = db.scalars(select(PlannerInstruction).where(
        PlannerInstruction.patrol_id == patrol_id, PlannerInstruction.scan_started_at.is_not(None),
        PlannerInstruction.scan_started_at <= at,
        (PlannerInstruction.done_at.is_(None)) | (PlannerInstruction.done_at >= at),
    ).order_by(PlannerInstruction.scan_started_at.desc())).first()
    if ins is None:
        return None
    lat, lon = db.execute(text("SELECT ST_Y(target), ST_X(target) FROM aerial.planner_instruction WHERE id = :i"),
                          {"i": ins.id}).one()
    return {"id": ins.id, "zone_id": ins.zone_id, "alt_m": ins.alt_m, "pitch_deg": ins.pitch_deg, "lat": lat,
            "lon": lon, "at_point": bool(ins.at_instructed_point)}


def zone_at(db: Session, site_id: uuid.UUID, lat: float, lon: float) -> uuid.UUID | None:
    return db.scalar(text("""
        SELECT z.id FROM site_config.zone z JOIN site_config.config_version v ON v.id = z.config_version_id
        WHERE z.site_id = :s AND v.status = 'published'
          AND ST_Contains(z.geom, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)) LIMIT 1"""),
        {"s": site_id, "lat": lat, "lon": lon})


@dataclass
class Pipeline:
    db: Session
    video_source_id: uuid.UUID
    detector: Detector
    pose_at: Callable[[Frame], Pose | None] = lambda f: None
    live: bool = True
    tracker: IouTracker = field(default_factory=IouTracker)
    _last_store_t: float = -1e9
    _first_seen: set[int] = field(default_factory=set)
    stats: dict = field(default_factory=lambda: {"frames": 0, "observations": 0, "latency_ms": []})

    def __post_init__(self):
        self.source = self.db.get(VideoSource, self.video_source_id)
        self.patrol = self.db.get(Patrol, self.source.patrol_id)
        drone = self.db.get(Drone, self.patrol.drone_id)
        self.profile = drone.capability_profile or profile_for(drone.model)
        self.lens = self.profile.get("lens", {"hfov_deg": 80.0})
        self.mask = RELAY_MASKS.get(self.source.relay_mask or "none", []) if self.live else []
        self.site_id = self.patrol.site_id

    def process(self, frames: list[Frame]) -> list[dict]:
        """Runs one batch and returns the overlay messages sent."""
        results = self.detector.infer(frames)
        sent = [self._frame(f, dets) for f, dets in zip(frames, results, strict=True)]
        # A slow hazard look (falls) that finished in the background: stored with the frame it was made on, so its
        # time and map position are that frame's. Not drawn on the live view, which has moved on; its alert is raised.
        take_late = getattr(self.detector, "take_late", None)
        for f, dets in take_late() if take_late else []:
            self._frame(f, dets, late=True)
        return sent

    def _frame(self, f: Frame, dets: list[Detection], late: bool = False) -> dict:
        dets = [d for d in dets if not in_mask(d, f.width, f.height, self.mask)]
        if late:  # its own track ids: feeding an old frame to the tracker would age the people tracked now
            for d in dets:
                d.track_id, self.tracker.next_id = self.tracker.next_id, self.tracker.next_id + 1
        else:
            dets = self.tracker.update(dets)
        at = datetime.fromtimestamp(f.t, UTC)
        ctx = instruction_context(self.db, self.patrol.id, at)
        pose = self.pose_at(f)
        boxes = []
        store_frame = not late and f.t - self._last_store_t >= 0.9 * STORE_EVERY_S  # 0.9: 1 frame a second, jittery
        if store_frame:
            self._last_store_t = f.t
        for d in dets:
            p = self._place(d, f, pose, ctx)
            boxes.append({"bbox": [round(v / (f.width if i % 2 == 0 else f.height), 4)
                                   for i, v in enumerate(d.bbox)],
                          "class": d.cls, "conf": round(d.confidence, 3), "track_id": d.track_id,
                          "approximate": p is not None and p.quality == "coarse"})
            # People are stored for whole frames, about one a second, so a scan can be counted by how many are
            # seen together in one frame (checks.count_people). Falls and other hazards are rare: always stored.
            if late or d.cls != "person" or store_frame:
                self._store(d, f, at, p, ctx)
        self.db.commit()
        now = time.time()
        latency = int((now - f.arrived) * 1000) if f.arrived else None
        msg = {"type": "overlay.frame", "msg_id": overlay.new_msg_id(), "video_source_id": str(self.source.id),
               "frame_ts": at.isoformat(), "latency_ms": latency, "boxes": boxes}
        if late:
            return msg
        if self.live:
            overlay.publish(self.db, msg)
        self.stats["frames"] += 1
        if latency is not None:
            self.stats["latency_ms"].append(latency)
        return msg

    def _terrain(self, pose: Pose | None):
        """Ground heights from the site's map pack (D72), relative to the take-off point. The take-off height is
        read under the first position seen while the drone is still low (under 30 m); until then, and with no
        pack, the ground is taken as flat at take-off height."""
        if getattr(self, "_dem_terrain", None) is not None or pose is None or pose.alt_rel > 30:
            return getattr(self, "_dem_terrain", None)
        dem = maps.dem_for(self.site_id)
        if dem is None:
            return None
        t = maps.DemTerrain(dem, pose.lat, pose.lon)
        self._dem_terrain = t if t.usable else None
        return self._dem_terrain

    def _place(self, d: Detection, f: Frame, pose: Pose | None, ctx: dict | None) -> Placement | None:
        instruction = ctx if ctx and ctx["at_point"] else None
        return place(d.bbox, f.width, f.height, pose=pose, lens=self.lens, instruction=instruction,
                     terrain=self._terrain(pose))

    def _store(self, d: Detection, f: Frame, at: datetime, p: Placement | None, ctx: dict | None) -> None:
        zone_id = None
        if p is not None and p.method in ("telemetry", "nadir"):
            zone_id = zone_at(self.db, self.site_id, p.lat, p.lon)
        elif p is not None and p.method == "instruction":
            zone_id = ctx["zone_id"]
        evidence_id = None
        if d.track_id not in self._first_seen:  # first sighting of this track: keep the frame
            self._first_seen.add(d.track_id)
            evidence_id = save_frame(self.db, self.site_id, f).id
        o = Observation(
            site_id=self.site_id, video_source_id=self.source.id, frame_t=at, cls=d.cls,
            confidence=d.confidence, bbox_px=[round(v, 1) for v in d.bbox], track_id=d.track_id,
            frame_w=f.width, frame_h=f.height,
            geom=func.ST_SetSRID(func.ST_MakePoint(p.lon, p.lat), 4326) if p else None,
            geo_quality=p.quality if p else "none", error_radius_m=p.error_radius_m if p else None,
            placement=p.method if p else None, zone_id=zone_id, instruction_id=ctx["id"] if ctx else None,
            model_id=(d.model or (self.detector.model_id, self.detector.model_version))[0],
            model_version=(d.model or (self.detector.model_id, self.detector.model_version))[1], evidence_id=evidence_id)
        self.db.add(o)
        self.stats["observations"] += 1
        if o.cls != "person":  # fall, wildlife, fire, smoke, obstruction: alert at once, not at the end of the scan
            self.db.flush()
            if hazards.check(self.db, o, at):
                self.stats["hazards"] = self.stats.get("hazards", 0) + 1

    def mark_status(self, status: str, fps: float | None = None) -> None:
        lat = self.stats["latency_ms"][-20:]
        self.db.execute(VideoSource.__table__.update().where(VideoSource.id == self.source.id).values(
            status=status, last_frame_at=datetime.now(UTC), fps=fps,
            latency_ms=int(sum(lat) / len(lat)) if lat else None))
        self.db.commit()
