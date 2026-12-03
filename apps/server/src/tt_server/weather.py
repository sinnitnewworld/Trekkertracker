"""Live weather forecast for drone patrols (F-OPS-2, D57, T-WX-1).

When the field station is online it fetches the forecast for the site's base point and keeps it in the site's
settings, so it is still there when the link drops. A patrol start uses it while it is fresh (60 minutes);
otherwise the pilot enters the conditions, as before.

Sources (TT_WEATHER):
  ""            no forecast; pilots always enter conditions
  "open-meteo"  api.open-meteo.com (no key). Its free tier is for non-commercial use; a commercial operator needs
                Open-Meteo's paid plan or another provider. Data licence CC BY 4.0 (credit shown on the pilot page).
  "http:<url>"  any service that answers GET <url>?lat=..&lon=.. with
                {"current": {"rain", "wind_ms", "gust_ms", "temp_c"}, "hours": [{"t", "rain", "wind_ms", "temp_c",
                "rain_chance"}]}
"""
import json
import logging
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from .aerial.patrols import FORECAST_FRESH, site_point
from .config import get_settings
from .models.platform import Site

log = logging.getLogger("tt.weather")
REFRESH_EVERY = timedelta(minutes=30)
OPEN_METEO = "https://api.open-meteo.com/v1/forecast"

Get = Callable[[str], dict]


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=10) as r:  # noqa: S310 - configured provider address
        return json.loads(r.read().decode())


def rain_level(mm_per_h: float | None) -> str:
    """Rain as the drone limits use it: none, light (under 2.5 mm/h) or heavy."""
    if mm_per_h is None or mm_per_h < 0.1:
        return "none"
    return "light" if mm_per_h < 2.5 else "heavy"


def _open_meteo(lat: float, lon: float, get: Get) -> dict:
    q = urllib.parse.urlencode({
        "latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}", "wind_speed_unit": "ms", "timezone": "UTC",
        "current": "temperature_2m,wind_speed_10m,wind_gusts_10m,precipitation",
        "hourly": "temperature_2m,wind_speed_10m,precipitation,precipitation_probability", "forecast_hours": 12})
    d = get(f"{OPEN_METEO}?{q}")
    cur, h = d["current"], d.get("hourly") or {}
    hours = [{"t": f"{t}:00Z" if len(t) == 16 else t, "temp_c": h["temperature_2m"][i],
              "wind_ms": h["wind_speed_10m"][i], "rain": rain_level(h["precipitation"][i]),
              "rain_chance": (h.get("precipitation_probability") or [None] * len(h["time"]))[i]}
             for i, t in enumerate(h.get("time") or [])]
    return {"rain": rain_level(cur.get("precipitation")), "wind_ms": cur.get("wind_speed_10m"),
            "gust_ms": cur.get("wind_gusts_10m"), "temp_c": cur.get("temperature_2m"), "hours": hours,
            "source": "open-meteo", "credit": "Weather data by Open-Meteo.com (CC BY 4.0)"}


def _http(url: str, lat: float, lon: float, get: Get) -> dict:
    d = get(f"{url}{'&' if '?' in url else '?'}{urllib.parse.urlencode({'lat': lat, 'lon': lon})}")
    cur = d["current"]
    return {"rain": cur.get("rain", "none"), "wind_ms": cur.get("wind_ms"), "gust_ms": cur.get("gust_ms"),
            "temp_c": cur.get("temp_c"), "hours": d.get("hours") or [], "source": "provider", "credit": d.get("credit")}


def fetch(lat: float, lon: float, get: Get | None = None) -> dict | None:
    src = get_settings().weather
    get = get or _get
    if src == "open-meteo":
        return _open_meteo(lat, lon, get)
    if src.startswith(("http:", "https:")):
        url = src[5:] if src.startswith("http:") and not src.startswith("http://") else src
        return _http(url, lat, lon, get)
    return None


def refresh(db: Session, site: Site, now: datetime | None = None, get: Get | None = None, force: bool = False) -> dict:
    """Fetches a new forecast if the cached one is older than 30 minutes. A failure keeps the old one."""
    now = now or datetime.now(UTC)
    s = dict(site.settings or {})
    wx = s.get("weather") or {}
    if not get_settings().weather:
        return {"refreshed": False, "reason": "no forecast source set up"}
    if not force and wx.get("at") and now - datetime.fromisoformat(wx["at"]) < REFRESH_EVERY:
        return {"refreshed": False, "reason": "fresh"}
    pt = site_point(site)
    if pt is None:
        return {"refreshed": False, "reason": "the site has no base point"}
    try:
        got = fetch(pt[0], pt[1], get)
    except Exception as e:  # noqa: BLE001 - offline or provider down: keep the cache
        log.info("weather fetch failed: %s", e)
        s["weather_error"] = {"at": now.isoformat(), "error": str(e)[:200]}
        site.settings = s
        return {"refreshed": False, "reason": "offline", "error": str(e)[:200]}
    if got is None:
        return {"refreshed": False, "reason": "no forecast source set up"}
    s["weather"] = {**got, "at": now.isoformat()}
    s.pop("weather_error", None)
    site.settings = s
    return {"refreshed": True}


def status(site: Site, now: datetime | None = None) -> dict:
    """What the pilot page and dashboard show: the cached forecast, how old it is, and whether a start may use it."""
    now = now or datetime.now(UTC)
    s = site.settings or {}
    wx = s.get("weather")
    err = s.get("weather_error")
    if not wx or not wx.get("at"):
        return {"state": "none", "source_set_up": bool(get_settings().weather), "error": (err or {}).get("error")}
    age = now - datetime.fromisoformat(wx["at"])
    return {**wx, "state": "fresh" if age <= FORECAST_FRESH else "stale", "age_min": int(age.total_seconds() // 60),
            "source_set_up": bool(get_settings().weather), "error": (err or {}).get("error")}
