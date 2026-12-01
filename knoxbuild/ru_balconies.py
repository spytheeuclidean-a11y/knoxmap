"""Russian balconies that jut out of the facade (region "ru").

A Soviet block of up to eight storeys carries slab balconies standing out from the
wall, one above another in columns, on a few of the flats. The layout's own balconies
are cut into the building, so these are laid outside it as tile-only lots, the way a
bridge is: a concrete floor tile on each storey from the second up, with a black metal
rail on its three open sides. A balcony hangs off a street-facing (south or east) wall,
three tiles wide, centred on a window of the storey above the ground, and only on plain
wall with no door below it.
"""
from __future__ import annotations

import os
import random
import re
from dataclasses import dataclass

import numpy as np

from . import catalog
from .props import _write_lots

MIN_LEVELS = 3
LOGGIA_FROM = 9           # nine storeys and up have the layout's own loggias instead
COLUMN_APART = 4          # tiles between the centres of two columns
DECK_WIDE = 3
# What a lived-in balcony holds: about half of them hold one or two things, on
# the two side tiles (the middle one is the door's). Boxes, chairs and little
# tables are common, a bin or a battered box rarer, a barbecue the odd one.
PROP_SHARE = 0.5
PROP_BOXES = ("trashcontainers_01_024", "trashcontainers_01_026", "furniture_storage_02_017")
PROP_TABLE = "furniture_tables_high_01_014"
PROP_TRASH = ("trashcontainers_01_20", "trashcontainers_01_026")
PROP_GRILL = "appliances_cooking_01_035"
# garden chairs by the way they face: furniture_seating_outdoor_01_016 E, _017 S
PROP_CHAIR = {"S": "furniture_seating_outdoor_01_017", "E": "furniture_seating_outdoor_01_016"}
RAIL_W, RAIL_N = "fencing_01_002", "fencing_01_001"
# Fronts: (weight, low wall W/N tiles, glass W/N tiles on top of it or None). The low walls
# are walls_exterior_house_low_01 (rust red, blue-grey); the glass is the tall white window.
LOW = "walls_exterior_house_low_01_%03d"

WHITE = ("fixtures_windows_white_016", "fixtures_windows_white_017")   # tall; wall variant 9
METAL = ("fixtures_windows_metal_010", "fixtures_windows_metal_011")     # tall; wall variant 6
# The balcony door: wooden with glass panes, a tan one, a black one (West, North, WestOpen, NorthOpen).
DOORS = (("fixtures_doors_02", 4), ("fixtures_doors_01", 16), ("fixtures_doors_01", 20))
CANOPY = "blends_street_01_64"      # grey tarmac-coloured slab
FLOORS = ("concrete", "tile_grey", "office_grey")
# each tile layer holds one tile a square, so the wall, the glass and the corner posts that
# meet on one square go on separate layers


def _door(index: int) -> dict:
    sheet, n = DOORS[index]
    return {k: f"{sheet}_{n + i:03d}" for i, k in enumerate(("West", "North", "WestOpen", "NorthOpen"))}


@dataclass(frozen=True)
class Style:
    """One balcony front: the (West, North) wall pieces of its front and of its two sides, the
    (West, North) pieces laid over them (glazing) or None, and the corner post tiles."""
    front: tuple
    side: tuple
    front_top: tuple | None = None
    side_top: tuple | None = None
    post: tuple = ()


def _fence(name: str) -> tuple:
    from .fences import STYLES
    f = STYLES[name]
    return "fencing_01_%03d" % f["west1"], "fencing_01_%03d" % f["north1"]


def _house(style: str) -> dict:
    from . import catalog as C
    return next(h for h in C.HOUSE_STYLES if h["name"] == style)["exterior"]["tiles"]


def _front(rng) -> Style:
    """The front of one balcony column, one of five looks (weights in the table)."""
    metal = _fence("black_metal")
    grey_panel = (LOW % 24, LOW % 25)

    def cut(name, variant):
        t = _house(name)
        return t[f"WestWindow{variant}"], t[f"NorthWindow{variant}"]

    def solid(name):
        t = _house(name)
        return t["West"], t["North"]

    stucco, brick, render = _house("stucco"), _house("brick"), _house("render")
    looks = (
        (3, Style(metal, metal)),                                  # open black rail
        (2, Style(grey_panel, grey_panel, metal, metal)),          # grey panel under a rail
        (2, Style(cut("stucco", 9), solid("stucco"), WHITE, None,
                  (stucco["SouthEast"],))),                        # glazed front, solid sides
        (3, Style(cut("brick", 9), cut("brick", 9), WHITE, WHITE,
                  (brick["SouthEast"],))),                         # glazed all round
        (1, Style(cut("render", 6), solid("render"), METAL, None,
                  (render["SouthEast"],))),                        # closed box, a window in front
    )
    return rng.choices([look for _w, look in looks], [w for w, _look in looks])[0]


def _floors(tbx_path: str):
    """(inside grid, [floor text, ...]) of a building, or None."""
    try:
        with open(tbx_path, encoding="utf-8") as f:
            parts = f.read().split("<floor>")[1:]
    except OSError:
        return None
    grid_text = re.search(r"<rooms>(.*?)</rooms>", parts[0], re.S) if parts else None
    if not grid_text:
        return None
    grid = [[int(v) for v in r.strip().strip(",").split(",")]
            for r in grid_text.group(1).strip().splitlines() if r.strip()]
    return grid, parts


def _objects(floor: str, kind: str):
    for m in re.finditer(r'type="%s"[^>]*? x="(\d+)" y="(\d+)" dir="([NW])"' % kind, floor):
        yield int(m.group(1)), int(m.group(2)), m.group(3)


def _roof_tile(path: str) -> str | None:
    """The flat-roof tile a building file lays on its roof, so a balcony's ceiling matches it."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    top = re.search(r'RoofTop="(\d+)"', text)
    entries = re.findall(r'<tile_entry category="[^"]+">(.*?)</tile_entry>', text, re.S)
    if not top or int(top.group(1)) > len(entries):
        return None
    found = re.search(r'enum="West1" tile="([^"]+)"', entries[int(top.group(1)) - 1])
    return found.group(1) if found else None


def _clear_doorways(text: str, doors: list) -> str:
    """Take away the furniture standing on the two squares inside each balcony door, so a
    player can walk out. A piece is dropped whole, however many squares it covers."""
    from .buildtiles import parse_tbx
    b = parse_tbx(text)
    parts = text.split("<floor>")
    for z, x, y, d, _k in doors:
        step = (0, -1) if d == "N" else (-1, 0)
        want = {(x + step[0] * i, y + step[1] * i) for i in (1, 2)}
        for o in b.floors[z].objects:
            if o.get("type") != "furniture":
                continue
            idx = int(o.get("FurnitureTiles", -1))
            if not 0 <= idx < len(b.furniture) or b.furniture[idx]["layer"].startswith(("Wall", "Roof")):
                continue
            cells = {(int(o["x"]) + dx, int(o["y"]) + dy)
                     for dx, dy, _n in b.furniture[idx]["orients"].get(o.get("orient", "N"), [])}
            if cells & want:
                parts[z + 1] = re.sub(
                    r'\s*<object type="furniture"[^>]*? x="%s" y="%s"[^>]*FurnitureTiles="%d"[^>]*/>|'
                    r'\s*<object type="furniture"[^>]*FurnitureTiles="%d"[^>]*? x="%s" y="%s"[^>]*/>'
                    % (o["x"], o["y"], idx, idx, o["x"], o["y"]), "", parts[z + 1], count=1)
    return "<floor>".join(parts)


def _glass_doors(path: str, doors: list) -> None:
    """Make each (floor, x, y, dir, door set) window of the building file a glass door."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    nl = chr(10)
    first = text.count("</tile_entry>") + 1
    sets = sorted({d[4] for d in doors})
    entries = ""
    for k in sets:
        tiles = "".join(f'  <tile enum="{e}" tile="{v}"/>' + nl for e, v in _door(k).items())
        entries += ' <tile_entry category="doors">' + nl + tiles + " </tile_entry>" + nl
    last = text.rindex("</tile_entry>") + len("</tile_entry>" + nl)
    parts = text.split("<floor>")
    for z, x, y, d, k in doors:
        parts[z + 1] = re.sub(
            r'<object type="window"[^>]*? x="%d" y="%d" dir="%s"[^>]*/>' % (x, y, d),
            f'<object type="door" FrameTile="{catalog.DOOR_FRAME}" x="{x}" y="{y}" '
            f'dir="{d}" Tile="{first + sets.index(k)}"/>', parts[z + 1], count=1)
    text = "<floor>".join(parts)
    text = _clear_doorways(text, doors)
    last = text.rindex("</tile_entry>") + len("</tile_entry>" + nl)
    text = text[:last] + entries + text[last:]
    used = "".join(f" {first + i}" for i in range(len(sets)))
    text = re.sub(r"(<used_tiles>[^<]*)(</used_tiles>)", lambda m: m.group(1) + used + m.group(2),
                  text, count=1)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def balcony_props(rng: random.Random, face: str) -> list[tuple[int, str]]:
    """(side, tile) for what stands on one balcony deck: side 0 or 2 of its three tiles. Often
    nothing; never the middle tile, which is the door's."""
    if rng.random() >= PROP_SHARE:
        return []
    sides = rng.sample((0, 2), 2)
    roll = rng.random()
    if roll < 0.03:
        return [(sides[0], PROP_GRILL)]
    if roll < 0.20:
        return [(sides[0], rng.choice(PROP_TRASH))]
    kinds = ["box", "chair", "table"]
    first = rng.choice(kinds)
    tile = {"box": lambda: rng.choice(PROP_BOXES), "chair": lambda: PROP_CHAIR[face],
            "table": lambda: PROP_TABLE}
    out = [(sides[0], tile[first]())]
    if rng.random() < 0.35:
        out.append((sides[1], PROP_CHAIR[face] if first == "table" else tile[rng.choice(kinds)]()))
    return out


def place_ru_balconies(bdir: str, map_name: str, rows: list[dict], width: int, height: int,
                       seed: int = 0, edit: bool = True) -> tuple[list, dict]:
    """(lot placements, counts). Needs no mod: the tiles are the game's own. With `edit` the
    windows the balconies open off are made glass doors in the building files."""
    counts = {"balconies": 0}
    blocks = [r for r in rows if r.get("kind") == "apartment"
              and MIN_LEVELS <= int(r.get("levels") or 0) < LOGGIA_FROM]
    taken = np.zeros((height, width), dtype=bool)          # every building's footprint
    for r in rows:
        x, y, w, h = (int(r[k]) for k in ("tile_x", "tile_y", "width", "height"))
        taken[max(0, y):max(0, y + h), max(0, x):max(0, x + w)] = True
    tiles: list = []
    deck_all: set = set()
    for row in blocks:
        path = os.path.join(bdir, row["file"])
        found = _floors(path)
        if found is None:
            continue
        grid, floors = found
        gh, gw = len(grid), len(grid[0])
        tx, ty, levels = int(row["tile_x"]), int(row["tile_y"]), int(row["levels"])
        if len(floors) < 2:
            continue

        def inside(x, y):
            return 0 <= x < gw and 0 <= y < gh and grid[y][x] != 0

        doors = {(x, y, d) for x, y, d in _objects(floors[0], "door")}
        doors_made: list = []
        rng = random.Random(seed ^ (tx * 2246822519) ^ (ty * 3266489917))
        # one look, door and floor for the whole building, as a block's balconies are alike
        parity = rng.randrange(2)       # which of the two rows of alternate windows
        look = _front(rng)
        door_set = rng.randrange(len(DOORS))
        floor_tile = catalog.EXTRA_FLOORS[rng.choice(FLOORS)]
        roof_tile = _roof_tile(path) or floor_tile
        for face, edge, step in (("S", "N", (1, 0)), ("E", "W", (0, 1))):
            # the street-facing windows of the first storey above the ground
            spots = sorted((x, y) for x, y, d in _objects(floors[1], "window") if d == edge
                           and (not inside(x, y) and inside(x, y - 1) if face == "S"
                                else not inside(x, y) and inside(x - 1, y)))
            last = None
            for n, (x, y) in enumerate(spots):
                along = x if face == "S" else y
                if last is not None and along - last < COLUMN_APART:
                    continue
                if n % 2 != parity:         # a balcony every second window, as a Soviet block has
                    continue
                deck = [(x + step[0] * k, y + step[1] * k) for k in range(-1, DECK_WIDE - 1)]
                # plain, straight wall: every deck tile on the outside of an inside tile,
                # clear of the doors below, and of every building and the map edge
                if face == "S":
                    wall = all(not inside(a, b) and inside(a, b - 1) for a, b in deck)
                    rail = [(a, b + 1) for a, b in deck]
                else:
                    wall = all(not inside(a, b) and inside(a - 1, b) for a, b in deck)
                    rail = [(a + 1, b) for a, b in deck]
                if not wall or any((a, b, edge) in doors for a, b in deck):
                    continue
                if any((a + dx, b + dy, edge) in doors for a, b in deck
                       for dx, dy in ((step[0], step[1]), (-step[0], -step[1]))):
                    continue
                world = [(tx + a, ty + b) for a, b in deck + rail]
                if any(not (0 <= a < width and 0 <= b < height) or taken[b, a] or (a, b) in deck_all
                       for a, b in world):
                    continue
                last = along
                (a0, b0), (a1, b1) = deck[0], deck[-1]
                column = 0
                for z in range(1, min(levels, len(floors))):
                    # a flat opens onto its balcony through its window, which becomes a door
                    if (x, y, edge) not in {(i, j, k) for i, j, k in _objects(floors[z], "window")}:
                        continue
                    column += 1
                    doors_made.append((z, x, y, edge, door_set))
                    for a, b in deck:
                        tiles.append((tx + a, ty + b, z, "Floor", floor_tile))
                    # its own dice, so the looks and doors above draw what they always drew
                    stuff = random.Random(f"{seed}:{tx}:{ty}:{x}:{y}:{z}:props")
                    for side, prop in balcony_props(stuff, face):
                        tiles.append((tx + deck[side][0], ty + deck[side][1], z, "Furniture", prop))
                        counts["props"] = counts.get("props", 0) + 1
                    # on a south face the front is the north-edge piece and the sides the west-edge
                    # ones; on an east face the other way round
                    fi, si = (1, 0) if face == "S" else (0, 1)
                    if face == "S":
                        cells = [(a, b + 1) for a, b in deck], [(a0, b0), (a1 + 1, b1)]
                        spots = [(a0, b0 + 1), (a1 + 1, b0 + 1)]
                    else:
                        cells = [(a + 1, b) for a, b in deck], [(a0, b0), (a1, b1 + 1)]
                        spots = [(a0 + 1, b0), (a0 + 1, b1 + 1)]
                    for part, layer_tiles, layer in (
                            (cells[0], (look.front, look.front_top), fi),
                            (cells[1], (look.side, look.side_top), si)):
                        for a, b in part:
                            tiles.append((tx + a, ty + b, z, "Furniture", layer_tiles[0][layer]))
                            if layer_tiles[1]:
                                tiles.append((tx + a, ty + b, z, "Furniture2", layer_tiles[1][layer]))
                    tiles += [(tx + a, ty + b, z, "Furniture3", t) for a, b in spots for t in look.post]
                if column and look.front_top:
                    # an enclosed balcony has a ceiling: a slab over its top deck
                    top = max(m[0] for m in doors_made[-column:]) + 1
                    for a, b in deck:
                        tiles.append((tx + a, ty + b, top, "Floor", roof_tile))
                if column:
                    counts["balconies"] += 1
                else:
                    last = None
                    continue
                deck_all.update((tx + a, ty + b) for a, b in deck + rail)
        if edit and doors_made:
            _glass_doors(path, doors_made)
    # a flat concrete canopy over each street door: a slab on the second storey's level
    from .yards import _outside_doors
    for row in (r for r in rows if r.get("kind") == "apartment" and int(r.get("levels") or 0) >= 2):
        tx, ty = int(row["tile_x"]), int(row["tile_y"])
        try:
            outside = _outside_doors(os.path.join(bdir, row["file"]))
        except OSError:
            continue
        # the squares outside each street door, a pair of doors being one run of squares
        runs: dict = {}
        for ox, oy, ix, iy in outside:
            if (ox - ix, oy - iy) in ((0, 1), (1, 0)):       # a south or east door only
                south = oy > iy
                runs.setdefault((south, oy if south else ox), []).append(ox if south else oy)
        for (south, fixed), along in runs.items():
            along = sorted(set(along))
            groups, run = [], [along[0]]
            for t in along[1:]:
                if t == run[-1] + 1:
                    run.append(t)
                else:
                    groups.append(run)
                    run = [t]
            groups.append(run + [])
            for run in groups:
                if len(run) == 1:
                    run = [run[0], run[0] + 1]          # a canopy is never narrower than two
                slab = [(tx + t, ty + fixed) if south else (tx + fixed, ty + t) for t in run]
                if any(not (0 <= a < width and 0 <= b < height) or taken[b, a] or (a, b) in deck_all
                       for a, b in slab):
                    continue
                tiles += [(a, b, 1, "Floor", CANOPY) for a, b in slab]
                deck_all.update(slab)
                counts["canopies"] = counts.get("canopies", 0) + 1
    if not tiles:
        return [], counts
    return _write_lots(bdir, map_name, "rubalconies", tiles), counts
