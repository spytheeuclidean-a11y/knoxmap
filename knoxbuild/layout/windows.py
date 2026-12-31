"""Window and facade bay placement for finished building plans."""
from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

from ..uses import FRONT_ROOMS
from .access import door_sides
from .core import RETAIL_ROOMS
from .openings import _outside_runs, _room_at

if TYPE_CHECKING:
    from .furnishing import Building


# Tiles of wall per window bay, by what the building is, on its front and on
# its other sides. Not a setting: how glazed a facade is follows from what the
# building is. A tile is about a metre, and real buildings put a window in
# roughly every room-width of wall: a house every four metres or so across its
# front and fewer down the side; flats every three metres on every side, since
# each flat looks out wherever it can; offices and hotels close to a band of
# glass; a works or a barn only a few high windows. The old spacings (nine and
# sixteen tiles for flats) left city blocks looking like warehouses.
FACADE_SPACING = {
    "house": (3, 4), "apartment": (3, 3), "barn": (10, 20), "shed": (12, 24),
    # An airport terminal is glass: a pane every tile, both sides. A hangar
    # has solid metal/concrete walls with sparse high bay windows.
    "terminal": (1, 1),
    "hangar": (8, 12),
    "garage": (12, 24),
    "industrial": (6, 9), "shop": (3, 5), "restaurant": (3, 5),
    "civic": (2, 2), "school": (3, 3), "church": (4, 5), "medical": (3, 3),
}
DEFAULT_FACADE_SPACING = (4, 6)
# Towers are glass: from this many storeys an office or hotel is glazed on
# every tile of its outside wall.
GLASS_TOWER_FROM_LEVELS = 8
# The ground floor of a shop or restaurant is its shop front: glass across the
# front, broken only by the door.
SHOP_FRONT_KINDS = {"shop", "restaurant"}
# Buildings laid out like a house, where each room takes only the windows it
# needs. Elsewhere a room takes whatever its stretch of facade offers - an
# open office along a glazed wall is not limited to one window.
HOUSE_LIKE_KINDS = {"house", "barn", "shed", None}
# A house window per this many tiles of a room's outside wall, and the tiles
# kept clear either side of a shuttered window (its shutters, and a gap).
HOUSE_WINDOW_EVERY = 3
WINDOW_CLEARANCE_SHUTTERED = 2
# Most windows one room may take, whatever the facade offers it.
ROOM_WINDOW_CAP = {
    "bathroom": 1, "storage": 1, "hall": 2, "garage": 0, "shed": 1, "elevator": 0,
    "kitchen": 2, "bedroom": 3, "dining": 3, "office": 2, "livingroom": 5,
    "kidsbedroom": 2, "closet": 0, "laundry": 1,
    "generalstore": 6, "conveniencestore": 6, "clothingstore": 6, "cafe": 6,
}
DEFAULT_ROOM_WINDOW_CAP = 4
# Outside house-like buildings a facade keeps its rhythm whatever is behind
# it - a stockroom or washroom on an office front still has its window - so
# only these are capped. Limiting bathrooms and storerooms as in a house left
# a third of an office block's bays empty, holes all over the grid.
SERVICE_WINDOW_CAP = {"garage": 0, "mechanic": 0, "elevator": 0, "shed": 1}
# Rooms that must not be left without daylight.
# Kept to the rooms that matter: guaranteeing every office and dining room a
# window as well pushed facades back up to 1.09 windows per ten tiles of wall.
# Those rooms still get windows from the bays; they just are not promised one.
LIVED_IN = {"livingroom", "openplan", "bedroom", "kidsbedroom", "kitchen",
            "classroom", "restaurant"}
MIN_WALL_FOR_WINDOW = 3


def _facade_runs(grid: list[list[int]]) -> list[tuple[str, list[tuple[int, int, str, int, int]]]]:
    """The building's outside walls as straight runs.

    Each edge is (x, y, dir, inside_x, inside_y): where BuildingEd draws the
    wall, and the tile of the building behind it.
    """
    outside = [0] * len(grid[0])
    lines: dict[tuple[str, int], list[int]] = {}
    for y, row in enumerate(grid):
        above = grid[y - 1] if y else outside
        below = grid[y + 1] if y + 1 < len(grid) else outside
        for x, (here, up, down, left, right) in enumerate(
                zip(row, above, below, [0, *row], [*row[1:], 0])):
            if not here:
                continue
            if not up:
                lines.setdefault(("N", y), []).append(x)
            if not down:
                lines.setdefault(("S", y + 1), []).append(x)
            if not left:
                lines.setdefault(("W", x), []).append(y)
            if not right:
                lines.setdefault(("E", x + 1), []).append(y)
    runs = []
    for (side, fixed), positions in lines.items():
        positions.sort()
        run: list[int] = []
        for p in positions + [None]:
            if run and (p is None or p != run[-1] + 1):
                edges = []
                for m in run:
                    if side == "N":
                        edges.append((m, fixed, "N", m, fixed))
                    elif side == "S":
                        edges.append((m, fixed, "N", m, fixed - 1))
                    elif side == "W":
                        edges.append((fixed, m, "W", fixed, m))
                    else:
                        edges.append((fixed, m, "W", fixed - 1, m))
                runs.append((side, edges))
                run = []
            if p is not None:
                run.append(p)
    return runs


def _room_edges(grid: list[list[int]]) -> set[tuple[int, int, str]]:
    """The walls BuildingEd draws between one room and the next.

    _facade_runs only knows about the outside of the building. These are just
    as real to the renderer: where a room wall meets the facade on the same
    tile, that tile carries both a west and a north wall and is drawn as one
    corner piece.
    """
    h, w = len(grid), len(grid[0])
    out: set[tuple[int, int, str]] = set()
    for y in range(h):
        for x in range(w):
            here = grid[y][x]
            if not here:
                continue
            if x > 0 and grid[y][x - 1] and grid[y][x - 1] != here:
                out.add((x, y, "W"))
            if y > 0 and grid[y - 1][x] and grid[y - 1][x] != here:
                out.add((x, y, "N"))
    return out


def _sides_of(grid: list[list[int]], x: int, y: int, d: str) -> tuple[int, int]:
    """The room ids either side of a wall edge; 0 is outside."""
    h, w = len(grid), len(grid[0])

    def at(px, py):
        return grid[py][px] if 0 <= px < w and 0 <= py < h else 0

    return (at(x - 1, y), at(x, y)) if d == "W" else (at(x, y - 1), at(x, y))


def _doors_off_corners(storey, edges: set, corners: set) -> int:
    from .furnishing import DOOR_SPOTS_TRIED
    """Slide a door off an inside corner, where there is somewhere to slide to.

    A door has the same trouble a window does - BuildingEd draws a tile
    carrying both a west and a north wall as one corner piece, and a door on
    one comes out as neither door nor wall. On a shipped town map 989 doorways
    of 57,357 sat on one, over 741 buildings, which is what a player reads as
    a door that will not open.

    It moves along its own wall to the nearest tile that is not a corner, and
    where that whole boundary is corners - a stepped diagonal wall is one or
    two tiles long - to a clean wall the room shares with some other
    neighbour. Never at the cost of shutting a room off: every swap is checked
    against the rooms that could be reached before it.
    """
    keep_off = set(storey.party) | set(getattr(storey, "wall_pieces", ())) | storey.blocked_entrances
    # Every wall that is not a corner, by the pair of rooms it stands between.
    # Sliding along the door's own wall is not enough: a stepped diagonal side
    # is a wall one or two tiles long, so there is nowhere on it to slide to.
    # A door only has to separate the same two spaces, and the rest of that
    # boundary will do.
    boundary: dict[tuple[int, int], list] = {}
    for (ex, ey, ed) in edges:
        if (ex, ey) in corners or (ex, ey, ed) in keep_off:
            continue
        if storey.stair_steps.intersection(door_sides((ex, ey, ed))):
            continue
        boundary.setdefault(_sides_of(storey.grid, ex, ey, ed), []).append((ex, ey, ed))

    def homes(pair) -> tuple:
        """Which dwellings a wall stands between; -1 is the outside."""
        return tuple(sorted(storey.rooms[r - 1].unit if r else -1 for r in pair))

    def joinable(pair) -> bool:
        """Whether a door may hang between these two rooms at all."""
        a, b = pair
        if a == b or (a and storey.rooms[a - 1].is_shaft) \
                or (b and storey.rooms[b - 1].is_shaft):
            return False
        # Never a door from one person's flat into the next.
        ua, ub = homes(pair)
        return not (ua > 0 and ub > 0 and ua != ub)

    # Not from outside: a floor above the ground has no outside door, so a
    # walk that started there reached nothing and the check below waved
    # everything through. From a room, so it holds on every storey, and with
    # the outside among the rooms it reaches, so a front door cannot be moved
    # indoors either.
    start = next((i for i, r in enumerate(storey.rooms, 1) if not r.is_shaft), 0)

    def reaches(doors) -> set:
        """What can be walked to from inside, through doors alone. 0 is the
        outside, so it is in the set when a way in survives."""
        adj: dict[int, set] = {}
        for (x, y, d) in doors:
            a, b = _sides_of(storey.grid, x, y, d)
            if a == b:
                continue
            adj.setdefault(a, set()).add(b)
            adj.setdefault(b, set()).add(a)
        seen, stack = {start}, [start]
        while stack:
            here = stack.pop()
            # The outside counts as reached, so a way in cannot be moved
            # away, but it is not a corridor: going out of the front door and
            # round to the back is not how a room is got into.
            if here == 0:
                continue
            for nxt in adj.get(here, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return seen

    moved = 0
    for i, (x, y, d) in enumerate(storey.doors):
        if (x, y) not in corners:
            continue
        door = x, y, d
        limit = storey.entrance_limits.get(door)
        want = _sides_of(storey.grid, x, y, d)
        taken = set(storey.doors)
        before = reaches(storey.doors)
        spots = [s for s in boundary.get(want, ()) if s not in taken and (limit is None or s in limit)]
        if not spots and not storey.private_flats and limit is None:
            # That boundary is corners end to end. The room still has to open
            # onto something, so any clean wall it shares with a neighbour
            # will do - as long as the door keeps its job. A wall between the
            # same two dwellings only: move a flat's front door onto an inside
            # wall and the flat has no front door, move it onto the corridor
            # somewhere else and the flat it lands on has two.
            mine = {r for r in want if r}
            role = homes(want)
            spots = [s for pair, places in boundary.items()
                     if joinable(pair) and mine & set(pair) and homes(pair) == role
                     # not through the garage: it is no way through
                     and not any(r and storey.rooms[r - 1].kind == "garage"
                                 for r in set(pair) - mine)
                     for s in places if s not in taken]
        # The nearest first, so a front door stays on the front of the house.
        spots.sort(key=lambda s: (abs(s[0] - x) + abs(s[1] - y), s))
        for spot in spots[:DOOR_SPOTS_TRIED]:
            trial = list(storey.doors)
            trial[i] = spot
            if reaches(trial) >= before:
                storey.doors[i] = spot
                if limit is not None:
                    storey.entrance_limits.pop(door)
                    storey.entrance_limits[spot] = limit
                moved += 1
                break
    return moved


def _front_side(building: "Building", kind: str | None) -> set[str]:
    """Which walls count as the front, and get the closer window spacing.

    For a house, the wall with the front door. For a block of flats, both long
    sides: the ends are where the corridor comes out, and the flats look out
    over the street from the sides.
    """
    ground = building.storeys[0]
    if kind == "apartment" and ground.core is not None:
        x0, y0, x1, y1 = ground.core
        return {"W", "E"} if (y1 - y0) >= (x1 - x0) else {"N", "S"}
    for x, y, d in ground.doors:
        # An outside door has building on exactly one side of it.
        if d == "N":
            above, below = _room_at(ground, x, y - 1), _room_at(ground, x, y)
            if bool(above) != bool(below):
                return {"N"} if below else {"S"}
        else:
            left, right = _room_at(ground, x - 1, y), _room_at(ground, x, y)
            if bool(left) != bool(right):
                return {"W"} if right else {"E"}
    return {"S"}


def _bays(by_side: dict, front: set[str], near: int, far: int,
          only: set[str] | None = None) -> list[tuple[int, int, str, int, int]]:
    """Window positions along each side, `near` tiles apart on the front and
    `far` elsewhere. `only` limits them to those sides."""
    bays: list[tuple[int, int, str, int, int]] = []
    for side, edges in by_side.items():
        if only is not None and side not in only:
            continue
        # Position along the side: x for north and south faces, y for west
        # and east.
        along = (lambda e: e[3]) if side in ("N", "S") else (lambda e: e[4])
        positions = sorted({along(e) for e in edges})
        if len(positions) < MIN_WALL_FOR_WINDOW:
            continue
        spacing = max(1, near if side in front else far)
        if side not in front and len(positions) < spacing:
            continue            # a short side stays blank
        inner = positions[1:-1]
        if spacing == 1:
            chosen = set(inner)
        else:
            count = max(1, round(len(inner) / spacing))
            step = len(inner) / count
            chosen = {inner[int((i + 0.5) * step)] for i in range(count)}
        bays.extend(e for e in edges if along(e) in chosen)
    return bays


def _apartment_window_columns(storeys, bays_for):
    """Plan one set of windows per repeated residential facade."""
    from .furnishing import SWITCH, _wall_edge
    groups = defaultdict(list)
    for level, storey in enumerate(storeys[1:], 1):
        if not storey.private_flats:
            continue
        outside = {e[:3]: storey.grid[e[4]][e[3]]
                   for _side, run in _facade_runs(storey.grid) for e in run}
        facade = outside.keys()
        exposed = facade - storey.party - storey.railing
        edges = facade | _room_edges(storey.grid)
        corners = {(x, y) for x, y, d in edges
                   if (x, y, "N" if d == "W" else "W") in edges}
        _doors_off_corners(storey, edges, corners)
        obstructed = {(x + (offset if d == "N" else 0),
                       y + (offset if d == "W" else 0), d)
                      for x, y, d in storey.doors for offset in (-1, 0, 1)}
        # Wall decor may move for a window. Keep the fixed light switches.
        obstructed.update(_wall_edge(x, y, d)
                          for role, x, y, d in storey.furniture if role == SWITCH)
        legal = {}
        for edge in exposed - obstructed - storey.open_edge:
            r = storey.rooms[outside[edge] - 1]
            if edge[:2] not in corners and not (r.is_shaft or r.is_balcony) \
                    and SERVICE_WINDOW_CAP.get(r.kind, 1):
                legal[edge] = outside[edge] if r.kind in LIVED_IN else 0
        # A setback, balcony edge or newly exposed wall has its own facade.
        groups[frozenset(exposed)].append((level, legal))

    def beside(edge):
        x, y, d = edge
        for offset in (0, -1, 1):
            yield x + (offset if d == "N" else 0), y + (offset if d == "W" else 0), d

    result = {}
    for floors in groups.values():
        available = set.intersection(*(set(legal) for _, legal in floors))
        lights = {edge: {(level, legal[edge]) for level, legal in floors if legal[edge]}
                  for edge in available}
        unlit = set().union(*lights.values())
        columns = []

        def add(edge):
            columns.append(edge)
            unlit.difference_update(lights[edge])
            available.difference_update(beside(edge))

        # A blocked bay can move one tile on its facade, once for every
        # storey in the group. Furniture placement cannot move it again.
        for bay in bays_for(storeys[floors[0][0]].grid):
            edge = next((p for p in beside(bay[:3]) if p in available), None)
            if edge is not None:
                add(edge)
        # Supplement the regular bays once for the whole facade. Prefer a
        # column that gives daylight to the most rooms across these floors.
        while unlit:
            edge = max(sorted(available), key=lambda p: len(lights[p] & unlit), default=None)
            if edge is None or not lights[edge] & unlit:
                break
            add(edge)
        for level, _ in floors:
            result[level] = columns
    return result


def _place_windows(building: "Building", kind: str | None,
                   shop_ground: bool = False) -> None:
    """Windows in bays down the facade, the same bays on every storey.

    Two things made the buildings look wrong. Windows were spaced along every
    wall at the same pitch, so a house was as glazed down its side as across
    its front; and each storey placed its own, so no window sat above the one
    below. Real facades are built in bays: the positions are decided once for
    the building and repeated floor by floor, and a storey skips a bay only
    where the room behind has no use for a window.

    How many bays there are is not a setting. It follows from what the
    building is (FACADE_SPACING): a glass tower, a shop front, a block of
    flats and a barn are glazed nothing alike, and one dial for all of them
    could only ever be right for one.

    Bays are counted along each side of the building rather than along each
    straight run of wall. A building on its real footprint at 38 degrees has
    no straight runs at all - its sides are staircases of one- and two-tile
    steps - and requiring three tiles of straight wall left such a house with
    two windows. Counting along the side puts a window every few steps of the
    staircase, the way it would sit on the real diagonal wall.
    """
    if not building.storeys:
        return
    from .furnishing import (
        NARROW_FRONT_WINDOWS,
        _blocks,
        _cells_for,
        _is_wall_piece,
        _tiles_under,
        _under_a_window,
        _wall_edge,
    )
    front = _front_side(building, kind)
    near, far = FACADE_SPACING.get(kind or "house", DEFAULT_FACADE_SPACING)
    if kind == "civic" and len(building.storeys) >= GLASS_TOWER_FROM_LEVELS:
        near = far = 1
    by_side: dict[str, list[tuple[int, int, str, int, int]]] = {}
    for side, wall in _facade_runs(building.storeys[0].grid):
        by_side.setdefault(side, []).extend(wall)
    bays = _bays(by_side, front, near, far)
    ground_bays = bays
    glass: list[tuple[int, int, str, int, int]] = []
    glass_set: set = set()
    # A storey stepped back from the ones below has its own outside walls.
    bays_by_grid: dict = {}

    def bays_for(grid):
        key = tuple(tuple(bool(v) for v in row) for row in grid)
        if key not in bays_by_grid:
            sides: dict[str, list] = {}
            for side, wall in _facade_runs(grid):
                sides.setdefault(side, []).extend(wall)
            bays_by_grid[key] = _bays(sides, front, near, far)
        return bays_by_grid[key]

    if kind in SHOP_FRONT_KINDS or shop_ground:
        glass = _bays(by_side, front, 1, far, only=front)
        # Glass only where there is a shop behind it: a block of flats' long
        # sides are both "front", and its offices and toilets were glazed
        # like the shops.
        g0 = building.storeys[0]
        sales = RETAIL_ROOMS | FRONT_ROOMS | {"restaurant"}
        glass = [b for b in glass if g0.grid[b[4]][b[3]]
                 and g0.rooms[g0.grid[b[4]][b[3]] - 1].kind in sales]
        glass_set = set(glass)
        ground_bays = glass + [b for b in bays if b not in glass_set]
    house_like = kind in HOUSE_LIKE_KINDS
    apartment_columns = (_apartment_window_columns(building.storeys, bays_for)
                         if kind == "apartment" else {})

    for level, storey in enumerate(building.storeys):
        if level in apartment_columns:
            storey.windows[:] = apartment_columns[level]
            continue
        # Where the floor below put its windows. A house is laid out room by
        # room on every storey, so its rooms upstairs are not the rooms
        # downstairs and its windows landed wherever this floor's rooms
        # happened to want them: looking up at one from the street, 27 of
        # every 100 upstairs windows stood above a window. A wall that has a
        # window below it takes that column first, and the even spacing fills
        # whatever is left.
        under = set(building.storeys[level - 1].windows) if level else set()
        wall_edges = set(getattr(storey, "wall_pieces", set()))
        # Every tile of whatever hangs on a wall, not only the one it is anchored
        # on: wall_pieces holds one edge per piece, so a three-tile whiteboard
        # kept a window off its first tile and had one through the other two.
        for role, fx, fy, fd in storey.furniture:
            if _is_wall_piece(role):
                try:
                    cells = _cells_for(role, fx, fy, fd)
                except KeyError:
                    cells = [(fx, fy)]
                wall_edges |= {_wall_edge(cx, cy, fd) for cx, cy in cells}
        blocked = set(wall_edges) | storey.party | storey.railing
        if house_like:
            # Shuttered windows extend onto the adjacent wall tile on either
            # side, so keep them at least one tile clear of wall decor too.
            for ex, ey, ed in wall_edges:
                blocked.add((ex - 1, ey, ed) if ed == "N" else (ex, ey - 1, ed))
                blocked.add((ex + 1, ey, ed) if ed == "N" else (ex, ey + 1, ed))
        # Edges with a dresser, shelf or lamp behind them. A window there has
        # its square cleared, and in a full room the piece has nowhere else
        # to go and is thrown away: nine in ten of the pieces the clear-up
        # took out stood at a window. A house window moves along its wall to
        # a clear stretch when there is one; a room gets its window anyway.
        behind = set()
        cover = set()
        for role, fx, fy, fd in storey.furniture:
            if _blocks(role):
                cover.update(_tiles_under(role, fx, fy, fd))
            if _blocks(role) and not _under_a_window(role):
                for cx, cy in _tiles_under(role, fx, fy, fd):
                    behind |= {(cx, cy, "N"), (cx, cy + 1, "N"), (cx, cy, "W"), (cx + 1, cy, "W")}

        def hemmed(edge) -> bool:
            """A window whose square has furniture both sides of it along the
            wall: the gap between two dressers, a pocket nobody can open it
            from."""
            x, y, d = edge
            sides = ((x - 1, y), (x + 1, y), (x - 1, y - 1), (x + 1, y - 1)) if d == "N"                 else ((x, y - 1), (x, y + 1), (x - 1, y - 1), (x - 1, y + 1))
            return (sides[0] in cover and sides[1] in cover) or (sides[2] in cover and sides[3] in cover)

        def worse(edge) -> int:
            return 2 if edge in behind else 1 if hemmed(edge) else 0
        # No window where a tile carries both a west and a north wall - the
        # inside corner of every step down a diagonal side. BuildingEd draws
        # that corner as one piece; a window there replaced it with a window
        # facing one way, and the other half of the wall was left out.
        #
        # A room wall counts as much as the facade does. This used to ask
        # _facade_runs alone, which only knows the outside of the building, so
        # the corner where a room's wall meets the facade was not blocked -
        # and that is most of them. Counted on a city map: 290 windows over
        # 60 buildings hanging in a gap, every one of them where an inside
        # wall arrives at the outside one on the same tile.
        edges = {(x, y, d) for _side, wall in _facade_runs(storey.grid)
                 for x, y, d, _ix, _iy in wall} | _room_edges(storey.grid)
        on_corner = {(x, y) for x, y, d in edges
                     if (x, y, "N" if d == "W" else "W") in edges}
        blocked |= {(x, y, d) for x, y, d in edges if (x, y) in on_corner}
        # Doors land on those corners too, and break them the same way. They
        # move along their wall rather than being dropped, so nothing is shut
        # in - and it happens before the windows are placed, which keep clear
        # of wherever the doors end up.
        _doors_off_corners(storey, edges, on_corner)
        # Shuttered windows need the tile either side for their shutters: a
        # window two tiles from a door or another window had its shutters
        # jammed against the frame or overlapping the next one's.
        clear = WINDOW_CLEARANCE_SHUTTERED if house_like else 1
        for x, y, d in storey.doors:
            for off in range(-clear, clear + 1):
                blocked.add((x + off, y, d) if d == "N" else (x, y + off, d))
        placed: list[tuple[int, int, str]] = []

        def spaced(x, y, d):
            for px, py, pd in placed:
                if pd != d:
                    continue
                if d == "N" and py == y and abs(px - x) <= clear:
                    return False
                if d == "W" and px == x and abs(py - y) <= clear:
                    return False
            return True

        def add(edge):
            # Never across the hole in a mall floor. That edge is a railing
            # over the concourse below, and glazing it put windows in mid-air
            # inside the building.
            if edge in storey.railing or edge in storey.open_edge:
                return
            storey.windows.append(edge)
            placed.append(edge)

        taken: dict[int, int] = {}
        if house_like and under:
            # Every column the floor below glazed, in one pass over the
            # facade rather than room by room: the room boundaries upstairs
            # are not the ones downstairs, and asking per room left half the
            # columns to the even spacing again.
            where = {(x, y, d): (ix, iy)
                     for _side, wall in _facade_runs(storey.grid)
                     for x, y, d, ix, iy in wall}
            for edge in sorted(under):
                spot = where.get(edge)
                if spot is None or edge in blocked or not spaced(*edge):
                    continue
                # A facade is built in columns. Where the window below stands
                # and a dresser or a shelf is against the wall upstairs, the
                # window goes in anyway: the clear-up moves the piece, and
                # dropping the column instead is what gave the town away.
                # A hemmed edge - furniture both sides of a pocket - still
                # gives way, because there the window cannot be opened.
                if worse(edge) and edge not in behind:
                    continue
                idx = storey.grid[spot[1]][spot[0]]
                if not idx:
                    continue
                room = storey.rooms[idx - 1]
                cap = 0 if room.is_core else ROOM_WINDOW_CAP.get(
                    room.kind, DEFAULT_ROOM_WINDOW_CAP)
                if room.is_shaft or taken.get(idx, 0) >= cap:
                    continue
                add(edge)
                taken[idx] = taken.get(idx, 0) + 1
        if house_like:
            # A house's windows are placed room by room, centred on each
            # outside wall and evenly spread along it, as Knox County's are.
            # Bays laid out for the whole facade put two or three windows
            # side by side in one room and none along the rest of the wall.
            for idx, room in enumerate(storey.rooms, 1):
                if room.is_shaft:
                    continue
                cap = ROOM_WINDOW_CAP.get(room.kind, DEFAULT_ROOM_WINDOW_CAP)
                if room.is_core:
                    cap = 0
                # The street front first, then the longest wall: taking the
                # longest first spent a front room's few windows on its side
                # wall and left the house blank to the street.
                runs = sorted(_outside_runs(storey, idx),
                              key=lambda r: (r[0] not in front, -len(r[1])))
                for _side, wall in runs:
                    if taken.get(idx, 0) >= cap or len(wall) < MIN_WALL_FOR_WINDOW:
                        continue
                    n = max(1, min(cap - taken.get(idx, 0),
                                   (len(wall) + 1) // HOUSE_WINDOW_EVERY))
                    for k in range(n):
                        i = int((k + 0.5) * len(wall) / max(1, n))
                        # The nearest spot to the even spacing that is clear
                        # of doors, corners and the other windows.
                        for j in sorted(range(1, len(wall) - 1),
                                        key=lambda j: (worse(wall[j]), abs(j - i))):
                            edge = wall[j]
                            if edge not in blocked and spaced(*edge):
                                add(edge)
                                taken[idx] = taken.get(idx, 0) + 1
                                break
        for x, y, d, ix, iy in ([] if house_like else (ground_bays if level == 0 else bays_for(storey.grid))):
            if (x, y, d) in blocked:
                continue
            idx = storey.grid[iy][ix]
            if not idx:
                continue
            room = storey.rooms[idx - 1]
            if house_like:
                cap = ROOM_WINDOW_CAP.get(room.kind, DEFAULT_ROOM_WINDOW_CAP)
            else:
                cap = SERVICE_WINDOW_CAP.get(room.kind, 1 << 30)
            if room.is_shaft:
                continue
            # A corridor or stair hall along an outside wall gets that wall's
            # windows like any room: capped at one, a corridor running the
            # length of a tower's side left sixty tiles of blank brick.
            if taken.get(idx, 0) >= cap:
                continue
            add((x, y, d))
            taken[idx] = taken.get(idx, 0) + 1
            if level == 0 and (kind in SHOP_FRONT_KINDS or shop_ground) \
                    and (x, y, d, ix, iy) in glass_set:
                storey.shop_front.add((x, y, d))

        # The bays keep windows in columns, but a room they miss would have no
        # daylight at all. Any room people spend time in that still has none
        # gets one in the middle of its longest outside wall.
        for idx, room in enumerate(storey.rooms, 1):
            if taken.get(idx) or room.kind not in LIVED_IN:
                continue
            for _side, wall in _outside_runs(storey, idx):
                # A straight wall keeps its corners clear; a one- or two-tile
                # step of a diagonal wall has no corners to spare.
                inner = wall[1:-1] if len(wall) >= MIN_WALL_FOR_WINDOW else wall
                candidates = sorted(inner, key=lambda e: (worse(e), abs(
                    wall.index(e) - len(wall) // 2)))
                spot = next((e for e in candidates if e not in blocked and spaced(*e)), None)
                if spot is not None:
                    add(spot)
                    taken[idx] = 1
                    break

        # A British terraced house four or five tiles wide
        # (profile.narrow_stairs) is built like Liverpool's: on the street, the
        # door and a window downstairs and two windows above, one over each.
        # The shutter gap kept either side of the door left the street a door
        # and bare brick, and British styles have no shutters.
        if house_like and getattr(building.profile, "narrow_stairs", False):
            street_side = {building.street} if building.street else front
            runs = [[(x, y, d) for x, y, d, _ix, _iy in wall]
                    for side, wall in _facade_runs(storey.grid) if side in street_side]
            front_edges = [e for run in runs for e in run]
            ends = {e for run in runs for e in (run[0], run[-1])}
            ground = building.storeys[0]
            # Upstairs, the columns of the ground floor's door and window.
            below = (set(ground.doors) | set(ground.windows)) if level else set()
            want = NARROW_FRONT_WINDOWS[min(level, 1)]
            doors = set(storey.doors)
            have = [e for e in front_edges if e in set(storey.windows)]
            spots = [e for e in front_edges
                     if e not in doors and e not in storey.party and e not in have
                     and e not in storey.railing and e not in storey.open_edge
                     and (e[0], e[1]) not in on_corner]
            hung_over = set()
            while len(have) < want and spots:
                # Over a ground-floor opening, clear of anything hung there,
                # off the wall's ends (next door's party wall), not beside
                # another window, and then as far from the door as that allows.
                spot = max(spots, key=lambda e: (
                    e in below, e not in wall_edges, e not in ends,
                    all(abs(e[0] - w[0]) + abs(e[1] - w[1]) > 1 for w in have),
                    min((abs(e[0] - x) + abs(e[1] - y) for x, y, _d in doors), default=0)))
                add(spot)
                have.append(spot)
                spots.remove(spot)
                if spot in wall_edges:
                    hung_over.add(spot)
            if hung_over:
                # A front three tiles wide has two places for its windows, and
                # a light switch or a picture on one left the street a blank
                # wall (Anfield's north-facing terraces). The window wins and
                # the switch goes back on another wall.
                from .assemble import _relight
                from .furnishing import SWITCH
                kept, unlit = [], set()
                for piece in storey.furniture:
                    role, fx, fy, fd = piece
                    if _is_wall_piece(role) and any(
                            _wall_edge(cx, cy, fd) in hung_over
                            for cx, cy in _cells_for(role, fx, fy, fd)):
                        if role == SWITCH:
                            unlit.add(storey.grid[fy][fx])
                        continue
                    kept.append(piece)
                storey.furniture = kept
                storey.wall_pieces -= hung_over
                _relight(storey, unlit, set(storey.windows) | set(storey.doors))


