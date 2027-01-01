"""Basements: a cellar under a house, a plant room under a school, levels of
bunker under a military base.

A basement is its own lot, `<parent>_bsmt.tbx`, laid at a level below 0 with its
top floor at -1, and the room tables keep it a building of its own, apart from
the one above, as the game's own maps do (buildheader.placed_rooms). Where each one goes is settled here, in build order,
before the buildings are laid out across processes: one map of the squares
already taken underground, so no two basements share a square on any level.

Build 42's levels run from -32 to 31 (zombie.iso.IsoChunkMap, read for analysis).
"""
from __future__ import annotations

import random
from dataclasses import dataclass

import numpy as np

BOTTOM_LEVEL = -32

LARGE_KINDS = {"school", "medical", "civic", "police", "fire", "fire_police", "mall", "industrial"}
CHURCH_MIN_M2 = 600
LARGE_TWO_LEVELS_M2 = 3_000
INSTALLATION_SITE_M2 = 50_000          # an industrial site this big goes deep
SITE_M2_PER_LEVEL = 20_000
# A works' plant rooms, not a bunker: an estate's levels added a third of a big
# port city's save buffer (the game's room table, tools/make_map_mod.save_bytes).
INDUSTRIAL_MAX_LEVELS = 2
# ponytail: a square crop centred on the parent; follow the site's own shape if
# a big base's basement looks cut off.
INSTALLATION_MAX_TILES = 40_000        # per level, so a base is not one building of thousands of rooms
EAST_ASIA = {"cn", "jp", "kr"}         # houses there rarely have a cellar
BLOCK = 32


def tier(kind: str | None, footprint_m2: float, site_m2: float) -> str | None:
    """"house", "large", "installation", or None for a building with no basement."""
    if kind is None or kind in ("house", "apartment"):
        return "house"
    if kind == "military":
        return "installation"
    if kind == "industrial" and site_m2 >= INSTALLATION_SITE_M2:
        return "installation"
    if kind in LARGE_KINDS or (kind == "church" and footprint_m2 >= CHURCH_MIN_M2):
        return "large"
    return None


def levels_for(tier: str, footprint_m2: float, site_m2: float, max_depth: int,
               kind: str | None = None) -> int:
    if tier == "house":
        return 1
    if tier == "large":
        return min(2 if footprint_m2 >= LARGE_TWO_LEVELS_M2 else 1, max_depth)
    deepest = min(max_depth, -BOTTOM_LEVEL)
    if kind == "industrial":
        deepest = min(deepest, INDUSTRIAL_MAX_LEVELS)
    # The two-level floor gives way to the user's depth cap.
    return min(max(2, 1 + int(site_m2 // SITE_M2_PER_LEVEL)), deepest)


class Underground:
    """The squares basements have taken, level by level, in 32 x 32 blocks."""

    def __init__(self):
        self._levels: dict[int, dict[tuple[int, int], np.ndarray]] = {}

    def _blocks(self, x0: int, y0: int, mask: np.ndarray):
        """(block key, block slice, mask slice) for each block the mask covers."""
        h, w = mask.shape
        for by in range(y0 // BLOCK, (y0 + h - 1) // BLOCK + 1):
            for bx in range(x0 // BLOCK, (x0 + w - 1) // BLOCK + 1):
                ax, ay = max(x0, bx * BLOCK), max(y0, by * BLOCK)
                bx1, by1 = min(x0 + w, (bx + 1) * BLOCK), min(y0 + h, (by + 1) * BLOCK)
                yield ((bx, by), (slice(ay - by * BLOCK, by1 - by * BLOCK),
                                  slice(ax - bx * BLOCK, bx1 - bx * BLOCK)),
                       (slice(ay - y0, by1 - y0), slice(ax - x0, bx1 - x0)))

    def fits(self, x0: int, y0: int, mask: np.ndarray, levels: int) -> bool:
        for z in range(-1, -levels - 1, -1):
            taken = self._levels.get(z, {})
            for key, there, here in self._blocks(x0, y0, mask):
                block = taken.get(key)
                if block is not None and (block[there] & mask[here]).any():
                    return False
        return True

    def take(self, x0: int, y0: int, mask: np.ndarray, levels: int) -> None:
        for z in range(-1, -levels - 1, -1):
            taken = self._levels.setdefault(z, {})
            for key, there, here in self._blocks(x0, y0, mask):
                block = taken.setdefault(key, np.zeros((BLOCK, BLOCK), dtype=bool))
                block[there] |= mask[here]


@dataclass
class BasementSpec:
    tier: str
    kind: str
    levels: int
    dx: int               # the basement lot's corner, from the parent lot's corner
    dy: int
    mask: np.ndarray      # its squares, in its own lot


def _inside(mask: np.ndarray) -> np.ndarray:
    """The footprint less its outer ring: the walls of two units of one building
    stand side by side, and their basements must not touch."""
    m = np.asarray(mask, dtype=bool)
    out = m.copy()
    out[0, :] = out[-1, :] = False
    out[:, 0] = out[:, -1] = False
    out[1:, :] &= m[:-1, :]
    out[:-1, :] &= m[1:, :]
    out[:, 1:] &= m[:, :-1]
    out[:, :-1] &= m[:, 1:]
    return out


def _site_mask(shape, row: dict, inside: np.ndarray, size: tuple[int, int]):
    """(dx, dy, mask) of a site's squares around the parent, within the map and
    INSTALLATION_MAX_TILES, joined to the parent's own."""
    import shapely
    x0, y0, w, h = row["x0"], row["y0"], row["w"], row["h"]
    side = int(INSTALLATION_MAX_TILES ** 0.5)
    cx, cy = x0 + w // 2, y0 + h // 2
    a, b, c, d = shape.bounds
    lx = max(int(a), cx - side // 2, 0)
    ly = max(int(b), cy - side // 2, 0)
    hx = min(int(c) + 1, lx + side, size[0])
    hy = min(int(d) + 1, ly + side, size[1])
    xs, ys = np.meshgrid(np.arange(lx, hx) + 0.5, np.arange(ly, hy) + 0.5)
    mask = shapely.contains_xy(shape, xs, ys)
    # The parent's own squares, wherever the crop or the site's edge falls.
    ux0, uy0 = min(lx, x0), min(ly, y0)
    ux1, uy1 = max(hx, x0 + w), max(hy, y0 + h)
    out = np.zeros((uy1 - uy0, ux1 - ux0), dtype=bool)
    out[ly - uy0:hy - uy0, lx - ux0:hx - ux0] = mask
    out[y0 - uy0:y0 - uy0 + h, x0 - ux0:x0 - ux0 + w] |= inside
    return ux0 - x0, uy0 - y0, out


def reserve(rows: list[dict], settings, region: str | None, areas, rng: random.Random,
            size: tuple[int, int], m2_per_tile: float = 1.0,
            underground: Underground | None = None) -> list[BasementSpec | None]:
    """Where each building's basement goes, in build order, or None.

    A row is {"kind", "x0", "y0", "w", "h", "mask"}: the parent lot and its
    footprint. `areas` answers shape_around(x, y) with the site a building
    stands in (areas.AreaIndex), or is None. `size` is the map, in tiles."""
    underground = underground or Underground()
    share = settings.basement_share * (0.25 if region in EAST_ASIA else 1.0)
    out: list[BasementSpec | None] = [None] * len(rows)
    if settings.max_basement_depth < 1:
        return out
    # Bases first, biggest building first, so the bunker under a site goes to
    # its barracks and not to a guard hut too small to take the stairs; the
    # rest in build order. The house share is rolled in build order regardless.
    rolls = []
    for row in rows:
        rolls.append(rng.random())
        for _ in range(1, row.get("roll_span", 1)):
            rng.random()

    def first(i):
        r = rows[i]
        return (0, -int(np.count_nonzero(r["mask"]))) if r["kind"] in ("military", "industrial") else (1, 0)

    for i in sorted(range(len(rows)), key=first):
        row = rows[i]
        kind = row["kind"] or "house"
        fitted = np.zeros((row["h"], row["w"]), dtype=bool)
        m = np.asarray(row["mask"], dtype=bool)[:row["h"], :row["w"]]
        fitted[:m.shape[0], :m.shape[1]] = m
        row = {**row, "mask": fitted}
        footprint_m2 = float(np.count_nonzero(row["mask"])) * m2_per_tile
        site = None
        if areas is not None and kind in ("military", "industrial"):
            site = areas.shape_around(row["x0"] + row["w"] / 2, row["y0"] + row["h"] / 2)
        site_m2 = site.area * m2_per_tile if site is not None else 0.0
        t = tier(kind, footprint_m2, site_m2)
        if t is None or (t == "house" and rolls[i] >= share):
            continue
        levels = levels_for(t, footprint_m2, site_m2, settings.max_basement_depth, kind)
        inside = _inside(row["mask"])
        # Under its own footprint an installation's building has a building's
        # basement: the first one on a site takes the bunker under all of it,
        # and an estate of warehouses is not a stack of bunkers.
        tries = [(t, levels, 0, 0, inside) if t != "installation" else
                 ("large", levels_for("large", footprint_m2, 0, settings.max_basement_depth),
                  0, 0, inside)]
        if t == "installation":
            whole = _site_mask(site, row, inside, size) if site is not None else (0, 0, inside)
            tries.insert(0, (t, levels, *whole))
        spec = None
        for got, deep, dx, dy, mask in tries:
            if mask.any() and underground.fits(row["x0"] + dx, row["y0"] + dy, mask, deep):
                underground.take(row["x0"] + dx, row["y0"] + dy, mask, deep)
                spec = BasementSpec(got, kind, deep, dx, dy, mask)
                break
        out[i] = spec
    return out


# --- laying one out ----------------------------------------------------------

# Where the stairs down may start, best first: through a hall, past the
# laundry, and only then out of a kitchen. A big building also takes a stair in
# any room but a bathroom or a bedroom.
STAIR_ROOMS = ("hall", "corridor", "lobby", "laundry", "storage", "office", "kitchen",
               "dining", "livingroom")
NOT_STAIR_ROOMS = {"bathroom", "bedroom", "kidsbedroom"}
# A house with no wall in any other room to stand a stairwell against goes
# down through a bedroom before it goes without a basement.
LAST_RESORT_ROOMS = {"bedroom", "kidsbedroom"}


# What a house's cellar is, as (layout kind, weight, finished). A finished one
# keeps the house's own walls and floors; the rest are bare concrete.
HOUSE_BASEMENTS = (("basement_house", 35, False), ("basement_house_rec", 20, True),
                   ("basement_house_workshop", 15, False),
                   ("basement_house_shelter", 10, True),
                   ("basement_house_cellar", 20, False),
                   ("basement_house_gym", 10, True), ("basement_house_utility", 12, False),
                   ("basement_house_games", 8, True), ("basement_house_guest", 8, True),
                   ("basement_house_study", 7, True), ("basement_house_playroom", 6, True))


def _house_basement(seed: int) -> tuple[str, bool]:
    """(layout kind, finished) of a house's cellar, a function of its seed."""
    pick = random.Random(seed ^ 0x5BD1E995).uniform(0, sum(w for _k, w, _f in HOUSE_BASEMENTS))
    for kind, weight, finished in HOUSE_BASEMENTS:
        pick -= weight
        if pick <= 0:
            return kind, finished
    return HOUSE_BASEMENTS[0][0], False


@dataclass
class Basement:
    building: object      # layout.Building, its storeys bottom first
    dx: int
    dy: int
    levels: int
    finished: bool = False
    seed: int | None = None    # set for a house's cellar: picks its bare walls


def _run(x: int, y: int, d: str) -> list[tuple[int, int]]:
    """The squares a flight and its landings take (layout.STAIR_RUN)."""
    from .layout import STAIR_RUN
    return [(x, y + i) if d == "N" else (x + i, y) for i in range(STAIR_RUN)]


def _top(x: int, y: int, d: str) -> list[tuple[int, int]]:
    """What a flight from below takes of the floor it rises to: the square a
    player steps off at, then the three over the steps (buildtiles._stair_squares)."""
    return _run(x, y, d)[:4]


def _core(x: int, y: int, d: str) -> tuple[int, int, int, int]:
    """The shaft around a flight, as layout._stairs_in_core reads one back."""
    from .layout import STAIR_RUN
    if d == "N":
        return (x - 1, y - 1, x + 1, y + STAIR_RUN - 1)
    return (x - 1, y - 1, x + STAIR_RUN - 1, y + 1)


def _shaft(x: int, y: int, d: str, under: np.ndarray) -> tuple[int, int, int, int] | None:
    """_core where it lies inside `under`, else the same less the side that
    does not: beside an outside wall the flight has a lane on one side only.
    None where neither fits."""
    uh, uw = under.shape
    x0, y0, x1, y1 = _core(x, y, d)
    narrow = ([(x, y0, x1, y1), (x0, y0, x, y1)] if d == "N"
              else [(x0, y, x1, y1), (x0, y0, x1, y)])
    for a0, b0, a1, b1 in [(x0, y0, x1, y1)] + narrow:
        if a0 >= 0 and b0 >= 0 and a1 < uw and b1 < uh and under[b0:b1 + 1, a0:a1 + 1].all():
            return a0, b0, a1, b1
    return None


def _well(x: int, y: int, d: str, lane: int | None) -> list[tuple[int, int]]:
    """The squares of the room a flight comes up in: the step-off square and
    the three over the steps, and with `lane` (-1 or 1) the squares beside
    them to walk round by."""
    run = _top(x, y, d)
    if lane is None:
        return run
    ox, oy = (lane, 0) if d == "N" else (0, lane)
    return run + [(a + ox, b + oy) for a, b in run]


# What each kind of well tries, in order, as the lanes beside the flight: a
# home's cellar stairs shut in on their own (None), other buildings' in a hall
# with a lane to walk round by (-1, 1). Always along a wall of the room, always
# behind a wall and a door: a flight left open in a floor is a hole in the
# middle of somebody's living room, and a building with no place for a well
# goes without a basement.
WELL_TRIES = {"stairwell": [[None], [-1, 1]], "hall": [[-1, 1], [None]]}


def find_stair_spot(ground, under: np.ndarray, kinds: tuple[str, ...] | None,
                    avoid: set, well: str = "stairwell"):
    """(x, y, dir, lane, door) on the ground floor where a flight can come up
    from below.

    The square a player steps off at and the three left open over the steps
    (_top) lie in one room of `kinds` (None: any room but a bathroom or a
    bedroom), off every door and `avoid`; the shaft below (_shaft) lies inside
    `under` (the basement's squares, in the ground floor's tiles).

    The flight gets a room of its own (`well`, WELL_TRIES), cut out of that
    room along one of its walls, with `door` its way in beside the step-off
    square and `lane` the hall's side, or None. The first spot that moves no
    furniture wins, rooms taken in the order of `kinds`, a full shaft below
    before a narrow one. None where no such room fits."""
    from .layout import _cells_for, _is_wall_piece
    grid = ground.grid
    h, w = len(grid), len(grid[0]) if grid else 0
    blocked = set(avoid) | set(ground.void) | set(ground.holes)
    for x, y, d in ground.doors:
        blocked |= {(x, y), (x, y - 1) if d == "N" else (x - 1, y)}
    furnished = {c for f in ground.furniture if not _is_wall_piece(f[0])
                 for c in _cells_for(f[0], f[1], f[2], f[3])}
    floor: dict[int, set] = {}      # each room's squares, once asked for

    def room_kind(x, y):
        v = grid[y][x]
        return ground.rooms[v - 1].kind if v else None

    def ok(x, y, d):
        run = _top(x, y, d)
        if any(not (0 <= a < w and 0 <= b < h) or (a, b) in blocked for a, b in run):
            return False
        first = grid[run[0][1]][run[0][0]]
        if first == 0 or any(grid[b][a] != first for a, b in run):
            return False
        return _shaft(x, y, d, under) is not None

    def at(a, b):
        return grid[b][a] if 0 <= a < w and 0 <= b < h else 0

    def walled_in(x, y, d, lane):
        """(squares, door, square before the door) of a room for the flight
        along a wall of its room, or None."""
        sq = _well(x, y, d, lane)
        r = grid[y][x]
        if any(at(a, b) != r or (a, b) in blocked for a, b in sq):
            return None
        # One long side against a wall the room already has.
        if d == "N":
            lo, hi = min(a for a, _ in sq) - 1, max(a for a, _ in sq) + 1
            sides = [[(lo, b) for _, b in _top(x, y, d)], [(hi, b) for _, b in _top(x, y, d)]]
        else:
            lo, hi = min(b for _, b in sq) - 1, max(b for _, b in sq) + 1
            sides = [[(a, lo) for a, _ in _top(x, y, d)], [(a, hi) for a, _ in _top(x, y, d)]]
        if not any(all(at(*p) != r for p in side) for side in sides):
            return None
        got = way_in(sq, d, lane, r)
        if got is None:
            return None
        _sq, _door, o = got
        # What is left of the room still hangs together around obstacles
        # (upstairs stairs, elevator doors, voids, holes) so a basement
        # stairwell can never pinch a thin hallway shut.
        if r not in floor:
            floor[r] = {(a, b) for b in range(h) for a in range(w) if grid[b][a] == r}
        obstacles = set(avoid) | set(ground.void) | set(ground.holes)
        walkable = floor[r] - obstacles
        rest = walkable - set(sq)
        if not rest or o not in rest:
            return None
        # Compute how many walkable components the room had *before* the well.
        def _connected(cells, start):
            seen, todo = {start}, [start]
            while todo:
                a, b = todo.pop()
                for n in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                    if n in cells and n not in seen:
                        seen.add(n)
                        todo.append(n)
            return seen

        before = _connected(walkable, o)
        after = _connected(rest, o)
        # Never split the previously reachable part of the room/hallway.
        if after != (before - set(sq)):
            return None
        return got

    def way_in(sq, d, lane, r):
        """The way in, beside the step-off square: off the end of the flight
        first, then its side."""
        landing = [sq[0]] + ([sq[4]] if lane else [])
        ends = [(0, -1), (1, 0), (-1, 0)] if d == "N" else [(-1, 0), (0, 1), (0, -1)]
        for la, lb in landing:
            for ex, ey in ends:
                o = (la + ex, lb + ey)
                if o in sq or at(*o) != r or o in blocked:
                    continue
                door = (la, max(lb, o[1]), "N") if ex == 0 else (max(la, o[0]), lb, "W")
                return sq, door, o
        return None

    spots = [(x, y, d) for y in range(h) for x in range(w) for d in ("N", "W")
             if room_kind(x, y) and ok(x, y, d)]
    order = kinds or STAIR_ROOMS

    def place(spot, loose=False):
        kind = room_kind(spot[0], spot[1])
        if loose:
            if kind in order:
                return order.index(kind)
            return len(order) if kind in LAST_RESORT_ROOMS else None
        if kinds is None and kind in NOT_STAIR_ROOMS:
            return None
        return order.index(kind) if kind in order else (len(order) if kinds is None else None)

    def best(lanes, spots, loose=False):
        ranked = []
        for spot in spots:
            p = place(spot, loose)
            if p is None:
                continue
            for lane in lanes:
                got = walled_in(*spot, lane)
                if got:
                    sq, door, o = got
                    ranked.append(((p, bool((set(sq) | {o}) & furnished), lane or 0),
                                   (*spot, lane, door)))
        return min(ranked)[1] if ranked else None

    full = [s for s in spots if _shaft(*s, under) == _core(*s)]
    for some in (full, [s for s in spots if s not in set(full)]):
        for lanes in WELL_TRIES[well]:
            got = best(lanes, some)
            # Not in a room it was meant for: in a bedroom, behind a door.
            if got is None and kinds is not None:
                got = best(lanes, some, loose=True)
            if got:
                return got
    return None


def plan_basement(parent, spec: BasementSpec, seed: int, settings) -> Basement | None:
    """Lay out `spec` under `parent` (a layout.Building), or None when the
    ground floor has nowhere for the stairs. On success the parent's ground
    floor is cleared over the flight and opened (Plan.holes)."""
    from .layout import Building, _cells_for, _clear_for_stairs, _is_wall_piece, build_plan
    ground = parent.storeys[0]
    h, w = spec.mask.shape
    # The basement's squares in the parent's tiles.
    under = np.zeros((parent.height, parent.width), dtype=bool)
    for y in range(parent.height):
        by = y - spec.dy
        if 0 <= by < h:
            for x in range(parent.width):
                bx = x - spec.dx
                if 0 <= bx < w:
                    under[y, x] = spec.mask[by, bx]
    avoid = {c for s in parent.stairs_at(0) for c in _run(*s)}
    for x, y, d in parent.stairs_at(0):
        # The hall's only square beside the flight up stays the hall's.
        beside = [(a, b) for a, b in (((x - 1, y), (x + 1, y)) if d == "N" else ((x, y - 1), (x, y + 1)))
                  if 0 <= a < parent.width and 0 <= b < parent.height
                  and ground.grid[b][a] == ground.grid[y][x]]
        if len(beside) == 1:
            avoid.add(beside[0])
    for role, x, y, d in ground.furniture:
        if role == "elevator_door":     # both sides of it: a wall must not cross it
            avoid |= {(a - i, b) if d == "W" else (a, b - i)
                      for a, b in _cells_for(role, x, y, d) for i in (0, 1)}
    if ground.private_flats:
        avoid |= ground.public_path
        avoid |= {(x, y) for y, row in enumerate(ground.grid) for x, rid in enumerate(row)
                  if rid and (ground.rooms[rid - 1].unit or ground.rooms[rid - 1].access_role)}
    kinds = STAIR_ROOMS if spec.tier == "house" else None
    # Homes and works go down behind a door at the top of the stairs; other
    # buildings' stairs come up in a stair hall of their own.
    well = ("stairwell" if spec.tier == "house"
            or (spec.tier == "large" and spec.kind == "industrial") else "hall")
    spot = find_stair_spot(ground, under, kinds, avoid, well)
    if spot is None:
        return None
    sx, sy, d, lane, door = spot
    here = (sx - spec.dx, sy - spec.dy, d)
    core = _shaft(*here, spec.mask)
    # Keep only the 4-connected component of spec.mask reachable from the
    # stairs, so narrow-waisted footprints never leave isolated basement rooms.
    reach = np.zeros_like(spec.mask, dtype=bool)
    mh, mw = spec.mask.shape
    q = [(cx, cy) for cx, cy in _run(*here)
         if 0 <= cx < mw and 0 <= cy < mh and spec.mask[cy, cx]]
    for cx, cy in q:
        reach[cy, cx] = True
    while q:
        cx, cy = q.pop()
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if 0 <= nx < mw and 0 <= ny < mh and spec.mask[ny, nx] and not reach[ny, nx]:
                reach[ny, nx] = True
                q.append((nx, ny))
    mask = (reach if reach.any() else spec.mask).tolist()
    kind, finished = (f"basement_{spec.kind}", False)
    if spec.tier == "house" and spec.kind in ("house", None):
        kind, finished = _house_basement(seed)
    storeys = [build_plan(w, h, seed=seed + 977 * i, kind=kind,
                          mask=mask, ground=False, settings=settings, core=core,
                          level=i, levels=spec.levels + 1, stairs=here,
                          corridor=spec.tier == "installation")
               for i in range(spec.levels)]
    for st in storeys:
        st.windows = []
        _clear_for_stairs(st, *here)
    building = Building(width=w, height=h, storeys=storeys, stairs=[here] * spec.levels)
    sq = _well(sx, sy, d, lane)
    clear = _wall_off(ground, sq, door)
    # A wall piece two or three squares long with one end in the new hall
    # would hang across its wall, in two rooms.
    ground.furniture = [f for f in ground.furniture if not _is_wall_piece(f[0])
                        or len({c in sq for c in _cells_for(f[0], f[1], f[2], f[3])}) == 1]
    # Keep a 1-tile walkable ring around the stairwell free of floor
    # furniture so a middle-of-room stairwell never has its side halls
    # choked by armchairs or sofas.
    ring = {(nx, ny) for ax, ay in sq
            for nx, ny in ((ax + 1, ay), (ax - 1, ay), (ax, ay + 1), (ax, ay - 1))
            if (nx, ny) not in sq}
    clear |= ring
    ground.furniture = [f for f in ground.furniture if _is_wall_piece(f[0])
                        or not (set(_cells_for(f[0], f[1], f[2], f[3])) & clear)]
    ground.holes |= set(_top(sx, sy, d)[1:])
    # The basement adds a new stairwell/door after the ground floor was
    # furnished, so clear any furniture now blocking routes between rooms,
    # hallways, doors, or the basement access itself.
    from .layout.furnishing import _clear_blocked_routes, _stair_route_bounds, _ways_in

    stair_feet, rising = _stair_route_bounds(parent.stairs_at(0))
    _clear_blocked_routes(ground, _ways_in(parent, 0, ground),
                          stair_feet=stair_feet, rising=rising)
    # _wall_off carves a new hall room (and may move a wall switch into it),
    # so ensure every ground-floor room still has a light switch.
    from .layout.assemble import _relight, _wall_edge
    blocked_edges = (ground.railing | ground.open_edge
                     | {_wall_edge(dx, dy, dd) for dx, dy, dd in ground.doors}
                     | {_wall_edge(wx, wy, wd) for wx, wy, wd in ground.windows})
    _relight(ground, set(range(1, len(ground.rooms) + 1)), blocked_edges)
    return Basement(building, spec.dx, spec.dy, spec.levels, finished,
                    seed if spec.tier == "house" else None)


def _wall_off(ground, squares: list[tuple[int, int]], door: tuple[int, int, str]) -> set:
    """Make `squares` a hall of their own, of the same flat as the room they
    are cut from, with `door` into that room. Returns what has to be cleared
    of furniture: the hall, and the squares either side of its door."""
    from .layout import Room, _cells_for, _is_wall_piece
    from .layout.assemble import _wall_edge
    a, b = squares[0]
    was = ground.rooms[ground.grid[b][a] - 1]
    xs, ys = [p[0] for p in squares], [p[1] for p in squares]
    ground.rooms.append(Room(min(xs), min(ys), max(xs), max(ys), kind="hall",
                             unit=was.unit, business=was.business))
    for x, y in squares:
        ground.grid[y][x] = len(ground.rooms)
    ground.doors.append(door)
    # A wall thin_plan() kept inside the room would stand across the stairs:
    # it goes, and what hung on it with it.
    inside = set(squares)
    across = {(x, y, d) for x, y, d in ground.kept_walls
              if {(x, y), (x, y - 1) if d == "N" else (x - 1, y)} <= inside}
    if across:
        ground.kept_walls -= across
        ground.wall_pieces -= across
        ground.furniture = [f for f in ground.furniture if not _is_wall_piece(f[0])
                            or not any(_wall_edge(cx, cy, f[3]) in across
                                       for cx, cy in _cells_for(*f))]
    x, y, e = door
    return set(squares) | {(x, y), (x, y - 1) if e == "N" else (x - 1, y)}


# The bare walls a house's cellar may have, as (style table, variant index,
# weight): grey block (the industrial kit), painted block, and the coloured
# commercial plaster. Which a cellar gets is a function of its seed.
CELLAR_WALLS = (("industrial", None, 40), ("civic", 0, 20), ("civic", 1, 15),
                ("civic", 2, 15), ("civic", 3, 10))


def _cellar_walls(seed: int | None) -> dict:
    from . import catalog as C
    if seed is None:
        return C.SPECIAL_STYLES["industrial"]
    table, i, _w = random.Random(seed ^ 0x3C6EF372).choices(
        CELLAR_WALLS, weights=[w for _t, _i, w in CELLAR_WALLS])[0]
    return C.SPECIAL_STYLES[table] if i is None else C.SPECIAL_STYLE_VARIANTS[table][i]


def basement_style(style: dict | None, finished: bool = False,
                   seed: int | None = None) -> dict:
    """The building's style with concrete walls and floors: the industrial kit,
    or for a house's cellar (`seed` given) one of CELLAR_WALLS laid over
    concrete. A finished cellar keeps the house's own interior walls and floor."""
    from . import catalog as C
    plant = _cellar_walls(seed)
    concrete = C.SPECIAL_STYLES["industrial"]
    out = dict(style or {})
    out.update(exterior=plant["exterior"], roof=None, trim=None, shutters=None,
               grime=None, windows_by_levels=None)
    if not (finished and out.get("interior") and out.get("floor")):
        out.update(interior=plant["interior"], floor=concrete["floor"])
    out.setdefault("name", "basement")
    return out


def render_basement(b: Basement, label: str, style: dict | None) -> str:
    from .tbx import render_tbx
    return render_tbx(b.building, label, basement_style(style, b.finished, b.seed), roof=False)
