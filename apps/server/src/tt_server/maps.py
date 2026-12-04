"""Offline map packs, one per site (PRD D72, TRD T-UI-3, T-UI-6, architecture ADR-012).

A pack is a folder of files on the station, made once while online and used with no internet after that:

  basemap.pmtiles   OpenStreetMap vector tiles (Protomaps daily build), cut to the site's area. © OpenStreetMap, ODbL.
  terrain.pmtiles   Terrain-RGB tiles ("terrarium" encoding) for hill shading and contour lines on the map.
  dem.tif           The elevation model for the same area (Copernicus GLO-30), used to place drone sightings.
  fonts/, sprites/  Map labels and icons (Noto Sans glyphs, OFL; Protomaps sprites).
  manifest.json     What is in the pack, where it came from, when, and the credits the map must show.

The world base map is read by HTTP range requests, so only the site's tiles are downloaded. Country-level zooms and
the boundary layer are left out: a trail pack never shows India's outer boundary (DST guidelines, 2021).
"""
import functools
import json
import logging
import math
import pathlib
import shutil
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from pmtiles.reader import MmapSource, Reader
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer

from .config import get_settings

log = logging.getLogger("tt.maps")

ATTRIBUTION_OSM = "© OpenStreetMap contributors"
ATTRIBUTION_DEM = ("Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH "
                   "2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved")
BASEMAP_BUILDS = "https://build.protomaps.com/{date}.pmtiles"
TERRAIN_TILE = ("https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM/"
                "Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM.tif")
ASSETS = "https://raw.githubusercontent.com/protomaps/basemaps-assets/main"
FONTS = ("Noto Sans Regular", "Noto Sans Medium", "Noto Sans Italic")
# Latin, Latin extended, general punctuation and symbols, Devanagari, Bengali, Gujarati, Tamil/Telugu, Kannada/Malayalam.
GLYPH_RANGES = (0, 256, 512, 768, 2304, 2560, 2816, 3072, 3328, 8192, 8448)
SPRITES = tuple(f"{flavour}{size}.{ext}" for flavour in ("light", "dark") for size in ("", "@2x") for ext in ("json", "png"))
BASE_MINZOOM, BASE_MAXZOOM = 9, 15  # zoom 9 shows ~200 km: no country borders
TERRAIN_MINZOOM, TERRAIN_MAXZOOM = 8, 12  # 30 m data: zoom 12 is ~35 m per pixel
MAX_TILES = 60_000
UA = {"User-Agent": "TrekkerTracker-mappack/1"}


class PackError(Exception):
    pass


def pack_dir(key) -> pathlib.Path:
    """A site's pack (key: the site id) or a catalogue trail's pack (key: "trail-<id>")."""
    return pathlib.Path(get_settings().data_dir) / "map-packs" / str(key)


def trail_key(trail_id: str) -> str:
    return f"trail-{trail_id}"


def bbox_around(points: list[tuple[float, float]], margin_m: float) -> tuple[float, float, float, float]:
    """(lon, lat) points plus a margin, in degrees."""
    lons, lats = [p[0] for p in points], [p[1] for p in points]
    dlat = margin_m / 111_320
    dlon = margin_m / (111_320 * max(math.cos(math.radians((min(lats) + max(lats)) / 2)), 0.1))
    return (round(min(lons) - dlon, 5), round(min(lats) - dlat, 5), round(max(lons) + dlon, 5),
            round(max(lats) + dlat, 5))


def manifest(site_id) -> dict | None:
    try:
        return json.loads((pack_dir(site_id) / "manifest.json").read_text())
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------ tile maths (Web Mercator)

def lonlat_to_tile(lon: float, lat: float, z: int) -> tuple[int, int]:
    n = 2 ** z
    lat = max(min(lat, 85.0511), -85.0511)
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)
    return min(max(x, 0), n - 1), min(max(y, 0), n - 1)


def tile_bounds(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    """(west, south, east, north) in degrees."""
    n = 2 ** z

    def lat(yy):
        return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * yy / n))))
    return x / n * 360 - 180, lat(y + 1), (x + 1) / n * 360 - 180, lat(y)


def tiles_in(bbox: tuple[float, float, float, float], z: int):
    w, s, e, n = bbox
    x0, y0 = lonlat_to_tile(w, n, z)
    x1, y1 = lonlat_to_tile(e, s, z)
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            yield x, y


def count_tiles(bbox, minzoom: int, maxzoom: int) -> int:
    return sum(sum(1 for _ in tiles_in(bbox, z)) for z in range(minzoom, maxzoom + 1))


def site_bbox(db, site_id, margin_m: float = 3000) -> tuple[float, float, float, float]:
    """The published map's extent (routes, zones, areas) plus a margin, in degrees."""
    from sqlalchemy import text  # noqa: PLC0415
    row = db.execute(text("""
        WITH v AS (SELECT id FROM site_config.config_version WHERE site_id = :s AND status = 'published'),
        g AS (SELECT geom FROM site_config.route WHERE config_version_id IN (SELECT id FROM v)
              UNION ALL SELECT geom FROM site_config.zone WHERE config_version_id IN (SELECT id FROM v)
              UNION ALL SELECT geom FROM site_config.map_area WHERE config_version_id IN (SELECT id FROM v))
        SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e) FROM (SELECT ST_Extent(geom) e FROM g) t"""),
        {"s": site_id}).first()
    if row is None or row[0] is None:
        raise PackError("Publish the site's map first: the pack covers its routes and zones")
    w, s, e, n = row
    dlat = margin_m / 111_320
    dlon = margin_m / (111_320 * max(math.cos(math.radians((s + n) / 2)), 0.1))
    return round(w - dlon, 5), round(s - dlat, 5), round(e + dlon, 5), round(n + dlat, 5)


# ------------------------------------------------------------------ fetching

def _open(url: str, headers: dict | None = None, timeout: int = 60):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 - configured map sources


def http_source(url: str) -> Callable[[int, int], bytes]:
    """Byte ranges of a remote PMTiles file. Directories are cached; each tile is fetched once."""
    @functools.lru_cache(maxsize=4096)
    def get_bytes(offset: int, length: int) -> bytes:
        for attempt in range(4):
            try:
                with _open(url, {"Range": f"bytes={offset}-{offset + length - 1}"}) as r:
                    data = r.read()
                if len(data) != length:
                    raise PackError(f"Short read from {url}")
                return data
            except (urllib.error.URLError, TimeoutError, PackError):
                if attempt == 3:
                    raise
        raise PackError("unreachable")
    return get_bytes


def latest_basemap_url(today: datetime | None = None, probe=None) -> str:
    """The newest Protomaps daily build (they are named by date; today's may not exist yet)."""
    today = today or datetime.now(UTC)
    probe = probe or (lambda u: _open(u, {"Range": "bytes=0-126"}, timeout=20).close())
    for back in range(0, 10):
        url = BASEMAP_BUILDS.format(date=(today - timedelta(days=back)).strftime("%Y%m%d"))
        try:
            probe(url)
            return url
        except (urllib.error.URLError, OSError):
            continue
    raise PackError("Couldn't reach the Protomaps base map builds (build.protomaps.com). Is the station online?")


# ------------------------------------------------------------------ base map

def extract(get_bytes, out: pathlib.Path, bbox, minzoom: int = BASE_MINZOOM, maxzoom: int = BASE_MAXZOOM,
            progress: Callable[[str], None] = lambda _m: None) -> dict:
    """Copies the tiles of `bbox` from a PMTiles archive (local or remote) into a new archive."""
    src = Reader(get_bytes)
    h = src.header()
    maxzoom = min(maxzoom, h["max_zoom"])
    total = count_tiles(bbox, minzoom, maxzoom)
    if total > MAX_TILES:
        raise PackError(f"The area needs {total} tiles; at most {MAX_TILES}. Make the margin smaller.")
    wanted = sorted((zxy_to_tileid(z, x, y), z, x, y) for z in range(minzoom, maxzoom + 1) for x, y in tiles_in(bbox, z))
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part")
    written = 0
    with open(tmp, "wb") as f:
        w = Writer(f)
        for i, (tid, z, x, y) in enumerate(wanted):
            data = src.get(z, x, y)
            if data:
                w.write_tile(tid, data)
                written += 1
            if i % 200 == 0:
                progress(f"Base map: {i} of {len(wanted)} tiles")
        if not written:
            raise PackError("The base map has no tiles for this area")
        try:
            meta = src.metadata()
        except (ValueError, OSError):
            meta = {}
        meta = {k: v for k, v in meta.items() if k in ("vector_layers", "name", "version", "description")}
        meta["attribution"] = ATTRIBUTION_OSM
        w.finalize(_header(h["tile_type"], h["tile_compression"], bbox, minzoom), meta)
    tmp.replace(out)
    return {"tiles": written, "minzoom": minzoom, "maxzoom": maxzoom}


def _header(tile_type, compression, bbox, minzoom: int) -> dict:
    w, s, e, n = bbox
    return {"tile_type": tile_type, "tile_compression": compression,
            "min_lon_e7": int(w * 1e7), "min_lat_e7": int(s * 1e7), "max_lon_e7": int(e * 1e7),
            "max_lat_e7": int(n * 1e7), "center_zoom": max(minzoom, 12),
            "center_lon_e7": int((w + e) / 2 * 1e7), "center_lat_e7": int((s + n) / 2 * 1e7)}


# ------------------------------------------------------------------ terrain

def copernicus_tiles(bbox) -> list[str]:
    w, s, e, n = bbox
    urls = []
    for lat in range(math.floor(s), math.floor(n) + 1):
        for lon in range(math.floor(w), math.floor(e) + 1):
            urls.append(TERRAIN_TILE.format(ns="N" if lat >= 0 else "S", lat=abs(lat), ew="E" if lon >= 0 else "W",
                                            lon=abs(lon)))
    return urls


def fetch_dem(bbox, out: pathlib.Path, progress=lambda _m: None) -> dict:
    """Downloads the Copernicus tiles under the area (cached), and saves the area as one GeoTIFF."""
    import numpy as np  # noqa: PLC0415
    import rasterio  # noqa: PLC0415
    from rasterio.merge import merge  # noqa: PLC0415

    cache = pathlib.Path(get_settings().data_dir) / "map-cache" / "copernicus"
    cache.mkdir(parents=True, exist_ok=True)
    paths = []
    for url in copernicus_tiles(bbox):
        local = cache / pathlib.PurePosixPath(urllib.parse.urlparse(url).path).name
        if not local.exists():
            progress(f"Terrain: downloading {local.name}")
            try:
                with _open(url, timeout=300) as r, open(local.with_suffix(".part"), "wb") as f:
                    shutil.copyfileobj(r, f)
                local.with_suffix(".part").replace(local)
            except urllib.error.HTTPError as err:
                if err.code in (403, 404):  # sea: no tile
                    continue
                raise
        paths.append(local)
    if not paths:
        raise PackError("No terrain data for this area")
    srcs = [rasterio.open(p) for p in paths]
    try:
        arr, transform = merge(srcs, bounds=bbox, nodata=-32767)
        profile = {"driver": "GTiff", "height": arr.shape[1], "width": arr.shape[2], "count": 1, "dtype": "float32",
                   "crs": srcs[0].crs, "transform": transform, "nodata": -32767, "compress": "deflate"}
    finally:
        for s in srcs:
            s.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out, "w", **profile) as dst:
        dst.write(arr.astype(np.float32))
    return {"width": int(arr.shape[2]), "height": int(arr.shape[1])}


def write_dem(out: pathlib.Path, heights, bbox) -> None:
    """Saves an elevation array (row 0 = north) covering `bbox` as a GeoTIFF. Used for the demo and tests."""
    import numpy as np  # noqa: PLC0415
    import rasterio  # noqa: PLC0415
    from rasterio.transform import from_bounds  # noqa: PLC0415
    a = np.asarray(heights, dtype=np.float32)
    out.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out, "w", driver="GTiff", height=a.shape[0], width=a.shape[1], count=1, dtype="float32",
                       crs="EPSG:4326", transform=from_bounds(*bbox, a.shape[1], a.shape[0]), nodata=-32767,
                       compress="deflate") as dst:
        dst.write(a, 1)


@dataclass
class Dem:
    """An elevation grid in degrees (EPSG:4326). Heights in metres; NaN outside the data."""
    heights: object  # numpy array, row 0 = north
    west: float
    north: float
    dx: float
    dy: float

    @classmethod
    def load(cls, path: pathlib.Path) -> "Dem":
        import numpy as np  # noqa: PLC0415
        import rasterio  # noqa: PLC0415
        with rasterio.open(path) as src:
            a = src.read(1).astype(np.float32)
            if src.nodata is not None:
                a[a == src.nodata] = np.nan
            t = src.transform
        return cls(a, t.c, t.f, t.a, -t.e)

    def sample(self, lons, lats, clamp: bool = False):
        """Bilinear heights at many points (numpy arrays). Outside the grid: NaN, or the nearest edge if `clamp`."""
        import numpy as np  # noqa: PLC0415
        h = self.heights
        fx = (np.asarray(lons) - self.west) / self.dx - 0.5
        fy = (self.north - np.asarray(lats)) / self.dy - 0.5
        x0 = np.clip(np.floor(fx).astype(int), 0, h.shape[1] - 1)
        y0 = np.clip(np.floor(fy).astype(int), 0, h.shape[0] - 1)
        x1 = np.clip(x0 + 1, 0, h.shape[1] - 1)
        y1 = np.clip(y0 + 1, 0, h.shape[0] - 1)
        tx = np.clip(fx - x0, 0, 1)
        ty = np.clip(fy - y0, 0, 1)
        v = (h[y0, x0] * (1 - tx) * (1 - ty) + h[y0, x1] * tx * (1 - ty) + h[y1, x0] * (1 - tx) * ty
             + h[y1, x1] * tx * ty)
        outside = (fx < -0.5) | (fy < -0.5) | (fx > h.shape[1] - 0.5) | (fy > h.shape[0] - 0.5)
        return v if clamp else np.where(outside, np.nan, v)

    def at(self, lon: float, lat: float) -> float | None:
        import numpy as np  # noqa: PLC0415
        v = float(self.sample(np.array([lon]), np.array([lat]))[0])
        return None if math.isnan(v) else v


def terrarium_png(heights) -> bytes:
    """Mapzen Terrarium encoding: height = R*256 + G + B/256 - 32768."""
    import io  # noqa: PLC0415

    import numpy as np  # noqa: PLC0415
    from PIL import Image  # noqa: PLC0415
    v = np.nan_to_num(heights, nan=0.0) + 32768.0
    r = np.floor(v / 256)
    g = np.floor(v - r * 256)
    b = np.floor((v - np.floor(v)) * 256)
    img = np.stack([r, g, b], axis=-1).clip(0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(img, "RGB").save(buf, "PNG", optimize=True)
    return buf.getvalue()


def terrain_tiles(dem: Dem, bbox, out: pathlib.Path, minzoom=TERRAIN_MINZOOM, maxzoom=TERRAIN_MAXZOOM,
                  progress=lambda _m: None) -> dict:
    import numpy as np  # noqa: PLC0415
    wanted = sorted((zxy_to_tileid(z, x, y), z, x, y) for z in range(minzoom, maxzoom + 1) for x, y in tiles_in(bbox, z))
    tmp = out.with_suffix(".part")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(tmp, "wb") as f:
        w = Writer(f)
        for i, (tid, z, x, y) in enumerate(wanted):
            n = 2 ** z
            px = (np.arange(256) + 0.5) / 256
            lons = (x + px) / n * 360 - 180
            lats = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y + px) / n))))
            grid_lon, grid_lat = np.meshgrid(lons, lats)
            w.write_tile(tid, terrarium_png(dem.sample(grid_lon, grid_lat, clamp=True)))
            if i % 100 == 0:
                progress(f"Terrain: {i} of {len(wanted)} tiles")
        w.finalize(_header(TileType.PNG, Compression.NONE, bbox, minzoom),
                   {"attribution": ATTRIBUTION_DEM, "encoding": "terrarium"})
    tmp.replace(out)
    return {"tiles": len(wanted), "minzoom": minzoom, "maxzoom": maxzoom}


# ------------------------------------------------------------------ fonts and icons

def fetch_assets(folder: pathlib.Path, progress=lambda _m: None) -> int:
    n = 0
    for font in FONTS:
        d = folder / "fonts" / font
        d.mkdir(parents=True, exist_ok=True)
        for start in GLYPH_RANGES:
            name = f"{start}-{start + 255}.pbf"
            if (d / name).exists():
                continue
            with _open(f"{ASSETS}/fonts/{urllib.parse.quote(font)}/{name}") as r:
                (d / name).write_bytes(r.read())
            n += 1
    progress("Labels and icons")
    (folder / "sprites").mkdir(parents=True, exist_ok=True)
    for name in SPRITES:
        with _open(f"{ASSETS}/sprites/v4/{name}") as r:
            (folder / "sprites" / name).write_bytes(r.read())
    with _open(f"{ASSETS}/fonts/OFL.txt") as r:
        (folder / "fonts" / "OFL.txt").write_bytes(r.read())
    return n


# ------------------------------------------------------------------ build

_lock = threading.Lock()


def _status(site_id, **kw) -> None:
    d = pack_dir(site_id)
    d.mkdir(parents=True, exist_ok=True)
    try:
        cur = json.loads((d / "status.json").read_text())
    except (OSError, ValueError):
        cur = {}
    cur.update(kw, updated_at=datetime.now(UTC).isoformat())
    (d / "status.json").write_text(json.dumps(cur))


def status(site_id) -> dict:
    try:
        return json.loads((pack_dir(site_id) / "status.json").read_text())
    except (OSError, ValueError):
        return {"state": "none"}


def request_build(site_id, by: str | None = None, *, basemap: bool = True, terrain: bool = True) -> None:
    _status(site_id, state="requested", step="Waiting for the background process", error=None, by=by,
            basemap=basemap, terrain=terrain)


def build(db, site_id, *, basemap_url: str | None = None, basemap: bool = True, terrain: bool = True,
          margin_m: float = 3000, maxzoom: int = BASE_MAXZOOM, dem_from: pathlib.Path | None = None,
          assets: bool = True, sample: bool = False, progress=None,
          bbox: tuple[float, float, float, float] | None = None) -> dict:
    """Makes (or remakes) a pack: the site's (its published map's area) or, with `bbox` and a trail key, a
    catalogue trail's. Needs internet unless `dem_from` is given and basemap/assets are off."""
    bbox = bbox or site_bbox(db, site_id, margin_m)
    final = pack_dir(site_id)
    final.parent.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path(tempfile.mkdtemp(prefix="pack-", dir=final.parent))

    def step(msg):
        _status(site_id, state="building", step=msg)
        if progress:
            progress(msg)
        log.info("map pack %s: %s", site_id, msg)

    files, sources, credits = {}, [], []
    try:
        if basemap:
            url = basemap_url or latest_basemap_url()
            step("Base map: reading the world map index")
            src = http_source(url) if url.startswith("http") else MmapSource(open(url, "rb"))  # noqa: SIM115
            files["basemap"] = extract(src, work / "basemap.pmtiles", bbox, maxzoom=maxzoom, progress=step)
            sources.append({"layer": "basemap", "source": url, "licence": "ODbL 1.0 (Produced Work)"})
            credits.append(ATTRIBUTION_OSM)
        if terrain:
            if dem_from is not None:
                shutil.copy(dem_from, work / "dem.tif")
            else:
                fetch_dem(bbox, work / "dem.tif", progress=step)
            dem = Dem.load(work / "dem.tif")
            files["terrain"] = terrain_tiles(dem, bbox, work / "terrain.pmtiles", progress=step)
            sources.append({"layer": "terrain", "source": "sample (demo data, not real)" if sample else
                            "Copernicus DEM GLO-30 (AWS open data)",
                            "licence": "made up, no licence needed" if sample else "Copernicus DEM licence"})
            if not sample:
                credits.append(ATTRIBUTION_DEM)
        if assets and basemap:
            step("Labels and icons")
            fetch_assets(work, progress=step)
        man = {"key": str(site_id), "created_at": datetime.now(UTC).isoformat(), "bbox": list(bbox),
               "files": files, "sources": sources, "attribution": " · ".join(credits) or "Sample terrain",
               "sample": sample, "has_basemap": "basemap" in files, "has_terrain": "terrain" in files,
               "size_bytes": sum(p.stat().st_size for p in work.rglob("*") if p.is_file())}
        (work / "manifest.json").write_text(json.dumps(man, indent=1))
        with _lock:  # swap in the new pack; the old one stays until the new one is complete
            old = final.with_name(final.name + ".old")
            if final.exists():
                shutil.rmtree(old, ignore_errors=True)
                final.replace(old)
            work.replace(final)
            shutil.rmtree(old, ignore_errors=True)
        _readers.cache_clear()
        if isinstance(site_id, uuid.UUID):
            _record(db, site_id, man)
        _status(site_id, state="ready", step=None, error=None)
        return man
    except Exception as err:
        shutil.rmtree(work, ignore_errors=True)
        _status(site_id, state="failed", step=None, error=str(err)[:300])
        raise


def _record(db, site_id, man: dict) -> None:
    import hashlib  # noqa: PLC0415

    from . import audit  # noqa: PLC0415
    from .models.site_config import OfflinePack  # noqa: PLC0415
    d = pack_dir(site_id)
    db.add(OfflinePack(site_id=site_id, pmtiles_uri=str(d / "basemap.pmtiles") if man["has_basemap"] else "",
                       dem_uri=str(d / "dem.tif") if man["has_terrain"] else "",
                       sha256=hashlib.sha256((d / "manifest.json").read_bytes()).hexdigest()))
    audit.record(db, action="map_pack.build", actor_kind="system", site_id=site_id, entity="site",
                 entity_id=str(site_id), payload={"bbox": man["bbox"], "size_bytes": man["size_bytes"],
                                                  "sample": man["sample"]})
    db.commit()


def sample_heights(bbox, cells: int = 400):
    """Made-up hills and a valley for demos and tests (not real terrain)."""
    import numpy as np  # noqa: PLC0415
    w, s, e, n = bbox
    lon, lat = np.meshgrid(np.linspace(w, e, cells), np.linspace(n, s, cells))
    u, v = (lon - w) / (e - w), (lat - s) / (n - s)
    h = 900 + 500 * v + 180 * np.sin(u * 9) * np.cos(v * 7) + 120 * np.cos((u + v) * 13)
    h -= 260 * np.exp(-((u - 0.5) ** 2) / 0.01)  # a river valley running north-south
    return h


def build_sample(db, site_id, margin_m: float = 3000, progress=None, bbox=None) -> dict:
    """A terrain-only pack with made-up heights, labelled as such. Needs no internet."""
    bbox = bbox or site_bbox(db, site_id, margin_m)
    tmp = pathlib.Path(tempfile.mkdtemp())
    try:
        write_dem(tmp / "dem.tif", sample_heights(bbox), bbox)
        return build(db, site_id, basemap=False, terrain=True, margin_m=margin_m, dem_from=tmp / "dem.tif",
                     assets=False, sample=True, progress=progress, bbox=bbox)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def process_requests(db) -> int:
    """Worker step: builds packs that a site lead asked for on the Map page."""
    root = pathlib.Path(get_settings().data_dir) / "map-packs"
    if not root.exists():
        return 0
    done = 0
    from . import catalogue  # noqa: PLC0415
    for d in root.iterdir():
        bbox = None
        if d.name.startswith("trail-"):
            key = d.name
            trail = catalogue.trail(d.name.removeprefix("trail-"))
            if trail is None or not catalogue.has_points(trail):
                continue
            bbox = catalogue.bbox(trail)
        else:
            try:
                key = uuid.UUID(d.name)
            except ValueError:
                continue
        st = status(key)
        if st.get("state") != "requested":
            continue
        try:
            build(db, key, basemap=st.get("basemap", True), terrain=st.get("terrain", True), bbox=bbox)
            done += 1
        except Exception as err:  # noqa: BLE001 - reported on the Map page
            log.warning("map pack %s failed: %s", key, err)
    return done


# ------------------------------------------------------------------ reading (serving and placement)

@functools.lru_cache(maxsize=32)
def _readers(path: str, mtime: float) -> Reader:
    return Reader(MmapSource(open(path, "rb")))  # noqa: SIM115 - kept open while cached


def tile(site_id, layer: str, z: int, x: int, y: int) -> tuple[bytes, str, str | None] | None:
    """(data, content type, content encoding) or None."""
    p = pack_dir(site_id) / f"{layer}.pmtiles"
    if layer not in ("basemap", "terrain") or not p.exists():
        return None
    r = _readers(str(p), p.stat().st_mtime)
    h = r.header()
    if z < h["min_zoom"] or z > h["max_zoom"]:
        return None
    data = r.get(z, x, y)
    if not data and layer == "terrain":
        # Just outside the area: contour lines need the neighbouring tiles, so draw one from the elevation file
        # (edge heights carried outwards) instead of leaving a gap.
        data = _edge_terrain(site_id, z, x, y)
    if not data:
        return None
    ctype = {TileType.MVT: "application/vnd.mapbox-vector-tile", TileType.PNG: "image/png",
             TileType.JPEG: "image/jpeg", TileType.WEBP: "image/webp"}.get(h["tile_type"], "application/octet-stream")
    enc = "gzip" if h["tile_compression"] == Compression.GZIP else None
    return data, ctype, enc


_dems: dict[str, tuple[float, Dem]] = {}


@functools.lru_cache(maxsize=256)
def _edge_tile(path: str, mtime: float, z: int, x: int, y: int) -> bytes:
    import numpy as np  # noqa: PLC0415
    dem = dem_for_path(pathlib.Path(path))
    n = 2 ** z
    px = (np.arange(256) + 0.5) / 256
    lons = (x + px) / n * 360 - 180
    lats = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y + px) / n))))
    return terrarium_png(dem.sample(*np.meshgrid(lons, lats), clamp=True))


def _edge_terrain(site_id, z: int, x: int, y: int) -> bytes | None:
    p = pack_dir(site_id) / "dem.tif"
    if not p.exists():
        return None
    w, s, e, n = (manifest(site_id) or {}).get("bbox", (0, 0, 0, 0))
    tw, ts, te, tn = tile_bounds(z, x, y)
    margin = (tn - ts) * 2  # only next to the area, not anywhere in the world
    if te < w - margin or tw > e + margin or tn < s - margin or ts > n + margin:
        return None
    return _edge_tile(str(p), p.stat().st_mtime, z, x, y)


def dem_for(site_id) -> Dem | None:
    p = pack_dir(site_id) / "dem.tif"
    return dem_for_path(p) if p.exists() else None


def dem_for_path(p: pathlib.Path) -> Dem:
    m = p.stat().st_mtime
    hit = _dems.get(str(p))
    if hit is None or hit[0] != m:
        hit = (m, Dem.load(p))
        _dems[str(p)] = hit
    return hit[1]


class DemTerrain:
    """Ground height for placing sightings: the DEM's height minus the take-off point's height (georef.Terrain)."""

    def __init__(self, dem: Dem, takeoff_lat: float, takeoff_lon: float):
        self.dem = dem
        self.base = dem.at(takeoff_lon, takeoff_lat)

    @property
    def usable(self) -> bool:
        return self.base is not None

    def height_above_takeoff(self, lat: float, lon: float) -> float:
        h = self.dem.at(lon, lat)
        return 0.0 if h is None or self.base is None else h - self.base

