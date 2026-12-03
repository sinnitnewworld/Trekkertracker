"""Pixel → ground placement (TRD §7.2, T-GEO-1..3, T-TD-3, T-TD-6).

Three ways, best first:
- telemetry: cast a ray through the bottom-centre of the box using the lens profile and the camera direction
  (aircraft or gimbal yaw + gimbal pitch), then meet the ground. `geo_quality = fine`.
- nadir: position and height known but not the camera direction; assume the camera points straight down.
  `geo_quality = coarse`, error radius from the height.
- instruction: no telemetry at all (Potensic Atom 2, Avata live). The pilot pressed Start scan at the instructed
  point, so the detection is placed at the instruction's target with a wide radius covering the whole view.
  `geo_quality = coarse`, labelled "Approximate position" in the UI.

The ground is flat at the take-off height until a DEM is loaded from the offline pack (`Terrain`). Distances use a
local tangent plane, which is accurate to well under a metre over the few hundred metres a drone sees.
"""
import math
from dataclasses import dataclass
from typing import Protocol

EARTH_R = 6_371_008.8


class Terrain(Protocol):
    def height_above_takeoff(self, lat: float, lon: float) -> float: ...


class FlatTerrain:
    def height_above_takeoff(self, lat: float, lon: float) -> float:
        return 0.0


@dataclass
class Pose:
    lat: float
    lon: float
    alt_rel: float  # metres above take-off
    yaw: float | None = None  # degrees clockwise from north (camera heading)
    pitch: float | None = None  # degrees, 0 = horizon, -90 = straight down


@dataclass
class Placement:
    lat: float
    lon: float
    error_radius_m: float
    quality: str  # fine | coarse | none
    method: str  # telemetry | nadir | instruction | tagged


def offset(lat: float, lon: float, east_m: float, north_m: float) -> tuple[float, float]:
    dlat = north_m / EARTH_R
    dlon = east_m / (EARTH_R * math.cos(math.radians(lat)))
    return lat + math.degrees(dlat), lon + math.degrees(dlon)


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R * math.asin(math.sqrt(a))


def undistort(nx: float, ny: float, k1: float) -> tuple[float, float]:
    """Inverse of r_d = r_u (1 + k1 r_u²), by fixed-point iteration (wide-angle lenses, T-TD-6)."""
    if not k1:
        return nx, ny
    ux, uy = nx, ny
    for _ in range(8):
        r2 = ux * ux + uy * uy
        ux, uy = nx / (1 + k1 * r2), ny / (1 + k1 * r2)
    return ux, uy


def _direction(pose: Pose, px: float, py: float, w: int, h: int, hfov_deg: float, k1: float):
    """Unit-free ray direction in (east, north, up) for a pixel."""
    f = (w / 2) / math.tan(math.radians(hfov_deg) / 2)
    nx, ny = undistort((px - w / 2) / f, (py - h / 2) / f, k1)
    # Camera frame: x right, y down, z forward; pitched about the right axis, then turned to the heading.
    pitch = math.radians(pose.pitch if pose.pitch is not None else -90.0)
    yaw = math.radians(pose.yaw or 0.0)
    fwd = (math.sin(yaw) * math.cos(pitch), math.cos(yaw) * math.cos(pitch), math.sin(pitch))
    right = (math.cos(yaw), -math.sin(yaw), 0.0)
    down = (math.sin(yaw) * math.sin(pitch), math.cos(yaw) * math.sin(pitch), -math.cos(pitch))
    return tuple(fwd[i] + nx * right[i] + ny * down[i] for i in range(3))


def ray_ground(pose: Pose, px: float, py: float, w: int, h: int, hfov_deg: float, k1: float = 0.0,
               terrain: Terrain | None = None) -> tuple[float, float, float] | None:
    """Ground point (lat, lon, slant range m) for pixel (px, py); None if the ray points at or above the horizon."""
    terrain = terrain or FlatTerrain()
    d = _direction(pose, px, py, w, h, hfov_deg, k1)
    if d[2] >= -1e-6:
        return None
    ground, s = 0.0, 0.0
    for _ in range(4):  # flat first, then refine against the terrain
        s = (pose.alt_rel - ground) / -d[2]
        lat, lon = offset(pose.lat, pose.lon, d[0] * s, d[1] * s)
        new_ground = terrain.height_above_takeoff(lat, lon)
        if abs(new_ground - ground) < 0.5:
            break
        ground = new_ground
    return lat, lon, s * math.sqrt(sum(c * c for c in d))


def place(bbox: tuple[float, float, float, float], w: int, h: int, *, pose: Pose | None, lens: dict,
          instruction: dict | None = None, terrain: Terrain | None = None) -> Placement | None:
    """Best available placement for a detection box (pixels). None when nothing is known (zone tag only)."""
    hfov, k1 = float(lens.get("hfov_deg", 80.0)), float(lens.get("k1", 0.0))
    px, py = (bbox[0] + bbox[2]) / 2, bbox[3]
    if pose is not None and pose.alt_rel is not None and pose.alt_rel > 1:
        if pose.yaw is not None and pose.pitch is not None:
            hit = ray_ground(pose, px, py, w, h, hfov, k1, terrain)
            if hit:
                lat, lon, slant = hit
                # 0.5° pointing error + 3 m GPS, growing with range; capped so a near-horizon ray isn't trusted.
                radius = 3.0 + slant * math.tan(math.radians(0.5)) * 2
                if radius <= 60:
                    return Placement(lat, lon, round(radius, 1), "fine", "telemetry")
        nadir = Pose(pose.lat, pose.lon, pose.alt_rel, pose.yaw or 0.0, -90.0)
        hit = ray_ground(nadir, px, py, w, h, hfov, k1, terrain)
        if hit:
            half_footprint = pose.alt_rel * math.tan(math.radians(hfov) / 2)
            return Placement(hit[0], hit[1], round(5.0 + half_footprint, 1), "coarse", "nadir")
    if instruction is not None:
        alt, pitch = float(instruction["alt_m"]), float(instruction["pitch_deg"])
        # The view of an oblique camera reaches roughly alt / tan(|pitch| - hfov/2) away; the whole view is the radius.
        lower = max(5.0, abs(pitch) - hfov / 2 * (h / w))
        reach = alt / math.tan(math.radians(lower)) if lower < 89 else alt * math.tan(math.radians(hfov / 2))
        radius = min(800.0, max(alt, reach) + 10.0)
        return Placement(instruction["lat"], instruction["lon"], round(radius, 1), "coarse", "instruction")
    return None


def footprint(pose: Pose, w: int, h: int, lens: dict, max_range_m: float) -> list[tuple[float, float]]:
    """Ground polygon [(lon, lat)…, closed] seen by the camera, cut at max_range_m (the useful detection range),
    used for zone coverage. Flat ground."""
    hfov, k1 = float(lens.get("hfov_deg", 80.0)), float(lens.get("k1", 0.0))
    edge = [(x, h) for x in (0, w / 4, w / 2, 3 * w / 4, w)] + [(w, h / 2), (w, 0), (w / 2, 0), (0, 0), (0, h / 2)]
    pts = []
    for px, py in edge:
        d = _direction(pose, px, py, w, h, hfov, k1)
        norm = math.sqrt(sum(c * c for c in d))
        s = pose.alt_rel / -d[2] if d[2] < -1e-6 else math.inf
        s = min(s, max_range_m / norm)
        lat, lon = offset(pose.lat, pose.lon, d[0] * s, d[1] * s)
        pts.append((lon, lat))
    pts.append(pts[0])
    return pts
