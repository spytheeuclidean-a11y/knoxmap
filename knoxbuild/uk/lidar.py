"""How high things stand, from the Environment Agency's LiDAR (England only).

The EA serves its 1 m composite surface (DSM, last return) and ground (DTM) models as
web coverages, so only the map's own ground is asked for: a few megabytes per square
kilometre and model, kept in KnoxMap's cache. Nothing needs it: with no network,
outside England or on ground never surveyed, `heights` is None (or holds no numbers
there) and the layout goes by the mapped outlines alone.

Data: Environment Agency, Open Government Licence v3.0.
"""
from __future__ import annotations

import math
import urllib.error
from pathlib import Path

import numpy as np
from pyproj import Transformer

WCS = "https://environment.data.gov.uk/spatialdata/{name}/wcs"
MODELS = {
    "dsm": ("lidar-composite-digital-surface-model-last-return-dsm-1m",
            "9ba4d5ac-d596-445a-9056-dae3ddec0178__Lidar_Composite_Elevation_LZ_DSM_1m"),
    "dtm": ("lidar-composite-digital-terrain-model-dtm-1m",
            "13787b9a-26a4-4775-8523-806d13af58fc__Lidar_Composite_Elevation_DTM_1m"),
}
TILE_M = 1000            # one request and one cached file each
MAX_TILES = 64           # square kilometres; a bigger map goes without rather than ask for gigabytes
MARGIN_M = 5
# England, in British National Grid metres: nothing is asked for outside it.
ENGLAND = (80_000, 5_000, 656_000, 658_000)
TO_BNG = Transformer.from_crs(4326, 27700, always_xy=True).transform
BUILT_M = 2.5            # this much above the ground is a building (or a tree)
# Storeys from the ridge's height, calibrated on houses of known kind: bungalows'
# ridges have a median of 4.8 m, two-storey houses' 7.4 m.
STOREY_RIDGE_M = ((5.8, 1), (10.3, 2), (13.0, 3))
MIN_CELLS = 12           # a footprint smaller than this says nothing about its height


def cache_dir() -> Path:
    from knoxdata import cache
    return cache.dataset_dir("ea_lidar")


def _fetch(model: str, e: int, n: int, path: Path) -> bool:
    """One tile into the cache. False: there is none, or the service cannot be reached."""
    from knoxdata import cache
    name, coverage = MODELS[model]
    url = (f"{WCS.format(name=name)}?service=WCS&version=2.0.1&request=GetCoverage"
           f"&coverageId={coverage}&format=image/tiff"
           f"&subset=E({e},{e + TILE_M})&subset=N({n},{n + TILE_M})")
    try:
        cache.download(url, path, attempts=2, timeout=120)
        return True
    except urllib.error.HTTPError as exc:
        if 400 <= exc.code < 500 and exc.code != 429:
            path.with_suffix(".none").touch()     # no survey here: not asked again
        return False
    except OSError:                               # no network
        return False


def _read(path: Path) -> np.ndarray:
    from PIL import Image
    with Image.open(path) as im:
        a = np.array(im, dtype="float32")
    if a.shape != (TILE_M, TILE_M):
        raise ValueError(f"{path.name} is {a.shape}")
    a[(a < -1000) | (a > 3000)] = np.nan          # no survey here
    return a


def _mosaic(model: str, box, stop) -> np.ndarray | None:
    e0, n0, e1, n1 = box
    out = np.full((n1 - n0, e1 - e0), np.nan, dtype="float32")
    got = False
    for e in range(e0 // TILE_M * TILE_M, e1, TILE_M):
        for n in range(n0 // TILE_M * TILE_M, n1, TILE_M):
            stop()
            path = cache_dir() / f"{model}_{e}_{n}.tif"
            if path.with_suffix(".none").exists():
                continue
            if not path.exists() and not _fetch(model, e, n, path):
                if not got and not path.with_suffix(".none").exists():
                    return None                   # not reachable: no use asking for the rest
                continue
            try:
                a = _read(path)
            except (OSError, ValueError):         # cut short, or an error page: asked again next time
                path.unlink(missing_ok=True)
                continue
            got = True
            x0, x1, y0, y1 = max(e0, e), min(e1, e + TILE_M), max(n0, n), min(n1, n + TILE_M)
            out[n1 - y1:n1 - y0, x0 - e0:x1 - e0] = a[n + TILE_M - y1:n + TILE_M - y0, x0 - e:x1 - e]
    return out if got else None


class Heights:
    """Height above the ground, a metre a cell, row 0 at the north (NaN: not surveyed)."""

    def __init__(self, box, above: np.ndarray):
        self.box = box
        self.above = above
        self.built = np.nan_to_num(above, nan=0.0) > BUILT_M

    def at(self, x, y) -> np.ndarray:
        """The height at points in British National Grid metres (0 off the survey)."""
        e0, _n0, _e1, n1 = self.box
        c = np.clip(np.floor(np.asarray(x) - e0).astype(int), 0, self.above.shape[1] - 1)
        r = np.clip(np.floor(n1 - np.asarray(y)).astype(int), 0, self.above.shape[0] - 1)
        return np.nan_to_num(self.above[r, c], nan=0.0)

    def window(self, bounds, res: float) -> np.ndarray:
        """Where it is built up, over these bounds at `res` metres."""
        e0, _n0, _e1, n1 = self.box
        minx, miny, maxx, maxy = bounds
        xs = np.arange(minx, maxx, res) + res / 2
        ys = np.arange(maxy, miny, -res) - res / 2
        c = np.clip((xs - e0).astype(int), 0, self.built.shape[1] - 1)
        r = np.clip((n1 - ys).astype(int), 0, self.built.shape[0] - 1)
        return self.built[np.ix_(r, c)]

    def storeys(self, outline) -> int | None:
        """Storeys from the ridge over an outline in British National Grid metres, or None."""
        import shapely
        e0, _n0, _e1, n1 = self.box
        inner = outline.buffer(-1.0)              # the walls and eaves drop out
        if inner.is_empty:
            return None
        minx, miny, maxx, maxy = inner.bounds
        xs, ys = np.meshgrid(np.arange(math.floor(minx), maxx) + 0.5, np.arange(math.floor(miny), maxy) + 0.5)
        inside = shapely.contains_xy(inner, xs, ys)
        r, c = np.floor(n1 - ys[inside]).astype(int), np.floor(xs[inside] - e0).astype(int)
        on = (r >= 0) & (r < self.above.shape[0]) & (c >= 0) & (c < self.above.shape[1])
        z = self.above[r[on], c[on]]
        z = z[~np.isnan(z)]
        if len(z) < MIN_CELLS:
            return None
        ridge = float(np.percentile(z, 95))
        if ridge < BUILT_M:
            return None                           # nothing stands there: demolished, or not built yet
        return next((n for top, n in STOREY_RIDGE_M if ridge < top), None)


def heights(proj, should_stop=None) -> Heights | None:
    """The map's heights, or None when the LiDAR has nothing to say about it."""
    import knoxstop

    def stop():
        knoxstop.check(should_stop, "the LiDAR heights")
    corners = [proj.to_latlon(x, y) for x in (0, proj.width) for y in (0, proj.height)]
    es, ns = zip(*(TO_BNG(lon, lat) for lat, lon in corners))
    if not all(map(math.isfinite, es + ns)):
        return None
    box = (math.floor(min(es)) - MARGIN_M, math.floor(min(ns)) - MARGIN_M,
           math.ceil(max(es)) + MARGIN_M, math.ceil(max(ns)) + MARGIN_M)
    tiles = ((box[2] - 1) // TILE_M - box[0] // TILE_M + 1) * ((box[3] - 1) // TILE_M - box[1] // TILE_M + 1)
    if tiles > MAX_TILES or not (ENGLAND[0] <= box[0] and box[2] <= ENGLAND[2]
                                 and ENGLAND[1] <= box[1] and box[3] <= ENGLAND[3]):
        return None
    try:
        dtm = _mosaic("dtm", box, stop)
        dsm = _mosaic("dsm", box, stop) if dtm is not None else None
    except knoxstop.Stopped:
        raise
    except Exception as exc:      # noqa: BLE001 - an extra; the map is made without it
        print(f"British layout        : no LiDAR ({type(exc).__name__})")
        return None
    if dsm is None or not np.isfinite(dsm - dtm).any():
        return None
    return Heights(box, dsm - dtm)
