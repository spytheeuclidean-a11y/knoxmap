"""Every home's back garden: found on its plot, laid out (garden_layout.py), and dressed
with the game's own pieces, in place of the Knox County back yard.

The layouts need OR-Tools, and are cached by the garden's shape, its type and this code
(cache/gardens), so a second build is as fast as without. Without OR-Tools the gardens
are lawn inside their boundaries.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
from collections import Counter

import numpy as np

import knoxfiles
from generator import pz_colors as C

from .. import yards
from ..bitmaps import same_colour
from . import garden_layout as L
from .grid import dilate, label

REACH = 40               # squares from a house its garden is looked for
LEAST = 6                # a garden smaller than this is left as it is
LAYER = "Furniture4"     # not the fences' (Furniture): a square holds one tile a layer
PARALLEL_FROM = 8        # gardens to solve before worker processes pay

TABLE = {"x": ("furniture_tables_high_01_56", "furniture_tables_high_01_57"),
         "y": ("furniture_tables_high_01_59", "furniture_tables_high_01_58")}
CHAIR = {"S": "furniture_seating_outdoor_01_17", "N": "furniture_seating_outdoor_01_18",
         "E": "furniture_seating_outdoor_01_16", "W": "furniture_seating_outdoor_01_19"}
BENCH = {"x": ("furniture_seating_outdoor_01_0", "furniture_seating_outdoor_01_1"),
         "y": ("furniture_seating_outdoor_01_3", "furniture_seating_outdoor_01_2")}
SLIDE = {"x": ("location_community_park_01_18", "location_community_park_01_19"),
         "y": ("location_community_park_01_17", "location_community_park_01_16")}
BBQ = "appliances_cooking_01_35"
COMPOSTER = "carpentry_02_116"
GNOME = tuple(f"vegetation_ornamental_01_{k}" for k in (48, 49, 56, 57))
BIRD_BATH = "vegetation_ornamental_01_50"
SHRUB = ("vegetation_ornamental_01_8", "vegetation_ornamental_01_9")
FLOWERBED = tuple(f"vegetation_ornamental_01_{k}" for k in range(16, 24))
VEG = tuple(f"vegetation_farming_01b_{k}" for k in range(116, 120))
LINE = {"x": (C.LINE_X0, C.LINE_XM, C.LINE_X1), "y": (C.LINE_Y0, C.LINE_YM, C.LINE_Y1)}
GROUND = {"flags": C.PAVING_STONE, "gravel": C.LIGHT_ASPHALT, "long_grass": C.DARK_GRASS}
ZONE_GROUND = {"patio": C.PAVING_STONE, "yard": C.PAVING_STONE, "veg": C.DIRT, "compost": C.DIRT,
               "pond": C.WATER, "rockery": C.LIGHT_ASPHALT}
FURNISHED = ("family", "new_build", "ornamental", "large", "cottage", "low_maint")
BED_RUN = 3              # a block of this many squares each way is planted with one thing


def ready() -> bool:
    """Whether OR-Tools is installed."""
    import importlib.util
    try:
        return importlib.util.find_spec("ortools") is not None
    except (ImportError, ValueError):
        return False


def gardens_of(plots, rows, out_dir, occupied, ground, veg) -> list[dict]:
    """Each home's back garden: its plot's squares further from the street than the house,
    joined to it, less what is built there."""
    H, W = plots.shape
    paved = np.any([same_colour(ground, c) for c in yards.LAWNLESS], axis=0)
    trees = np.any(veg != 0, axis=2)
    out = []
    for r in rows:
        if r.get("kind") not in ("house", "apartment"):
            continue
        x0, y0, w, h = (int(r[k]) for k in ("tile_x", "tile_y", "width", "height"))
        if x0 < 0 or y0 < 0 or x0 + w > W or y0 + h > H:
            continue
        oy, ox = max(0, y0 - REACH), max(0, x0 - REACH)
        sl = np.s_[oy:y0 + h + REACH, ox:x0 + w + REACH]
        house = np.zeros(occupied[sl].shape, bool)
        house[y0 - oy:y0 - oy + h, x0 - ox:x0 - ox + w] = occupied[y0:y0 + h, x0:x0 + w]
        ring = dilate(house) & ~house
        around = Counter(plots.plot[sl][ring].tolist())
        around.pop(0, None)
        if not house.any() or not around:
            continue
        k = around.most_common(1)[0][0]
        street = plots.to_street[sl]
        back = (plots.plot[sl] == k) & (street > float(np.median(street[house])) + 0.5) & ~occupied[sl] & ~plots.street[sl]
        lab, n = label(back)
        if n > 1:                                 # the piece of it by the house
            near = Counter(lab[dilate(house, 2) & back].tolist()).most_common(1)
            back = (lab == near[0][0]) if near else back & False
        if back.sum() < LEAST:
            continue
        ys, xs = np.nonzero(back | house)
        a, b = np.s_[int(ys.min()):int(ys.max()) + 1], np.s_[int(xs.min()):int(xs.max()) + 1]
        gx, gy = ox + b.start, oy + a.start
        touching = int((occupied[sl] & ring).sum())
        g = {"key": f"{gx},{gy},{r['file']}", "origin": (gx, gy), "area": int(back.sum()),
             "form": "detached" if touching == 0 else "terrace" if touching > 12 else "semi",
             "garden": back[a, b], "house": house[a, b],
             "paved": (paved[sl] & back)[a, b], "trees": (trees[sl] & back)[a, b]}
        doors = yards._outside_doors(os.path.join(out_dir, "buildings", r["file"]))
        g["doors"] = [(x, y) for x, y in ((x0 + dx - gx, y0 + dy - gy) for dx, dy, _ix, _iy in doors)
                      if 0 <= y < g["garden"].shape[0] and 0 <= x < g["garden"].shape[1] and g["garden"][y, x]]
        out.append(g)
    return out


def _cache_path() -> str:
    import knoxpaths
    return os.path.join(str(knoxpaths.BASE_DIR), "cache", "gardens", "plans.json")


def _code() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    h = hashlib.sha1()
    for name in ("garden_layout.py", "gardens.json", "grid.py"):
        with open(os.path.join(here, name), "rb") as f:
            h.update(f.read())
    return h.hexdigest()


def _key(g: dict, kind: str, code: str) -> str:
    h = hashlib.sha1(code.encode())
    for a in ("garden", "paved", "trees", "house"):
        h.update(repr(g[a].shape).encode() + np.packbits(g[a]).tobytes())
    h.update(repr((sorted(g["doors"]), kind, g["key"])).encode())
    return h.hexdigest()


def _solve(job: tuple) -> dict | None:
    g, kind = job
    try:
        plan = L.layout(g, kind)
    except Exception:      # noqa: BLE001 - that garden stays lawn
        return None
    return {"zones": plan.zones, "ground": plan.ground.tolist()}


def plans_for(gardens: list[dict], should_stop=None) -> list:
    """Each garden's Plan (None: it stays lawn), from the cache or solved."""
    import knoxstop
    path, code = _cache_path(), _code()
    cache = {}
    try:
        with open(path, encoding="utf-8") as f:
            cache = json.load(f)
    except (OSError, ValueError):
        pass
    kinds = [L.choose_type(g) for g in gardens]
    keys = [_key(g, kind, code) for g, kind in zip(gardens, kinds)]
    todo = {k: (g, kind) for k, g, kind in zip(keys, gardens, kinds) if k not in cache}
    if todo:
        workers = int(os.environ.get("KNOXBUILD_WORKERS") or max(1, (os.cpu_count() or 4) // 2))
        if workers > 1 and len(todo) >= PARALLEL_FROM:
            from concurrent.futures import ProcessPoolExecutor
            pool = ProcessPoolExecutor(max_workers=min(workers, len(todo)))
            try:
                for k, plan in zip(todo, pool.map(_solve, todo.values(), chunksize=4)):
                    cache[k] = plan
                    knoxstop.check(should_stop, "the gardens")
            finally:
                pool.shutdown(cancel_futures=True)
        else:
            for k, job in todo.items():
                cache[k] = _solve(job)
                knoxstop.check(should_stop, "the gardens")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        knoxfiles.write(path, cache)
    out = []
    for k, kind in zip(keys, kinds):
        d = cache.get(k)
        out.append(L.Plan(kind, [tuple(z) for z in d["zones"]], np.array(d["ground"], np.int8)) if d else None)
    return out


def dress(plan: L.Plan, g: dict) -> tuple[dict, dict, list]:
    """A layout as ground and vegetation colours {(x, y): colour} and loose tiles, a piece
    being all the tiles of one object, in map squares."""
    rng = random.Random(L.seed_of(g["key"]))
    ox, oy = g["origin"]
    garden, gr = g["garden"], plan.ground
    H, W = garden.shape
    ground, veg, pieces = {}, {}, []
    used = set(g["doors"])

    def free(x, y):
        return 0 <= x < W and 0 <= y < H and garden[y, x] and (x, y) not in used and not g["trees"][y, x]

    def put(*squares):
        """One object over several squares (x, y, tile), whole or not at all."""
        if not all(free(x, y) for x, y, _t in squares):
            return False
        used.update((x, y) for x, y, _t in squares)
        pieces.append([(ox + x, oy + y, 0, LAYER, t) for x, y, t in squares])
        return True

    def stand(x, y, colour):
        if free(x, y):
            used.add((x, y))
            veg[(ox + x, oy + y)] = colour
    own = GROUND.get(L.TABLES["types"][plan.kind]["ground"])
    for y, x in zip(*np.nonzero(garden & ~g["paved"] & ~g["trees"])):
        y, x = int(y), int(x)
        kind = gr[y, x]
        colour = C.DIRT if kind in (L.BED, L.BED_FRONT) else C.PAVING_STONE if kind == L.PATH else own
        if colour is not None:
            ground[(ox + x, oy + y)] = colour
            if colour == C.DARK_GRASS and rng.random() < 0.6:
                veg[(ox + x, oy + y)] = C.GRASS_ON_DARK
    for zone, zx, zy, w, h in plan.zones:
        along = "x" if w >= h else "y"
        cells = [(x, y) for y in range(zy, zy + h) for x in range(zx, zx + w)]
        for x, y in cells:
            if zone in ZONE_GROUND and garden[y, x] and not g["trees"][y, x]:
                ground[(ox + x, oy + y)] = ZONE_GROUND[zone]
                veg.pop((ox + x, oy + y), None)
        pair = cells[:2] if along == "x" else [cells[0], cells[w] if len(cells) > w else cells[0]]
        if zone == "patio" and plan.kind in FURNISHED:
            # the table and its chairs at the far end from the door
            far = max(cells, key=lambda c: min((abs(c[0] - x) + abs(c[1] - y) for x, y in g["doors"]), default=0))
            tx, ty = min(far[0], zx + w - 2), far[1]
            if put((tx, ty, TABLE["x"][0]), (tx + 1, ty, TABLE["x"][1])):
                up = ty - 1 >= zy
                for x in (tx, tx + 1):
                    put((x, ty - 1 if up else ty + 1, CHAIR["S" if up else "N"]))
            if plan.kind in ("family", "large") and rng.random() < 0.6:
                put((*rng.choice(cells), BBQ))
        elif zone == "yard":
            for c in rng.sample(cells, 2):
                stand(*c, C.FLOWERS)              # tubs
        elif zone == "veg":
            for x, y in cells:
                if (y - zy if along == "x" else x - zx) % 2 == 0:
                    put((x, y, VEG[(x + y) % len(VEG)]))
        elif zone == "compost":
            put((*cells[0], COMPOSTER))
        elif zone == "prop_line":
            run = sorted(cells, key=lambda c: c[0] if along == "x" else c[1])
            if all(free(*c) for c in run):
                first, mid, last = LINE[along]
                for k, c in enumerate(run):
                    stand(*c, first if k == 0 else last if k == len(run) - 1 else mid)
        elif zone == "play" and pair[0] != pair[1]:
            put((*pair[0], SLIDE[along][0]), (*pair[1], SLIDE[along][1]))
        elif zone == "bench" and pair[0] != pair[1]:
            put((*pair[0], BENCH[along][0]), (*pair[1], BENCH[along][1]))
        elif zone == "bins":
            stand(*cells[0], C.BIN)
        elif zone == "bird_table":
            put((*cells[0], BIRD_BATH))
        elif zone == "gnomes":
            put((*cells[0], rng.choice(GNOME)))
        elif zone in ("shrub", "fruit_tree"):
            put((*cells[0], rng.choice(SHRUB)))
        elif zone == "rockery":
            for c in cells:
                if rng.random() < 0.7:
                    stand(*c, C.BUSHES)
    for y, x in zip(*np.nonzero((gr == L.BED) | (gr == L.BED_FRONT))):
        y, x = int(y), int(x)
        block = random.Random(f"{(ox + x) // BED_RUN}|{(oy + y) // BED_RUN}|{gr[y, x]}")
        row = SHRUB if gr[y, x] == L.BED and block.random() < 0.35 else FLOWERBED
        put((x, y, block.choice(row)))
    return ground, veg, pieces


def lay(plots, rows, out_dir, occupied, ground, veg, taken, should_stop=None) -> tuple[list, Counter]:
    """The gardens painted into the bitmaps: (their loose tiles, as structures.pack_loose takes
    them, how many of each type). `taken`: squares with loose pieces on them already."""
    gardens = gardens_of(plots, rows, out_dir, occupied, ground, veg)
    tiles, kinds = [], Counter()
    # A building's east and south walls stand on the squares beyond it, and so would a piece of
    # furniture there: one of them would be lost.
    shut = occupied | taken
    shut[:, 1:] |= occupied[:, :-1]
    shut[1:, :] |= occupied[:-1, :]
    shut[1:, 1:] |= occupied[:-1, :-1]
    for g, plan in zip(gardens, plans_for(gardens, should_stop)):
        if plan is None:
            continue
        paint, plants, pieces = dress(plan, g)
        for (x, y), colour in paint.items():
            ground[y, x] = colour
        for (x, y), colour in plants.items():
            if not shut[y, x]:
                veg[y, x] = colour
        for piece in pieces:
            if not any(shut[t[1], t[0]] for t in piece):
                tiles += piece
                for t in piece:
                    shut[t[1], t[0]] = True
        kinds[plan.kind] += 1
    return tiles, kinds
