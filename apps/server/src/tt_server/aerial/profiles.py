"""Capability profiles for the Phase 1 test drones (architecture doc 12 §12.2) and how features read them.

Features are turned on by capability, never by drone model (T-DRN-1). Weather limits stay conservative until they are
copied from each drone's manual (device check V6): no rain, wind below 8 m/s, 0–40 °C.
"""
from copy import deepcopy

CONSERVATIVE_LIMITS = {"rain": "none", "max_wind_ms": 8.0, "min_temp_c": 0.0, "max_temp_c": 40.0}

# Lens: horizontal field of view in degrees and a single radial distortion term (k1) for wide lenses (T-TD-6).
# Values are starting points until checked against ground markers (T-GEO-4).
PROFILES: dict[str, dict] = {
    "Potensic Atom 2": {
        "model": "Potensic Atom 2", "tier": 1, "video_in": ["relay_app", "upload"], "relay_mask": "potensic_eve",
        "telemetry": "none", "telemetry_fields": [], "placement": "instruction_anchored", "camera": "perspective",
        "thermal": False, "sdk_control": False, "waypoints": False, "max_flight_min": 32, "category_in": "nano",
        "lens": {"hfov_deg": 82.0, "k1": 0.0}, "cruise_ms": 8.0, "cold_factor": 0.8,
        "limits": {"rain": "none", "max_wind_ms": "verify from manual", "min_temp_c": "verify", "max_temp_c": "verify"},
    },
    "DJI Avata 360": {
        "model": "DJI Avata 360", "tier": 2, "video_in": ["rtmp", "relay_app", "upload"], "relay_mask": "dji_fly",
        "live_view": "transmission_view_only", "telemetry": "srt_file",
        "telemetry_fields": ["lat", "lon", "alt_rel", "alt_abs", "gimbal"], "placement": "georeferenced",
        "camera": "360", "single_lens_mode": True, "thermal": False, "sdk_control": False, "waypoints": False,
        "max_flight_min": 23, "category_in": "micro", "fpv_goggles_need_observer": True,
        "lens": {"hfov_deg": 116.0, "k1": -0.18}, "cruise_ms": 8.0, "cold_factor": 0.8,
        "limits": {"rain": "none", "max_wind_ms": "verify from manual", "min_temp_c": "verify", "max_temp_c": "verify"},
    },
}

# Areas of each drone app's mirrored screen that are on-screen controls, not camera picture (T-TD-2). Fractions of
# the frame: [x1, y1, x2, y2]. Detections whose box centre falls inside a masked area are dropped before analysis.
# To be measured on real screen recordings during device check V2.
RELAY_MASKS: dict[str, list[list[float]]] = {
    "none": [],
    "dji_fly": [[0.0, 0.0, 1.0, 0.09], [0.0, 0.88, 1.0, 1.0], [0.0, 0.09, 0.07, 0.88], [0.93, 0.09, 1.0, 0.88]],
    "potensic_eve": [[0.0, 0.0, 1.0, 0.1], [0.0, 0.86, 1.0, 1.0], [0.0, 0.1, 0.08, 0.86], [0.92, 0.1, 1.0, 0.86]],
}


def profile_for(model: str) -> dict:
    """A known profile, or a cautious Tier 1 profile for any other drone."""
    if model in PROFILES:
        return deepcopy(PROFILES[model])
    return {"model": model, "tier": 1, "video_in": ["rtmp", "upload"], "relay_mask": "none", "telemetry": "none",
            "telemetry_fields": [], "placement": "instruction_anchored", "camera": "perspective", "thermal": False,
            "max_flight_min": 20, "category_in": "unknown", "lens": {"hfov_deg": 80.0, "k1": 0.0},
            "cruise_ms": 6.0, "cold_factor": 0.8, "limits": dict(CONSERVATIVE_LIMITS)}


def limits(profile: dict) -> dict:
    """Weather limits with every unverified value replaced by the conservative default."""
    out = {}
    for k, default in CONSERVATIVE_LIMITS.items():
        v = (profile.get("limits") or {}).get(k)
        if k == "rain":
            out[k] = v if v in ("none", "light") else default
        else:
            out[k] = float(v) if isinstance(v, int | float) else default
    return out


def needs_observer(profile: dict) -> bool:
    return bool(profile.get("fpv_goggles_need_observer"))


def needs_registration(profile: dict) -> bool:
    """Micro class and above need a UIN and remote pilot certificate (T-TD-8). Unknown drones are treated as needing
    them."""
    return profile.get("category_in") != "nano"
