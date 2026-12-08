"""Starting and ending patrols (TRD T-DRN-7, T-TD-2, T-TD-7, T-TD-8, T-WX-1, T-MD-9, D34, D63).

A patrol can start only when the drone's registration, the pilot's certificate and the site's area permission are
valid on the day, a visual observer is named when the drone is flown with goggles, no-fly is not set, it is daylight
(unless the drone has thermal), and the weather is inside the drone's limits. Each live patrol gets its own stream key,
shown as addresses and a QR code for DJI Fly or a relay app; the key stops working when the patrol ends.
"""
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

import segno
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth.security import token_hash
from ..config import get_settings
from ..models.operations import Drone, NoFlyFlag, Patrol, Pilot, PlannerInstruction, VideoSource
from ..models.platform import Site
from ..perception.sun import is_night
from .profiles import limits, needs_observer, needs_registration, profile_for

FORECAST_FRESH = timedelta(minutes=60)


@dataclass
class Blocked(Exception):
    reason: str  # registration | certificate | area_permission | observer | no_fly | night | weather | battery
    detail: str
    items: list[str]


def _valid(until: datetime | None, now: datetime) -> bool:
    return until is not None and until >= now


def site_point(site: Site) -> tuple[float, float] | None:
    base = (site.settings or {}).get("base") or {}
    if "lat" in base and "lon" in base:
        return float(base["lat"]), float(base["lon"])
    return None


def current_conditions(site: Site, given: dict | None, now: datetime) -> dict | None:
    """Pilot-entered conditions, else the cached forecast if it is fresh (T-WX-1)."""
    if given:
        return {**given, "source": given.get("source", "pilot")}
    wx = (site.settings or {}).get("weather")
    if wx and wx.get("at") and now - datetime.fromisoformat(wx["at"]) <= FORECAST_FRESH:
        return {k: wx.get(k) for k in ("rain", "wind_ms", "gust_ms", "temp_c")} | {"source": "forecast"}
    return None


def weather_problems(profile: dict, cond: dict) -> list[str]:
    lim = limits(profile)
    out = []
    rain = cond.get("rain", "none")
    if rain not in ("none", None) and not (rain == "light" and lim["rain"] == "light"):
        out.append(f"Rain ({rain}): this drone is limited to {'no rain' if lim['rain'] == 'none' else 'light rain'}")
    wind = cond.get("wind_ms")
    if wind is not None and float(wind) > lim["max_wind_ms"]:
        out.append(f"Wind {float(wind):g} m/s is above the {lim['max_wind_ms']:g} m/s limit")
    gust = cond.get("gust_ms")
    if gust is not None and float(gust) > lim["max_wind_ms"] * 1.5:
        out.append(f"Gusts of {float(gust):g} m/s are too strong for this drone")
    temp = cond.get("temp_c")
    if temp is not None and not lim["min_temp_c"] <= float(temp) <= lim["max_temp_c"]:
        out.append(f"Temperature {float(temp):g} °C is outside {lim['min_temp_c']:g}–{lim['max_temp_c']:g} °C")
    return out


def start_checks(db: Session, site: Site, drone: Drone, pilot: Pilot | None, *, observer: str | None,
                 goggles: bool, conditions: dict | None, battery_pct: int | None, now: datetime) -> list[str]:
    """Raises Blocked with every problem of the first failing kind; returns warnings otherwise."""
    profile = drone.capability_profile or profile_for(drone.model)
    regs = []
    if needs_registration(profile):
        if not drone.registration_ref:
            regs.append(f"{drone.label} has no registration (UIN) recorded")
        elif not _valid(drone.permission_valid_until, now):
            regs.append(f"{drone.label}'s registration has expired or has no end date")
    if regs:
        raise Blocked("registration", "The drone's registration is not valid today", regs)
    if needs_registration(profile):
        if pilot is None or not pilot.rpc_ref or not _valid(pilot.valid_until, now):
            raise Blocked("certificate", "The pilot's remote pilot certificate is not valid today",
                          ["Record a valid remote pilot certificate for this pilot"])
    area = (site.settings or {}).get("area_permission") or {}
    until = datetime.fromisoformat(area["valid_until"]) if area.get("valid_until") else None
    if not area.get("ref") or not _valid(until, now):
        raise Blocked("area_permission", "The site's permission to fly is not valid today",
                      ["Record the area permission and its end date in site settings"])
    if needs_observer(profile) and goggles and not (observer or "").strip():
        raise Blocked("observer", "Flying with goggles needs a named visual observer",
                      ["Enter the observer's name"])
    flag = db.scalars(select(NoFlyFlag).where(NoFlyFlag.site_id == site.id, NoFlyFlag.starts_at <= now,
                                              (NoFlyFlag.ends_at.is_(None)) | (NoFlyFlag.ends_at > now))).first()
    if flag is not None:
        raise Blocked("no_fly", f"No-fly is set ({flag.reason})", [flag.note or "Ask the operator to lift it"])
    loc = site_point(site)
    if loc and get_settings().night_rule and is_night(now, *loc) and not profile.get("thermal"):
        raise Blocked("night", "It is after dusk and this drone has no thermal camera",
                      ["Drone checks at night are not reliable without thermal"])
    if conditions is None:
        raise Blocked("weather", "Enter the current weather (no fresh forecast)", ["Rain, wind and temperature"])
    problems = weather_problems(profile, conditions)
    if problems:
        raise Blocked("weather", "Weather is outside this drone's limits", problems)
    if battery_pct is None or not 1 <= battery_pct <= 100:
        raise Blocked("battery", "Enter the battery level (1–100 %)", ["There is no live battery feed (T-TD-7)"])
    warnings = []
    if isinstance((profile.get("limits") or {}).get("max_wind_ms"), str):
        warnings.append("Weather limits are cautious defaults until they are copied from the drone's manual")
    if battery_pct < 50:
        warnings.append("Battery below 50 %: expect a short patrol")
    return warnings


STREAM_CODE_CHARS = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0/o, 1/l/i: easy to type on a controller
STREAM_CODE_LEN = 8
STREAM_CODE_RE = re.compile(f"^[{STREAM_CODE_CHARS}]{{{STREAM_CODE_LEN}}}$")


def drone_stream_code(db: Session, drone: Drone) -> str:
    """The drone's short stream name, made the first time it is needed and kept for every later flight."""
    if not drone.stream_code:
        while True:
            code = "".join(secrets.choice(STREAM_CODE_CHARS) for _ in range(STREAM_CODE_LEN))
            if db.scalars(select(Drone.id).where(Drone.stream_code == code)).first() is None:
                break
        drone.stream_code = code
        db.flush()
    return drone.stream_code


def live_source_for_code(db: Session, code: str) -> VideoSource | None:
    """The live video source of the active patrol of the drone with this short stream name, if any."""
    if not STREAM_CODE_RE.match(code or ""):
        return None
    drone = db.scalars(select(Drone).where(Drone.stream_code == code)).first()
    if drone is None:
        return None
    return db.scalars(select(VideoSource).join(Patrol, Patrol.id == VideoSource.patrol_id).where(
        Patrol.drone_id == drone.id, Patrol.status == "active", VideoSource.stream_key_hash.is_not(None),
        VideoSource.kind == "live_rtmp").order_by(VideoSource.created_at.desc())).first()


def short_stream_url(code: str) -> str:
    s = get_settings()
    port = "" if int(s.rtmp_port) == 1935 else f":{s.rtmp_port}"
    return f"rtmp://{s.media_host}{port}/live/{code}"


def stream_addresses(video_source_id: uuid.UUID, key: str) -> dict:
    s = get_settings()
    path = f"live/{video_source_id}"
    k = quote(key, safe="")
    rtmp = f"rtmp://{s.media_host}:{s.rtmp_port}/{path}?user=pilot&pass={k}"
    out = {
        "rtmp_url": rtmp,
        "rtmp_server": f"rtmp://{s.media_host}:{s.rtmp_port}/live",
        "rtmp_stream_key": f"{video_source_id}?user=pilot&pass={k}",
        "rtsp_url": f"rtsp://pilot:{k}@{s.media_host}:{s.rtsp_port}/{path}",
        "srt_url": f"srt://{s.media_host}:{s.srt_port}?streamid=publish:{path}:pilot:{k}",
    }
    out["qr_svg"] = segno.make(rtmp, error="m").svg_data_uri(scale=4, border=2)
    return out


def new_live_source(db: Session, patrol: Patrol, relay_mask: str | None, camera: str) -> tuple[VideoSource, str]:
    key = secrets.token_urlsafe(18)
    vs = VideoSource(patrol_id=patrol.id, kind="live_rtmp", relay_mask=relay_mask, camera=camera,
                     stream_key_hash=token_hash(key), status="waiting")
    db.add(vs)
    db.flush()
    return vs, key


def end_patrol(db: Session, patrol: Patrol, now: datetime | None = None) -> None:
    now = now or datetime.now(UTC)
    patrol.status, patrol.ended_at = "ended", now
    for vs in db.scalars(select(VideoSource).where(VideoSource.patrol_id == patrol.id)).all():
        vs.stream_key_hash = None  # the key stops working at once (doc 4)
        if vs.status != "ended":
            vs.status = "ended"
    for ins in db.scalars(select(PlannerInstruction).where(PlannerInstruction.patrol_id == patrol.id,
                                                           PlannerInstruction.status.in_(["issued", "scanning"]))):
        ins.status, ins.skip_reason = "skipped", "Patrol ended"
