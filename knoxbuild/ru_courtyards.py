"""The ground floor of a Russian block of flats: what stands by the stairs and in the yard.

Region "ru" only (build.py calls this for no other). For each block of flats:

* at every stair entrance a bench (Project Russia's park bench, the game's own
  bench without the mod), a mailbox from the mod, and now and then a wheelie bin;
* a palisadnik, a small fenced flower garden on the street side of the ground
  floor, in the stretches between the entrances;
* in the grass between blocks a playground (the mod's see-saws and spring
  riders; the game's slides without the mod), a bench by it, drying racks.

Pieces are single tiles whose look was checked on a render of the sprite. The
playground's swings, slides and climbers are several tiles in layouts the
definitions do not describe, and the game's swing is a three-tile set on two
levels, so none of them is placed. No parked cars: the mod has no car tile.
Props go into tile-only lots like the cemetery's (knoxbuild/props.py); the fence
runs are handed back for the fence builder.
"""
from __future__ import annotations

import os
import random
import re

import numpy as np
from PIL import Image

from generator import pz_colors as C

from . import catalog
from .bitmaps import read_rgb, same_colour
from .props import _write_lots
from .structures import pack_loose

LAYER = "Furniture"
GRASS = (C.DARK_GRASS, C.MEDIUM_GRASS, C.LIGHT_GRASS)
FACING = {(0, 1): "S", (1, 0): "E", (0, -1): "N", (-1, 0): "W"}

# Project Russia's park bench is two tiles: S and N run along x (low x first), E and
# W along y, higher sprite first (checked on a render of the pieces).
MOD_BENCH = {"S": ("furniture_seating_loz_000", "furniture_seating_loz_001"),
             "N": ("furniture_seating_loz_004", "furniture_seating_loz_005"),
             "E": ("furniture_seating_loz_003", "furniture_seating_loz_002"),
             "W": ("furniture_seating_loz_007", "furniture_seating_loz_006")}
# The game's benches are one tile each (furniture_seating_outdoor_01). 0-3 seat
# the sitter looking south or east, 4-7 are the same seen from behind; which of
# a pair faces which way is read off the sprites, not from the game.
VANILLA_BENCH = {"S": "furniture_seating_outdoor_01_000", "E": "furniture_seating_outdoor_01_001",
                 "N": "furniture_seating_outdoor_01_005", "W": "furniture_seating_outdoor_01_006"}
# The game's three green wheelie bins and the A-frame drying racks.
BINS = ("trashcontainers_01_000", "trashcontainers_01_001", "trashcontainers_01_002",
        "trashcontainers_01_003")
RACKS = ("vegetation_drying_01_000", "vegetation_drying_01_001")
# Self-contained one-tile pieces: the mod's see-saws and elephant spring riders,
# the game's two green slides and its two red ones.
MOD_PLAY = ("MV_RUS_kids_park_playgrounds_02_000", "MV_RUS_kids_park_playgrounds_02_010",
            "MV_RUS_kids_park_playgrounds_02_001", "MV_RUS_kids_park_playgrounds_02_004")
VANILLA_PLAY = ("location_community_park_01_016", "location_community_park_01_019",
                "location_community_park_01_031", "location_community_park_01_038")

# Project Russia's window gratings (RUS_windows_house_gratings_01): wall overlays in W/N
# pairs, window-sized: pale and black sunbursts, pale and black grids.
GRATINGS = (("RUS_windows_house_gratings_01_000", "RUS_windows_house_gratings_01_001"),
            ("RUS_windows_house_gratings_01_004", "RUS_windows_house_gratings_01_005"),
            ("RUS_windows_house_gratings_01_016", "RUS_windows_house_gratings_01_017"),
            ("RUS_windows_house_gratings_01_020", "RUS_windows_house_gratings_01_021"))
GRATING_SHARE = 0.75     # of the ground-floor blocks that have grilles, per window
GRATING_BLOCKS = 0.0     # of the blocks; none: the pale grates read as webbing on dark brick

ENTRANCE_BIN_SHARE = 0.5
PLAYGROUND_SHARE = 0.7
PLAYGROUND_MIN_SIDE = 10         # a block shorter than this has no yard worth a playground
PLAYGROUND_APART = 28            # tiles between two playgrounds
RACK_SHARE = 0.4
GARDEN_DEPTH = 2
GARDEN_MIN = 4
GARDEN_MAX = 7
GARDEN_SHARE = 0.9
DOOR_ROOM = 3                    # lateral tiles either side of a door left clear of a garden


def _mailbox(face: str) -> str | None:
    one = (catalog.RUS_FURNITURE.get("rus_mailboxes_blue") or {}).get(face)
    return next(iter(one.values())) if one else None


def ground_windows(tbx_path: str) -> list[tuple[int, int, str]]:
    """(x, y, "N" or "W") of each ground-floor window on an outside wall, in the
    building's own tiles."""
    with open(tbx_path, encoding="utf-8") as f:
        parts = f.read().split("<floor>", 2)
    if len(parts) < 2:
        return []
    floor = parts[1]
    grid_text = re.search(r"<rooms>(.*?)</rooms>", floor, re.S)
    if not grid_text:
        return []
    grid = [[int(v) for v in row.strip().strip(",").split(",")]
            for row in grid_text.group(1).strip().splitlines() if row.strip()]
    gh, gw = len(grid), len(grid[0])

    def inside(x, y):
        return 0 <= x < gw and 0 <= y < gh and grid[y][x] != 0

    out = []
    for m in re.finditer(r'type="window"[^>]*? x="(\d+)" y="(\d+)" dir="([NW])"', floor):
        x, y, d = int(m.group(1)), int(m.group(2)), m.group(3)
        a, b = ((x, y - 1), (x, y)) if d == "N" else ((x - 1, y), (x, y))
        if inside(*a) != inside(*b):
            out.append((x, y, d))
    return out


def _dilate(mask: np.ndarray, r: int) -> np.ndarray:
    out = mask.copy()
    for _ in range(r):
        grown = out.copy()
        grown[1:] |= out[:-1]
        grown[:-1] |= out[1:]
        grown[:, 1:] |= out[:, :-1]
        grown[:, :-1] |= out[:, 1:]
        out = grown
    return out


def _all_in_window(good: np.ndarray, side: int) -> np.ndarray:
    """[y, x] True where the side x side window with its top-left there is all good."""
    s = np.pad(good.astype(np.int32).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    n = side
    return (s[n:, n:] - s[:-n, n:] - s[n:, :-n] + s[:-n, :-n]) == n * n


def place_ru_courtyards(out_dir: str, map_name: str, bdir: str, rows: list[dict],
                        occupied: np.ndarray, fronts: set, use_mod: bool,
                        metres_per_tile: float = 1.0, seed: int = 0) -> tuple[list, list, dict]:
    """(lot placements, fence runs for build_fences' `extra`, counts)."""
    from .yards import _outside_doors

    counts = {"benches": 0, "mailboxes": 0, "bins": 0, "gardens": 0, "playgrounds": 0,
              "racks": 0, "grilles": 0}
    bmp = os.path.join(out_dir, f"{map_name}.bmp")
    blocks = [r for r in rows if r.get("kind") == "apartment"]
    if not blocks or not os.path.exists(bmp):
        return [], [], counts
    ground = read_rgb(bmp)
    h, w = ground.shape[:2]
    veg_path = os.path.join(out_dir, f"{map_name}_veg.bmp")
    veg = read_rgb(veg_path) if os.path.exists(veg_path) else None
    veg_nothing = (np.ones((h, w), dtype=bool) if veg is None
                   else same_colour(veg, C.VEG_NOTHING))
    grass = np.zeros((h, w), dtype=bool)
    for colour in GRASS:
        grass |= same_colour(ground, colour)
    stone = same_colour(ground, C.PAVING_STONE)
    occ = np.zeros((h, w), dtype=bool)
    ch, cw = min(h, occupied.shape[0]), min(w, occupied.shape[1])
    occ[:ch, :cw] = occupied[:ch, :cw]
    kerb = np.zeros((h, w), dtype=bool)
    for colour in (C.DARK_ASPHALT, C.MEDIUM_ASPHALT, C.LIGHT_ASPHALT, C.DARKEST_ASPHALT,
                   C.PALE_CONCRETE):
        kerb |= same_colour(ground, colour)
    front_mask = np.zeros((h, w), dtype=bool)
    for x, y in fronts:
        if 0 <= x < w and 0 <= y < h:
            front_mask[y, x] = True

    tiles: list = []
    taken = occ.copy()
    fences: list = []

    def ok(x, y, paving=False):
        return (0 <= x < w and 0 <= y < h and not taken[y, x] and not front_mask[y, x]
                and veg_nothing[y, x] and (grass[y, x] or (paving and stone[y, x])))

    def put(x, y, tile):
        taken[y, x] = True
        occupied[y, x] = True
        tiles.append((x, y, 0, LAYER, tile))

    all_doors = []
    for row in blocks:
        path = os.path.join(bdir, row["file"])
        try:
            doors = _outside_doors(path)
        except OSError:
            doors = []
        all_doors.append([(row["tile_x"] + ox, row["tile_y"] + oy, ox - ix, oy - iy)
                          for ox, oy, ix, iy in doors])

    # --- grilles on the ground-floor windows ----------------------------------------
    grilles: list = []
    if use_mod:
        for row in blocks:
            rng = random.Random(seed ^ (row["tile_x"] * 2246822519) ^ (row["tile_y"] * 3266489917))
            if rng.random() >= GRATING_BLOCKS:
                continue
            pair = rng.choice(GRATINGS)
            try:
                windows = ground_windows(os.path.join(bdir, row["file"]))
            except OSError:
                continue
            for x, y, d in windows:
                if rng.random() < GRATING_SHARE:
                    grilles.append((row["tile_x"] + x, row["tile_y"] + y, 0, "WallFurniture",
                                    pair[0 if d == "W" else 1]))
        counts["grilles"] = len(grilles)

    # --- the stairs -------------------------------------------------------------
    for row, doors in zip(blocks, all_doors):
        rng = random.Random(seed ^ (row["tile_x"] * 73856093) ^ (row["tile_y"] * 19349663))
        for ex, ey, dx, dy in doors:
            face = FACING.get((dx, dy))
            if face is None:
                continue
            lx, ly = abs(dy), abs(dx)             # along the wall
            s = rng.choice((-1, 1))

            def at(lat, depth=0):
                return ex + lx * lat + dx * depth, ey + ly * lat + dy * depth

            # the bench, a few tiles along the wall, looking out
            if use_mod:
                spots = [at(s * 3), at(s * 4)]
                if all(ok(*p, paving=True) for p in spots):
                    order = sorted(spots)
                    for p, tile in zip(order, MOD_BENCH[face]):
                        put(*p, tile)
                    counts["benches"] += 1
            else:
                p = at(s * 3)
                if ok(*p, paving=True):
                    put(*p, VANILLA_BENCH[face])
                    counts["benches"] += 1
            # and one on the other side of the door, as at a real entrance
            if use_mod:
                spots = [at(-s * 4), at(-s * 5)]
                if all(ok(*p, paving=True) for p in spots):
                    for p, tile in zip(sorted(spots), MOD_BENCH[face]):
                        put(*p, tile)
                    counts["benches"] += 1
            else:
                p = at(-s * 4)
                if ok(*p, paving=True):
                    put(*p, VANILLA_BENCH[face])
                    counts["benches"] += 1
            if use_mod:
                box = _mailbox(face)
                p = at(-s * 2)
                if box and ok(*p, paving=True):
                    put(*p, box)
                    counts["mailboxes"] += 1
            if rng.random() < ENTRANCE_BIN_SHARE:
                p = at(s * 5)
                if ok(*p):
                    put(*p, rng.choice(BINS))
                    counts["bins"] += 1

    # --- palisadniks ------------------------------------------------------------
    for row, doors in zip(blocks, all_doors):
        rng = random.Random(seed ^ (row["tile_x"] * 40503) ^ (row["tile_y"] * 2654435761))
        bx0, by0, bw, bh = row["tile_x"], row["tile_y"], row["width"], row["height"]
        for (ox, oy) in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            if rng.random() >= GARDEN_SHARE:
                continue
            lx, ly = abs(oy), abs(ox)
            lo, hi = (bx0, bx0 + bw) if lx else (by0, by0 + bh)
            wall = (by0 + bh if oy > 0 else by0) if oy else (bx0 + bw if ox > 0 else bx0)
            first = (wall if (ox > 0 or oy > 0) else wall - 1)
            # lateral tiles whose outward strip is free, grass, and not a door's
            door_at = [(ex * lx + ey * ly) for ex, ey, dx_, dy_ in doors if (dx_, dy_) == (ox, oy)]
            run, runs = [], []
            for t in list(range(lo, hi)) + [None]:
                good = t is not None and not any(abs(t - d) <= DOOR_ROOM for d in door_at)
                if good:
                    for depth in range(GARDEN_DEPTH):
                        x = (t if lx else first + ox * depth)
                        y = (t if ly else first + oy * depth)
                        if not ok(x, y):
                            good = False
                            break
                if good:
                    run.append(t)
                    continue
                if len(run) >= GARDEN_MIN:
                    runs.append(run)
                run = []
            for run in runs:
                run = run[:GARDEN_MAX]
                mid = run[len(run) // 2]
                # the street: paving or tarmac a few tiles out
                probe = [(mid if lx else first + ox * d, mid if ly else first + oy * d)
                         for d in range(GARDEN_DEPTH, GARDEN_DEPTH + 5)]
                if not any(0 <= x < w and 0 <= y < h and (kerb[y, x] or stone[y, x])
                           for x, y in probe):
                    continue
                cells = [(t if lx else first + ox * d, t if ly else first + oy * d)
                         for t in run for d in range(GARDEN_DEPTH)]
                for x, y in cells:
                    taken[y, x] = True
                    occupied[y, x] = True
                    if veg is not None:
                        veg[y, x] = C.FLOWERS
                # fence: out from the wall, along, and back (vertices are tile corners)
                a, b = run[0], run[-1] + 1
                far = wall + (ox + oy) * GARDEN_DEPTH
                if lx:
                    pts = [(a, wall), (a, far), (b, far), (b, wall)]
                else:
                    pts = [(wall, a), (far, a), (far, b), (wall, b)]
                fences.append((pts, "white_picket", []))
                counts["gardens"] += 1
                break

    # --- the yard ---------------------------------------------------------------
    keep_out = _dilate(taken | front_mask | stone | kerb, 1)
    good = grass & veg_nothing & ~keep_out
    side = 5
    roomy = _all_in_window(good, side) if h >= side and w >= side else None
    mid_play = MOD_PLAY if use_mod else VANILLA_PLAY
    placed: list[tuple[int, int]] = []
    if roomy is not None and metres_per_tile <= 1.5:
        for row in blocks:
            rng = random.Random(seed ^ (row["tile_x"] * 83492791) ^ (row["tile_y"] * 297121507))
            bx0, by0, bw, bh = row["tile_x"], row["tile_y"], row["width"], row["height"]
            if max(bw, bh) < PLAYGROUND_MIN_SIDE or rng.random() >= PLAYGROUND_SHARE:
                continue
            y0, y1 = max(0, by0 - 14), min(roomy.shape[0], by0 + bh + 14)
            x0, x1 = max(0, bx0 - 14), min(roomy.shape[1], bx0 + bw + 14)
            cands = []
            for y in range(y0, y1):
                for x in range(x0, x1):
                    if not roomy[y, x]:
                        continue
                    cx, cy = x + side // 2, y + side // 2
                    dist = max(bx0 - cx, cx - (bx0 + bw - 1), by0 - cy, cy - (by0 + bh - 1), 0)
                    if 4 <= dist <= 12 and all(abs(cx - px) + abs(cy - py) >= PLAYGROUND_APART
                                               for px, py in placed):
                        cands.append((x, y))
            if not cands:
                continue
            x, y = rng.choice(cands)
            if not all(ok(x + i, y + j) for i in range(side) for j in range(side)):
                continue
            pieces = [(x + 1, y + 1), (x + 3, y + 1), (x + 1, y + 3), (x + 3, y + 3)]
            pick = list(mid_play)
            rng.shuffle(pick)
            for (px, py), tile in zip(pieces, pick):
                put(px, py, tile)
            # a bench on the near edge, looking at it
            bx_, by_ = x + 2, y + 5
            if ok(bx_, by_) and ok(bx_ + 1, by_) and use_mod:
                put(bx_, by_, MOD_BENCH["N"][0])
                put(bx_ + 1, by_, MOD_BENCH["N"][1])
                counts["benches"] += 1
            elif ok(bx_, by_) and not use_mod:
                put(bx_, by_, VANILLA_BENCH["N"])
                counts["benches"] += 1
            placed.append((x + side // 2, y + side // 2))
            counts["playgrounds"] += 1
            # keep the next block's pass off these tiles
            roomy[max(0, y - side - 1):y + side + 2, max(0, x - side - 1):x + side + 2] = False

        # drying racks: a line of two, back of the block
        for row in blocks:
            rng = random.Random(seed ^ (row["tile_x"] * 19349663) ^ (row["tile_y"] * 83492791) ^ 0xD)
            if rng.random() >= RACK_SHARE:
                continue
            bx0, by0, bw, bh = row["tile_x"], row["tile_y"], row["width"], row["height"]
            spots = []
            for y in range(max(1, by0 - 8), min(h - 1, by0 + bh + 8)):
                for x in range(max(1, bx0 - 8), min(w - 2, bx0 + bw + 8)):
                    dist = max(bx0 - x, x - (bx0 + bw - 1), by0 - y, y - (by0 + bh - 1), 0)
                    if 3 <= dist <= 7 and good[y, x] and good[y, x + 1]:
                        spots.append((x, y))
            if spots:
                x, y = rng.choice(spots)
                if ok(x, y) and ok(x + 1, y):
                    put(x, y, RACKS[0])
                    put(x + 1, y, RACKS[1])
                    counts["racks"] += 1

    if veg is not None and counts["gardens"]:
        Image.fromarray(veg).save(veg_path, format="BMP")
    placements = _write_lots(bdir, map_name, "rucourt", tiles) if tiles else []
    if grilles:
        # On top of the building, which stands on the same tiles.
        placements += pack_loose(bdir, map_name, "rugrille", grilles, on_top=True)
    return placements, fences, counts
