"""Serialise a Plan to BuildingEd's .tbx format.

Schema taken from BuildingWriter in timbaker/buildinged. Two index conventions
differ and are easy to get backwards:

    tile entries   1-based, and 0 means "none"   (entryIndex)
    furniture      0-based, no null form         (furnitureIndex)

Element order inside <building> follows the writer: tile entries, furniture,
user_tiles, used_tiles, used_furniture, the <room> list, then <floor>.
"""
from __future__ import annotations

import functools
import random
import zlib
from xml.sax.saxutils import quoteattr

from . import catalog as C
from .ru_interiors import floor_for, wall_for
from .layout import (ROOM_STYLE, STAIR_RUN, Building, Plan, _erika_ready, _melos_ready,
                     _project_russia_ready, roof_caps, roof_rects)


def _stable_seed(*parts) -> int:
    """A seed that is the same in every process. hash() of a string is not:
    Python randomises it per process, so two builds of one map picked
    different floors and trims, and the build could not be repeated."""
    return zlib.crc32(repr(parts).encode("utf-8"))


# Version 4 is the first that carries a per-room Ceiling tile. Writing 3 still
# loads - the reader accepts 1..7 - but then it silently back-fills ceilings
# itself, so we may as well state them.
VERSION = 4


_quoted = functools.lru_cache(maxsize=1 << 16)(quoteattr)


def _attrs(pairs: list[tuple[str, object]]) -> str:
    # Nearly every value is a coordinate or an index. Quoting those through
    # quoteattr, nine million calls for a town, was 40% of the time spent
    # writing buildings; numbers never need escaping.
    # The rest are tile names, a few thousand of them over and over.
    return "".join([f' {k}="{v}"' if type(v) is int else f" {k}={_quoted(str(v))}"
                    for k, v in pairs])


def _roomless_tbx_header(width: int, height: int, extra_entries=(),
                         roof_idx: tuple[int, int, int] | None = None) -> list[str]:
    """Write the standard header and tile entries for a roomless TBX. A roofed
    one adds `extra_entries` (its roof kit) and names their `roof_idx`."""
    cap, slope, top = roof_idx or (C.ROOF_CAP, C.ROOF_SLOPE, C.ROOF_TOP)
    attrs = [("version", VERSION), ("width", width), ("height", height),
             ("ExteriorWall", C.EXTERIOR_WALL), ("ExteriorWallTrim", 0),
             ("Door", C.DOOR), ("DoorFrame", C.DOOR_FRAME), ("Window", C.WINDOW),
             ("Curtains", C.CURTAINS), ("Shutters", 0), ("Stairs", C.STAIRS),
             ("RoofCap", cap), ("RoofSlope", slope),
             ("RoofTop", top), ("GrimeWall", 0)]
    out = ['<?xml version="1.0" encoding="UTF-8"?>', f"<building{_attrs(attrs)}>"]
    for entry in list(C.TILE_ENTRIES) + list(extra_entries):
        out.append(f' <tile_entry category={_quoted(entry["category"])}>')
        for enum_name, tile in entry["tiles"].items():
            out.append(f'  <tile enum={_quoted(enum_name)} tile={_quoted(tile)}/>')
        out.append(" </tile_entry>")
    return out


# A pitched roof needs room for two slopes; a narrower strip of a house (a
# porch, one step of a turned footprint) keeps a flat roof.
PEAK_MIN_TILES = 4
# The 30-degree roofs the game's own houses wear, which BuildingEd sizes to an
# odd number of tiles across, 3 to 11; a house up to two tiles wider takes an
# 11 and a flat strip. Wider than that, the steep 45-degree gable with a flat
# top in the middle is all the editor offers.
PEAK30_MAX_ACROSS = 11
HIP_MAX_ACROSS = 7
_PEAK_DEPTHS = {1: "Point5", 2: "One", 3: "OnePoint5", 4: "Two", 5: "TwoPoint5"}
_NO_CAPS = {"cappedW": False, "cappedN": False, "cappedE": False, "cappedS": False}


_SHALLOW_DEPTH = "OnePoint5"


def _peak_depth(across: int, shallow: bool = False) -> str:
    """BuildingEd's depth for a 45-degree peaked roof this many tiles across.

    `shallow` lowers it: on a garage the full depth is a roof taller than the
    walls beneath it.
    """
    depth = _PEAK_DEPTHS.get(across, "Three")
    if shallow and depth in ("Three", "TwoPoint5", "Two"):
        return _SHALLOW_DEPTH
    return depth


# A one-storey part of a two-storey house is pitched too (it was always flat); only a strip
# narrower than NARROW_PEAK_MIN stays flat. Set PITCH_LOWER_ROOFS = False for the old roofs.
PITCH_LOWER_ROOFS = True
NARROW_PEAK_MIN = 2
# A footprint of many wings gives each its own roof, and a steep 30-degree one over a wide
# block rises twice as high as the 45-degree roofs of the wings beside it. Past
# MANY_WING_RECTS pieces a block wider than MANY_WING_PEAK30_MAX across takes the 45-degree
# roof too, whose height stops at three levels.
MANY_WING_RECTS = 3
MANY_WING_PEAK30_MAX = 7
# On a diagonal edge the same footprint breaks into many tiny rectangles, and a gable on each
# reads as a row of teeth along the eave. In such a footprint a piece under this many tiles
# stays flat, level with the wall top, so the eave is one line. A 45-degree chamfer leaves a
# 5x5 piece too, and its 30-degree gable between two roofs of other pitch broke the eave.
MANY_WING_MIN_PITCHED_AREA = 30


def _roof_pieces(rects, peaked: bool, roof30: bool = True, shallow: bool = False,
                 gable_only: bool = False, hip_only: bool = False):
    """(RoofType, Depth, caps, (x, y, w, h)) for each roof over a footprint.

    Flat roofs are never capped: at depth three a cap is a storey-high wall of
    roof tiles laid over the top storey's own walls. A pitched roof is capped
    at its gable ends where they are the outside of the house, and left open
    where it runs into the next roof.

    30-degree roofs need an odd width across their slopes. On an even one the
    roof covers one tile less and a flat strip takes the last row, on the side
    away from the camera (north or west) where it shows least. A house that is
    a single rectangle gets a hip roof about half the time, as Knox County's
    do; an L-shape keeps gables, whose ends meet cleanly.
    """
    out = []
    single = len(rects) == 1
    for rx, ry, rw, rh, caps in rects:
        across = min(rw, rh)
        tooth = len(rects) >= MANY_WING_RECTS and rw * rh < MANY_WING_MIN_PITCHED_AREA
        if not peaked or across < NARROW_PEAK_MIN or tooth:
            out.append(("FlatTop", "Three", dict(_NO_CAPS), (rx, ry, rw, rh)))
            continue
        if hip_only:
            odd = across if across % 2 else across - 1
            if not roof30 or not single or odd < 3 or odd > 11:
                out.append(("FlatTop", "Three", dict(_NO_CAPS), (rx, ry, rw, rh)))
                continue
            along_x = rw >= rh
            box = ((rx, ry + (rh - odd), rw, odd) if along_x
                   else (rx + (rw - odd), ry, odd, rh))
            if along_x and rh != odd:
                out.append(("FlatTop", "Three", dict(_NO_CAPS), (rx, ry, rw, rh - odd)))
            elif not along_x and rw != odd:
                out.append(("FlatTop", "Three", dict(_NO_CAPS), (rx, ry, rw - odd, rh)))
            out.append(("Peak30Quad", "Zero", dict(_NO_CAPS), box))
            continue
        along_x = rw >= rh
        # a narrow wing (2-3 across) takes a low 45-degree roof rather than a flat one
        steep_block = len(rects) >= MANY_WING_RECTS and across > MANY_WING_PEAK30_MAX
        if not roof30 or across < 3 or (not gable_only and (
                steep_block or across > PEAK30_MAX_ACROSS or across % 2 == 0
                or across < PEAK_MIN_TILES)):
            cap = dict(_NO_CAPS)
            if along_x:
                cap["cappedW"], cap["cappedE"] = caps["cappedW"], caps["cappedE"]
                out.append(("PeakWE", _peak_depth(rh, shallow), cap, (rx, ry, rw, rh)))
            else:
                cap["cappedN"], cap["cappedS"] = caps["cappedN"], caps["cappedS"]
                out.append(("PeakNS", _peak_depth(rw, shallow), cap, (rx, ry, rw, rh)))
            continue
        odd = across if across % 2 else across - 1
        if gable_only:
            # Stock shallow gables stop at eleven; surplus stays behind the far eave.
            odd = min(odd, PEAK30_MAX_ACROSS)
        # Hips only on small houses: across a wide one the four slopes meet
        # in a tall point that looks like a hat.
        hip = (not gable_only and single and odd <= HIP_MAX_ACROSS
               and (rx * 31 + ry * 17 + rw * 7 + rh) % 2 == 0)
        cap = dict(_NO_CAPS)
        if along_x:
            box = (rx, ry + (rh - odd), rw, odd)
            if rh != odd:
                out.append(("FlatTop", "Three", dict(_NO_CAPS), (rx, ry, rw, rh - odd)))
            if not hip:
                cap["cappedW"], cap["cappedE"] = caps["cappedW"], caps["cappedE"]
            out.append(("Peak30Quad" if hip else "Peak30WE", "Zero", cap, box))
        else:
            box = (rx + (rw - odd), ry, odd, rh)
            if rw != odd:
                out.append(("FlatTop", "Three", dict(_NO_CAPS), (rx, ry, rw - odd, rh)))
            if not hip:
                cap["cappedN"], cap["cappedS"] = caps["cappedN"], caps["cappedS"]
            out.append(("Peak30Quad" if hip else "Peak30NS", "Zero", cap, box))
    return out


# The roof of an irregular building is planned as a whole (roof_plan).
WING_MIN_ACROSS = 6         # a 45-degree roof reaches its full height from here
WING_MAX_ACROSS = 16        # deeper than this is a hall, and halls have flat roofs
MAX_WINGS = 4               # more ridges than this is a row of teeth
WINGS_MIN_SHARE = 0.7       # of the footprint; less, and a ridge stands lost in a flat roof


def _side_by_side(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    """Whether two roofs (x, y, w, h) touch along the eaves of both: a valley
    between them, where a gable end against an eave is a wing."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    if (aw >= ah) != (bw >= bh):
        return False
    if aw >= ah:
        return (ay + ah == by or by + bh == ay) and max(ax, bx) < min(ax + aw, bx + bw)
    return (ax + aw == bx or bx + bw == ax) and max(ay, by) < min(ay + ah, by + bh)


def _maximal_rects(todo: list[list[bool]]):
    """Every rectangle of True squares that cannot grow, as (x, y, w, h)."""
    h, w = len(todo), len(todo[0])
    up = [0] * w
    for y in range(h):
        up = [up[x] + 1 if todo[y][x] else 0 for x in range(w)]
        below = todo[y + 1] if y + 1 < h else None
        stack: list[tuple[int, int]] = []          # (first column, height)
        for x in range(w + 1):
            cur = up[x] if x < w else 0
            start = x
            while stack and stack[-1][1] > cur:
                start, tall = stack.pop()
                if below is None or not all(below[start:x]):
                    yield start, y - tall + 1, x - start, tall
            if cur and (not stack or stack[-1][1] < cur):
                stack.append((start, cur))


def _wings(inside: list[list[bool]]) -> list[tuple[int, int, int, int]]:
    """The wings of a footprint as (x, y, w, h), biggest first, for one ridge
    along each. Empty when the building is too deep, or has too many wings or
    too little of itself in them, for a pitched roof."""
    todo = [row[:] for row in inside]
    wings: list[tuple[int, int, int, int]] = []
    while len(wings) <= MAX_WINGS:
        fits = [r for r in _maximal_rects(todo)
                if min(r[2:]) >= (WING_MIN_ACROSS if wings else PEAK_MIN_TILES)
                and not any(_side_by_side(r, other) for other in wings)]
        if not fits:
            break
        x, y, w, h = max(fits, key=lambda r: (r[2] * r[3], -r[1], -r[0]))
        wings.append((x, y, w, h))
        for row in todo[y:y + h]:
            row[x:x + w] = [False] * w
    if (len(wings) > MAX_WINGS or any(min(w, h) > WING_MAX_ACROSS for _x, _y, w, h in wings)
            or sum(w * h for _x, _y, w, h in wings) < WINGS_MIN_SHARE * sum(map(sum, inside))):
        return []
    return wings


def roof_plan(footprint: list[list[int]], peaked: bool, roof30: bool = True,
              gable_only: bool = False, hip_only: bool = False):
    """The roofs of one storey, in the form _roof_pieces gives them.

    Most buildings are roofed rectangle by rectangle. On an irregular one that
    set ridges side by side, a saw along the front, and put a gable on every
    step of a diagonal wall. Such a building is planned as a whole: one ridge
    along each wing, all of one pitch and height, meeting end-on, and a low
    flat roof over the steps. One with no such plan is flat all over."""
    rects = roof_rects(footprint)
    pieces = _roof_pieces(rects, peaked, roof30, gable_only=gable_only, hip_only=hip_only)
    ridges = [box for kind, _depth, _caps, box in pieces if kind != "FlatTop"]
    inside = [[bool(v) for v in row] for row in footprint]
    saw = len(ridges) > MAX_WINGS or any(
        _side_by_side(a, b) for i, a in enumerate(ridges) for b in ridges[:i])
    hall = len(rects) >= MANY_WING_RECTS and (
        any(min(w, h) > WING_MAX_ACROSS for _x, _y, w, h in ridges)
        or 2 * sum(w * h for _x, _y, w, h in ridges) < sum(map(sum, inside)))
    if not ridges or not (saw or hall):
        return pieces
    wings = _wings(inside)
    if not wings and not hall and len(ridges) == 2:
        return pieces           # a small house of two gables, better than a flat one
    pitched = [[False] * len(row) for row in inside]
    for x, y, w, h in wings:
        for row in pitched[y:y + h]:
            row[x:x + w] = [True] * w
    # The gentle 30-degree roof only where every wing is as wide as the next.
    widths = {min(w, h) for _x, _y, w, h in wings}
    low = roof30 and len(widths) == 1 and min(widths) % 2 == 1 and min(widths) <= MANY_WING_PEAK30_MAX
    out = []
    for x, y, w, h in wings:
        run, ends = ("WE", ("cappedW", "cappedE")) if w >= h else ("NS", ("cappedN", "cappedS"))
        caps = roof_caps(pitched, x, y, w, h)
        kind, depth = ("Peak30" + run, "Zero") if low else ("Peak" + run, _peak_depth(min(w, h)))
        out.append((kind, depth, {**_NO_CAPS, **{end: caps[end] for end in ends}}, (x, y, w, h)))
    steps = [[int(v and not p) for v, p in zip(*rows)] for rows in zip(inside, pitched)]
    return out + _roof_pieces(roof_rects(steps), False)


def floor_options(kind: str, of_kind: dict, mansion: bool = False) -> list[str]:
    """The finishes a room of `kind` may be laid in: a mansion's own where it
    has them for that room, the building kind's or the room kind's otherwise.
    Only names the catalogue has a tile entry for."""
    from .layout import FLOOR_CHOICES, MANSION_FLOORS

    if mansion:
        own = [o for o in MANSION_FLOORS.get(kind, ()) if o in C.EXTRA_FLOORS]
        if own:
            return own
    return [o for o in of_kind.get(kind, FLOOR_CHOICES.get(kind, ()))
            if o in C.EXTRA_FLOORS]


# Flat roofs carry a few rooftop AC units, kept off the edges and well spaced.
ROOF_MIN_TILES = 60
ROOF_AC_EVERY = 300


def _rooftop(grid: list[list[int]], width: int, height: int,
             seed: str | int = 0) -> list[tuple[str, int, int, str]]:
    import random

    tiles = [(x, y) for y in range(1, height - 1) for x in range(1, width - 1)
             if all(grid[y + dy][x + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1))]
    area = sum(1 for row in grid for v in row if v)
    if area < ROOF_MIN_TILES or not tiles:
        return []
    rng = random.Random(f"{seed}:{width}:{height}:{area}")
    # Only the air-conditioning unit stands on a roof (vents/hatches in
    # rooftop_furniture are attachedCeiling/wall-mounted and floated above the
    # roof). Keep the count sparse so roofs look realistic rather than cluttered.
    wanted = ["roof_ac"] * max(1, area // ROOF_AC_EVERY)
    taken: set[tuple[int, int]] = set()
    out = []
    rng.shuffle(tiles)
    for role in wanted:
        for x, y in tiles:
            if any(abs(x - ox) <= 3 and abs(y - oy) <= 3 for ox, oy in taken):
                continue
            taken.add((x, y))
            out.append((role, x, y, rng.choice(("W", "N"))))
            break
    return out


CHIMNEY_MIN_TILES = 30
CHIMNEY_SECOND_AT = 220
GB_CHIMNEY_MIN_TILES = 15
GB_CHIMNEY_SECOND_AT = 90


def _chimneys(grid: list[list[int]], width: int, height: int,
              seed: str | int = 0, *,
              british: bool = False) -> list[tuple[str, int, int, str]]:
    """Chimneys on a pitched roof, where the camera sees every one.

    A gabled roof came out as a bare slope of tiles. Build 42 has no chimney
    of its own in the roof sets, but the brick stacks on rooftop_furniture
    (024/025) stand on a floor like the air-conditioning unit does, and on the
    roof floor that is where a chimney belongs. The big houses get two.
    British terraces and semis get chimneys down to smaller footprints and
    twin stacks on wider rows.
    """
    import random

    tiles = [(x, y) for y in range(1, height - 1) for x in range(1, width - 1)
             if all(grid[y + dy][x + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1))]
    area = sum(1 for row in grid for value in row if value)
    min_tiles = GB_CHIMNEY_MIN_TILES if british else CHIMNEY_MIN_TILES
    second_at = GB_CHIMNEY_SECOND_AT if british else CHIMNEY_SECOND_AT
    if british and not tiles:
        tiles = [(x, y) for y in range(height) for x in range(width)
                 if grid[y][x] and (0 < x < width - 1 or 0 < y < height - 1)]
    if area < min_tiles or not tiles:
        return []
    rng = random.Random(f"{seed}:chimney:{width}:{height}:{area}")
    rng.shuffle(tiles)
    wanted = 1 + (1 if area >= second_at else 0)
    out = []
    for _ in range(wanted):
        for x, y in tiles:
            if any(abs(x - ox) <= 1 and abs(y - oy) <= 1 for _r, ox, oy, _o in out):
                continue
            out.append(("roof_chimney", x, y, rng.choice(("W", "N"))))
            break
    return out


def _edge_runs(edges) -> list[tuple[str, int, int, int]]:
    """Collapse contiguous `(x, y, "W"|"N")` wall edges into `(dir, fixed, start, length)` runs."""
    lines: dict[tuple[str, int], list[int]] = {}
    for x, y, d in edges:
        lines.setdefault((d, x if d == "W" else y), []).append(y if d == "W" else x)
    runs: list[tuple[str, int, int, int]] = []
    for (d, fixed), along in sorted(lines.items()):
        along = sorted(set(along))
        start = prev = along[0]
        for pos in along[1:]:
            if pos == prev + 1:
                prev = pos
            else:
                runs.append((d, fixed, start, prev - start + 1))
                start = prev = pos
        runs.append((d, fixed, start, prev - start + 1))
    return runs


def _outside_faces(grid) -> list[tuple[int, int, str]]:
    """The wall edges `(x, y, "W"|"N")` of a floor's south and east faces: the
    ones on an empty square, which is where the exterior wall is drawn and the
    only ones the street sees."""
    h, w = len(grid), len(grid[0])

    def room(x, y):
        return grid[y][x] if 0 <= x < w and 0 <= y < h else 0

    return ([(x, y, "W") for y in range(h) for x in range(w + 1)
             if room(x - 1, y) and not room(x, y)]
            + [(x, y, "N") for y in range(h + 1) for x in range(w)
               if room(x, y - 1) and not room(x, y)])


def entrance_dressing(storey, rng) -> tuple[dict, list]:
    """A canopy and a step for each street door of a block's ground floor.

    Returns ({(x, y): awning tile}, [(role, x, y, orient)]): the awning from the
    shop-front set goes over the door on the wall square, and a pale slab lies
    on the square outside it. Only a south or east wall is seen from the street,
    so only doors there get either; a shop's doors keep their glass.
    """
    faces = set(_outside_faces(storey.grid))
    shop = {(d, fixed, t) for d, fixed, start, length in _storefront_runs(storey, storey.doors)
            for t in range(start, start + length)} if storey.shop_front else set()
    awning = rng.choice(C.AWNINGS[2:])
    awnings, steps = {}, []
    for x, y, d in storey.doors:
        along = (d, x if d == "W" else y, y if d == "W" else x)
        if (x, y, d) in faces and along not in shop and (x, y, d) not in getattr(
                storey, "garage_door_tiles", ()):
            awnings[(x, y)] = awning[d]
            steps.append(("entrance_step", x, y, d))
    return awnings, steps


METAL_DOOR_SHARE = 0.9    # of a Russian block's buildings: fixtures_doors_02 red and black metal
METAL_DOORS = (("fixtures_doors_02", 8), ("fixtures_doors_02", 12))
MOSAIC_SHARE = 0.25       # of the Russian blocks that can carry one
MOSAIC_WIDE = 6           # a mural is six tiles across; RUS_MOSAICS holds two per edge


def mosaic_dressing(storeys, rng) -> dict[int, dict]:
    """A Soviet mosaic on a blank south or east face: {storey: {(x, y): tile}}.

    The murals are six wall overlays side by side, so a face needs six squares
    in a row with no window or door in them on that storey. Only a south or east
    wall is seen from the street. The top storey is tried first, then down to
    the first; a block with no such face gets none.
    """
    art = C.RUS_MOSAICS
    if len(storeys) < 3 or not art.get("N") or not art.get("W") or rng.random() >= MOSAIC_SHARE:
        return {}
    pick = rng.randrange(max(1, len(art["N"]) // MOSAIC_WIDE))
    strips = {d: art[d][pick * MOSAIC_WIDE:(pick + 1) * MOSAIC_WIDE] for d in ("N", "W")}
    strips["W"] = strips["W"][::-1]     # a west mural reads the other way along the wall
    for level in range(len(storeys) - 1, 0, -1):
        storey = storeys[level]
        used = {(x, y, d) for x, y, d in list(storey.windows) + list(storey.doors)}
        runs: dict[tuple[str, int], list[int]] = {}
        for x, y, d in _outside_faces(storey.grid):
            if (x, y, d) not in used:
                runs.setdefault((d, x if d == "W" else y), []).append(y if d == "W" else x)
        for (d, fixed), along in sorted(runs.items()):
            along.sort()
            for i in range(len(along) - MOSAIC_WIDE + 1):
                if along[i + MOSAIC_WIDE - 1] - along[i] == MOSAIC_WIDE - 1:
                    return {level: {((fixed, along[i] + k) if d == "W" else (along[i] + k, fixed)):
                                    tile for k, tile in enumerate(strips[d])}}
    return {}


def _storefront_runs(storey, doors) -> list[tuple[str, int, int, int]]:
    """The ground floor's shop glass as straight runs of wall: (edge dir,
    fixed coordinate, first tile along, length). A run spans from its first
    glazed tile to its last, taking in the doors and the bits of wall beside
    them, and stops wherever the line is no longer an outside wall."""
    grid = storey.grid
    h, w = len(grid), len(grid[0])

    def cell(x, y):
        return grid[y][x] if 0 <= x < w and 0 <= y < h else 0

    def outside(d, fixed, t):
        x, y = (fixed, t) if d == "W" else (t, fixed)
        a, b = (cell(x - 1, y), cell(x, y)) if d == "W" else (cell(x, y - 1), cell(x, y))
        return bool(a) != bool(b)

    lines: dict[tuple[str, int], list[int]] = {}
    for x, y, d in storey.shop_front:
        lines.setdefault((d, x if d == "W" else y), []).append(y if d == "W" else x)
    door_at = {(d, x if d == "W" else y, y if d == "W" else x) for x, y, d in doors}
    runs = []
    for (d, fixed), along in sorted(lines.items()):
        lo, hi = min(along), max(along)
        # A shop door just past the last pane belongs to the shop front too.
        for step in (-1, 1):
            end = lo if step < 0 else hi
            for k in (1, 2):
                if (d, fixed, end + k * step) in door_at and all(
                        outside(d, fixed, end + i * step) for i in range(1, k + 1)):
                    end += k * step
                    break
            lo, hi = (end, hi) if step < 0 else (lo, end)
        start = None
        for t in range(lo, hi + 2):
            if t <= hi and outside(d, fixed, t):
                start = t if start is None else start
            elif start is not None:
                runs.append((d, fixed, start, t - start))
                start = None
    return runs


def shopfront_dressing(storey, rng) -> tuple[dict, dict]:
    """Tiles for a shop's awnings and its sign, for maps without Erika's Tiles.

    The game's own shop furniture has both: awnings to sit over the glass and
    four-tile signboards to hang on the wall a storey up. Without them a shop
    is windows in brick, which from across the road is a row of boxes with
    doors. Returns ((x, y) -> sign tile, (x, y) -> awning tile): the sign on
    the squares a floor above the glass, the awnings over the glass itself,
    skipping the door.
    """
    runs = [r for r in _storefront_runs(storey, storey.doors) if r[3] >= 2]
    if not runs:
        return {}, {}
    grid = storey.grid
    # Only a south or east wall is seen from the street: a sign on the other
    # side of the building hangs on its inner face.
    visible = [r for r in runs
               if (r[0] == "N" and (r[1] >= len(grid) or not grid[r[1]][r[2]]))
               or (r[0] == "W" and (r[1] >= len(grid[0]) or not grid[r[2]][r[1]]))]
    if not visible:
        return {}, {}
    door_at = {(x, y) for x, y, _d in storey.doors}
    awning = rng.choice(C.AWNINGS)
    awnings = {}
    for d, fixed, start, length in visible:
        for t in range(start, start + length):
            x, y = (fixed, t) if d == "W" else (t, fixed)
            if (x, y) not in door_at:
                awnings[(x, y)] = awning[d]
    d, fixed, start, length = max(visible, key=lambda r: r[3])
    fits = [s for s in C.GAME_SIGNS.get(d, ()) if len(s) <= length]
    sign = {}
    if fits:
        strip = rng.choice(fits)
        first = start + (length - len(strip)) // 2
        sign = {((fixed, first + j) if d == "W" else (first + j, fixed)): tile
                for j, tile in enumerate(strip)}
    return sign, awnings


# Tall, full-height, or wide storefront windows that standard 1-tile curtains
# and blinds do not fit (they float in the middle or hang past the glass).
_NO_CURTAIN_WINDOWS = frozenset({
    "fixtures_windows_01_048", "fixtures_windows_01_050",
    "fixtures_windows_metal_010", "fixtures_windows_metal_011",
    "fixtures_windows_white_016", "fixtures_windows_white_017",
    "fixtures_windows_white_020", "fixtures_windows_white_021",
    "fixtures_windows_white_022", "fixtures_windows_white_023",
    "fixtures_windows_wood_016", "fixtures_windows_wood_017",
})


def _window_allows_curtains(entry: dict | None) -> bool:
    if not entry:
        return True
    tiles = entry.get("tiles") or {}
    return not any(t in _NO_CURTAIN_WINDOWS for t in tiles.values())


def _add(entries: list[dict], entry: dict | None) -> int:
    """The 1-based index of `entry` in the tile-entry table, appending it if it
    is not there yet; 0, BuildingEd's "none", for no entry."""
    if not entry:
        return 0
    C._complete_window_cutouts(entry)
    if entry in entries:
        return entries.index(entry) + 1
    entries.append(entry)
    return len(entries)


# How many room kinds in a building carry wall trim. Knox County's schools
# How many different interior wall sets one building uses. Knox County's
# figure, measured over 77 buildings in Muldraugh, is 4.48.
#
# A mall is the exception: every unit in it is let to somebody else and
# painted to suit, and the game's own runs to 117 different wall tiles in the
# one building where an ordinary house has a dozen. It gets one per room kind
# instead, out of the whole list.
INTERIOR_WALLS_PER_BUILDING = 4
# One per storey for a mall concourse, so the ground floor seen through the
# atrium is plainly a different floor from the gallery you are standing on.
CONCOURSE_FLOORS = ("tile_cream", "tile_grey", "civic_pale", "tile_white")
WALLS_PER_KIND = {"mall": 99}
# run to 0.25 pieces of walls_interior_detailing per 10 m2 and ours to 2.43
# with every room trimmed, so about one kind in ten keeps it.
TRIM_SHARE = 0.12


def render_tbx(plan: Plan | Building, name: str,
               style: dict | None = None, roof: bool = True) -> str:
    """Return the complete .tbx document for a plan or a stack of them.

    `roof=False` leaves the roof out, and the roof floor with it: a basement's
    top storey has the building above it for a ceiling.

    `style` supplies this building's own exterior and interior wall materials,
    and optionally a floor that overrides the usual per-room palette. Each .tbx
    carries its own tile-entry table, so styles cost nothing globally: the
    style's entries are simply appended after the shared ones and referenced by
    their new indices.
    """
    building = plan if isinstance(plan, Building) else Building(
        width=plan.width, height=plan.height, storeys=[plan], profile=plan.profile,
        grand=plan.grand)
    storeys = building.storeys

    entries = list(C.TILE_ENTRIES)
    exterior_idx = C.EXTERIOR_WALL
    interior_idx = C.INTERIOR_WALL
    floor_override = None
    window_idx = C.WINDOW
    roof_cap_idx = C.ROOF_CAP
    curtains_idx = C.CURTAINS
    front_idx = front_curtains = None
    slope_idx, top_idx, peaked = C.ROOF_SLOPE, C.ROOF_TOP, False
    trim_idx = shutters_idx = grime_idx = 0
    roof30 = False
    # A second exterior wall over some storeys: a Russian block's colour bands.
    band_idx, band_levels = 0, frozenset()
    metal_door = 0          # a Russian block's street doors are almost always metal

    if style:
        C._complete_window_cutouts(style["exterior"])
        C._complete_window_cutouts(style["interior"])
        entries.append(style["exterior"])
        exterior_idx = len(entries)
        entries.append(style["interior"])
        interior_idx = len(entries)
        if style.get("floor"):
            entries.append(style["floor"])
            floor_override = len(entries)
        if style.get("window"):
            entries.append(style["window"])
            window_idx = len(entries)
        curtains_idx = _add(entries, style.get("curtains")) if "curtains" in style else C.CURTAINS
        if not _window_allows_curtains(style.get("window")):
            curtains_idx = 0
        # Taller buildings of a kind take bigger windows: the last row whose
        # storey count this building reaches.
        for levels, entry, curtains in style.get("windows_by_levels") or ():
            if len(storeys) >= levels and levels > 1:
                window_idx = _add(entries, entry)
                curtains_idx = _add(entries, curtains) if _window_allows_curtains(entry) else 0
        trim_idx = _add(entries, style.get("trim"))
        shutters_idx = _add(entries, style.get("shutters"))
        grime_idx = _add(entries, style.get("grime"))
        if style.get("entrance") and random.Random(f"{name}:metaldoor").random() < METAL_DOOR_SHARE:
            sheet, first = random.Random(f"{name}:metaldoor2").choice(METAL_DOORS)
            metal_door = _add(entries, {"category": "doors", "tiles": {
                k: f"{sheet}_{first + i:03d}" for i, k in
                enumerate(("West", "North", "WestOpen", "NorthOpen"))}})
        if style.get("band"):
            from .regional import ru_band_levels
            band_idx = _add(entries, style["band"]["exterior"])
            band_levels = ru_band_levels(style["band"]["rule"], len(storeys))
        if style.get("roof"):
            kit = style["roof"]
            if kit.get("slopes"):
                slope_idx = _add(entries, kit["slopes"])
            top_idx = _add(entries, kit["tops"])
            peaked = bool(kit.get("peaked"))
            # 30-degree roofs only where the gable ends have 30-degree tiles.
            roof30 = "CapPeak30S1" in ((kit.get("caps") or {}).get("tiles") or {})                 and "Slope30S1" in ((kit.get("slopes") or {}).get("tiles") or {})
        if style.get("shop_front"):
            entry, curtains = style["shop_front"]
            front_idx = _add(entries, entry)
            front_curtains = _add(entries, curtains) if _window_allows_curtains(entry) else 0
    # Garages use the stock low shingled gable, independent of their wall style.
    garage_only = bool(building.rooms) and all(r.kind == "garage"
                                               for r in building.rooms)
    # A hangar keeps the flat roof but not what usually stands on one. The
    # game's own airfield roofs its hangar in shallow pale metal and its
    # terminal flat; a house gable kit over a twenty-six tile span is
    # thirteen tiles tall, which is a barn. Flat and bare is the nearer of
    # the two, and the air handling units are what made it read as a
    # distribution shed.
    hangar = bool(building.rooms) and any(r.kind == "hangar"
                                          for r in building.rooms)
    garage_kit = next(s["roof"] for s in C.HOUSE_STYLES if s["name"] == "brick") if garage_only else None
    if garage_kit:
        # The gable ends are the garage's own wall, not white clapboard: the caps
        # of the style its walls are made of, when it has the low-pitch tiles.
        # A house style built of the same wall wins: the industrial kit's own
        # gable tiles are cream whatever the walls are (cream gables on brick).
        wall = entries[exterior_idx - 1]["tiles"].get("West")
        own_caps = next((s["roof"]["caps"] for s in C.HOUSE_STYLES
                         if wall and s["exterior"]["tiles"].get("West") == wall
                         and "CapPeak30S1" in ((s.get("roof") or {}).get("caps") or {}).get("tiles", {})),
                        None) or ((style or {}).get("roof") or {}).get("caps") or {}
        if "CapPeak30S1" not in (own_caps.get("tiles") or {}):
            own_caps = next(s["roof"]["caps"] for s in C.HOUSE_STYLES if s["name"] == "clapboard")
        garage_kit = dict(garage_kit, caps=own_caps)
        slope_idx = _add(entries, garage_kit["slopes"])
        top_idx = _add(entries, garage_kit["tops"])
        peaked = roof30 = True
    # With Erika's Tiles, a shop front is a wall of glass in a painted frame,
    # not windows set in brick, and a sign hangs over it.
    runs: list[tuple[str, int, int, int]] = []
    glazed: set[tuple[int, int, str]] = set()
    user_tiles: dict[int, dict[tuple[int, int], str]] = {}
    store_ext = store_int = store_door = 0
    erika = _erika_ready()
    melos = _melos_ready()
    storefronts = (
        (list(C.ERIKA_STOREFRONTS) if erika else [])
        + (list(getattr(C, "MELOS_STOREFRONTS", ())) if melos else [])
    )
    region = getattr(building.profile, "region", None)
    is_gb = region == "gb"
    small_street_shop = region in ("gb", "jp", "it") and building.width * building.height <= 160
    erika_front = bool(front_idx and storefronts and storeys[0].shop_front
                       and not small_street_shop
                       and not (style or {}).get("plain_front"))
    if erika_front:
        rng = random.Random(name)
        ext, inte, door = rng.choice(storefronts)
        store_ext, store_int, store_door = _add(entries, ext), _add(entries, inte), _add(entries, door)
        # A one-tile run is a step in a slanted wall, not a shop window.
        runs = [r for r in _storefront_runs(storeys[0], storeys[0].doors) if r[3] >= 2]
        for d, fixed, start, length in runs:
            glazed.update((fixed, t, d) if d == "W" else (t, fixed, d)
                          for t in range(start, start + length))
        # The sign goes on the longest run the street can see, one storey up
        # so it hangs above the glass. Only the south and east faces are
        # seen: a sign on a north or west wall is drawn on its inner side.
        grid = storeys[0].grid
        seen = [r for r in runs
                if (r[0] == "N" and (r[1] >= len(grid) or not grid[r[1]][r[2]]))
                or (r[0] == "W" and (r[1] >= len(grid[0]) or not grid[r[2]][r[1]]))]
        if seen and len(storeys) > 1:
            d, fixed, start, length = max(seen, key=lambda r: r[3])
            signs = (
                (list(C.ERIKA_SIGNS.get(d, ())) if erika else [])
                + (list(getattr(C, "MELOS_SIGNS", {}).get(d, ())) if melos else [])
            )
            fits = [s for s in signs if len(s) <= length]
            if fits:
                sign = rng.choice(fits)
                first = start + (length - len(sign)) // 2
                user_tiles[1] = {((fixed, first + j) if d == "W" else (first + j, fixed)): tile
                                 for j, tile in enumerate(sign)}
    # Without Erika's Tiles a shop front is windows in brick. The game's own
    # shop furniture has an awning to hang over the glass and a signboard to
    # hang a storey up; both are painted tiles, so they cost the file nothing
    # but their names.
    if storeys[0].shop_front and not erika_front and not (style or {}).get("plain_front"):
        sign, awnings = shopfront_dressing(storeys[0],
                                           random.Random(f"{name}:shopfront"))
        # A signboard hangs one storey up, over the glass. A single-storey shop
        # has no storey there to hang it on, and the roof floor is not a wall -
        # the sign would be painted on the slates.
        if sign and len(storeys) > 1:
            user_tiles[1] = sign
        if awnings:
            user_tiles.setdefault(0, {}).update(awnings)
    if (style or {}).get("superstore"):      # no other shop's name on a grocery store
        from .grocery_stores import sign_over
        user_tiles[1] = sign_over(storeys[0]) if style["superstore"] != "unsigned" else {}
    # A Russian block's street doors: a canopy over each and a step outside.
    entrance_steps: list = []
    if style and style.get("entrance"):
        awnings, entrance_steps = entrance_dressing(
            storeys[0], random.Random(f"{name}:entrance"))
        # no painted awning: a Soviet entrance has a flat concrete canopy, laid outside the
        # building by ru_balconies.place_ru_balconies
    if style and style.get("mosaic"):
        for level, tiles in mosaic_dressing(storeys, random.Random(f"{name}:mosaic")).items():
            for pos, tile in tiles.items():
                user_tiles.setdefault(level, {}).setdefault(pos, tile)
    # A depth-three flat roof walls in its storey with the cap entry's
    # CapGap tiles, which BuildingTemplates.txt sets to stucco - every top
    # floor came out stucco whatever the building was made of. Give each
    # building a cap entry whose gaps are its own exterior wall.
    ext_tiles = entries[exterior_idx - 1]["tiles"]
    if ext_tiles.get("West") and ext_tiles.get("North"):
        base = (garage_kit or (style or {}).get("roof") or {}).get("caps") or entries[C.ROOF_CAP - 1]
        cap = dict(base["tiles"])
        cap["CapGapE3"], cap["CapGapS3"] = ext_tiles["West"], ext_tiles["North"]
        entries.append({"category": "roof_caps", "tiles": cap})
        roof_cap_idx = len(entries)

    if peaked and not garage_only and region != "it":
        rooftop = _chimneys(storeys[-1].grid, building.width, building.height,
                            name, british=is_gb)
    elif peaked or garage_only or hangar:
        # A hangar keeps its flat roof bare: the air handling units a flat
        # roof usually gets are what made it read as a distribution shed.
        rooftop = []
    else:
        rooftop = _rooftop(storeys[-1].grid, building.width, building.height, name)
    # Which furniture roles this building actually uses, in first-use order.
    roles: list[str] = []
    for storey in storeys:
        for role, _x, _y, _o in storey.furniture:
            if role not in roles:
                roles.append(role)
    for role, _x, _y, _o in rooftop + entrance_steps:
        if role not in roles:
            roles.append(role)

    out: list[str] = ['<?xml version="1.0" encoding="UTF-8"?>']

    b_kind = (
        next((s.kind for s in storeys if s.kind and not s.kind.startswith("basement_")), None)
        or next((s.kind for s in storeys if s.kind), None)
    )
    stairs_rng = random.Random(f"stairs:{name}")
    stairs_idx = C.stairs_for_kind(b_kind, stairs_rng)
    building_attrs = [
        ("version", VERSION),
        ("width", building.width),
        ("height", building.height),
        ("ExteriorWall", exterior_idx),
        ("ExteriorWallTrim", trim_idx),
        ("Door", C.DOOR),
        ("DoorFrame", C.DOOR_FRAME),
        ("Window", window_idx),
        ("Curtains", curtains_idx),
        ("Shutters", shutters_idx),
        ("Stairs", stairs_idx),
        ("RoofCap", roof_cap_idx),
        ("RoofSlope", slope_idx),
        ("RoofTop", top_idx),
        ("GrimeWall", grime_idx),
    ]
    # A floor per room kind, drawn once for this building from the shares the
    # game lays them in (layout.FLOOR_CHOICES). One house keeps one floor per
    # kind so it reads as one house; the next house down the street draws
    # again. A style's own floor still overrides the lot. This has to happen
    # before the tile entries are written out below, and before used_tiles is
    # counted, or the new entries never reach the file.
    from .layout import KIND_FLOOR_CHOICES

    # What sort of building this is, for the rooms it floors differently: a
    # station's corridor is not somebody's hallway.
    of_kind = KIND_FLOOR_CHOICES.get(
        next((s.kind for s in storeys if s.kind), None) or "", {})
    # The style's floor is the building's default, not its whole story. It
    # used to override every room, which meant a school, a shop, a civic
    # building and a block of flats each had one floor throughout - a shop
    # tile down a school corridor, one carpet over a flat's bathroom and its
    # kitchen alike - and none of the per-room floors below ever applied to
    # them. Knox County gives a bathroom 18 different floors and a kitchen 35.
    # A room with a floor of its own takes it; the rest fall back to the
    # style's.
    # Which room kinds this building trims (see InteriorWallTrim below).
    trim_rng = random.Random(
        _stable_seed(name, building.width, building.height, 'trim'))
    trimmed = {k for k in sorted({r.kind for r in building.rooms})
               if trim_rng.random() < TRIM_SHARE}
    room_floor: dict[str, int] = {}
    # A national interior profile (Russia) fixes the floor of its room kinds:
    # a catalog.FLOOR_* constant is already a tile-table index, so no entry is
    # added. 0 means the profile has no say and the draws below stay as before.
    interior = getattr(building.profile, "interior", None)
    # ...but only in homes and the kinds the profile has a table for: the hall of
    # a castle or a barn and a station's bathroom keep their own floors.
    from .layout.furnishing import HOME_KINDS

    here = next((s.kind for s in storeys if s.kind), None)
    ru_floors_here = interior is not None and (here in HOME_KINDS or here in interior.wishlists)

    def ru_floor(kind: str) -> int:
        return floor_for(interior, kind, 0) if ru_floors_here else 0

    pick_rng = random.Random(
        _stable_seed(name, len(building.rooms), building.width,
                     building.height))
    for kind in sorted({r.kind for r in building.rooms}):
        if ru_floor(kind):
            room_floor[kind] = ru_floor(kind)
            continue
        options = floor_options(kind, of_kind, getattr(building, "grand", False))
        if not options:
            continue
        if building.profile:
            choice = pick_rng.choices(
                options, weights=[building.profile.floor_weight(option)
                                  for option in options], k=1)[0]
        else:
            choice = pick_rng.choice(options)
        entries.append(C.floor_entry(choice))
        room_floor[kind] = len(entries)

    # A mall's concourse runs the same floor on every storey in Knox County,
    # which reads as one surface when two of them are in view at once and the
    # opening is all that tells them apart. Each storey gets its own here, so
    # a glance down the atrium shows which floor is which.
    storey_floor: dict[int, int] = {}
    if any(r.kind == "concourse" for r in building.rooms):
        for level in range(len(storeys)):
            name_ = CONCOURSE_FLOORS[level % len(CONCOURSE_FLOORS)]
            entries.append(C.floor_entry(name_))
            storey_floor[level] = len(entries)
    level_of = {id(r): lvl for lvl, st in enumerate(storeys) for r in st.rooms}

    # Interior walls, room by room. InteriorWall has always been a per-room
    # attribute here and every room was given the same one, so a building was
    # one colour throughout however many its style could have used. Knox
    # County paints 4.48 different sets into a single building - a kitchen is
    # not the colour of the bedroom next door - over 9 in all. A few are dealt
    # out per room kind rather than per room, so two bedrooms match and the
    # kitchen does not, the way the floors above already work.
    room_wall: dict[str, int] = {}
    palette = [interior_idx]
    spare = [e for e in C.INTERIOR_WALLS
             if not style or e != style.get("interior")]
    pick_rng.shuffle(spare)
    kinds_here = sorted({r.kind for r in building.rooms})
    want = min(WALLS_PER_KIND.get(getattr(storeys[0], "kind", None) or "",
                                  INTERIOR_WALLS_PER_BUILDING),
               len(kinds_here))
    for entry in spare[:max(0, want - 1)]:
        entries.append(entry)
        palette.append(len(entries))
    for i, kind in enumerate(kinds_here):
        # A mall gives each trade its own; everywhere else they share a few.
        room_wall[kind] = (palette[i % len(palette)] if want >= len(kinds_here)
                           else pick_rng.choice(palette))

    if ru_floors_here:
        for kind in kinds_here:
            room_wall[kind] = (_add(entries, wall_for(interior, kind, f"{name}"))
                               or room_wall[kind])

    flat_floors, flat_walls = {}, {}
    apartment_floors = KIND_FLOOR_CHOICES.get("apartment", {})
    for storey in storeys:
        if storey.flat_furnishing_seed is None:
            continue
        for room in storey.rooms:
            if not room.unit:
                continue
            seed = f"{storey.flat_furnishing_seed}:{room.unit}"
            # Two rooms of the same kind share a finish within a flat.
            flat_walls[id(room)] = random.Random(f"{seed}:walls").choice(palette)
            if ru_floors_here:
                flat_walls[id(room)] = (_add(entries, wall_for(interior, room.kind, seed))
                                        or flat_walls[id(room)])
            options = floor_options(room.kind, apartment_floors)
            if ru_floor(room.kind):
                flat_floors[id(room)] = ru_floor(room.kind)
            elif options:
                floor_rng = random.Random(f"{seed}:{room.kind}:floor")
                if building.profile:
                    chosen = floor_rng.choices(options, weights=[
                        building.profile.floor_weight(option) for option in options], k=1)[0]
                else:
                    chosen = floor_rng.choice(options)
                flat_floors[id(room)] = _add(entries, C.floor_entry(chosen))

    # Every tile entry has to be in the table before the table is written:
    # one added later indexes past the end of it.
    rails = any(st.railing for st in storeys)
    rail_idx = _add(entries, C.RAILING) if rails else 0
    rail_ext_idx = _add(entries, C.RAILING_EXT) if rails else 0
    balcony_floor = (_add(entries, C.floor_entry("concrete"))
                     if any(r.is_balcony for r in building.rooms) else 0)
    pier_wall = 0
    if any(getattr(st, "piers", None) for st in storeys):
        from .grocery_stores import PANEL
        pier_wall = _add(entries, PANEL)
    stalls = any(st.stalls for st in storeys)
    stall_wall = _add(entries, {"category": "interior_walls", "tiles": {
        "West": "fixtures_bathroom_01_040", "North": "fixtures_bathroom_01_044",
        "WestDoor": "fixtures_bathroom_01_043", "NorthDoor": "fixtures_bathroom_01_042"}}) if stalls else 0
    stall_door = _add(entries, {"category": "doors", "tiles": {
        "West": "fixtures_bathroom_01_048", "North": "fixtures_bathroom_01_049",
        "WestOpen": "fixtures_bathroom_01_050", "NorthOpen": "fixtures_bathroom_01_051"}}) if stalls else 0

    secure_door = 0
    if any(getattr(st, "secure", None) for st in storeys):
        from .gun_counter import DOOR, finish
        secure_door = _add(entries, DOOR)
        for st in storeys:
            finish(st, entries, _add, flat_floors, flat_walls)

    out.append(f"<building{_attrs(building_attrs)}>")

    for entry in entries:
        out.append(f' <tile_entry category={_quoted(entry["category"])}>')
        for enum_name, tile in entry["tiles"].items():
            out.append(f'  <tile enum={_quoted(enum_name)} tile={_quoted(tile)}/>')
        out.append(" </tile_entry>")

    for role in roles:
        # BuildingWriter only writes a layer when it is not the default. Leaving
        # it off a wall piece drops it onto the floor layer, which is how light
        # switches, paintings and mirrors ended up standing mid-room.
        layer = C.FURNITURE_LAYERS.get(role, "Furniture")
        out.append(" <furniture>" if layer == "Furniture"
                   else f" <furniture layer={_quoted(layer)}>")
        # All four facings, in the order BuildingWriter emits them. Writing only
        # W and N leaves the E/S slots empty, so any object facing that way
        # renders as nothing at all.
        for orient in ("W", "N", "E", "S"):
            tiles = C.FURNITURE[role].get(orient)
            if not tiles:
                continue
            out.append(f'  <entry orient="{orient}">')
            for key, tile in tiles.items():
                dx, dy = key.split(",")
                out.append(f'   <tile x="{dx}" y="{dy}" name={_quoted(tile)}/>')
            out.append("  </entry>")
        out.append(" </furniture>")

    names = sorted({t for tiles in user_tiles.values() for t in tiles.values()})
    name_idx = {t: str(i + 1) for i, t in enumerate(names)}
    role_idx = {r: i for i, r in enumerate(roles)}
    if names:
        out.append(" <user_tiles>")
        out.extend(f"  <tile tile={_quoted(t)}/>" for t in names)
        out.append(" </user_tiles>")

    def user_tile_layer(level: int) -> str | None:
        tiles = user_tiles.get(level)
        if not tiles:
            return None
        cols, rows = building.width + 1, building.height + 1
        text = ["\n"]
        for y in range(rows):
            row = [name_idx[tiles[(x, y)]] if (x, y) in tiles else "0"
                   for x in range(cols)]
            text.append(",".join(row) + ("," if y < rows - 1 else "") + "\n")
        return '  <tiles layer="WallFurniture">' + "".join(text) + "</tiles>"

    used = " ".join(str(i) for i in range(1, len(entries) + 1))
    out.append(f" <used_tiles>{used}</used_tiles>")
    used_f = " ".join(str(i) for i in range(len(roles)))
    out.append(f" <used_furniture>{used_f}</used_furniture>")

    for room in building.rooms:
        floor_idx, _label, _ = ROOM_STYLE[room.kind]
        floor_idx = room_floor.get(room.kind, floor_idx)
        # The shipped templates set Name identical to InternalName; the room
        # name is what reaches the game's room definitions, so don't get
        # creative with it.
        # An open-plan flat's one room is ours; the game knows it as a living
        # room, and the name is what its loot tables key off (layout.ROOM_NAME).
        from .layout import ROOM_NAME
        game_name = ROOM_NAME.get(room.kind, room.kind)
        room_attrs = [
            ("Name", game_name),
            ("InternalName", game_name),
            ("Color", C.ROOM_COLORS[room.kind]),
            ("InteriorWall", flat_walls.get(id(room), room_wall.get(room.kind, interior_idx))),
            # Skirting and picture rail. Set on every room it came to 2.43
            # pieces per 10 m2 against Knox County's 0.25 - a band of
            # detailing round every wall of every room, which at a distance
            # reads as fittings hung all the way along. Only some rooms get
            # it, drawn once per building per kind so one room is not
            # trimmed and the one next door bare.
            ("InteriorWallTrim",
             C.INTERIOR_WALL_TRIM if room.kind in trimmed else 0),
            # A room with a floor of its own first, then the style's, then
            # the room kind's own default.
            ("Floor",
             (balcony_floor if room.is_balcony else 0)
             or (storey_floor.get(level_of.get(id(room)), 0)
              if room.kind == "concourse" else 0)
             or flat_floors.get(id(room)) or room_floor.get(room.kind) or floor_override or floor_idx),
            ("GrimeFloor", 0),
            ("GrimeWall", 0),
            # A concourse has no ceiling: it is open to the storey above, and
            # BuildingEd draws a room's ceiling on the floor above it - which
            # laid a lid straight across the hole and hid the ground floor
            # the hole is cut to show.
            ("Ceiling", 0 if room.kind == "concourse" or room.is_balcony else C.CEILING),
        ]
        out.append(f" <room{_attrs(room_attrs)}/>")

    attic: list[str] = []
    # pitched roofs over a lower storey's exposed part stand on the floor above that storey,
    # as the top storey's stand on the roof floor
    above_roofs: dict[int, list[str]] = {}
    for level, storey in enumerate(storeys):
        out.append(" <floor>")
        out.extend(above_roofs.pop(level, []))
        for x, y, d in sorted(getattr(storey, "piers", ())):
            out.append("  <object" + _attrs([
                ("type", "wall"), ("length", 1), ("InteriorTile", pier_wall),
                ("ExteriorTrim", 0), ("InteriorTrim", 0), ("x", x), ("y", y),
                ("dir", "N" if d == "W" else "W"), ("Tile", 0)]) + "/>")
        for sx, sy, facing in storey.stalls:
            if facing == "N":
                walls = [(sx, sy + 1, "W")]
                if sx > 0 and storey.grid[sy][sx - 1] == storey.grid[sy][sx]:
                    walls.append((sx, sy, "N"))
                if sx + 1 < storey.width and storey.grid[sy][sx + 1] == storey.grid[sy][sx]:
                    walls.append((sx + 1, sy, "N"))
                door_x, door_y = sx, sy + 1
            else:
                walls = [(sx + 1, sy, "N")]
                if sy > 0 and storey.grid[sy - 1][sx] == storey.grid[sy][sx]:
                    walls.append((sx, sy, "W"))
                if sy + 1 < storey.height and storey.grid[sy + 1][sx] == storey.grid[sy][sx]:
                    walls.append((sx, sy + 1, "W"))
                door_x, door_y = sx + 1, sy
            for x, y, d in walls:
                out.append("  <object" + _attrs([
                    ("type", "wall"), ("length", 1), ("InteriorTile", stall_wall),
                    ("ExteriorTrim", 0), ("InteriorTrim", 0), ("x", x), ("y", y),
                    ("dir", d), ("Tile", 0)]) + "/>")
            out.append("  <object" + _attrs([
                ("type", "door"), ("FrameTile", 0), ("x", door_x), ("y", door_y),
                ("dir", facing), ("Tile", stall_door)]) + "/>")

        if band_idx and level in band_levels and not (storey.kind or "").startswith("basement_"):
            skip = set(storey.railing) | set(storey.open_edge) | set(getattr(storey, "shop_front", ()))
            edges = [e for e in _outside_faces(storey.grid) if e not in skip]
            for d, fixed, start, length in _edge_runs(edges):
                x, y = (fixed, start) if d == "W" else (start, fixed)
                out.append("  <object" + _attrs([
                    ("type", "wall"), ("length", length), ("InteriorTile", 0),
                    ("ExteriorTrim", trim_idx if level == 0 else 0), ("InteriorTrim", 0),
                    ("x", x), ("y", y), ("dir", "N" if d == "W" else "W"),
                    ("Tile", band_idx)]) + "/>")

        # Emit explicit wall objects wherever room adjacency alone will not
        # keep a dividing wall:
        # 1. Adjacent rooms sharing the same game Name (e.g. bathroom next to
        #    bathroom or hall next to hall), which BuildingEd / PZWorldEd can
        #    merge by name.
        # 2. Walls preserved by thin_plan() (`storey.kept_walls`) when two
        #    rooms were merged in the grid to stay within PZ's 10 MB save
        #    buffer, so doors and wall furniture keep their walls.
        if storey.rooms:
            from .layout import ROOM_NAME
            skip_explicit = (set(storey.railing) | set(storey.open_edge)
                             | set(getattr(storey, "garage_door_tiles", ())))
            seen_explicit: set[tuple[int, int, str]] = set()
            by_style: dict[tuple[int, int], list[tuple[int, int, str]]] = {}
            sh, sw = len(storey.grid), len(storey.grid[0]) if storey.grid else 0

            def _add_explicit_wall(gx: int, gy: int, side: str, room_id: int) -> None:
                edge = (gx, gy, side)
                if edge in skip_explicit or edge in seen_explicit:
                    return
                seen_explicit.add(edge)
                ra = storey.rooms[room_id - 1]
                w_idx = flat_walls.get(id(ra), room_wall.get(ra.kind, interior_idx))
                t_idx = C.INTERIOR_WALL_TRIM if ra.kind in trimmed else 0
                by_style.setdefault((w_idx, t_idx), []).append(edge)

            for gy in range(sh):
                row = storey.grid[gy]
                for gx in range(sw):
                    a = row[gx]
                    if not a:
                        continue
                    na = ROOM_NAME.get(storey.rooms[a - 1].kind, storey.rooms[a - 1].kind)
                    if gx > 0:
                        b = row[gx - 1]
                        if b and b != a and ROOM_NAME.get(storey.rooms[b - 1].kind, storey.rooms[b - 1].kind) == na:
                            _add_explicit_wall(gx, gy, "W", a)
                    if gy > 0:
                        b = storey.grid[gy - 1][gx]
                        if b and b != a and ROOM_NAME.get(storey.rooms[b - 1].kind, storey.rooms[b - 1].kind) == na:
                            _add_explicit_wall(gx, gy, "N", a)
            for gx, gy, side in sorted(getattr(storey, "kept_walls", ())):
                if 0 <= gx < sw and 0 <= gy < sh:
                    a = storey.grid[gy][gx]
                    if a:
                        _add_explicit_wall(gx, gy, side, a)
            for (w_idx, t_idx), edges in sorted(by_style.items()):
                for d, fixed, start, length in _edge_runs(edges):
                    wx, wy = (fixed, start) if d == "W" else (start, fixed)
                    out.append("  <object" + _attrs([
                        ("type", "wall"), ("length", length), ("InteriorTile", w_idx),
                        ("ExteriorTrim", 0), ("InteriorTrim", t_idx),
                        ("x", wx), ("y", wy), ("dir", "N" if d == "W" else "W"),
                        ("Tile", 0)]) + "/>")

        # The three doors _widen_vehicle_entry cut into one wide opening are
        # still three door objects - BuildingEd has no object that spans more
        # than one tile - but each takes its own third of the garage door
        # tile instead of all three using the plain house door.
        garage_tiles = sorted(getattr(storey, "garage_door_tiles", ()),
                              key=lambda edge: edge[0] if edge[2] == "N" else -edge[1])

        outside = set(_outside_faces(storey.grid)) if metal_door else ()
        for x, y, direction in storey.doors:
            # In the shop glass: a glass door, framed by the glass wall itself.
            shop_door = level == 0 and (x, y, direction) in glazed
            garage_pos = (garage_tiles.index((x, y, direction))
                          if (x, y, direction) in garage_tiles else None)
            if garage_pos is not None:
                # IsoDoor links panels along +x for N walls and -y for W walls.
                garage_slot = garage_pos % len(C.GARAGE_DOOR)
                # Garage sprites supply their own frame; clear the single-door jambs.
                out.append("  <object" + _attrs([
                    ("type", "wall"), ("length", 1), ("InteriorTile", 0),
                    ("ExteriorTrim", 0), ("InteriorTrim", 0), ("x", x), ("y", y),
                    ("dir", "N" if direction == "W" else "W"), ("Tile", 0)]) + "/>")
                attrs = [("type", "door"), ("FrameTile", 0),
                         ("x", x), ("y", y), ("dir", direction),
                         ("Tile", C.GARAGE_DOOR[garage_slot])]
            else:
                attrs = [("type", "door"), ("FrameTile", 0 if shop_door else C.DOOR_FRAME),
                         ("x", x), ("y", y), ("dir", direction),
                         ("Tile", secure_door if (x, y, direction) in getattr(storey, "secure", ())
                          else store_door if shop_door
                          else metal_door if metal_door and level == 0 and (x, y, direction) in outside
                          else C.DOOR)]
            out.append(f"  <object{_attrs(attrs)}/>")
        # The railing round the hole in this floor, one run per edge. A wall
        # object overrides what the room adjacency would have drawn, which is
        # how the shop glass below works too.
        # Nothing at all where an escalator arrives: a wall object with no
        # tile on it, which is what stops the exterior wall coming back.
        for x, y, d in sorted(storey.open_edge):
            out.append("  <object" + _attrs([
                ("type", "wall"), ("length", 1), ("InteriorTile", 0),
                ("ExteriorTrim", 0), ("InteriorTrim", 0), ("x", x), ("y", y),
                ("dir", "N" if d == "W" else "W"), ("Tile", 0)]) + "/>")

        if storey.railing and rail_idx:
            for d, fixed, start, length in _edge_runs(storey.railing):
                x, y = (fixed, start) if d == "W" else (start, fixed)
                rail_attrs = [("type", "wall"), ("length", length),
                              ("InteriorTile", rail_idx), ("ExteriorTrim", 0),
                              ("InteriorTrim", 0), ("x", x), ("y", y),
                              ("dir", "N" if d == "W" else "W"),
                              ("Tile", rail_ext_idx)]
                out.append(f"  <object{_attrs(rail_attrs)}/>")

        if level == 0:
            for d, fixed, start, length in runs:
                x, y = (fixed, start) if d == "W" else (start, fixed)
                # A wall object runs along y when its dir is N, placing west
                # walls, and along x when it is W.
                attrs = [("type", "wall"), ("length", length), ("InteriorTile", store_int),
                         ("ExteriorTrim", 0), ("InteriorTrim", 0), ("x", x), ("y", y),
                         ("dir", "N" if d == "W" else "W"), ("Tile", store_ext)]
                out.append(f"  <object{_attrs(attrs)}/>")

        for x, y, direction in storey.windows:
            if level == 0 and (x, y, direction) in glazed:
                continue                        # the glass wall is the window
            tile, curtains = window_idx, curtains_idx
            if front_idx and (x, y, direction) in getattr(storey, "shop_front", ()):
                tile, curtains = front_idx, front_curtains
            attrs = [("type", "window"), ("CurtainsTile", curtains),
                     ("ShuttersTile", 0 if tile == front_idx else shutters_idx),
                     ("x", x), ("y", y),
                     ("dir", direction), ("Tile", tile)]
            out.append(f"  <object{_attrs(attrs)}/>")

        for role, x, y, orient in (storey.furniture + (entrance_steps if level == 0 else [])):
            # Project Russia redefines the game's radio sheet; with the mod on, the game throws
            # building a radio object and drops the whole 8x8 chunk ("Failed to load chunk").
            if role == "radio" and _project_russia_ready():
                continue
            attrs = [("type", "furniture"),
                     ("FurnitureTiles", role_idx[role]),
                     ("orient", orient), ("x", x), ("y", y)]
            out.append(f"  <object{_attrs(attrs)}/>")

        # A staircase belongs to the storey it rises from; the reader puts the
        # opening in the floor above by itself. Only N and W are valid
        # directions - Stairs::bounds returns an empty rect for anything else,
        # and an empty rect is treated as an invalid object.
        for sx, sy, sdir in building.stairs_at(level):
            dx, dy = (0, 1) if sdir == "N" else (1, 0)
            is_basement = bool(storey.kind and storey.kind.startswith("basement_"))
            if not roof or is_basement:
                has_upper = True
            elif level + 1 < len(storeys):
                above_grid = storeys[level + 1].grid
                tx, ty = sx - dx, sy - dy
                has_upper = (
                    0 <= ty < len(above_grid)
                    and 0 <= tx < len(above_grid[0])
                    and above_grid[ty][tx] > 0
                    and all(
                        0 <= sy + dy * i < len(above_grid)
                        and 0 <= sx + dx * i < len(above_grid[0])
                        and above_grid[sy + dy * i][sx + dx * i] > 0
                        for i in range(STAIR_RUN)
                    )
                )
            else:
                has_upper = False
            if has_upper:
                flight_stairs_idx = (
                    C.stairs_for_kind(storey.kind, stairs_rng)
                    if is_basement
                    else stairs_idx
                )
                attrs = [("type", "stairs"), ("x", sx), ("y", sy),
                         ("dir", sdir), ("Tile", flight_stairs_idx)]
                out.append(f"  <object{_attrs(attrs)}/>")
        for hx, hy in sorted(getattr(storey, "holes", ())):   # a plan cached before holes
            out.append(f"  <object{_attrs([('type', 'hole'), ('x', hx), ('y', hy)])}/>")

        # Roofs on the top storey only - one on each would bury every floor
        # below under a ceiling of roof tiles - and shaped to the footprint
        # rather than its bounding box, so an L-shaped building does not carry
        # a roof over its own back yard.
        # A roof over whatever of this storey has no storey above it: the
        # whole top floor, and the ledge where a tower steps back.
        above = storeys[level + 1].grid if level + 1 < len(storeys) else None
        # A square left open in the storey above - the hole down the middle of
        # a mall's upper floor - has no room there, but it is still built
        # over: roofing it would put a ceiling across the concourse and hide
        # the floor the hole exists to show.
        open_above = (storeys[level + 1].void
                      if level + 1 < len(storeys) else set())
        exposed = [[v if v and not storey.rooms[v - 1].is_balcony
                    and (above is None or not (above[y][x] or (x, y) in open_above)) else 0
                    for x, v in enumerate(row)] for y, row in enumerate(storey.grid)]
        if roof and any(any(row) for row in exposed):
            sname = str(style.get("name", "")) if style else ""
            hip_only = bool(style and not garage_only
                            and ("melos_tiles_walls_" in sname or "erika_" in sname))
            for roof_type, depth, cap, (rx, ry, rw, rh) in roof_plan(
                    exposed, peaked and (above is None or PITCH_LOWER_ROOFS), roof30,
                    gable_only=garage_only, hip_only=hip_only):
                roof_attrs = [
                    ("type", "roof"),
                    ("width", rw),
                    ("height", rh),
                    ("RoofType", roof_type),
                    ("Depth", depth),
                    ("cappedW", str(cap["cappedW"]).lower()),
                    ("cappedN", str(cap["cappedN"]).lower()),
                    ("cappedE", str(cap["cappedE"]).lower()),
                    ("cappedS", str(cap["cappedS"]).lower()),
                    ("CapTiles", roof_cap_idx),
                    ("SlopeTiles", slope_idx),
                    ("TopTiles", top_idx),
                    ("x", rx), ("y", ry),
                ]
                line = f"  <object{_attrs(roof_attrs)}/>"
                # BuildingEd measures a roof's height up from the floor it is
                # on. A flat roof at depth three on the top storey ends level
                # with its ceiling, which is right; a pitched roof there rose
                # through the top storey, its gable ends covering the upstairs
                # walls. Pitched roofs go on the roof floor above instead.
                if roof_type == "FlatTop":
                    out.append(line)
                elif above is None:
                    attic.append(line)
                else:
                    above_roofs.setdefault(level + 1, []).append(line)

        # Match BuildingWriter byte for byte: a comma follows every value
        # except the very last one, and each row ends with a newline.
        grid = building.grid_for(level)
        rooms_csv = ",\n".join(",".join(map(str, row)) for row in grid)
        out.append(f"  <rooms>\n{rooms_csv}\n</rooms>")
        if (layer := user_tile_layer(level)):
            out.append(layer)

        out.append(" </floor>")

    if not roof:
        out.append("</building>")
        return "\n".join(out) + "\n"
    # The roof floor: no rooms. It holds the pitched roofs, and the flat roof
    # tops BuildingEd places here from the depth-three roofs below.
    zero_row = ",".join(["0"] * building.width)
    empty_csv = ",\n".join([zero_row] * building.height)
    out.append(" <floor>")
    out.extend(attic)
    for role, x, y, orient in rooftop:
        attrs = [("type", "furniture"), ("FurnitureTiles", role_idx[role]),
                 ("orient", orient), ("x", x), ("y", y)]
        out.append(f"  <object{_attrs(attrs)}/>")
    out.append(f"  <rooms>\n{empty_csv}\n</rooms>")
    if (layer := user_tile_layer(len(storeys))):
        out.append(layer)
    out.append(" </floor>")
    if attic:
        # A pitched roof's top rises a full storey above the roof floor, and
        # BuildingEd lays what is up there on the floor above that.
        out.append(" <floor>")
        out.append(f"  <rooms>\n{empty_csv}\n</rooms>")
        out.append(" </floor>")
    out.append("</building>")
    return "\n".join(out) + "\n"
