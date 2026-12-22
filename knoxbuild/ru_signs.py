"""Russian shop fascias, street-name plates and direction signs (region "ru").

Needs Project Russia Tiles: the signs are `D_signs`, `D_signs_2`,
`RUS_namesigns_03` and `RUS_SignCity`, and the vanilla signs are in English,
so without the mod nothing is placed.

All lettering is baked into the sprites, so a map cannot print its own names:
a shop gets a fixed word chosen by its tag (PRODUKTY, APTEKA, POCHTA ...), and
the street-name plates and direction boards are the ones with no lettering.
Brand logos (D_signs 0, 1, 60 to 63, 96, 97) are never used.

A fascia hangs on the south or east face of the shop's building, the two faces
the camera sees: a wall-furniture sprite on the north edge of the tile below
the building faces south, one on the west edge of the tile east of it faces
east. A word is one sprite or two; two lie left to right on screen, which is
along x for a south face and from larger to smaller y for an east face.
"""
from __future__ import annotations

import os
import re
from collections import deque

import numpy as np

from generator import osm

from . import catalog
from .bitmaps import read_rgb
from .props import _write_lots
from .ru_street import _Grid, _centre

PANEL = "WallFurniture"
POST = "Furniture"
# word -> {"W": sprites for an east face, "N": for a south face}; each is one
# sprite or a left-to-right pair of `<sheet>_<index>`. Read off contact sheets.
D1, D2 = "D_signs", "D_signs_2"
WORDS = {
    "produkty": {"W": (D1, 2, 3), "N": (D1, 4, 5)},
    "ovoshchi": {"W": (D2, 0, 1), "N": (D2, 8, 9)},
    "hleb": {"W": (D2, 2, 3), "N": (D2, 10, 11)},
    "pirozhki": {"W": (D2, 6, 7), "N": (D2, 14, 15)},
    "atelye": {"W": (D2, 4, 5), "N": (D2, 12, 13)},
    "obuv": {"W": (D1, 68, 69), "N": (D1, 70, 71)},
    "tkani": {"W": (D1, 64, 65), "N": (D1, 66, 67)},
    "parikmakher": {"W": (D1, 8, 9), "N": (D1, 10, 11)},
    "avtozapchasti": {"W": (D1, 76, 77), "N": (D1, 78, 79)},
    "avtotekh": {"W": (D1, 72, 73), "N": (D1, 74, 75)},
    "novostroy": {"W": (D1, 110, 111), "N": (D1, 118, 119)},
    "pivo": {"W": (D1, 38, 39), "N": (D1, 36, 37)},
    "zoo": {"W": (D1, 56, 57), "N": (D1, 58, 59)},
    "myaso": {"W": (D1, 94), "N": (D1, 95)},
    "pochta": {"W": (D1, 86), "N": (D1, 87)},
    "apteka": {"W": (D1, 104, 105)},          # no south-face version exists
    "poliklinika": {"W": (D1, 92, 93)},
}
SHOP_WORD = {
    "convenience": "produkty", "supermarket": "produkty", "general": "produkty",
    "department_store": "produkty", "variety_store": "produkty",
    "greengrocer": "ovoshchi", "bakery": "hleb", "pastry": "pirozhki",
    "confectionery": "pirozhki", "clothes": "atelye", "boutique": "atelye",
    "fashion": "atelye", "tailor": "atelye", "fabric": "tkani", "shoes": "obuv",
    "hairdresser": "parikmakher", "beauty": "parikmakher", "car_parts": "avtozapchasti",
    "car_repair": "avtotekh", "car": "avtotekh", "doityourself": "novostroy",
    "hardware": "novostroy", "paint": "novostroy", "alcohol": "pivo",
    "beverages": "pivo", "pet": "zoo", "butcher": "myaso", "seafood": "myaso",
}
AMENITY_WORD = {
    "post_office": "pochta", "pharmacy": "apteka", "clinic": "poliklinika",
    "doctors": "poliklinika", "fast_food": "pirozhki", "cafe": "pirozhki",
    "bar": "pivo", "pub": "pivo",
}
PLATE = ("RUS_namesigns_03", 46, 47)      # blank white plate on a post, two facings
BOARD = ("RUS_SignCity", 57, 58)          # blank blue board on a post, two facings
SHOP_REACH = 4
MAX_SHOP_SIGNS = 3000
MAX_PLATES = 150
JUNCTION_CELL = 32
EDGE_BAND = 3
MAX_BOARDS = 12


def word_for(tags: dict) -> str | None:
    return SHOP_WORD.get(tags.get("shop") or "") or AMENITY_WORD.get(tags.get("amenity") or "")


def load_shops(out_dir: str, info: dict, map_name: str, proj) -> list:
    """(word, (x, y)) for every mapped shop or amenity that has a fascia."""
    cache = (os.path.join(out_dir, info["osm_cache"]) if info.get("osm_cache")
             else osm.cache_path(out_dir, map_name))
    bbox = info.get("bbox") or {}
    wanted = (tuple(info["osm_bbox"]) if info.get("osm_bbox")
              else (bbox.get("south"), bbox.get("west"), bbox.get("north"), bbox.get("east")))
    out = []
    for feat in osm.load_cache(cache, wanted, filters=None) or []:
        word = word_for(feat.tags)
        if not word or not feat.geometry:
            continue
        if feat.kind == "node":
            pts = [feat.geometry[0]]
        elif feat.kind == "way":
            pts = feat.geometry
        else:
            continue
        out.append((word, _centre([proj.to_px(lat, lon) for lat, lon in pts])))
    return out


def _sprite(sheet: str, index: int) -> str | None:
    name = "%s_%03d" % (sheet, index)
    for role in ("rus_sign_shop", "rus_sign_street_name", "rus_sign_direction"):
        if name in (catalog.RUS_OBJECTS.get(role) or ()):
            return name
    return None


def _blob(occ: np.ndarray, x: int, y: int, limit: int = 40) -> set:
    """The building tiles connected to (x, y), within `limit` tiles of it."""
    seen, todo = {(x, y)}, deque([(x, y)])
    while todo:
        cx, cy = todo.popleft()
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if (nx, ny) in seen or abs(nx - x) > limit or abs(ny - y) > limit:
                continue
            if 0 <= ny < occ.shape[0] and 0 <= nx < occ.shape[1] and occ[ny, nx]:
                seen.add((nx, ny))
                todo.append((nx, ny))
    return seen


def _wall_info(bdir: str, rows: list[dict]) -> dict:
    """Where a sign may hang, from the buildings' own ground floors: the outside
    tiles of each real south ("S") and east ("E") wall, and the tiles whose wall
    edge, or a neighbour along it, holds a door or a window ("NO_N", "NO_W")."""
    info = {"S": set(), "E": set(), "NO_N": set(), "NO_W": set()}
    for row in rows:
        try:
            with open(os.path.join(bdir, row["file"]), encoding="utf-8") as f:
                parts = f.read().split("<floor>", 2)
        except OSError:
            continue
        grid_text = re.search(r"<rooms>(.*?)</rooms>", parts[1], re.S) if len(parts) > 1 else None
        if not grid_text:
            continue
        grid = [[int(v) for v in r.strip().strip(",").split(",")]
                for r in grid_text.group(1).strip().splitlines() if r.strip()]
        h, w = len(grid), len(grid[0])
        tx, ty = int(row["tile_x"]), int(row["tile_y"])

        def inside(x, y):
            return 0 <= x < w and 0 <= y < h and grid[y][x] != 0
        for y in range(h):
            for x in range(w):
                if inside(x, y) and not inside(x, y + 1):
                    info["S"].add((tx + x, ty + y + 1))
                if inside(x, y) and not inside(x + 1, y):
                    info["E"].add((tx + x + 1, ty + y))
        for m in re.finditer(r'type="(?:door|window)"[^>]*? x="(\d+)" y="(\d+)" dir="([NW])"', parts[1]):
            x, y = tx + int(m.group(1)), ty + int(m.group(2))
            if m.group(3) == "N":
                info["NO_N"].update({(x - 1, y), (x, y), (x + 1, y)})
            else:
                info["NO_W"].update({(x, y - 1), (x, y), (x, y + 1)})
    return info


def _fascia(g: _Grid, occ: np.ndarray, word: str, x: int, y: int, walls: dict | None = None) -> bool:
    start = next(((x + dx, y + dy) for r in range(SHOP_REACH + 1)
                  for dy in range(-r, r + 1) for dx in range(-r, r + 1)
                  if max(abs(dx), abs(dy)) == r and 0 <= y + dy < occ.shape[0]
                  and 0 <= x + dx < occ.shape[1] and occ[y + dy, x + dx]), None)
    if start is None:
        return False
    blob = _blob(occ, *start)
    sets = WORDS[word]
    cands = []
    for face, key in (("S", "N"), ("E", "W")):
        if key not in sets:
            continue
        sheet, *idx = sets[key]
        names = [_sprite(sheet, i) for i in idx]
        if None in names:
            continue
        n = len(names)
        for bx, by in blob:
            # the building's own tile, then the outside tile and its neighbours
            # along the face; a face is flat where every tile of the word is.
            if face == "S":
                run = [(bx + k, by) for k in range(n)]
                out = [(a, b + 1) for a, b in run]
                ok = all((a, b) in blob and (a, b + 1) not in blob for a, b in run)
                placed = list(zip(out, names))                 # left to right = +x
            else:
                run = [(bx, by - k) for k in range(n)]
                out = [(a + 1, b) for a, b in run]
                ok = all((a, b) in blob and (a + 1, b) not in blob for a, b in run)
                placed = list(zip(out, names))                # out runs from larger y; left = larger y
            if ok and walls is not None:
                clear = walls["S"] if face == "S" else walls["E"]
                shut = walls["NO_N"] if face == "S" else walls["NO_W"]
                ok = all(t in clear and t not in shut for t in out)
            if ok and all(g.free(a, b) for a, b in out):
                near = abs(bx - x) + abs(by - y)
                cands.append((near, face, placed))
    if not cands:
        return False
    _near, _face, placed = min(cands, key=lambda c: (c[0], c[1]))
    for (a, b), name in placed:
        g.put(a, b, name, layer=PANEL)
    return True


def _shift(a: np.ndarray, dx: int, dy: int) -> np.ndarray:
    """out[y, x] = a[y + dy, x + dx], False off the edge."""
    out = np.zeros_like(a)
    h, w = a.shape
    out[max(0, -dy):h - max(0, dy), max(0, -dx):w - max(0, dx)] =         a[max(0, dy):h - max(0, -dy), max(0, dx):w - max(0, -dx)]
    return out


def _plates(g: _Grid, rng_cap: int) -> int:
    """A blank street plate at the corner of each crossroads or T-junction."""
    arms = np.zeros((g.h, g.w), dtype=np.uint8)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        run = np.ones((g.h, g.w), dtype=bool)
        for n in range(1, 7):
            run &= _shift(g.road, dx * n, dy * n)
        arms += run
    junction = g.road & (arms >= 3)
    ys, xs = np.nonzero(junction)
    cells: dict = {}
    for x, y in zip(xs.tolist(), ys.tolist()):
        cells.setdefault((x // JUNCTION_CELL, y // JUNCTION_CELL), []).append((x, y))
    n = 0
    sprites = [_sprite(PLATE[0], PLATE[1]), _sprite(PLATE[0], PLATE[2])]
    for k, pts in sorted(cells.items()):
        if n >= rng_cap or None in sprites:
            break
        mx = int(round(sum(p[0] for p in pts) / len(pts)))
        my = int(round(sum(p[1] for p in pts) / len(pts)))
        # a free tile off the carriageway, a few tiles out from the middle
        for dx, dy in ((4, 4), (-4, -4), (4, -4), (-4, 4)):
            spot = g.spot(mx + dx, my + dy, 2)
            if spot and not g.road[spot[1], spot[0]]:
                g.put(*spot, sprites[(mx + my) % 2], layer=POST)
                n += 1
                break
    return n


def _entrances(g: _Grid) -> int:
    """A blank blue direction board a few tiles inside each road that leaves the map."""
    sprites = [_sprite(BOARD[0], BOARD[1]), _sprite(BOARD[0], BOARD[2])]
    if None in sprites:
        return 0
    n = 0
    bands = (("top", g.road[EDGE_BAND, :], lambda i: (i, EDGE_BAND + 4)),
             ("bottom", g.road[g.h - 1 - EDGE_BAND, :], lambda i: (i, g.h - 5 - EDGE_BAND)),
             ("left", g.road[:, EDGE_BAND], lambda i: (EDGE_BAND + 4, i)),
             ("right", g.road[:, g.w - 1 - EDGE_BAND], lambda i: (g.w - 5 - EDGE_BAND, i)))
    for k, (_name, line, at) in enumerate(bands):
        idx = np.nonzero(line)[0]
        if not len(idx):
            continue
        groups = np.split(idx, np.nonzero(np.diff(idx) > 1)[0] + 1)
        for grp in groups:
            if len(grp) < 5 or n >= MAX_BOARDS:
                continue
            x, y = at(int(grp[0]))       # the near kerb of the road
            spot = g.spot(x, y, 2)
            if spot and not g.road[spot[1], spot[0]]:
                g.put(*spot, sprites[k % 2], layer=POST)
                n += 1
    return n


def place_ru_signs(out_dir: str, map_name: str, bdir: str, occupied: np.ndarray,
                   shops: list, mod: bool, rows: list[dict] | None = None) -> tuple[list, dict]:
    """Returns (placements, counts). Nothing without the mod. With the building `rows`
    a fascia hangs only on real wall clear of doors and windows."""
    counts = {"shop_signs": 0, "plates": 0, "direction_signs": 0}
    bmp = os.path.join(out_dir, f"{map_name}.bmp")
    if not mod or not os.path.exists(bmp):
        return [], counts
    ground = read_rgb(bmp)
    g = _Grid(ground, occupied)
    building = occupied[:g.h, :g.w].copy()    # before anything of ours goes in
    walls = _wall_info(bdir, rows) if rows else None
    for word, (x, y) in shops:
        if counts["shop_signs"] >= MAX_SHOP_SIGNS:
            break
        counts["shop_signs"] += _fascia(g, building, word, x, y, walls)
    counts["plates"] = _plates(g, MAX_PLATES)
    counts["direction_signs"] = _entrances(g)
    if not g.tiles:
        return [], counts
    for x, y, *_ in g.tiles:
        occupied[y, x] = True
    return _write_lots(bdir, map_name, "russigns", g.tiles), counts
