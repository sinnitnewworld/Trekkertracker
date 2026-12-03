"""DJI `.SRT` telemetry sidecar parser (T-DRN-3, T-TD-4).

DJI drones write one subtitle per video frame (or per second on older models) with the time and the aircraft state.
Field names and spacing differ between models and firmware, so the parser reads every `name: number` pair it finds
and the older `GPS(lon, lat, alt)` form. Times in the file are the controller's local time; pass the site timezone.
Missing fields are reported so placement quality can be lowered to match.
"""
import re
from bisect import bisect_left
from dataclasses import dataclass, fields
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

_CUE_TIME = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->")
_CLOCK = re.compile(r"(\d{4})[-.](\d{2})[-.](\d{2})[ T](\d{2}):(\d{2}):(\d{2})(?:[.,:](\d{1,6}))?")
_PAIR = re.compile(r"([A-Za-z_]+)\s*:\s*(-?\d+(?:\.\d+)?)")
_GPS = re.compile(r"GPS\s*\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*(?:,\s*(-?[\d.]+))?\s*\)")
_TAGS = re.compile(r"<[^>]+>")

ALIASES = {
    "latitude": "lat", "lat": "lat", "longitude": "lon", "lon": "lon", "longtitude": "lon",
    "rel_alt": "alt_rel", "abs_alt": "alt_abs", "altitude": "alt_abs", "barometer": "alt_rel", "h": "alt_rel",
    "gb_yaw": "gimbal_yaw", "gb_pitch": "gimbal_pitch", "gimbal_pitch": "gimbal_pitch", "gimbal_yaw": "gimbal_yaw",
    "drone_yaw": "yaw", "yaw": "yaw", "focal_len": "focal_mm", "focal_length": "focal_mm",
}


@dataclass
class TelemetryPoint:
    offset_s: float  # from the start of the video
    t: datetime | None  # absolute time (UTC), if the file has a clock line
    lat: float | None = None
    lon: float | None = None
    alt_rel: float | None = None
    alt_abs: float | None = None
    yaw: float | None = None
    gimbal_pitch: float | None = None
    gimbal_yaw: float | None = None
    focal_mm: float | None = None


def parse(text: str, tz: str = "UTC") -> list[TelemetryPoint]:
    zone = ZoneInfo(tz)
    out: list[TelemetryPoint] = []
    for block in re.split(r"\r?\n\s*\r?\n", text.strip()):
        cue = _CUE_TIME.search(block)
        if not cue:
            continue
        h, m, s, ms = cue.groups()
        offset = int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")[:3]) / 1000
        body = _TAGS.sub(" ", block[cue.end():].split("\n", 1)[-1] if "\n" in block[cue.end():] else "")
        clock = _CLOCK.search(body)
        t = None
        if clock:
            y, mo, d, hh, mi, ss, frac = clock.groups()
            micro = int((frac or "0").ljust(6, "0")[:6])
            t = datetime(int(y), int(mo), int(d), int(hh), int(mi), int(ss), micro, tzinfo=zone).astimezone(ZoneInfo("UTC"))
            body = body[:clock.start()] + body[clock.end():]
        p = TelemetryPoint(offset, t)
        for name, value in _PAIR.findall(body):
            key = ALIASES.get(name.lower())
            if key and getattr(p, key) is None:
                setattr(p, key, float(value))
        gps = _GPS.search(body)
        if gps and p.lat is None:
            p.lon, p.lat = float(gps.group(1)), float(gps.group(2))
            if gps.group(3) and p.alt_abs is None:
                p.alt_abs = float(gps.group(3))
        if p.lat == 0 and p.lon == 0:  # no satellite fix yet
            p.lat = p.lon = None
        if p.focal_mm is not None and p.focal_mm > 100:  # some models write focal length ×10
            p.focal_mm /= 10
        out.append(p)
    return out


def missing_fields(points: list[TelemetryPoint]) -> list[str]:
    names = ["lat", "lon", "alt_rel", "yaw", "gimbal_pitch"]
    return [n for n in names if not any(getattr(p, n) is not None for p in points)]


def at_offset(points: list[TelemetryPoint], offset_s: float, max_gap_s: float = 2.0) -> TelemetryPoint | None:
    """Telemetry interpolated at a video offset; None if no sample is within max_gap_s."""
    if not points:
        return None
    keys = [p.offset_s for p in points]
    i = bisect_left(keys, offset_s)
    if i < len(points) and abs(points[i].offset_s - offset_s) < 1e-6:
        return points[i]
    before = points[i - 1] if i > 0 else None
    after = points[i] if i < len(points) else None
    if before is None or after is None:
        p = before or after
        return p if abs(p.offset_s - offset_s) <= max_gap_s else None
    if after.offset_s - before.offset_s > max_gap_s * 2:
        return None
    f = (offset_s - before.offset_s) / (after.offset_s - before.offset_s)
    mid = TelemetryPoint(offset_s, before.t + (after.t - before.t) * f if before.t and after.t else None)
    for fl in fields(TelemetryPoint):
        if fl.name in ("offset_s", "t"):
            continue
        a, b = getattr(before, fl.name), getattr(after, fl.name)
        if a is not None and b is not None:
            if fl.name in ("yaw", "gimbal_yaw"):
                d = (b - a + 180) % 360 - 180
                setattr(mid, fl.name, a + d * f)
            else:
                setattr(mid, fl.name, a + (b - a) * f)
        else:
            setattr(mid, fl.name, a if a is not None else b)
    return mid


def at_time(points: list[TelemetryPoint], t: datetime, max_gap_s: float = 2.0) -> TelemetryPoint | None:
    """Telemetry at an absolute time, for re-placing live observations (T-TD-4)."""
    anchored = [p for p in points if p.t is not None]
    if not anchored:
        return None
    start = anchored[0].t - timedelta(seconds=anchored[0].offset_s)
    return at_offset(points, (t - start).total_seconds(), max_gap_s)
