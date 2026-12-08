"""Live video recordings on the station (D80).

The media server records every live stream untouched, in one-minute pieces (`vision.mediamtx_config`):
`<data_dir>/recordings/live/<name>/<YYYY-MM-DD_HH-MM-SS-ffffff>.mp4`, where `<name>` is the drone's short stream
name or the video source id, and the time is when the piece started (station clock, UTC).

Pieces belong to a patrol by drone and time. They are used for replay on the dashboard and by the second look
(perception/second_look.py), and are deleted after the site's `raw_video_days` (retention.py): footage of people
is never kept forever.
"""
import pathlib
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models.operations import Drone, Patrol, VideoSource

SEGMENT_S = 60  # recordSegmentDuration in the media server config
_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})-(\d{1,6})\.mp4$")


@dataclass
class Segment:
    path: pathlib.Path
    start: datetime
    end: datetime

    @property
    def name(self) -> str:
        return f"{self.path.parent.name}/{self.path.name}"


def root() -> pathlib.Path:
    return pathlib.Path(get_settings().data_dir) / "recordings" / "live"


def started_at(p: pathlib.Path) -> datetime | None:
    m = _NAME.match(p.name)
    if not m:
        return None
    t = datetime.strptime(m.group(1), "%Y-%m-%d_%H-%M-%S").replace(tzinfo=UTC)
    return t + timedelta(microseconds=int(m.group(2).ljust(6, "0")[:6]))


def _folders(db: Session, patrol: Patrol) -> list[pathlib.Path]:
    names = {str(v) for v in db.scalars(select(VideoSource.id).where(VideoSource.patrol_id == patrol.id)).all()}
    drone = db.get(Drone, patrol.drone_id)
    if drone is not None and drone.stream_code:
        names.add(drone.stream_code)
    return [root() / n for n in sorted(names)]


def _pieces(folder: pathlib.Path) -> list[tuple[pathlib.Path, datetime]]:
    if not folder.is_dir():
        return []
    out = [(p, t) for p in folder.iterdir() if (t := started_at(p)) is not None]
    return sorted(out, key=lambda x: x[1])


def for_patrol(db: Session, patrol: Patrol, start: datetime | None = None, end: datetime | None = None
               ) -> list[Segment]:
    """The patrol's pieces, oldest first, optionally only those overlapping [start, end]. A piece runs until the next
    one starts, at most SEGMENT_S (the last piece of a stream ends when the stream stopped)."""
    lo = patrol.started_at - timedelta(seconds=SEGMENT_S)
    hi = patrol.ended_at or datetime.now(UTC)
    out = []
    for folder in _folders(db, patrol):
        pieces = _pieces(folder)
        for i, (p, t) in enumerate(pieces):
            if not lo <= t <= hi:
                continue
            nxt = pieces[i + 1][1] if i + 1 < len(pieces) else None
            e = t + timedelta(seconds=SEGMENT_S)
            if nxt is not None and nxt < e:
                e = nxt
            out.append(Segment(p, t, e))
    out.sort(key=lambda s: s.start)
    if start is not None:
        out = [s for s in out if s.end >= start]
    if end is not None:
        out = [s for s in out if s.start <= end]
    return out


def find(db: Session, patrol: Patrol, name: str) -> Segment | None:
    """A piece of this patrol by its name (`folder/file`); None for anything else, so a name can't reach other
    files."""
    return next((s for s in for_patrol(db, patrol) if s.name == name), None)


def prune(db: Session, site_id: uuid.UUID, before: datetime) -> int:
    """Deletes this site's pieces that started before `before`."""
    n = 0
    patrols = db.scalars(select(Patrol).where(Patrol.site_id == site_id, Patrol.started_at < before)).all()
    for pt in patrols:
        for folder in _folders(db, pt):
            for p, t in _pieces(folder):
                if t < before:
                    p.unlink(missing_ok=True)
                    n += 1
    return n
