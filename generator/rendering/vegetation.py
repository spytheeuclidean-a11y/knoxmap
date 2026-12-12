"""The vegetation pass: woodland, hedges and orchards, gardens, wild growth, and clearing
trees off buildings and roads."""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter

from .. import pz_colors as C
from ..osm import OSMFeature, classify
from .geometry import _feature_coords_px, _is_polygon
from .projection import Projector
from .roads import RU_COUNTRIES
from . import woodland
from .noise import (aligned_start, block_ids, global_ids_of, global_origin,
                    global_window_ids, hash01, lattices, noise_quantiles, smooth_noise)

import knoxstop


def _paint_vegetation(veg: Image.Image, landscape: Image.Image,
                      feats: list[OSMFeature], proj: Projector,
                      density: float = 1.0, should_stop=None,
                      extra_forest=None, stand_m: float = 60.0,
                      edge_m: float = 30.0, params=None) -> None:
    _paint_vegetation_extras(veg, landscape, feats, proj)
    _paint_woodland(veg, landscape,
                    [f for f in feats if classify(f.tags, _is_polygon(f)) in
                     {"forest", "scrub", "tree_single"}], proj, density, should_stop,
                    extra_forest=extra_forest, stand_m=stand_m, edge_m=edge_m,
                    params=params)


def _paint_woodland(veg: Image.Image, landscape: Image.Image,
                    feats: list[OSMFeature], proj: Projector,
                    density: float = 1.0, should_stop=None,
                    extra_forest=None, stand_m: float = 60.0,
                    edge_m: float = 30.0, params=None) -> None:
    """Paint trees on the vegetation bitmap.

    Forest polygons get full density (TREES), scrub becomes bushes+trees,
    single-tree nodes become small dots. Forest edges get downgraded to a
    mix with dark grass so the transition isn't a hard rectangle.

    `density` below 1 thins the woodland by stepping every tile down one
    grade - full trees become a mix with dark grass, a mix becomes sparse,
    sparse becomes nothing - and above 1 it does the reverse. Which matters
    because trees are cover: a map buried in forest plays completely
    differently from the same map with hedgerows.

    Then the forests - the polygons and WorldCover's tree cover, not single
    trees or scrub - are shaped into stands, thin patches and clearings that
    thin out towards their edge (generator/rendering/forest_shape.py).
    """
    knoxstop.check(should_stop, 'the woodland')
    mask = Image.new("L", veg.size, 0)
    mask_draw = ImageDraw.Draw(mask)
    forest_only = Image.new("L", veg.size, 0)
    forest_draw = ImageDraw.Draw(forest_only)
    scrub_mask = Image.new("L", veg.size, 0)
    scrub_draw = ImageDraw.Draw(scrub_mask)

    for feat in feats:
        cat = classify(feat.tags, _is_polygon(feat))
        rings = _feature_coords_px(feat, proj)
        if cat == "forest":
            if _is_polygon(feat):
                for ring in rings:
                    if len(ring) >= 3:
                        mask_draw.polygon(ring, fill=255)
                        forest_draw.polygon(ring, fill=255)
        elif cat == "scrub":
            if _is_polygon(feat):
                for ring in rings:
                    if len(ring) >= 3:
                        scrub_draw.polygon(ring, fill=255)
        elif cat == "tree_single":
            if rings and rings[0]:
                x, y = rings[0][0]
                r = max(1, int(2 / proj.meters_per_tile))
                mask_draw.ellipse((x - r, y - r, x + r, y + r), fill=255)

    if extra_forest is not None and extra_forest.any():
        # WorldCover tree cover OSM left blank: a wood like any mapped one.
        import numpy as np
        mask = Image.fromarray(np.maximum(np.asarray(mask),
                                          extra_forest.astype(np.uint8) * 255), "L")
        forest_only = Image.fromarray(np.maximum(np.asarray(forest_only),
                                                 extra_forest.astype(np.uint8) * 255), "L")

    # Build a "border band" of the forest mask so we can paint edges lighter.
    eroded = mask.filter(ImageFilter.MinFilter(5))
    veg_px = veg.load()
    mask_px = mask.load()
    eroded_px = eroded.load()
    scrub_px = scrub_mask.load()
    land_px = landscape.load()

    # Thickest to thinnest. `density` shifts every tile along this ladder.
    GRADES = [C.VEG_NOTHING, C.SPARSE_TREES, C.TREES_DARK_GRASS, C.TREES]

    def graded(colour) -> tuple[int, int, int]:
        if density == 1.0:
            return colour
        i = GRADES.index(colour)
        shift = round((density - 1.0) * 2)
        return GRADES[min(max(i + shift, 0), len(GRADES) - 1)]

    w, h = veg.size
    if not (w*h >= woodland.MIN_PIXELS and woodland.paint(
            veg, landscape, mask, eroded, scrub_mask, graded(C.TREES_DARK_GRASS),
            graded(C.TREES), should_stop)):
        _paint_woodland_tiles(veg_px, mask_px, eroded_px, scrub_px, land_px, w, h,
                              graded, should_stop)
    # Stands, thin patches and clearings, thinning to the edge.
    import numpy as np
    from .forest_shape import shape_forest
    forest = np.asarray(forest_only) > 0
    if forest.any():
        shape_forest(veg, landscape, forest, density, stand_m, edge_m,
                     proj.meters_per_tile, params, young_trees=tree_rules_ready())


def _paint_woodland_tiles(veg_px, mask_px, eroded_px, scrub_px, land_px, w, h,
                          graded, should_stop) -> None:
    """The woodland a tile at a time, where the native worker cannot."""
    for y in range(h):
        if y % 256 == 0:
            knoxstop.check(should_stop, 'the woodland')
        for x in range(w):
            if scrub_px[x, y]:
                veg_px[x, y] = C.BUSHES_TREES_DARK_GRASS
            if mask_px[x, y]:
                # Only paint trees on grass / dirt. Skip water, roads, buildings.
                lp = land_px[x, y]
                if lp == C.WATER:
                    continue
                shade = graded(C.TREES if eroded_px[x, y]
                               else C.TREES_DARK_GRASS)
                if shade == C.VEG_NOTHING:
                    continue
                veg_px[x, y] = shade
                # Trees on a grass tile → switch the landscape to DARK_GRASS
                # so the PZ renderer is happy (trees sit on dark grass best).
                if lp in (C.MEDIUM_GRASS, C.LIGHT_GRASS):
                    land_px[x, y] = C.DARK_GRASS


GRASS_COLOURS = (C.DARK_GRASS, C.MEDIUM_GRASS, C.LIGHT_GRASS)


def _paint_vegetation_extras(veg: Image.Image, landscape: Image.Image,
                             feats: list[OSMFeature], proj: Projector) -> None:
    """Hedges, orchards, cemeteries and wetland, which are not woodland.

    Hedges are rows of bushes a metre or two wide along their line. Orchard
    trees go in on a regular grid - what makes an orchard recognisable from
    the air is that its trees stand in rows. Cemeteries get scattered flowers
    and the odd tree, wetland patches of dense bush.
    """
    gx0, gy0 = global_origin()
    draw = ImageDraw.Draw(veg)
    vp = veg.load()
    lp = landscape.load()
    w, h = veg.size

    def polygon_mask(feat):
        mask = Image.new("1", veg.size, 0)
        md = ImageDraw.Draw(mask)
        for ring in _feature_coords_px(feat, proj):
            if len(ring) >= 3:
                md.polygon(ring, fill=1)
        return mask

    for feat in feats:
        cat = classify(feat.tags, _is_polygon(feat))
        if feat.tags.get("barrier") == "hedge":
            width = max(1, int(round(1.5 / proj.meters_per_tile)))
            for ring in _feature_coords_px(feat, proj):
                if len(ring) >= 2:
                    draw.line(ring, fill=C.BUSHES, width=width)
        elif cat in {"orchard", "cemetery", "wetland"} and _is_polygon(feat):
            mask = polygon_mask(feat)
            bbox = mask.getbbox()
            if not bbox:
                continue
            mp = mask.load()
            x0, y0, x1, y1 = bbox
            spacing = max(2, int(round(4 / proj.meters_per_tile)))
            # One roll a tile, a hash of the tile's global position, so a
            # polygon is planted the same whichever chunk it is drawn in.
            rolls = hash01(global_window_ids(y0, y1, x0, x1), 0x5EED)
            for y in range(y0, y1):
                for x in range(x0, x1):
                    # Keep roads, sidewalks, paving, paths, rail, and water intact.
                    if not mp[x, y] or lp[x, y] not in GRASS_COLOURS:
                        continue
                    if cat == "orchard":
                        if (x + gx0) % spacing == 0 and (y + gy0) % spacing == 0:
                            vp[x, y] = C.TREES
                            lp[x, y] = C.DARK_GRASS
                    elif cat == "cemetery":
                        # Sparse shade trees only; headstones, paths and plazas
                        # go in later via knoxbuild/props.py (which clears veg
                        # wherever a plot or walkway lands).
                        if rolls[y - y0, x - x0] < 0.008:
                            vp[x, y] = C.TREES
                            lp[x, y] = C.DARK_GRASS
                    else:
                        if rolls[y - y0, x - x0] < 0.35:
                            vp[x, y] = C.DENSE_BUSHES_GRASS
                            lp[x, y] = C.DARK_GRASS


# Garden planting. Trees came only from mapped woods, orchards and single-tree
# nodes, and suburbs rarely map their garden trees, so a real leafy suburb
# came out as houses standing on bare lawn. Yards - grass within reach of a
# house, clear of roads and paths - get a tree about every GARDEN_TREE_EVERY
# tiles each way, and a few shrubs against the house walls.
GARDEN_REACH_TILES = 18        # how far from a house its yard reaches
GARDEN_TREE_EVERY = 9
GARDEN_TREE_CHANCE = 0.6
GARDEN_CLEAR_OF_HOUSE = 3      # a tree trunk this far off the wall at least
GARDEN_CLEAR_OF_PAVING = 2     # and off the kerb, drive or path
SHRUB_CHANCE = 0.12            # per tile of lawn along a house wall
# Russian courtyards: a tree about every 5 tiles at most, and lilac and
# caragana hedges along the facades, over twice the default.
RU_GARDEN_TREE_EVERY = 5
RU_GARDEN_TREE_CHANCE = 0.85
RU_SHRUB_CHANCE = 0.3
# Tufts over open grass. A lawn of one flat grass tile looked like felt beside
# the vanilla map, whose grass is broken up by clumps everywhere.
SHORT_GRASS_SHARE = 0.2
# Long grass is off: its rule mixes in flowerbed tiles, which came out as pink
# and blue squares all over every lawn.
LONG_GRASS_SHARE = 0.0


# Rows of the map worked on at a time in _box_any. A whole town's summed-area
# table is four bytes a tile twice over - a 6000 x 5400 map needed a third of a
# gigabyte for one call, which is what ran a 32-bit Python out of memory. In
# strips it is a few megabytes, for the same answer.
BOX_STRIP_ROWS = 512


def _box_any(mask, radius: int):
    """True wherever `mask` is true within `radius` tiles (a square reach)."""
    import numpy as np

    h, w = mask.shape
    out = np.zeros((h, w), dtype=bool)
    k = 2 * radius + 1
    for top in range(0, h, BOX_STRIP_ROWS):
        bottom = min(h, top + BOX_STRIP_ROWS)
        # The strip, plus the rows on either side that can reach into it. Past
        # the top and bottom of the map there is nothing, which is what the
        # padding stands for, exactly as it did for the whole map at once.
        y0, y1 = max(0, top - radius), min(h, bottom + radius)
        block = np.pad(mask[y0:y1].astype(np.int32), radius + 1)
        ii = block.cumsum(0)
        ii = ii.cumsum(1)
        rows = y1 - y0
        total = (ii[k:k + rows, k:k + w] - ii[0:rows, k:k + w]
                 - ii[k:k + rows, 0:w] + ii[0:rows, 0:w])
        out[top:bottom] = total[top - y0:bottom - y0] > 0
    return out


def _paint_gardens(veg: Image.Image, landscape: Image.Image,
                   building_feats: list[OSMFeature], proj: Projector,
                   density: float = 1.0, country: str | None = None) -> int:
    """Trees in yards and shrubs along house walls. Returns trees planted.

    In Russia, Belarus and Kazakhstan the yards and the courtyards between
    blocks are planted far thicker (RU_GARDEN_*): poplar, birch and lilac fill
    the space a micro-district leaves between its slabs."""
    import numpy as np
    russian = country in RU_COUNTRIES

    if not building_feats or density <= 0:
        return 0
    w, h = veg.size
    houses = Image.new("1", (w, h), 0)
    hd = ImageDraw.Draw(houses)
    for feat in building_feats:
        for ring in _feature_coords_px(feat, proj):
            if len(ring) >= 3:
                hd.polygon(ring, fill=1)

    pad = GARDEN_REACH_TILES
    yard = np.zeros((h, w), dtype=bool)
    beside = np.zeros((h, w), dtype=bool)
    open_grass = np.zeros((h, w), dtype=bool)

    # Process in strips with a reach halo to avoid keeping gigabytes of
    # intermediate RGB arrays in memory simultaneously.
    for top in range(0, h, BOX_STRIP_ROWS):
        bottom = min(h, top + BOX_STRIP_ROWS)
        y0 = max(0, top - pad)
        y1 = min(h, bottom + pad)

        ground_s = np.asarray(landscape.crop((0, y0, w, y1)))
        grass_s = np.zeros(ground_s.shape[:2], dtype=bool)
        for colour in GRASS_COLOURS:
            grass_s |= np.all(ground_s == colour, axis=2)

        veg_s = np.asarray(veg.crop((0, y0, w, y1)))
        empty_s = np.all(veg_s == 0, axis=2)
        house_s = np.asarray(houses.crop((0, y0, w, y1)), dtype=bool)

        lawn_s = grass_s & empty_s & ~house_s
        paved_near_s = _box_any(~grass_s & ~house_s, GARDEN_CLEAR_OF_PAVING)

        reach_house_s = _box_any(house_s, GARDEN_REACH_TILES)
        clear_house_s = _box_any(house_s, GARDEN_CLEAR_OF_HOUSE)
        wall_s = _box_any(house_s, 1)

        y_s = lawn_s & reach_house_s & ~clear_house_s & ~paved_near_s
        b_s = lawn_s & wall_s & ~house_s & ~paved_near_s
        og_s = lawn_s & ~b_s & ~house_s

        offset = top - y0
        valid_len = bottom - top
        yard[top:bottom] = y_s[offset : offset + valid_len]
        beside[top:bottom] = b_s[offset : offset + valid_len]
        open_grass[top:bottom] = og_s[offset : offset + valid_len]

    del houses

    # Every roll is a hash of the block's or tile's global position, so a yard
    # comes out the same whichever chunk it is drawn in.
    step = RU_GARDEN_TREE_EVERY if russian else GARDEN_TREE_EVERY
    chance = min(1.0, (RU_GARDEN_TREE_CHANCE if russian else GARDEN_TREE_CHANCE) * density)
    px = veg.load()
    planted = 0
    ox, oy = global_origin()
    r0, c0 = aligned_start(0, oy, step), aligned_start(0, ox, step)
    rows, cols = (h - r0 + step - 1) // step, (w - c0 + step - 1) // step
    if rows > 0 and cols > 0:
        ids = block_ids((oy + r0) // step, rows, (ox + c0) // step, cols)
        won = hash01(ids, 1234) < chance
        pick = hash01(ids, 1235)
        for row, col in zip(*np.nonzero(won)):
            y0, x0 = r0 + int(row) * step, c0 + int(col) * step
            ys, xs = np.nonzero(yard[y0:y0 + step, x0:x0 + step])
            if len(xs) == 0:
                continue
            i = int(pick[row, col] * len(xs))
            px[int(x0 + xs[i]), int(y0 + ys[i])] = C.TREES
            planted += 1

    # Shrubs: lawn right against a wall, not in front of the paving.
    # The dice are rolled for the tiles in question, not for every tile on the
    # map: one roll each way over a town is a quarter of a gigabyte of floats.
    ys, xs = np.nonzero(beside)
    keep = hash01(global_ids_of(ys, xs), 1236) < (RU_SHRUB_CHANCE if russian else SHRUB_CHANCE) * density
    for x, y in zip(xs[keep].tolist(), ys[keep].tolist()):
        px[x, y] = C.BUSHES

    ys, xs = np.nonzero(open_grass)
    roll = hash01(global_ids_of(ys, xs), 1237)
    for colour, share, lo in ((C.SHORT_GRASS, SHORT_GRASS_SHARE, 0.0),
                              (C.GRASS_ON_DARK, LONG_GRASS_SHARE, SHORT_GRASS_SHARE)):
        pick = (roll >= lo) & (roll < lo + share)
        for x, y in zip(xs[pick].tolist(), ys[pick].tolist()):
            if px[x, y] == C.VEG_NOTHING:
                px[x, y] = colour
    return planted


# Growth on land nobody mapped.
#
# Trees came only from mapped woods, orchards, single-tree nodes and the
# gardens of houses, so any ground OpenStreetMap says nothing about came out
# as an unbroken lawn - "more often than not it's the program getting
# confused and not just a field of nothing". Real open country has scrub and
# stands of trees in it wherever nobody is farming or mowing.
#
# It is kept off light grass, which is what farmland and churchyards are
# painted, so a wheat field stays a wheat field. And it clumps: one roll per
# tile puts a tree every so often everywhere, which is an orchard, while a
# slow noise field over the map gives thickets here and open ground there.
WILD_TREE_EVERY_M = 11.0
WILD_CLUMP_M = 70.0            # how far a thicket or a clearing runs
WILD_TREE_CHANCE = 0.75        # at the thickest, per patch of that size
WILD_BUSH_SHARE = 0.45         # of what grows, this much is scrub
WILD_SAPLING_SHARE = 0.2       # and this much a young tree rather than a grown one
WILD_CLEAR_OF_PAVING = 2       # tiles off a kerb, a drive or a path
WILD_GROUND = (C.DARK_GRASS, C.MEDIUM_GRASS)


def _get_wild_strip_free(landscape: Image.Image, veg: Image.Image,
                         top: int, bottom: int, w: int, h: int,
                         pad: int = WILD_CLEAR_OF_PAVING, exclude=None):
    """Free open grass tiles on a horizontal strip, with reach boundary padding."""
    import numpy as np

    y0 = max(0, top - pad)
    y1 = min(h, bottom + pad)
    ground_s = np.asarray(landscape.crop((0, y0, w, y1)))
    open_s = np.zeros(ground_s.shape[:2], dtype=bool)
    for col in WILD_GROUND:
        open_s |= np.all(ground_s == col, axis=2)
    veg_s = np.asarray(veg.crop((0, y0, w, y1)))
    free_s = open_s & np.all(veg_s == 0, axis=2)
    if pad > 0:
        free_s &= ~_box_any(~open_s, pad)
    # WorldCover's class for this ground wins over the guess, so the strip is
    # the same whole-map `exclude` sliced to the rows it covers.
    if exclude is not None:
        free_s &= ~exclude[y0:y1]
    offset = top - y0
    return free_s[offset : offset + (bottom - top)]


def _paint_wild_growth(veg: Image.Image, landscape: Image.Image,
                       proj: Projector, density: float = 1.0, exclude=None) -> int:
    """Scatter trees and scrub over open grass. Returns what was planted.

    `exclude` (bool array) is ground WorldCover has a class for, which grows
    what its class says (landcover_veg.py) instead of a guess."""
    import numpy as np

    if density <= 0:
        return 0
    w, h = veg.size
    step = max(2, int(round(WILD_TREE_EVERY_M / proj.meters_per_tile)))
    clump = max(step * 2, int(round(WILD_CLUMP_M / proj.meters_per_tile)))
    px = veg.load()
    young = C.TREE_SMALL if tree_rules_ready() else C.TREES
    planted = 0

    # Blocks, clumps and strips all sit on the global grid, and each roll is a
    # hash of its global position: a chunk draws exactly what the whole map
    # would, whatever its size or where it starts.
    ox, oy = global_origin()
    strip_step_rows = max(step, (BOX_STRIP_ROWS // step) * step)
    first = aligned_start(0, oy, strip_step_rows)
    cuts = ([0] if first > 0 else []) + list(range(first, h, strip_step_rows)) + [h]
    c0 = aligned_start(0, ox, step)
    xs_all = np.arange(c0, w, step)

    for top, bottom in zip(cuts, cuts[1:]):
        if bottom <= top:
            continue
        free_strip = _get_wild_strip_free(landscape, veg, top, bottom, w, h,
                                          WILD_CLEAR_OF_PAVING, exclude)
        ys_all = np.arange(aligned_start(top, oy, step), bottom, step)
        if len(ys_all) == 0 or len(xs_all) == 0:
            continue
        gy, gx = ys_all + oy, xs_all + ox
        bid = block_ids(int(gy[0]) // step, len(ys_all), int(gx[0]) // step, len(xs_all))
        cell = (gy // clump)[:, None].astype(np.int64) << 32 | (gx // clump)[None, :].astype(np.int64)
        thickness = hash01(cell, 9871) ** 1.6
        won = hash01(bid, 9872) < np.minimum(1.0, WILD_TREE_CHANCE * thickness * density)
        pick = hash01(bid, 9873)
        kind = hash01(bid, 9874)
        for row, col in zip(*np.nonzero(won)):
            y_cur, x0 = int(ys_all[row]), int(xs_all[col])
            local_y = y_cur - top
            ys, xs = np.nonzero(free_strip[local_y : local_y + step, x0 : x0 + step])
            if len(xs) == 0:
                continue
            i = int(pick[row, col] * len(xs))
            roll = kind[row, col]
            px[int(x0 + xs[i]), int(y_cur + ys[i])] = (
                C.BUSHES if roll < WILD_BUSH_SHARE
                else young if roll < WILD_BUSH_SHARE + WILD_SAPLING_SHARE
                else C.TREES)
            planted += 1
    return planted


# Woods in the open. The scatter above is one tree to a patch, which across a
# field is a few lone trees and an empty horizon. A wood is a place: a few
# hundred metres of trees close together with a ragged edge, and a clearing
# between it and the next. They grow where smooth noise is highest, so they
# are blobs, not a grid of squares, and the share of open ground they take is
# a number to turn.
GROVE_SHARE = 0.14             # of open ground, at density 1
GROVE_CELL_M = 260.0           # how far apart woods are, give or take
GROVE_RAGGED_M = 70.0          # how ragged their edges are
GROVE_SOLID = 0.07             # noise above the edge where trees stand close
GROVE_LOOSE = 0.025            # ...and where they thin out toward the edge
GROVE_SEED = 5513


def _paint_groves(veg: Image.Image, landscape: Image.Image,
                  proj: Projector, density: float = 1.0, exclude=None) -> int:
    """Woods on open grass, off `exclude`. Returns the tiles planted."""
    import numpy as np

    if density <= 0:
        return 0
    w, h = veg.size

    big = max(8, int(round(GROVE_CELL_M / proj.meters_per_tile)))
    small = max(4, int(round(GROVE_RAGGED_M / proj.meters_per_tile)))
    specs = ((big, 0.85), (small, 0.15))
    lats = lattices(h, w, specs, GROVE_SEED)

    def noise(ys, xs):
        return smooth_noise(ys, xs, lats)

    # The edge is where the noise is high enough for `share` of the ground to
    # lie above it. It is the same number for every chunk of a map
    # (noise.noise_quantiles), not a quantile of the open ground in this one.
    share = min(0.6, GROVE_SHARE * density)
    edge = noise_quantiles(specs, GROVE_SEED, (1.0 - share,), (w, h))[0]

    planted = 0
    xs = np.arange(w, dtype=np.float32)
    for top in range(0, h, BOX_STRIP_ROWS):
        bottom = min(h, top + BOX_STRIP_ROWS)
        free_s = _get_wild_strip_free(landscape, veg, top, bottom, w, h,
                                      WILD_CLEAR_OF_PAVING, exclude)
        n = noise(np.arange(top, bottom, dtype=np.float32), xs)
        inside = free_s & (n > edge)
        if not inside.any():
            continue
        strip = np.array(veg.crop((0, top, w, bottom)).convert("RGB"))
        strip[inside] = C.SPARSE_TREES
        strip[inside & (n > edge + GROVE_LOOSE)] = C.TREES_DARK_GRASS
        strip[inside & (n > edge + GROVE_SOLID)] = C.TREES
        veg.paste(Image.fromarray(strip), (0, top))
        # Trees sit on dark grass, as the woods the mapper drew do.
        land = np.array(landscape.crop((0, top, w, bottom)).convert("RGB"))
        lawn = inside & (np.all(land == C.MEDIUM_GRASS, axis=2)
                         | np.all(land == C.LIGHT_GRASS, axis=2))
        if lawn.any():
            land[lawn] = C.DARK_GRASS
            landscape.paste(Image.fromarray(land), (0, top))
        planted += int(inside.sum())
    return planted


def _clear_building_vegetation(veg: Image.Image, feats: list[OSMFeature],
                               proj: Projector) -> None:
    """No trees or bushes inside a building.

    Woodland polygons and single-tree nodes are mapped independently of the
    buildings standing in them, so a tree painted under a house came out as a
    tree growing through its living-room floor.
    """
    mask = Image.new("1", veg.size, 0)
    md = ImageDraw.Draw(mask)
    for feat in feats:
        for ring in _feature_coords_px(feat, proj):
            if len(ring) >= 3:
                md.polygon(ring, fill=1)
    blank = Image.new("RGB", veg.size, C.VEG_NOTHING)
    veg.paste(blank, (0, 0), mask)


def _clear_road_vegetation(veg: Image.Image, landscape: Image.Image) -> None:
    """Keep trees, scrub, and grass off every rasterized road, sidewalk, rail, and water tile."""
    from ..rail_tiles import RAIL_RULES

    road_tuple = ((C.DARK_ASPHALT, C.MEDIUM_ASPHALT, C.LIGHT_ASPHALT,
                   C.DARKEST_ASPHALT, C.PALE_CONCRETE, C.PAVING,
                   C.DARK_POTHOLE, C.LIGHT_POTHOLE, C.WATER)
                  + tuple(colour for _, colour, _ in RAIL_RULES))
    veg_tuple = (C.TREES, C.TREES_DARK_GRASS, C.SPARSE_TREES,
                 C.GRASS_ON_DARK, C.SHORT_GRASS, C.LOT_OF_GRASS_AND_TREES,
                 C.BUSHES_TREES_DARK_GRASS, C.BUSHES, C.DENSE_BUSHES_GRASS,
                 C.FLOWERS, C.BOULDERS, C.ROCKS,
                 C.TREE_BIG, C.TREE_HUGE, C.TREE_GIANT, C.TREE_SMALL)
    _clear_growth_on(veg, landscape, road_tuple, veg_tuple)
    # Dirt is a path as often as it is bare ground: trees and grass come off
    # it, but the rock fields and tundra scrub paint_rocks lays on bare ground
    # (generator/rendering/fields.py) are meant to stay.
    _clear_growth_on(veg, landscape, (C.DIRT,),
                     tuple(c for c in veg_tuple if c not in (C.BOULDERS, C.ROCKS, C.BUSHES)))


def _clear_growth_on(veg: Image.Image, landscape: Image.Image,
                     ground_tuple: tuple, veg_tuple: tuple) -> None:
    """Clear every `veg_tuple` colour from tiles whose ground is in `ground_tuple`."""
    import numpy as np
    from . import native_pixels

    if native_pixels.clear_road_vegetation(
        veg, landscape, ground_tuple, veg_tuple, C.VEG_NOTHING
    ):
        return
    road_colours = np.array(ground_tuple, dtype=np.uint8)
    veg_colours = np.array(veg_tuple, dtype=np.uint8)
    width, height = landscape.size
    for top in range(0, height, 256):
        bottom = min(height, top + 256)
        ground = np.asarray(landscape.crop((0, top, width, bottom)))
        road = np.zeros(ground.shape[:2], dtype=bool)
        for colour in road_colours:
            road |= np.all(ground == colour, axis=2)
        if not road.any():
            continue
        vegetation = np.array(veg.crop((0, top, width, bottom)))
        is_veg = np.zeros(ground.shape[:2], dtype=bool)
        for colour in veg_colours:
            is_veg |= np.all(vegetation == colour, axis=2)
        clear = road & is_veg
        if not clear.any():
            continue
        vegetation[clear] = C.VEG_NOTHING
        veg.paste(Image.fromarray(vegetation), (0, top))


# Parks. A mapped park came out as mown grass with whatever the wild growth
# pass happened to drop on it, which is not what a park is. A park's trees
# stand round its edge, in a belt a few trees deep that screens it from the
# streets, and the middle is left open for whatever the park is for, with the
# odd specimen tree in it. Reported from a generated map: "in areas such as
# parks more big trees should probably generate, especially around the edges".
PARK_EDGE_M = 14.0              # how deep the belt of trees round a park runs
PARK_EDGE_TREE_EVERY_M = 5.0    # a tree about this far apart along the belt
PARK_EDGE_CHANCE = 0.9
PARK_EDGE_BUSH_SHARE = 0.3      # of what grows in the belt, this much is scrub
PARK_TREE_EVERY_M = 14.0        # and out in the middle, a tree now and then
PARK_CHANCE = 0.5
PARK_CLEAR_OF_PAVING = 1        # a path through a park keeps its width
# And of the trees, this share are young ones. Which size a tree comes out is
# otherwise the rule's to say, and the rule a park tree falls under calls for
# a grown one, so a park was a stand of trees all exactly the same height.
PARK_BELT_SAPLINGS = 0.25
PARK_SAPLINGS = 0.12
PARK_GROUND = (C.DARK_GRASS, C.MEDIUM_GRASS, C.LIGHT_GRASS)


def _polygon_mask(size, feats, proj):
    """A bool array, true inside these features' rings, or None if none drew."""
    import numpy as np

    mask = Image.new("1", size, 0)
    draw = ImageDraw.Draw(mask)
    drawn = 0
    for feat in feats:
        for ring in _feature_coords_px(feat, proj):
            if len(ring) >= 3:
                draw.polygon(ring, fill=1)
                drawn += 1
    if not drawn:
        return None
    return np.array(mask, dtype=bool)


def _block_picks(mask, step: int, salt: int, chance: float):
    """One place from each `step` x `step` block of the mask that wins its roll,
    as `(x, y, extra)`: `extra` is one more uniform number for the caller to use.

    The roll is per block, not per tile: one roll a tile plants something every
    so often everywhere, which is an orchard, while a block at a time leaves
    the gaps between trees that a wood or a park has. Which blocks come up is
    worked out over the whole mask at once - a town is thirty million tiles and
    looking at each of them in Python is minutes - and only the few that do are
    then looked into for a tile to use.

    The blocks sit on the global grid (a multiple of `step` from the map's
    corner) and every number is a hash of the block's global index and `salt`,
    so a block comes out the same whichever chunk it is drawn in. Only blocks
    that lie whole inside the mask are used.
    """
    import numpy as np

    h, w = mask.shape
    ox, oy = global_origin()
    r0, c0 = aligned_start(0, oy, step), aligned_start(0, ox, step)
    rows, cols = (h - r0) // step, (w - c0) // step
    if rows < 1 or cols < 1:
        return
    blocks = (mask[r0:r0 + rows * step, c0:c0 + cols * step]
              .reshape(rows, step, cols, step)
              .transpose(0, 2, 1, 3)
              .reshape(rows * cols, step * step))
    ids = block_ids((oy + r0) // step, rows, (ox + c0) // step, cols).ravel()
    wanted = blocks.any(1) & (hash01(ids, salt) < chance)
    at_roll = hash01(ids, salt + 1)
    extra = hash01(ids, salt + 2)
    for i in np.nonzero(wanted)[0].tolist():
        inside = np.nonzero(blocks[i])[0]
        at = int(inside[int(at_roll[i] * len(inside))])
        row, col = divmod(i, cols)
        yield c0 + col * step + at % step, r0 + row * step + at // step, float(extra[i])


PLAZA_PLANTER_MIN_TILES = 250
PLAZA_PLANTER_STEP = 16
PLAZA_PLANTER_CLEAR = 5


def _paint_plaza_planters(veg: Image.Image, landscape: Image.Image,
                          plaza_feats: list[OSMFeature], proj: Projector,
                          building_bool) -> int:
    """Break up large pedestrian plazas with small grass-and-tree planter beds."""
    import random
    import numpy as np

    if not plaza_feats:
        return 0
    w, h = landscape.size
    mask_im = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask_im)
    any_large = False
    for feat in plaza_feats:
        if not _is_polygon(feat):
            continue
        for ring in _feature_coords_px(feat, proj):
            if len(ring) < 3:
                continue
            # Quick bbox area pre-filter before rasterizing
            xs = [p[0] for p in ring]
            ys = [p[1] for p in ring]
            if (max(xs) - min(xs)) * (max(ys) - min(ys)) < PLAZA_PLANTER_MIN_TILES:
                continue
            md.polygon(ring, fill=255)
            any_large = True
    if not any_large:
        return 0

    plaza_mask = np.asarray(mask_im) > 0
    if plaza_mask.sum() < PLAZA_PLANTER_MIN_TILES:
        return 0
    land_px = landscape.load()
    veg_px = veg.load()
    young = C.TREE_SMALL if tree_rules_ready() else C.TREES
    planted = 0
    # The grid and the seeds are in whole-map tiles, so every chunk of a
    # chunked render puts its planters where the unchunked map does.
    ox, oy = global_origin()
    lo = PLAZA_PLANTER_CLEAR + 1      # the grid's phase, as it was before chunks
    for gy in range(aligned_start(lo, oy - lo, PLAZA_PLANTER_STEP),
                    h - PLAZA_PLANTER_CLEAR - 2, PLAZA_PLANTER_STEP):
        for gx in range(aligned_start(lo, ox - lo, PLAZA_PLANTER_STEP),
                        w - PLAZA_PLANTER_CLEAR - 2, PLAZA_PLANTER_STEP):
            # Ensure the 3x3 planter and its margin lie inside C.PAVING and clear of buildings.
            sub_plaza = plaza_mask[gy - PLAZA_PLANTER_CLEAR:gy + PLAZA_PLANTER_CLEAR + 3,
                                   gx - PLAZA_PLANTER_CLEAR:gx + PLAZA_PLANTER_CLEAR + 3]
            if not sub_plaza.all():
                continue
            if building_bool is not None and building_bool[
                gy - 2:gy + 5, gx - 2:gx + 5
            ].any():
                continue
            if not all(land_px[gx + dx, gy + dy] == C.PAVING
                       for dy in range(-1, 4) for dx in range(-1, 4)):
                continue
            rng = random.Random(((gx + ox) * 73856093) ^ ((gy + oy) * 19349663) ^ 0x51A2A)
            for dy in range(3):
                for dx in range(3):
                    land_px[gx + dx, gy + dy] = C.MEDIUM_GRASS
                    if dx == 1 and dy == 1:
                        veg_px[gx + dx, gy + dy] = young
                    elif rng.random() < 0.65:
                        veg_px[gx + dx, gy + dy] = rng.choice((C.FLOWERS, C.BUSHES))
            planted += 1
    return planted


def _paint_parks(veg: Image.Image, landscape: Image.Image,
                 park_feats: list[OSMFeature], proj: Projector,
                 density: float = 1.0) -> int:
    """Trees round the edge of every mapped park, and a few in the middle.

    Returns how many were planted."""
    import numpy as np

    if not park_feats or density <= 0:
        return 0
    w, h = veg.size
    park_im = Image.new("1", (w, h), 0)
    draw = ImageDraw.Draw(park_im)
    drawn = 0
    for feat in park_feats:
        for ring in _feature_coords_px(feat, proj):
            if len(ring) >= 3:
                draw.polygon(ring, fill=1)
                drawn += 1
    if not drawn:
        return 0

    deep = max(1, int(round(PARK_EDGE_M / proj.meters_per_tile)))
    pad = max(deep, PARK_CLEAR_OF_PAVING)

    belt = np.zeros((h, w), dtype=bool)
    middle = np.zeros((h, w), dtype=bool)

    # Process in strips to avoid holding full-resolution RGB arrays in RAM.
    for top in range(0, h, BOX_STRIP_ROWS):
        bottom = min(h, top + BOX_STRIP_ROWS)
        y0 = max(0, top - pad)
        y1 = min(h, bottom + pad)

        ground_s = np.asarray(landscape.crop((0, y0, w, y1)))
        grass_s = np.zeros(ground_s.shape[:2], dtype=bool)
        for colour in PARK_GROUND:
            grass_s |= np.all(ground_s == colour, axis=2)

        veg_s = np.asarray(veg.crop((0, y0, w, y1)))
        park_s = np.asarray(park_im.crop((0, y0, w, y1)), dtype=bool)

        free_s = park_s & grass_s & np.all(veg_s == 0, axis=2)
        free_s &= ~_box_any(~grass_s, PARK_CLEAR_OF_PAVING)

        belt_s = free_s & _box_any(~park_s, deep)
        mid_s = free_s & ~belt_s

        offset = top - y0
        valid_len = bottom - top
        belt[top:bottom] = belt_s[offset : offset + valid_len]
        middle[top:bottom] = mid_s[offset : offset + valid_len]

    del park_im

    px = veg.load()
    young = C.TREE_SMALL if tree_rules_ready() else C.TREES
    planted = 0
    for n, (where, every_m, chance, bushes, saplings) in enumerate((
            (belt, PARK_EDGE_TREE_EVERY_M, PARK_EDGE_CHANCE,
             PARK_EDGE_BUSH_SHARE, PARK_BELT_SAPLINGS),
            (middle, PARK_TREE_EVERY_M, PARK_CHANCE, 0.0, PARK_SAPLINGS))):
        step = max(2, int(round(every_m / proj.meters_per_tile)))
        for x, y, roll in _block_picks(where, step, 0xBEEC4 + 8 * n, min(1.0, chance * density)):
            px[x, y] = (C.BUSHES if roll < bushes
                        else young if roll < bushes + saplings else C.TREES)
            planted += 1
    return planted


# The big trees, and how thick on the ground each kind goes: one of that kind
# about every N tiles each way, as often as the chance says.
#
# Build 42 plants these as the ordinary tree of a wood - in its own maple
# forest a jumbo XL or XXL comes up about thirty times as often as a plain
# tree, and Knox County's cells carry some 1800 of them - while KnoxMap placed
# none at all, so every wood it made was undergrowth. A wood here is still
# mostly ordinary trees with the big ones standing out of it; a park's belt is
# where they matter most, because that is the side of a park people see.
WOOD_BIG_TREES = ((C.TREE_GIANT, 11, 0.55), (C.TREE_HUGE, 7, 0.6),
                  (C.TREE_BIG, 5, 0.6))
PARK_BELT_BIG_TREES = ((C.TREE_HUGE, 8, 0.6), (C.TREE_BIG, 5, 0.65))
PARK_BIG_TREES = ((C.TREE_GIANT, 22, 0.5), (C.TREE_HUGE, 14, 0.55),
                  (C.TREE_BIG, 10, 0.5))
WILD_BIG_TREES = ((C.TREE_GIANT, 24, 0.4), (C.TREE_HUGE, 14, 0.45),
                  (C.TREE_BIG, 9, 0.5))
# A mature tree in a garden, but never a jumbo XL or XXL: those lean over
# several squares, and a house behind one cannot be seen at all.
GARDEN_BIG_TREES = ((C.TREE_BIG, 15, 0.35),)
# Russian courtyards stand in the shade of old poplars, birches and maples
# that stand taller than the slabs' lower floors. Mostly 2x2, a few 3x3; no
# giants, which would hide a block.
RU_GARDEN_BIG_TREES = ((C.TREE_HUGE, 18, 0.4), (C.TREE_BIG, 8, 0.55))
# Tree colours a big one may replace. The mix tiles count - the thin edge of a
# wood is where a big tree reads best of all - but not the sparse ones, which
# are mostly grass.
PLANTABLE = (C.TREES, C.TREES_DARK_GRASS)


class _Canopy:
    """Keeps the picture of one big tree off the next.

    A jumbo takes a 2x2 square, a jumbo XL 3x3 and a jumbo XXL 5x5 - the
    footprints the game's own tree features reserve, with the rest of the
    square left as bare ground (features/tree/maple_jumbo*.lua). Two planted
    inside each other's square read as one shapeless mass, so each claims its
    square and nothing else goes in it.
    """

    def __init__(self, shape):
        import numpy as np

        self.taken = np.zeros(shape, dtype=bool)
        self.blocked = None

    def box(self, x: int, y: int, side: int):
        """The square a tree at (x, y) needs, or None if it runs off the map."""
        h, w = self.taken.shape
        if side % 2:
            reach = side // 2
            x0, y0 = x - reach, y - reach
        else:
            x0, y0 = x, y           # the game's 2x2 keeps its tree in a corner
        if x0 < 0 or y0 < 0 or x0 + side > w or y0 + side > h:
            return None
        return slice(y0, y0 + side), slice(x0, x0 + side)

    def room(self, x: int, y: int, side: int):
        """That square, if nothing is standing in it already."""
        box = self.box(x, y, side)
        if box is None or self.taken[box].any():
            return None
        if self.blocked is not None and self.blocked[box].any():
            return None
        return box


def _plant_big_trees(veg: Image.Image, landscape: Image.Image,
                     wood_feats: list[OSMFeature], park_feats: list[OSMFeature],
                     building_feats: list[OSMFeature], proj: Projector,
                     density: float = 1.0, wood_mult: float = 1.0,
                     country: str | None = None) -> dict:
    """Grow some of the trees already planted into big ones.

    Every tree on the vegetation bitmap is one tile, and so was every tree in
    a KnoxMap map. The ones that make a wood look like a wood are several tiles
    across and need a square kept clear around them, so they are chosen here,
    out of the trees the passes above planted, once all of them are down and it
    can be seen what stands next to what.

    wood_mult multiplies the chances in woods and on wild ground (Big trees):
    woods from land cover are not OSM forest features and get the wild mix.
    Parks and gardens keep theirs.

    Returns how many of each kind went in."""
    import numpy as np

    counts: dict[str, int] = {}
    if density <= 0 or not tree_rules_ready():
        return counts
    w, h = veg.size

    # Build tree and blocked masks in strips rather than holding duplicate
    # 3-channel RGB arrays for the entire map in RAM.
    tree = np.zeros((h, w), dtype=bool)
    blocked = np.zeros((h, w), dtype=bool)

    for top in range(0, h, BOX_STRIP_ROWS):
        bottom = min(h, top + BOX_STRIP_ROWS)
        veg_s = np.asarray(veg.crop((0, top, w, bottom)))
        for col in PLANTABLE:
            tree[top:bottom] |= np.all(veg_s == col, axis=2)
        for col in (C.BUSHES, C.DENSE_BUSHES_GRASS, C.FLOWERS):
            blocked[top:bottom] |= np.all(veg_s == col, axis=2)

        ground_s = np.asarray(landscape.crop((0, top, w, bottom)))
        blocked[top:bottom] |= np.all(ground_s == C.WATER, axis=2)

    if not tree.any():
        return counts
    canopy = _Canopy(tree.shape)
    canopy.blocked = blocked

    woods = _polygon_mask(veg.size, [f for f in wood_feats if _is_polygon(f)
                                     and classify(f.tags, True) == "forest"], proj)
    parks = _polygon_mask(veg.size, park_feats, proj)
    gardens = _polygon_mask(veg.size, building_feats, proj)
    if gardens is not None:
        # a big tree's square is stamped whole, so it must not take in a building: it
        # cut the building's walls out where the two overlapped
        blocked |= _box_any(gardens, 3)
        gardens = _box_any(gardens, GARDEN_REACH_TILES)
    # Each kind of ground gets its own mix, and the ground already spoken for
    # is left out of the next: a wood inside a park is park.
    rest = np.ones(tree.shape, dtype=bool)
    rounds = []
    if parks is not None:
        deep = max(1, int(round(PARK_EDGE_M / proj.meters_per_tile)))
        belt = parks & _box_any(~parks, deep)
        rounds.append((belt, PARK_BELT_BIG_TREES, 1.0))
        rounds.append((parks & ~belt, PARK_BIG_TREES, 1.0))
        rest &= ~parks
    if woods is not None:
        rounds.append((woods & rest, WOOD_BIG_TREES, wood_mult))
        rest &= ~woods
    if gardens is not None:
        rounds.append((gardens & rest,
                       RU_GARDEN_BIG_TREES if country in RU_COUNTRIES else GARDEN_BIG_TREES,
                       1.0))
        rest &= ~gardens
    rounds.append((rest, WILD_BIG_TREES, wood_mult))

    px = veg.load()
    for n_round, (where, mix, mult) in enumerate(rounds):
        here = tree & where
        if not here.any():
            continue
        for n_mix, (colour, every, chance) in enumerate(mix):
            side = C.BIG_TREE_ROOM[colour]
            for x, y, _ in _block_picks(here, every, 0x7E3E5 + 64 * n_round + 8 * n_mix,
                                        min(1.0, chance * density * mult)):
                box = canopy.room(x, y, side)
                if box is None:
                    continue
                canopy.taken[box] = True
                # The rest of the square is bare ground under the tree, the
                # way the game's own features leave it.
                rows, cols = box
                for fy in range(rows.start, rows.stop):
                    for fx in range(cols.start, cols.stop):
                        px[fx, fy] = C.VEG_NOTHING
                px[x, y] = colour
                counts[str(colour)] = counts.get(str(colour), 0) + 1
    return counts


def tree_rules_ready() -> bool:
    """Whether the map tools have the rules for trees of a size we choose.

    They are written by worlded/patch_rules_b42_trees.py when Setup runs, and a
    colour with no rule behind it is dropped with a warning - so on an install
    set up before the big trees existed, every tree stays the size its own rule
    says until Setup is run again. KNOXMAP_NO_BIG_TREES=1 turns them off.
    """
    import os

    if os.environ.get("KNOXMAP_NO_BIG_TREES") == "1":
        return False
    try:
        import knoxpaths
        rules = knoxpaths.mapping_tools_dir() / "config" / "Rules.txt"
        text = rules.read_text(encoding="utf-8", errors="replace")
        return all(f"KnoxMap tree {what}" in text
                   for what in ("Small tree", "Giant tree"))
    except Exception:      # noqa: BLE001 - no tools, no trees of our own
        return False
