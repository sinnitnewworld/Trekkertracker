"""Sunrise and sunset (NOAA solar position approximation, accurate to about a minute) for the night rule (T-MD-9).

No flying between civil dusk and civil dawn: the sun more than 6° below the horizon.
"""
import math
from datetime import UTC, date, datetime, timedelta


def _sun_times(day: date, lat: float, lon: float, zenith_deg: float) -> tuple[datetime | None, datetime | None]:
    n = day.timetuple().tm_yday
    gamma = 2 * math.pi / 365 * (n - 1)
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(gamma) - 0.032077 * math.sin(gamma)
                       - 0.014615 * math.cos(2 * gamma) - 0.040849 * math.sin(2 * gamma))
    decl = (0.006918 - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma) - 0.006758 * math.cos(2 * gamma)
            + 0.000907 * math.sin(2 * gamma) - 0.002697 * math.cos(3 * gamma) + 0.00148 * math.sin(3 * gamma))
    la = math.radians(lat)
    cos_ha = (math.cos(math.radians(zenith_deg)) / (math.cos(la) * math.cos(decl))) - math.tan(la) * math.tan(decl)
    if cos_ha > 1 or cos_ha < -1:  # polar day or night
        return None, None
    ha = math.degrees(math.acos(cos_ha))
    midnight = datetime(day.year, day.month, day.day, tzinfo=UTC)
    rise = midnight + timedelta(minutes=720 - 4 * (lon + ha) - eqtime)
    set_ = midnight + timedelta(minutes=720 - 4 * (lon - ha) - eqtime)
    return rise, set_


def civil_twilight(day: date, lat: float, lon: float) -> tuple[datetime | None, datetime | None]:
    """Civil dawn and civil dusk (UTC) for the given UTC date."""
    return _sun_times(day, lat, lon, 96.0)


def is_night(at: datetime, lat: float, lon: float) -> bool:
    dawn, dusk = civil_twilight(at.astimezone(UTC).date(), lat, lon)
    if dawn is None:
        return False
    return not (dawn <= at <= dusk)
