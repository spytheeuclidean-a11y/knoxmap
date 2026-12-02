"""Dacha plots on allotment and garden land (Russian maps, overhaul step 9).

A dacha settlement is a grid of small fenced plots on dirt lanes, each with a
hut, raised beds, a drying line, a water barrel and a gate. Allotment land used
to be plain grass. Mod tiles (a plywood or sheet hut, a woodpile) are used when
Project Russia Tiles is in use, the game's own timber wall otherwise.

Not placed: the greenhouse and the polytunnel. Their sprite layouts are not
decoded (docs/RUSSIA_TILE_SURVEY.md), so there is no wall set to trust.
"""
from __future__ import annotations

import math
import random

from shapely.geometry import box

from generator import pz_colors as C

PLOT_W = 12
PLOT_H = 10
LANE = 1                      # a dirt row between two rows of plots
HUT = 3                       # a hut is HUT x HUT tiles
MAX_PLOTS = 4000


def mod_woodpiles() -> list[dict] | None:
    """The mod's two woodpile kinds as {facing: tile}, when Project Russia Tiles is in use."""
    from . import catalog as K
    from .layout import _project_russia_ready

    kinds = [K.FURNITURE.get(f"rus_woodpile_{i}") for i in (0, 1)]
    if not _project_russia_ready() or not all(kinds):
        return None
    return [{f: t["0,0"] for f, t in kind.items()} for kind in kinds]


def _hut_walls(rng: random.Random, mods: bool) -> dict:
    """The tile names of one hut's wall set: West, North, NorthWest, SouthEast, windows, doors."""
    from . import catalog as K

    sets = []
    if mods:
        sets = [w["entry"]["tiles"] for g in ("hut", "sheet") for w in K.RUS_SPECIAL_WALLS.get(g, ())]
    if not sets:
        timber = next(s for s in K.HOUSE_STYLES if s["name"] == "timber")
        sets = [timber["exterior"]["tiles"]]
    return rng.choice(sets)


def _hut(x0: int, y0: int, walls: dict) -> tuple:
    """A structure item for yards.pack_roofed_structures: a HUT-square box, door to the south."""
    n = HUT
    tiles = []
    for i in range(n):
        tiles.append((i, 0, 0, "Walls", walls["NorthWindow" if i == n // 2 else "North"]))
        tiles.append((i, n, 0, "Walls", walls["NorthDoor" if i == n // 2 else "North"]))
    for j in range(n):
        tiles.append((0, j, 0, "Walls", walls["West"]))
        tiles.append((n, j, 0, "Walls", walls["West"]))
    tiles = [t for t in tiles if t[:2] != (0, 0)] + [(0, 0, 0, "Walls", walls["NorthWest"])]
    tiles.append((n, n, 0, "Walls", walls["SouthEast"]))
    return (x0, y0, n, n, tiles, "FlatTop", "Three")


def plot_boxes(shape, free, limit: int = MAX_PLOTS) -> list[tuple[int, int]]:
    """Top-left corners of whole plots inside `shape` with every tile free."""
    minx, miny, maxx, maxy = shape.bounds
    out = []
    y = math.ceil(miny) + 1
    while y + PLOT_H <= maxy - 1 and len(out) < limit:
        x = math.ceil(minx) + 1
        while x + PLOT_W <= maxx - 1:
            if shape.contains(box(x, y, x + PLOT_W, y + PLOT_H)) and all(
                    free(i, j) for j in range(y, y + PLOT_H) for i in range(x, x + PLOT_W)):
                out.append((x, y))
            x += PLOT_W
        y += PLOT_H + LANE
    return out


def dress_dachas(shapes, free, paint, setveg, fences: list, structures: list,
                 lights: list | None, woodpiles: list | None, mods: bool) -> int:
    """Lay out plots on each shape. Returns how many. `free`, `paint` (ground, claims the tile) and `setveg`
    (the vegetation bitmap) are yards.paint_paths'; fences, structures and lights are its outputs."""
    count = 0
    for shape in shapes:
        for x0, y0 in plot_boxes(shape, free):
            rng = random.Random((x0 * 73856093) ^ (y0 * 19349663) ^ 0xDAC4A)
            for i in range(x0, x0 + PLOT_W):
                for j in range(y0, y0 + PLOT_H):
                    paint(i, j, C.MEDIUM_GRASS)
                if free(i, y0 + PLOT_H):
                    paint(i, y0 + PLOT_H, C.DIRT)
            # A low fence all round, a gate in the middle of the side to the lane.
            ring = [(x0, y0), (x0 + PLOT_W, y0), (x0 + PLOT_W, y0 + PLOT_H),
                    (x0, y0 + PLOT_H), (x0, y0)]
            fences.append((ring, "short_wooden", [(x0 + PLOT_W // 2, y0 + PLOT_H)]))
            # The hut in the back corner, its door to the garden.
            hx, hy = (x0 + 1, y0 + 1) if rng.random() < 0.5 else (x0 + PLOT_W - HUT - 1, y0 + 1)
            structures.append(_hut(hx, hy, _hut_walls(rng, mods)))
            for i in range(hx - 1, hx + HUT + 1):
                for j in range(hy - 1, hy + HUT + 2):
                    paint(i, j, C.DIRT)       # inside the plot, so free until now
            if lights is not None and woodpiles and rng.random() < 0.5:
                lights.append((hx + HUT + (1 if hx < x0 + PLOT_W // 2 else -HUT - 2), hy, 0,
                               "Furniture", woodpiles[rng.randrange(2)]["S"]))
            # Two raised beds side by side, soil in a frame.
            bed_y = y0 + 5
            for bed_x in (x0 + 1, x0 + 6):
                _bed(bed_x, bed_y, 4, 3, paint, setveg)
            # A drying line and a water barrel along the lane side.
            for k in range(5):
                setveg(x0 + 1 + k, y0 + PLOT_H - 1, (C.LINE_X0, C.LINE_XM, C.LINE_XM, C.LINE_XM,
                                                  C.LINE_X1)[k])
            setveg(x0 + PLOT_W - 2, y0 + PLOT_H - 2, C.BIN)
            count += 1
    return count


def _bed(x0: int, y0: int, bw: int, bh: int, paint, setveg) -> None:
    """The editor's planter, stretched: frame pieces by map direction, soil inside."""
    for j in range(bh):
        for i in range(bw):
            col = "W" if i == 0 else "E" if i == bw - 1 else "M"
            row = "N" if j == 0 else "S" if j == bh - 1 else "M"
            paint(x0 + i, y0 + j, C.DIRT)
            setveg(x0 + i, y0 + j, _FRAME[col, row])


_FRAME = {("W", "N"): C.BED_NW, ("W", "M"): C.BED_W, ("W", "S"): C.BED_SW,
          ("M", "N"): C.BED_N, ("M", "M"): C.BED_SOIL, ("M", "S"): C.BED_S,
          ("E", "N"): C.BED_NE, ("E", "M"): C.BED_E, ("E", "S"): C.BED_SE}
