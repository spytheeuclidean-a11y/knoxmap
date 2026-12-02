"""Russian street furniture and infrastructure, from mapped OSM features.

Bus shelters, traffic lights, level-crossing booms, wooden power poles,
transformers, chimneys and kiosks go down as tile-only lots (the way
knoxbuild/props.py puts headstones down), only on maps of region "ru".

The pieces come from Project Russia Tiles, so the mod passes (`mod=True`) only
when it is installed and the setting resolves on. Without it a bus stop gets a
vanilla bench and the rest is skipped: the vanilla set has no equivalent of a
Russian shelter, signal or pole. Sprite choices were read off contact sheets
of the mod (docs/RUSSIA_TILE_SURVEY.md); which way each faces was read by eye,
not decoded, and has not been checked in game.

The OSM features are read from the download beside the map, like
street_context._points_of_use. A map downloaded before the street filters
existed simply has none of them, and gets nothing here.
"""
from __future__ import annotations

import math
import os
import random

import numpy as np

from generator import osm
from generator import pz_colors as C

from . import catalog
from .bitmaps import read_rgb, same_colour
from .props import (CEMETERY_BENCH_N, CEMETERY_BENCH_W, _blocked_mask, _write_lots)

LAYER = "Furniture"
ASPHALT = (C.DARK_ASPHALT, C.MEDIUM_ASPHALT, C.LIGHT_ASPHALT, C.DARKEST_ASPHALT)
POLE_EVERY_M = 45.0
MAX_POLES = 8000
KIOSK_REACH = 6
# Sprites (index into the sheet), read by eye from contact sheets.
SHELTER_W, SHELTER_N, SHELTER_NW = 0, 1, 2     # RUS_Road_Stop_01: side, back, corner
BUS_SIGN = {"x": 20, "y": 21}                  # road along x / along y
LIGHT = {"x": 13, "y": 22}                     # RUS_russian_SVETOFOR
POLE = 84                                      # RUS_Street_LEP_01: wooden pole
TRANSFORMER = 104                              # RUS_Street_LEP_01: ground transformer
# Dbarrier: post with its boom. Arm lies across the road, so a road running along
# x has its posts north and south of it.
BOOM = {"north": 71, "south": 56, "west": 64, "east": 63}
CHECK_INSET = 26             # tiles in from the map edge: where a road is stopped
CHECK_MIN_WIDTH, CHECK_MAX_WIDTH = 5, 24
CHECK_MAX, CHECK_APART = 8, 40
CHECK_GAP = 3                # the open lane, a boom across it
RED_WHITE_BLOCKS = (48, 49, 50, 51)      # RUS_Street_01: striped concrete blocks
TYRES = (28, 29, 30)
RUBBLE = (72, 73, 76, 77)
QUARANTINE = {"x": (64, 65), "y": (72, 73)}   # RUS_SignCity: КАРАНТИН ПРОЕЗД ЗАПРЕЩЕН, two tiles
CHIMNEY_STOREYS = 4
CHIMNEYS = (0, 1, 4, 5, 8, 9, 12, 13, 16, 17, 20, 21, 24, 25, 28, 29)   # RUS_Street_03


def _obj(role: str, index: int) -> str | None:
    sprites = catalog.RUS_OBJECTS.get(role) or []
    return sprites[index] if 0 <= index < len(sprites) else None


def _sheet(role: str, sheet_index: int) -> str | None:
    """The sprite named `<sheet>_<index>` of a role, or None if the catalog lacks it."""
    for name in catalog.RUS_OBJECTS.get(role) or []:
        if name.endswith("_%03d" % sheet_index):
            return name
    return None


def load_features(out_dir: str, info: dict, map_name: str, proj) -> list:
    """The street features of the map's OSM download, as (kind, tags, [(x, y)] px)."""
    cache = (os.path.join(out_dir, info["osm_cache"]) if info.get("osm_cache")
             else osm.cache_path(out_dir, map_name))
    bbox = info.get("bbox") or {}
    wanted = (tuple(info["osm_bbox"]) if info.get("osm_bbox")
              else (bbox.get("south"), bbox.get("west"), bbox.get("north"), bbox.get("east")))
    out = []
    for feat in osm.load_cache(cache, wanted, filters=None) or []:
        t = feat.tags
        if not feat.geometry or not (osm.is_ru_street_only(t, feat.kind)
                                     or t.get("shop") == "kiosk"
                                     or t.get("building") == "boiler_house"):
            continue
        pts = [feat.geometry[0]] if feat.kind == "node" else (
            feat.geometry if feat.kind == "way" else [])
        px = [proj.to_px(lat, lon) for lat, lon in pts]
        if px:
            out.append((feat.kind, t, px))
    return out


class _Grid:
    """Free ground, the road next to a spot, and the tiles put down so far."""

    def __init__(self, ground: np.ndarray, occupied: np.ndarray):
        self.h, self.w = ground.shape[:2]
        # A pavement is somewhere to stand a shelter or a sign; only the
        # carriageway and water are refused (props.ROAD lumps them together).
        self.blocked = ((_blocked_mask(ground) & ~same_colour(ground, C.PALE_CONCRETE))
                        | occupied[:self.h, :self.w])
        self.road = np.zeros((self.h, self.w), dtype=bool)
        for colour in ASPHALT:
            self.road |= same_colour(ground, colour)
        self.tiles: list = []
        self.occupied = occupied[:self.h, :self.w].copy()
        self.used = np.zeros((self.h, self.w), dtype=bool)

    def put_on_road(self, x: int, y: int, tile: str | None, layer: str = LAYER) -> bool:
        """Like put, but the carriageway is allowed: a checkpoint stands on one."""
        if (tile is None or not (0 <= x < self.w and 0 <= y < self.h)
                or self.occupied[y, x] or self.used[y, x]):
            return False
        self.used[y, x] = self.blocked[y, x] = True
        self.tiles.append((x, y, 0, layer, tile))
        return True

    def free(self, x: int, y: int) -> bool:
        return 0 <= x < self.w and 0 <= y < self.h and not self.blocked[y, x]

    def put(self, x: int, y: int, tile: str | None, z: int = 0, layer: str = LAYER) -> bool:
        if tile is None or not self.free(x, y):
            return False
        self.blocked[y, x] = True
        self.tiles.append((x, y, z, layer, tile))
        return True

    def spot(self, x: int, y: int, reach: int = 4):
        """The nearest free tile to (x, y), nearest first."""
        for r in range(reach + 1):
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    if max(abs(dx), abs(dy)) == r and self.free(x + dx, y + dy):
                        return x + dx, y + dy
        return None

    def road_side(self, x: int, y: int, reach: int = 8):
        """(dx, dy) towards the nearest carriageway along an axis, or None."""
        best = None
        for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            for n in range(1, reach + 1):
                px, py = x + dx * n, y + dy * n
                if not (0 <= px < self.w and 0 <= py < self.h):
                    break
                if self.road[py, px]:
                    if best is None or n < best[0]:
                        best = (n, dx, dy)
                    break
        return None if best is None else (best[1], best[2])

    def road_axis(self, x: int, y: int) -> str | None:
        """"x" if the carriageway at (x, y) runs along x, "y" along y."""
        def run(dx, dy):
            n = 0
            while n < 12 and 0 <= x + dx * (n + 1) < self.w and 0 <= y + dy * (n + 1) < self.h \
                    and self.road[y + dy * (n + 1), x + dx * (n + 1)]:
                n += 1
            return n
        ax, ay = run(1, 0) + run(-1, 0), run(0, 1) + run(0, -1)
        if ax == ay == 0:
            return None
        return "x" if ax >= ay else "y"

    def edge(self, x: int, y: int, dx: int, dy: int, reach: int = 12):
        """The first non-road tile from (x, y) going (dx, dy), through the carriageway."""
        px, py = x, y
        for _ in range(reach):
            px, py = px + dx, py + dy
            if not (0 <= px < self.w and 0 <= py < self.h):
                return None
            if not self.road[py, px]:
                return px, py
        return None


def _bus_stop(g: _Grid, x: int, y: int, mod: bool) -> bool:
    spot = g.spot(x, y)
    if spot is None:
        return False
    x, y = spot
    side = g.road_side(x, y)
    if side is None:
        return False
    dx, dy = side
    if not mod:
        pair = CEMETERY_BENCH_W if dx else CEMETERY_BENCH_N
        run = [(x, y + k) if dx else (x + k, y) for k in range(2)]
        if all(g.free(a, b) for a, b in run):
            for (a, b), tile in zip(run, pair):
                g.put(a, b, tile)
            return True
        return False
    back, wall = _sheet("rus_bus_stop", SHELTER_N), _sheet("rus_bus_stop", SHELTER_W)
    corner = _sheet("rus_bus_stop", SHELTER_NW)
    if None in (back, wall, corner):
        return False
    # Three panels along the road with their backs away from it. Every sprite
    # is an N or W edge, so with the road to the north or west the back panels
    # go on the next row or column, the edge of this one facing away.
    if dy:
        row = y if dy > 0 else y + 1
        run = [(x + k, row) for k in range(3)]
        sign = (x + 3, row)
    else:
        col = x if dx > 0 else x + 1
        run = [(col, y + k) for k in range(3)]
        sign = (col, y + 3)
    if not all(g.free(a, b) for a, b in run):
        return False
    for k, (a, b) in enumerate(run):
        g.put(a, b, corner if k == 0 and (dy > 0 or dx > 0) else (back if dy else wall))
    g.put(*sign, _sheet("rus_bus_stop", BUS_SIGN["y" if dy else "x"]))
    return True


def _light(g: _Grid, x: int, y: int) -> bool:
    spot = g.spot(x, y, 3)
    if spot is None:
        return False
    axis = g.road_axis(*spot)
    return g.put(*spot, _sheet("rus_traffic_light", LIGHT.get(axis or "x")))


def _crossing(g: _Grid, x: int, y: int) -> bool:
    axis = g.road_axis(x, y)
    if axis is None or not g.road[min(y, g.h - 1), min(x, g.w - 1)]:
        return False
    # Posts either side of the carriageway, across the road from each other.
    a, b = ((0, -1), (0, 1)) if axis == "x" else ((-1, 0), (1, 0))
    names = ("north", "south") if axis == "x" else ("west", "east")
    first = g.edge(x, y, *a)
    second = g.edge(x, y, *b)
    if first is None or second is None:
        return False
    ok = g.put(*first, _sheet("rus_crossing_barrier", BOOM[names[0]]))
    return g.put(*second, _sheet("rus_crossing_barrier", BOOM[names[1]])) or ok


def _poles(g: _Grid, line: list, spacing: float, rng: random.Random) -> int:
    n, d = 0, spacing * rng.random()      # d: distance to the next pole
    for (x0, y0), (x1, y1) in zip(line, line[1:]):
        seg = math.hypot(x1 - x0, y1 - y0)
        while d <= seg:
            t = d / seg
            spot = g.spot(int(round(x0 + (x1 - x0) * t)), int(round(y0 + (y1 - y0) * t)), 1)
            if spot and g.put(*spot, _sheet("rus_power_line", POLE)):
                n += 1
            d += spacing
        d -= seg
    return n


def _centre(px: list):
    return (int(round(sum(p[0] for p in px) / len(px))),
            int(round(sum(p[1] for p in px) / len(px))))


def _chimney(g: _Grid, x: int, y: int, rng: random.Random) -> bool:
    spot = g.spot(x, y, 3)
    if spot is None:
        return False
    names = [n for n in (_sheet("rus_chimney", i) for i in CHIMNEYS) if n]
    if not names:
        return False
    name = rng.choice(names)
    g.blocked[spot[1], spot[0]] = True
    for z in range(CHIMNEY_STOREYS):
        g.tiles.append((spot[0], spot[1], z, LAYER, name))
    return True


def _kiosk(g: _Grid, x: int, y: int) -> bool:
    walls = catalog.RUS_SPECIAL_WALLS.get("kiosk")
    if not walls:
        return False
    t = walls[0]["entry"]["tiles"]
    for r in range(KIOSK_REACH + 1):
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if max(abs(dx), abs(dy)) != r:
                    continue
                ox, oy = x + dx, y + dy
                cells = [(ox + i, oy + j) for i in range(3) for j in range(3)]
                if not all(g.free(a, b) for a, b in cells):
                    continue
                plan = {(0, 0): t["NorthWest"], (2, 2): t["SouthEast"],
                        (1, 0): t["NorthWindow"], (0, 1): t["WestWindow"],
                        (2, 0): t["WestWindow"], (2, 1): t["West"],
                        (0, 2): t["North"], (1, 2): t["NorthDoor"]}
                for (i, j), tile in plan.items():
                    g.put(ox + i, oy + j, tile)
                return True
    return False


def _entrances(g: _Grid) -> list:
    """Roads that run off the map, as (side, line, first, last): where each
    crosses a line CHECK_INSET tiles in from the edge. Widest first, no two
    close together."""
    found = []
    for side in "WENS":
        line = (CHECK_INSET if side in "WN" else (g.w if side in "WE" else g.h) - 1 - CHECK_INSET)
        across = g.h if side in "WE" else g.w
        if not 0 <= line < (g.w if side in "WE" else g.h):
            continue
        t = 0
        while t < across:
            if not (g.road[t, line] if side in "WE" else g.road[line, t]):
                t += 1
                continue
            start = t
            while t < across and (g.road[t, line] if side in "WE" else g.road[line, t]):
                t += 1
            if CHECK_MIN_WIDTH <= t - start <= CHECK_MAX_WIDTH:
                found.append((t - start, side, line, start, t - 1))
    found.sort(reverse=True)
    chosen: list = []
    for width, side, line, a, b in found:
        mid = (a + b) // 2
        if any(s == side and abs(m - mid) < CHECK_APART for s, m in [(c[0], (c[2] + c[3]) // 2) for c in chosen]):
            continue
        chosen.append((side, line, a, b))
        if len(chosen) == CHECK_MAX:
            break
    return chosen


def _checkpoint(g: _Grid, side: str, line: int, a: int, b: int, rng: random.Random) -> bool:
    """A quarantine checkpoint across one road: a line of striped concrete
    blocks the whole width but for a lane with a boom across it, tyres and
    rubble in front of it, and a КАРАНТИН board on the verge."""
    horizontal = side in "WE"                 # the road runs along x, the line along y
    inward = 1 if side in "WN" else -1

    def at(t: int, k: int = 0):               # t across the road, k steps in from the line
        return (line + k * inward, t) if horizontal else (t, line + k * inward)

    mid = (a + b) // 2
    gap = range(mid - CHECK_GAP // 2, mid + CHECK_GAP // 2 + 1)
    blocks = [_sheet("rus_street_clutter", i) for i in RED_WHITE_BLOCKS]
    tyres = [_sheet("rus_street_clutter", i) for i in TYRES]
    rubble = [_sheet("rus_street_clutter", i) for i in RUBBLE]
    posts = ("north", "south") if horizontal else ("west", "east")
    if None in blocks or None in tyres or None in rubble:
        return False
    placed = 0
    for t in range(a, b + 1):
        if t == gap.start - 1:
            tile = _sheet("rus_crossing_barrier", BOOM[posts[0]])
        elif t == gap.stop:
            tile = _sheet("rus_crossing_barrier", BOOM[posts[1]])
        elif t in gap:
            continue
        else:
            tile = rng.choice(blocks)
        placed += g.put_on_road(*at(t), tile)
    # In front of the line, on the side the traffic comes from.
    for t in (a, b, gap.start - 2, gap.stop + 1):
        if a <= t <= b and rng.random() < 0.7:
            g.put_on_road(*at(t, -1), rng.choice(tyres))
    for t in rng.sample(range(a, b + 1), min(3, b - a + 1)):
        g.put_on_road(*at(t, -2), rng.choice(rubble))
    # The board stands on the verge beside the road, a few tiles before the line.
    first, second = (_sheet("rus_sign_direction", i) for i in QUARANTINE["x" if horizontal else "y"])
    for t in (a - 1, b + 1):
        x, y = at(t, -4)
        spot = g.spot(x, y, 2)
        if spot and first and second:
            nx, ny = (spot[0], spot[1] + 1) if horizontal else (spot[0] + 1, spot[1])
            if g.free(*spot) and g.free(nx, ny):
                g.put(*spot, first)
                g.put(nx, ny, second)
                break
    return placed > 0


def place_ru_street(out_dir: str, map_name: str, bdir: str, occupied: np.ndarray,
                    feats: list, metres_per_tile: float, mod: bool,
                    seed: int = 0x5AFE) -> tuple[list, dict]:
    """Lay the street furniture down. Returns (placements, counts)."""
    counts = {"bus_stops": 0, "lights": 0, "crossings": 0, "poles": 0,
              "transformers": 0, "chimneys": 0, "kiosks": 0, "checkpoints": 0}
    bmp = os.path.join(out_dir, f"{map_name}.bmp")
    if not os.path.exists(bmp) or (not feats and not mod):
        return [], counts
    g = _Grid(read_rgb(bmp), occupied)
    rng = random.Random(seed)
    spacing = max(4.0, POLE_EVERY_M / max(0.05, metres_per_tile))
    for kind, tags, px in feats:
        x, y = _centre(px)
        if kind == "node" and tags.get("highway") == "bus_stop":
            counts["bus_stops"] += _bus_stop(g, x, y, mod)
        elif not mod:
            continue
        elif kind == "node" and tags.get("highway") == "traffic_signals":
            counts["lights"] += _light(g, x, y)
        elif kind == "node" and tags.get("railway") == "level_crossing":
            counts["crossings"] += _crossing(g, x, y)
        elif tags.get("power") == "minor_line" and kind == "way":
            if counts["poles"] < MAX_POLES:
                counts["poles"] += _poles(g, px, spacing, rng)
        elif tags.get("power") == "substation":
            spot = g.spot(x, y, 2)
            if spot and g.put(*spot, _sheet("rus_power_line", TRANSFORMER)):
                counts["transformers"] += 1
        elif tags.get("man_made") == "chimney" or tags.get("building") == "boiler_house":
            counts["chimneys"] += _chimney(g, x, y, rng)
        elif tags.get("shop") == "kiosk":
            counts["kiosks"] += _kiosk(g, x, y)
    if mod:
        for entrance in _entrances(g):
            counts["checkpoints"] += _checkpoint(g, *entrance, rng)
    if not g.tiles:
        return [], counts
    for x, y, *_ in g.tiles:
        occupied[y, x] = True
    return _write_lots(bdir, map_name, "rustreet", g.tiles), counts
