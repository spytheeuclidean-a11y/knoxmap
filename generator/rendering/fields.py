"""Ground that is not just a colour: fields, pools in a marsh, rock fields.

Farmland was a plain light-grass plain from hedge to hedge. A farmed landscape
is plots: a few hundred metres of ploughed rows, some standing in corn, some
bare, the odd one left fallow, and a hedgerow along some of the boundaries.
Stock WorldEd already has the tiles - "Horizontal Dirt" and "Vertical Dirt"
are furrowed soil, and "Farm Corn 1/2" are standing stalks - and KnoxMap never
used them.

Fields are drawn on OSM `landuse=farmland` and on WorldCover cropland that OSM
left blank. Wetland gets pools and rock-ground classes get rocks, here too,
since all three repaint the ground before anything is planted on it.
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from .. import pz_colors as C
from .geometry import same_colour
from .noise import global_origin, hash01

# How big a plot is, metres, drawn per field (OSM) or per row and column of
# the grid (WorldCover). A field no longer than the top of this is one plot.
FIELD_CELL_M = (60.0, 150.0)
CORN_SHARE = 0.5               # of plots: standing corn on furrows
BARE_SHARE = 0.35              # ...bare furrows; the rest lie fallow
HEDGE_CHANCE = 0.4             # a plot whose boundary is a hedgerow
FALLOW_TUFTS = 0.2             # of a fallow plot's tiles, a tuft of grass
FIELD_SEED = 4421
STRIP_ROWS = 512


_hash01 = hash01


def _borders(field, pid):
    """Tiles of the field with a 4-neighbour outside it or in another plot."""
    h, w = field.shape
    edge = np.zeros((h, w), dtype=bool)
    pad_f = np.pad(field, 1, constant_values=False)
    pad_p = np.pad(pid, 1, constant_values=-1)
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        nf = pad_f[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
        np_ = pad_p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
        edge |= ~nf | (np_ != pid)
    return field & edge


def _paint_plots(land, veg, field, pid, furrow_h, tile_ids, salt: int):
    """Paint plots into the (rows, cols, 3) arrays `land` and `veg`, in place.

    `pid` numbers each tile's plot, `furrow_h` says per tile whether its plot's
    rows run across (else down). `tile_ids` are unique per tile on the map, for
    the per-tile tufts. Returns the plot ids painted.
    """
    if not field.any():
        return set()
    border = _borders(field, pid)
    inside = field & ~border
    kind = _hash01(pid, salt)
    corn = kind < CORN_SHARE
    fallow = kind >= CORN_SHARE + BARE_SHARE
    ploughed = inside & ~fallow
    empty = same_colour(veg, (0, 0, 0))
    land[ploughed & furrow_h] = C.DIRT_ROWS_H
    land[ploughed & ~furrow_h] = C.DIRT_ROWS_V
    second = _hash01(pid, salt + 1) < 0.5
    veg[ploughed & corn & ~second & empty] = C.CORN_1
    veg[ploughed & corn & second & empty] = C.CORN_2
    tufts = inside & fallow & empty & (_hash01(tile_ids, salt + 2) < FALLOW_TUFTS)
    veg[tufts] = C.SHORT_GRASS
    hedged = border & empty & (_hash01(pid, salt + 3) < HEDGE_CHANCE)
    veg[hedged] = C.BUSHES
    return set(np.unique(pid[field]).tolist())


def _polygon_field(landscape, veg, proj, ring, index: int, blocked=None) -> int:
    from shapely.geometry import Polygon

    from .noise import global_ids_of

    poly = Polygon(ring)
    if not poly.is_valid:
        poly = poly.buffer(0)
    if poly.is_empty or poly.area < 4:
        return 0
    w, h = landscape.size
    minx, miny, maxx, maxy = poly.bounds
    x0, y0 = max(0, int(math.floor(minx))), max(0, int(math.floor(miny)))
    x1, y1 = min(w, int(math.ceil(maxx)) + 1), min(h, int(math.ceil(maxy)) + 1)
    if x1 <= x0 or y1 <= y0:
        return 0
    mask = Image.new("L", (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(mask).polygon([(x - x0, y - y0) for x, y in ring], fill=255)
    box = (x0, y0, x1, y1)
    land = np.array(landscape.crop(box))
    vegp = np.array(veg.crop(box))
    field = (np.asarray(mask) > 0) & same_colour(land, C.LIGHT_GRASS)
    if blocked is not None:
        field &= ~blocked[y0:y1, x0:x1]
    if not field.any():
        return 0

    # The long side of the field sets which way the plots and the rows run.
    rect = list(poly.minimum_rotated_rectangle.exterior.coords)
    e1 = (rect[1][0] - rect[0][0], rect[1][1] - rect[0][1])
    e2 = (rect[2][0] - rect[1][0], rect[2][1] - rect[1][1])
    long_edge, short_edge = (e1, e2) if math.hypot(*e1) >= math.hypot(*e2) else (e2, e1)
    theta = math.atan2(long_edge[1], long_edge[0])
    across = abs(math.cos(theta)) >= abs(math.sin(theta))

    # Everything below is worked out in global tile coordinates, from the
    # polygon's own position, so a field is laid out the same whichever chunk
    # it is drawn in: the seed from its global centroid, the plot grid from
    # global coordinates, the plot ids from the grid cell (not from this
    # window's minimum or from the polygon's place in this chunk's list).
    gox, goy = global_origin()
    cx, cy = poly.centroid.x + gox, poly.centroid.y + goy
    seed = int((int(round(cx)) * 73856093) ^ (int(round(cy)) * 19349663) ^ FIELD_SEED) & 0xFFFFFFFF
    rng = np.random.default_rng(seed)
    biggest = FIELD_CELL_M[1] / proj.meters_per_tile
    ys, xs = np.mgrid[y0:y1, x0:x1]
    owner = (seed & 0x3FFFFF) << 40
    if math.hypot(*long_edge) <= biggest:
        pid = np.full(field.shape, owner, dtype=np.int64)
    else:
        cu = rng.uniform(*FIELD_CELL_M) / proj.meters_per_tile
        cv = rng.uniform(*FIELD_CELL_M) / proj.meters_per_tile
        gxs, gys = xs + gox, ys + goy
        u = gxs * math.cos(theta) + gys * math.sin(theta) + rng.uniform(0, cu)
        v = -gxs * math.sin(theta) + gys * math.cos(theta) + rng.uniform(0, cv)
        iu = np.floor(u / cu).astype(np.int64) + (1 << 19)
        iv = np.floor(v / cv).astype(np.int64) + (1 << 19)
        pid = owner | ((iu & 0xFFFFF) << 20) | (iv & 0xFFFFF)
    furrow_h = np.full(field.shape, across)
    tile_ids = global_ids_of(ys, xs)
    painted = _paint_plots(land, vegp, field, pid, furrow_h, tile_ids, FIELD_SEED)
    landscape.paste(Image.fromarray(land, "RGB"), (x0, y0))
    veg.paste(Image.fromarray(vegp, "RGB"), (x0, y0))
    return len(painted)


def _cuts(origin: int, length: int, cell, salt: int):
    """Boundaries of plots along one side of the map, laid out from global tile
    0: the plot index of each of `length` tiles starting at global tile
    `origin`, and every plot's size up to the last of them.

    Plot k's size is a hash of k, so the plots are the same whatever window
    they are read through."""
    end = origin + length
    most = end // 4 + 1                      # a plot is at least 4 tiles
    sizes = np.maximum(4, np.rint(cell[0] + hash01(np.arange(most), salt) * (cell[1] - cell[0]))).astype(np.int64)
    sizes = sizes[:int(np.searchsorted(np.cumsum(sizes), end)) + 1]
    index = np.repeat(np.arange(len(sizes)), sizes)[origin:end]
    return index, sizes


def _cropland(landscape, veg, proj, cropland) -> int:
    from .noise import global_tile_ids

    h, w = cropland.shape
    ox, oy = global_origin()
    cell = (FIELD_CELL_M[0] / proj.meters_per_tile, FIELD_CELL_M[1] / proj.meters_per_tile)
    col, col_w = _cuts(ox, w, cell, FIELD_SEED + 1)
    row, row_h = _cuts(oy, h, cell, FIELD_SEED + 2)
    painted = set()
    for top in range(0, h, STRIP_ROWS):
        bottom = min(h, top + STRIP_ROWS)
        a, b = max(0, top - 1), min(h, bottom + 1)
        field = cropland[a:b]
        if not field[top - a:top - a + (bottom - top)].any():
            continue
        r = row[a:b][:, None]
        c = col[None, :]
        pid = (r.astype(np.int64) << 20) + c
        furrow_h = col_w[c] >= row_h[r]
        tile_ids = global_tile_ids(a, b, w)
        land = np.array(landscape.crop((0, a, w, b)))
        vegp = np.array(veg.crop((0, a, w, b)))
        painted |= _paint_plots(land, vegp, field, pid, furrow_h, tile_ids, FIELD_SEED)
        keep = slice(top - a, top - a + (bottom - top))
        landscape.paste(Image.fromarray(land[keep], "RGB"), (0, top))
        veg.paste(Image.fromarray(vegp[keep], "RGB"), (0, top))
    return len(painted)


def paint_fields(landscape, veg, proj, polygons, cropland, blocked=None) -> int:
    """Plots on each OSM farmland polygon (pixel rings) and on the `cropland`
    mask (WorldCover, bool, or None). Only light-grass ground is ploughed, so
    a road or a track OSM drew across a field stays, and nothing `blocked`
    (bool: buildings and their yards) is. Returns plots painted."""
    plots = 0
    for index, ring in enumerate(polygons):
        if len(ring) >= 3:
            plots += _polygon_field(landscape, veg, proj, ring, index, blocked)
    if cropland is not None and blocked is not None:
        cropland = cropland & ~blocked
    if cropland is not None and cropland.any():
        plots += _cropland(landscape, veg, proj, cropland)
    return plots


# --- pools in wetland -------------------------------------------------------
#
# A marsh mapped as solid reeds is a hedge maze. Real ones are broken by open
# water: small pools among the reeds, banked by the thickest growth. They come
# from a small-scale noise field cut at the top tenth, which gives separate
# blobs a few to a dozen tiles across rather than one lake. Water cannot be
# walked through in Project Zomboid, so the share is kept low and the pools
# stay off roads, paths, buildings and the marsh's own edge.
POOL_SHARE = 0.10
POOL_CELL_M = 10.0
POOL_CLEAR_TILES = 2
POOL_SEED = 7001

# --- rock fields ----------------------------------------------------------
#
# Moss and lichen is tundra or bare upland: low ground cover broken by stone.
# Bare / sparse vegetation is scree, quarry spoil, desert. Both get clumps of
# low rocks you can walk over and the odd boulder that blocks the way, kept
# off roads and paths so it never closes a route; tundra also gets patches of
# moss (dark grass) and the odd low bush.
ROCK_SHARE = {100: 0.30, 60: 0.10}
BOULDER_SHARE = {100: 0.03, 60: 0.01}
MOSS_SHARE = 0.30
ROCK_CLUMP_M = 25.0
MOSS_CELL_M = 30.0
ROCK_CLEAR_TILES = 2
ROCK_SEED = 8123
TUNDRA_BUSH = 0.02


def _reach(mask, radius: int, outside: bool):
    """True wherever `mask` is true within `radius` tiles; past the map edge
    counts as `outside`."""
    from .vegetation import _box_any

    if not outside:
        return _box_any(mask, radius)
    padded = np.pad(mask, radius, constant_values=True)
    return _box_any(padded, radius)[radius:-radius, radius:-radius]


def _threshold(specs, seed: int, share: float, window) -> float:
    """The noise value above which `share` of the map lies. It is the noise's
    own quantile over the whole map (noise.noise_quantiles), the same for every
    chunk, not a quantile of this region's tiles. `window` is (width, height)."""
    from .noise import noise_quantiles

    return noise_quantiles(specs, seed, (1.0 - share,), window)[0]


def _strips(h: int):
    for top in range(0, h, STRIP_ROWS):
        yield top, min(h, top + STRIP_ROWS)


def _pool_keep_out_mask(landscape) -> np.ndarray:
    """True wherever roads, sidewalks, paving, water, or rail tiles already lie."""
    from ..rail_tiles import RAIL_RULES

    w, h = landscape.size
    codes = np.array([
        (r << 16) | (g << 8) | b
        for r, g, b in (
            C.DARKEST_ASPHALT, C.MEDIUM_ASPHALT, C.DARK_ASPHALT,
            C.LIGHT_ASPHALT, C.DARK_POTHOLE, C.LIGHT_POTHOLE,
            C.PALE_CONCRETE, C.PAVING, C.DIRT, C.SAND, C.CLAY,
            C.DIRT_GRASS, C.GRAVEL_DIRT, C.DIRT_ROWS_H, C.DIRT_ROWS_V,
            C.WATER,
            *(colour for _, colour, _ in RAIL_RULES),
        )
    ], dtype=np.uint32)
    keep = np.zeros((h, w), dtype=bool)
    for top, bottom in _strips(h):
        arr = np.asarray(landscape.crop((0, top, w, bottom)), dtype=np.uint32)
        keys = (arr[:, :, 0] << 16) | (arr[:, :, 1] << 8) | arr[:, :, 2]
        keep[top:bottom] = np.isin(keys, codes) | (arr[:, :, 0] == 206)
    return keep


def paint_pools(landscape, veg, proj, wet, blocked) -> int:
    """Open-water pools in the `wet` tiles, none on or near `blocked` ones
    (buildings, roads, rails) or the edge of the wet. Returns the pool tiles."""
    from .noise import lattices, smooth_noise

    if wet is None or not wet.any():
        return 0
    h, w = wet.shape
    keep_out = blocked | _pool_keep_out_mask(landscape)
    allowed = wet & ~_reach(~wet | keep_out, POOL_CLEAR_TILES, outside=True)
    if not allowed.any():
        return 0
    cell = max(3, int(round(POOL_CELL_M / proj.meters_per_tile)))
    specs = [(cell, 1.0)]
    lats = lattices(h, w, specs, POOL_SEED)
    edge = _threshold(specs, POOL_SEED, POOL_SHARE, (w, h))
    pool = np.zeros((h, w), dtype=bool)
    xs = np.arange(w, dtype=np.float32)
    for top, bottom in _strips(h):
        if not allowed[top:bottom].any():
            continue
        n = smooth_noise(np.arange(top, bottom, dtype=np.float32), xs, lats)
        pool[top:bottom] = allowed[top:bottom] & (n > edge)
    if not pool.any():
        return 0
    bank = wet & ~pool & ~keep_out & _reach(pool, 1, outside=False)
    for top, bottom in _strips(h):
        p, b = pool[top:bottom], bank[top:bottom]
        if not (p.any() or b.any()):
            continue
        land = np.array(landscape.crop((0, top, w, bottom)))
        vegp = np.array(veg.crop((0, top, w, bottom)))
        land[p] = C.WATER
        vegp[p] = C.VEG_NOTHING
        land[b] = C.DARK_GRASS
        vegp[b] = C.DENSE_BUSHES_GRASS
        landscape.paste(Image.fromarray(land, "RGB"), (0, top))
        veg.paste(Image.fromarray(vegp, "RGB"), (0, top))
    return int(pool.sum())


def paint_rocks(landscape, veg, proj, grid, owned) -> int:
    """Rock fields on WorldCover moss and lichen (100) and bare ground (60)
    that OSM left blank. Returns the rock and boulder tiles."""
    from .noise import global_tile_ids, lattices, smooth_noise

    if grid is None or owned is None:
        return 0
    h, w = owned.shape
    open_ = ~_reach(~owned, ROCK_CLEAR_TILES, outside=False)
    clump = max(3, int(round(ROCK_CLUMP_M / proj.meters_per_tile)))
    moss_cell = max(3, int(round(MOSS_CELL_M / proj.meters_per_tile)))
    xs = np.arange(w, dtype=np.float32)
    tile_ids = None
    placed = 0
    for code, share in ROCK_SHARE.items():
        region = owned & (grid == code)
        if not region.any():
            continue
        specs = [(clump, 0.8), (max(2, clump // 3), 0.2)]
        lats = lattices(h, w, specs, ROCK_SEED + code)
        edge = _threshold(specs, ROCK_SEED + code, min(1.0, 2 * share), (w, h))
        moss_specs = [(moss_cell, 1.0)]
        moss_lats = lattices(h, w, moss_specs, ROCK_SEED + 1000 + code)
        moss_edge = (_threshold(moss_specs, ROCK_SEED + 1000 + code, MOSS_SHARE, (w, h))
                     if code == 100 else None)
        boulder_p = BOULDER_SHARE[code] / max(1e-6, 2 * share)
        for top, bottom in _strips(h):
            r = region[top:bottom]
            if not r.any():
                continue
            ys = np.arange(top, bottom, dtype=np.float32)
            tile_ids = global_tile_ids(top, bottom, w)
            land = np.array(landscape.crop((0, top, w, bottom)))
            vegp = np.array(veg.crop((0, top, w, bottom)))
            land[r] = C.DIRT
            if moss_edge is not None:
                land[r & (smooth_noise(ys, xs, moss_lats) > moss_edge)] = C.DARK_GRASS
            inside = r & (smooth_noise(ys, xs, lats) > edge)
            roll = _hash01(tile_ids, ROCK_SEED + code)
            rocks = inside & (roll < 0.5)
            boulders = rocks & open_[top:bottom] & (_hash01(tile_ids, ROCK_SEED + code + 1) < boulder_p)
            vegp[rocks] = C.ROCKS
            vegp[boulders] = C.BOULDERS
            if code == 100:
                bush = r & ~rocks & (_hash01(tile_ids, ROCK_SEED + 2) < TUNDRA_BUSH)
                vegp[bush] = C.BUSHES
            placed += int(rocks.sum())
            landscape.paste(Image.fromarray(land, "RGB"), (0, top))
            veg.paste(Image.fromarray(vegp, "RGB"), (0, top))
    return placed
