"""System status for the banner at the top of every operator screen (T-OPS-4, design system: SystemBanner).

Levels (architecture doc 09 §degradation):
  L0 all working · L1 no internet (everything on site still works) · L2 drone view limited ·
  L3 no drone (GPS and checkpoint scans only) · L4 down: use the paper pack and radio.
The screen itself shows L4 when it can't reach the station at all.
"""
import pathlib
import shutil
import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth.principal import Principal
from ..config import get_settings
from ..db import get_session
from ..models.operations import Drone, Patrol, VideoSource
from ..models.platform import Site
from ..perception.zones import zone_statuses
from ..sync import core as sync_core
from .deps import require_any
from .operations import active_no_fly

router = APIRouter(prefix="/app/v1/sites/{site_id}", tags=["status"])

NO_FLY = {"no_fly": "No-fly set", "weather": "No flying: weather", "night": "No flying: night"}


def heartbeat_path() -> pathlib.Path:
    return pathlib.Path(get_settings().data_dir) / "worker.heartbeat"


def backup_path() -> pathlib.Path:
    return pathlib.Path(get_settings().data_dir) / "backup.last"


def worker_beat(now: datetime | None = None) -> None:
    """The background worker marks each pass, so the station can tell when rules stop running."""
    p = heartbeat_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text((now or datetime.now(UTC)).isoformat())


def status(db, site_id: uuid.UUID, now: datetime | None = None) -> dict:
    s = get_settings()
    now = now or datetime.now(UTC)
    level, reasons, checks = 0, [], []

    def check(key, label, state, detail=None, lvl=0, reason=None):
        nonlocal level
        checks.append({"key": key, "label": label, "state": state, "detail": detail})
        if lvl > level:
            level = lvl
        if reason:
            reasons.append(reason)

    # Background rules: without them no missed-checkpoint or overdue alert fires.
    if s.role != "cloud":
        try:
            last = datetime.fromisoformat(heartbeat_path().read_text().strip())
        except (OSError, ValueError):
            last = None
        limit = max(60, 4 * s.worker_interval_s)
        if last is None:
            check("worker", "Background checks", "warn", "Not started on this station (tt-worker)", 0,
                  "Background checks not started")
        elif (now - last).total_seconds() > limit:
            site = db.get(Site, site_id)
            at = last.astimezone(ZoneInfo(site.timezone)) if site else last  # site time, like every screen
            check("worker", "Background checks", "fail", f"Stopped at {at:%H:%M}", 4,
                  f"Background checks stopped at {at:%H:%M}: no overdue or missed-checkpoint alerts until restarted")
        else:
            check("worker", "Background checks", "ok", f"Last pass {int((now - last).total_seconds())} s ago")

    # Disk: evidence and video stop saving when it is full.
    try:
        du = shutil.disk_usage(pathlib.Path(s.data_dir).resolve().anchor if not pathlib.Path(s.data_dir).exists()
                               else s.data_dir)
        free = du.free / du.total * 100
        if free < 3:
            check("disk", "Disk space", "fail", f"{free:.0f}% free", 4, f"Disk full ({free:.0f}% free)")
        elif free < 20:  # T-OPS-4: warn above 80 % used
            check("disk", "Disk space", "warn", f"{free:.0f}% free", 0, f"Disk nearly full ({free:.0f}% free)")
        else:
            check("disk", "Disk space", "ok", f"{free:.0f}% free")
    except OSError:
        check("disk", "Disk space", "warn", "Couldn't read")

    # Backups: `trekker-station backup` marks each good one. A failed run used to leave an empty file and nobody knew.
    if s.role != "cloud":
        try:
            done = datetime.fromisoformat(backup_path().read_text().strip())
        except (OSError, ValueError):
            done = None
        if done is None:
            check("backup", "Backups", "warn", "None made yet (trekker-station backup)")
        elif (age := (now - done).total_seconds() / 3600) > 36:
            ago = f"{age / 24:.0f} days" if age >= 48 else f"{age:.0f} hours"
            check("backup", "Backups", "warn", f"Last good backup {ago} ago", 0, f"No backup for {ago}")
        else:
            check("backup", "Backups", "ok", f"Last good backup {age:.0f} h ago")

    # AI hardware: which accelerator the detector can use (informs O3).
    try:
        import onnxruntime as ort  # noqa: PLC0415

        prov = ort.get_available_providers()
        gpu = next((p for p in ("TensorrtExecutionProvider", "CUDAExecutionProvider") if p in prov), None)
        check("gpu", "AI hardware", "ok", f"GPU ({gpu.removesuffix('ExecutionProvider')})" if gpu else "CPU only")
    except ImportError:
        check("gpu", "AI hardware", "warn", "AI runtime not installed on this machine")

    # Media server (live drone video). Only a reason when a live feed is expected.
    if s.role != "cloud":
        from urllib.parse import urlparse  # noqa: PLC0415
        import socket  # noqa: PLC0415

        u = urlparse(s.media_webrtc_internal)
        try:
            with socket.create_connection((u.hostname or "127.0.0.1", u.port or 8889), timeout=0.3):
                check("media", "Media server", "ok")
        except OSError:
            live = db.scalar(select(VideoSource.id).join(Patrol, Patrol.id == VideoSource.patrol_id)
                             .where(Patrol.site_id == site_id, Patrol.status == "active",
                                    VideoSource.kind.like("live_%")).limit(1))
            check("media", "Media server", "fail" if live else "warn", "Not reachable: live video can't arrive",
                  2 if live else 0, "Media server down" if live else None)

    # Drones.
    flag = active_no_fly(db, site_id, now)
    drones = db.scalar(select(Drone.id).where(Drone.site_id == site_id).limit(1))
    if flag:
        check("drone", "Drone checks", "warn", NO_FLY.get(flag.reason, "No flying"), 3, NO_FLY.get(flag.reason))
    elif drones is None:
        check("drone", "Drone checks", "warn", "No drone set up at this site", 3, "No drone set up")
    else:
        zones = zone_statuses(db, site_id, now)
        stale = [z for z in zones if z["status"] == "stale"]
        stalled = db.scalar(select(VideoSource.id).join(Patrol, Patrol.id == VideoSource.patrol_id)
                            .where(Patrol.site_id == site_id, VideoSource.status == "stalled").limit(1))
        if stalled is not None:
            check("video", "Drone video", "warn", "A live video feed has stopped", 2, "Live video stopped")
        if stale:
            check("drone", "Drone checks", "warn", f"{len(stale)} zone(s) overdue for a check", 2,
                  f"{len(stale)} zone{'s' if len(stale) != 1 else ''} overdue for a drone check")
        else:
            check("drone", "Drone checks", "ok")

    # Internet / cloud link.
    if s.role != "cloud":
        st = sync_core.status(db, site_id)
        if st["state"] == "offline":
            check("cloud", "Cloud link", "warn", "Offline. Everything on site works; data syncs when it's back.", 1,
                  "No internet")
        elif st["state"] == "not_set_up":
            check("cloud", "Cloud link", "ok", "Not set up (on-site only)")
        else:
            check("cloud", "Cloud link", "ok")
        off = st.get("clock_offset_s")
        if off is not None and abs(off) > 60:
            check("clock", "Station clock", "warn", f"{off:+.0f} s from the cloud", 0, "Station clock is off")
        sync = {"online": st["state"] == "online", "queued": (st["queued"] or 0) + (st["files_waiting"] or 0),
                "oldest_s": st["oldest_unsent_s"], "configured": st["configured"]}
    else:
        sync = None

    return {"level": f"L{level}", "reasons": reasons, "checks": checks, "sync": sync, "server_time": now}


@router.get("/status")
def get_status(site_id: uuid.UUID, db: Session = Depends(get_session),
               _: Principal = Depends(require_any("dashboard.view", "patrol.fly", "fleet.view"))):
    return status(db, site_id)
