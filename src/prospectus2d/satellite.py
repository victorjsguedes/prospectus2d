"""Quarterly Sentinel-2 RGB imagery from public Source Cooperative COGs."""
from collections import OrderedDict
from functools import lru_cache
from math import ceil, floor
import re
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError

RESOLUTIONS = {"Low": 512, "Medium": 1024, "High": 2048}
images = OrderedDict()


def grid_bounds(section):
    return (float(section.x[0]), float(section.y[0]), float(section.x[-1]), float(section.y[-1]))


@lru_cache(maxsize=128)
def validate(code, bounds):
    raw = str(code).strip().upper().removeprefix("EPSG:").strip()
    if not raw.isascii() or not raw.isdigit():
        raise ValueError("Enter a numeric EPSG code for the map.")
    try:
        crs = CRS.from_epsg(int(raw))
        if not (crs.is_projected or crs.is_geographic) or len(crs.axis_info) != 2:
            raise ValueError("Choose a two-dimensional geographic or projected EPSG code.")
        if bounds is None:
            return int(raw)
        x0, y0, x1, y1 = bounds
        if crs.is_geographic and not (-180 <= x0 < x1 <= 180 and -90 <= y0 < y1 <= 90):
            raise ValueError("The map coordinates exceed longitude or latitude limits for this EPSG.")
        if crs.utm_zone and -180 <= x0 < x1 <= 180 and -90 <= y0 < y1 <= 90:
            raise ValueError("The coordinates look like decimal degrees. This UTM EPSG requires projected coordinates.")
        t = Transformer.from_crs(crs, 4326, always_xy=True)
        lon, lat = t.transform((x0+x1)/2, (y0+y1)/2, errcheck=True)
        area = crs.area_of_use
        if area:
            west, south, east, north = area.bounds
            longitude_ok = west <= lon <= east if west <= east else lon >= west or lon <= east
            if not longitude_ok or not south <= lat <= north:
                raise ValueError("The map center lies outside the area of use of this EPSG code.")
    except (ProjError, OverflowError) as exc:
        raise ValueError("Unknown EPSG code or invalid coordinates for this coordinate system.") from exc
    return int(raw)


def model_bounds(model):
    from .layers import product_limits
    from .plotting import DEFAULTS
    if any(l.role=="primary" for l in model.layers):
        return grid_bounds(model.section)
    if not any(l.visible and l.kind!="online satellite image" for l in model.layers):
        return None
    (x0,x1),(y0,y1) = [v[0] for v in product_limits(model,DEFAULTS)]
    return x0,y0,x1,y1


def product_key(model, options):
    from .layers import product_limits
    if not options.get("satellite") or model.section.kind!="map":
        return None
    bounds = model_bounds(model)
    validate(options.get("epsg",""), bounds)
    if bounds is None and not all(options[k] for k in ("xmin","xmax","ymin","ymax")):
        return None
    return image_key(model.section, options, [v[0] for v in product_limits(model,options)])


def image_key(section, options, bounds):
    if section.kind != "map" or not options.get("satellite"):
        return None
    code = validate(options.get("epsg", ""), None)
    (x0, x1), (y0, y1) = bounds
    bbox = (float(x0), float(y0), float(x1), float(y1))
    validate(options["epsg"], bbox)
    return code, bbox, options["satellite_resolution"]


# Latest complete transfer verified in the public mirror. Pin the quarter
# so a project does not silently change between sessions or mix seasons.
QUARTER = "2026/Q2"
ROOT = "https://data.source.coop/tge-labs/sentinel-2-quarterly-cloudless-mosaics/"
BANDS = "CDEFGHJKLMNPQRSTUVWX"
ROWS = "ABCDEFGHJKLMNPQRSTUV"
COLUMNS = ("ABCDEFGH", "JKLMNPQR", "STUVWXYZ")
MAX_TILES = 12


@lru_cache(maxsize=60)
def _index(zone):
    """List the available MGRS squares for one UTM zone, without sending a bbox."""
    from xml.etree import ElementTree

    prefix = f"{QUARTER}/{zone:02d}"
    params = {"list-type": 2, "prefix": prefix, "delimiter": "/"}
    names = []
    for _ in range(4):
        with urlopen(ROOT + "?" + urlencode(params), timeout=20) as response:
            page = ElementTree.fromstring(response.read(2_000_000))
        for item in page.findall("{*}CommonPrefixes/{*}Prefix"):
            name = item.text.rstrip("/").split("/")[-1]
            if re.fullmatch(rf"{zone:02d}[C-HJ-NP-X][A-HJ-NP-Z][A-HJ-NP-V]_\d+_\d+", name):
                names.append(name)
        if page.findtext("{*}IsTruncated") != "true":
            return tuple(names)
        token = page.findtext("{*}NextContinuationToken")
        if not token or token == params.get("continuation-token"):
            break
        params["continuation-token"] = token
    raise ValueError("Incomplete Sentinel-2 tile index.")


def _zones(west, south, east, north):
    """Standard UTM strips plus the Norway and Svalbard MGRS exceptions."""
    for zone in range(1, 61):
        start = 6 * zone - 186
        for lo, hi, edges in ((-80, 56, {}), (56, 64, {32: 3}), (64, 72, {}),
                              (72, 84, {32: 9, 33: 9, 34: 21, 35: 21, 36: 33, 37: 33})):
            left, right = edges.get(zone, start), edges.get(zone + 1, start + 6)
            if max(left, west) < min(right, east) and max(lo, south) < min(hi, north):
                yield zone
                break


def _tiles(code, bbox, *, neighbors=False):
    west, south, east, north = Transformer.from_crs(code, 4326, always_xy=True).transform_bounds(
        *bbox, densify_pts=21, errcheck=True)
    if south < -80 or north > 84 or west >= east:
        raise ValueError("Choose a map within the Sentinel-2 UTM grid, not crossing the date line.")
    zones = list(_zones(west, south, east, north))
    if neighbors:
        # Some MGRS edge cells are published only in the adjacent UTM strip.
        # Try adjacent strips only when the primary tiles left holes.
        margin = 1 if max(abs(south), abs(north)) < 56 else 4
        zones = [z for z in _zones(west-margin, south, east+margin, north) if z not in zones]
    too_large = "Reduce the map extent for online imagery (maximum 12 Sentinel-2 tiles)."
    if len(zones) > MAX_TILES or north - south > MAX_TILES:
        raise ValueError(too_large)
    for zone in zones:
        columns = COLUMNS[(zone - 1) % 3]
        for southern in (False, True):
            if (southern and south >= 0) or (not southern and north <= 0):
                continue
            utm = (32700 if southern else 32600) + zone
            left, bottom, right, top = Transformer.from_crs(code, utm, always_xy=True).transform_bounds(
                *bbox, densify_pts=21, errcheck=True)
            if (right-left)*(top-bottom) > MAX_TILES*100_000**2:
                raise ValueError(too_large)
            for name in _index(zone):
                band, col, row = name[2:5]
                if col not in columns or (band < "N") != southern:
                    continue
                # MGRS northing letters repeat every 2,000 km. Nearest cycle
                # to the band centre disambiguates them, including band X.
                lat = -80 + 8 * BANDS.index(band)
                if lat > north + 2 or lat + (12 if band == "X" else 8) < south - 2:
                    continue
                x = (columns.index(col) + 1) * 100_000
                y = ((ROWS.index(row) - (5 if zone % 2 == 0 else 0)) % 20) * 100_000
                middle = (lat + (6 if band == "X" else 4)) * 111_000 + (10_000_000 if southern else 0)
                y += round((middle - y - 50_000) / 2_000_000) * 2_000_000
                if x < right and x + 100_000 > left and y < top and y + 100_000 > bottom:
                    yield name


def _read_band(url, code, bbox, shape, transform):
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.warp import reproject
    from rasterio.windows import Window

    # Read only the intersecting COG blocks. Never pass local cloud credentials.
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT="20",
                      GDAL_HTTP_CONNECTTIMEOUT="10", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
        with rasterio.open(url) as ds:
            bounds = Transformer.from_crs(code, ds.crs, always_xy=True).transform_bounds(
                *bbox, densify_pts=21, errcheck=True)
            win = ds.window(*bounds)
            x0, y0 = max(0, floor(win.col_off)-2), max(0, floor(win.row_off)-2)
            x1 = min(ds.width, ceil(win.col_off + win.width)+2)
            y1 = min(ds.height, ceil(win.row_off + win.height)+2)
            if x1 <= x0 or y1 <= y0:
                return None
            window = Window(x0, y0, x1-x0, y1-y0)
            limit = max(shape)
            data = ds.read(1, window=window, out_shape=(min(y1-y0, limit), min(x1-x0, limit)),
                           resampling=Resampling.bilinear)
            source = ds.window_transform(window) * rasterio.Affine.scale(
                window.width/data.shape[1], window.height/data.shape[0])
            output = np.empty(shape, np.int16)
            reproject(data, output, src_transform=source, src_crs=ds.crs, src_nodata=-32768,
                      dst_transform=transform, dst_crs=f"EPSG:{code}", dst_nodata=-32768,
                      resampling=Resampling.bilinear)
            return output


def fetch(key):
    from concurrent.futures import ThreadPoolExecutor
    from rasterio.transform import from_bounds
    from xml.etree.ElementTree import ParseError

    code, bbox, resolution = key
    x0, y0, x1, y1 = bbox
    ratio = RESOLUTIONS[resolution] / max(x1-x0, y1-y0)
    width = max(1, round((x1-x0)*ratio))
    height = max(1, round((y1-y0)*ratio))
    transform = from_bounds(*bbox, width, height)
    pixels = np.zeros((height, width, 4), np.uint8)
    try:
        remaining = MAX_TILES
        with ThreadPoolExecutor(max_workers=3) as pool:
            for neighbors in (False, True):
                tiles = list(_tiles(code, bbox, neighbors=neighbors))
                if len(tiles) > remaining:
                    if neighbors:
                        break
                    raise ValueError("Reduce the map extent for online imagery (maximum 12 Sentinel-2 tiles).")
                remaining -= len(tiles)
                for tile in tiles:
                    jobs = [pool.submit(_read_band, f"{ROOT}{QUARTER}/{tile}/{band}.tif",
                                        code, bbox, (height, width), transform)
                            for band in ("B04", "B03", "B02")]
                    bands = [job.result() for job in jobs]
                    if any(b is None for b in bands):
                        continue
                    valid = pixels[..., 3] == 0
                    for band in bands:
                        valid &= band != -32768
                    # Fixed reflectance stretch and gamma avoid seams between tiles.
                    for channel, band in enumerate(bands):
                        pixels[..., channel][valid] = 255 * np.sqrt(np.clip(band[valid]/3500., 0, 1))
                    pixels[..., 3][valid] = 255
                if pixels[..., 3].all() or not remaining:
                    break
    except (ParseError, ProjError, OSError) as exc:
        raise ValueError(f"Cannot load Sentinel-2 imagery: {exc}") from exc
    if not pixels[..., 3].any():
        raise ValueError(f"No valid Sentinel-2 imagery for this area ({QUARTER}).")
    year, quarter = QUARTER.split("/")
    credit = f"Contains modified Copernicus Sentinel data {year} | Sentinel-2 {quarter}"
    return pixels, (x0, x1, y0, y1), credit


def remember(key, raster):
    images[key] = raster
    images.move_to_end(key)
    while len(images) > 8:
        images.popitem(last=False)

