"""English pubs for the room solver (room_solver.py): shops and pubs on a map with the British layout.

A town pub in 1990: a public bar and a lounge (or saloon) bar along the street,
each with its own door from the street and the counter across its back; the
cellar behind the counter, with its drop door to the yard; gents and ladies
off the bars (licensed premises have both); a snug or games room off a bar
and a kitchen for bar food in some. Upstairs the licensee's flat,
reached by a private stair from behind the bar, or where nobody lives over it
a function room.

The rooms are tables like every other programme's (room_solver.json shops:
grounds.pub, uppers.pub; kinds bar_room, cellar, function_room), solved by
room_solver as base@pub: shop_house@pub (the landlord's flat), shop_flats@pub,
shop_only@pub. This module says which building is a pub, fits its bars out
(fit_bars: the counter, the back bar, the tables) and says what a pub's plan
must have (check).
"""
from __future__ import annotations

BAR = "bar"     # uses.py: amenity=pub / bar / nightclub / biergarten -> ("bar", "barstorage")


def pub_use(uses) -> tuple | None:
    """The pub's use among a building's (front room, back room) uses, or None.
    A pub's food hygiene record or business rates are the same pub, so a pub
    with other uses is still one pub."""
    for use in uses or []:
        if use and use[0] == BAR:
            return tuple(use)
    return None


COUNTER = "counter_4"                    # Build's own bar counter (interiors.BACK_COUNTERS["bar"])
BACK_BAR = ["shop_fridge", "shelf"]     # the bottle fridges and shelves behind it, in turn
STOOL = "chair"                          # a stool at the counter, every other square
# A small table and two stools (along x, or along y), a set every 3 squares
# along its own line and every 2 across it: one square of aisle between rows.
TABLE_SETS = ([("round_table", 1, 0, "W"), ("chair", 0, 0, "W"), ("chair", 2, 0, "E")],
              [("round_table", 0, 1, "N"), ("chair", 0, 0, "N"), ("chair", 0, 2, "S")])
TABLE_PITCH = (3, 2)                     # (along the set, across it)
COUNTER_MAX = 8                          # squares of counter in one run
# How a bar takes its counter, deepest first: (squares deep the bar must be, a back
# bar behind the staff's aisle, rows in front of the counter to stand or sit,
# squares of run the counter needs, its flap among them). A shallow bar (a 4 x 3
# snug) has its counter one aisle off the wall and no back bar.
COUNTER_MODES = ((5, True, 2, 4), (4, True, 1, 3), (3, False, 1, 3))
OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E"}
STEP = {"N": (0, -1), "S": (0, 1), "W": (-1, 0), "E": (1, 0)}


def fit_bars(plan, street: str | None) -> int:
    """Fit out each bar of a pub, after Build's furnishing (to_building): the
    counter in a run across the room one aisle in from a wall - the wall with
    the cellar behind it if it can - its flap left open at one end; bottle
    fridges and shelves on the wall behind where the bar is deep enough
    (COUNTER_MODES); stools at the counter; small tables and stools over the
    floor (TABLE_SETS). Build's own fitting (interiors.furnish_dining) gave a big bar a
    table or two and a counter of a piece or none. A bar with no wall that takes
    a run keeps Build's pieces, with tables added on its free floor. What hangs on
    the walls (the light switch, pictures) stays. Returns the bars given a counter."""
    from . import catalog as C
    from . import interiors as I
    from . import layout as L
    fitted = 0
    for idx, room in enumerate(plan.rooms, 1):
        if room.kind != BAR:
            continue
        cells = I._cells(plan, idx, room)
        # the doorways, two squares in, stay clear
        clear = set()
        for x, y, d in plan.doors:
            for sq in ((x - 1, y), (x, y)) if d == "W" else ((x, y - 1), (x, y)):
                if sq in cells:
                    clear.add(sq)
                    dx, dy = (1 if sq[0] == x else -1, 0) if d == "W" else (0, 1 if sq[1] == y else -1)
                    clear.add((sq[0] + dx, sq[1] + dy))
        run = _counter_run(plan, idx, cells, clear, street)
        if run is None:
            # no counter: Build's pieces stay, the free floor gets tables
            taken = set(clear)
            for role, x, y, o in plan.furniture:
                if (x, y) in cells and C.FURNITURE_LAYERS.get(role, "Furniture") == "Furniture":
                    taken |= set(L._cells_for(role, x, y, o)) if o in C.FURNITURE.get(role, {}) else {(x, y)}
            _tables(plan, cells, taken)
            continue
        back, squares, back_bar = run
        frame = I.Frame(cells, OPPOSITE[back])
        # Build's standing pieces out of this bar; the wall-hung ones stay
        plan.furniture = [f for f in plan.furniture
                          if (f[1], f[2]) not in cells or C.FURNITURE_LAYERS.get(f[0], "Furniture") != "Furniture"]
        occupied = set(clear)
        for n, (a, d) in enumerate(squares):
            x, y = frame.xy(a, d)
            plan.furniture.append((COUNTER, x, y, L._facing(COUNTER, back)))
            sx, sy = frame.xy(a, d - 1)
            occupied |= {(x, y), (sx, sy)}                    # and room to stand at it
            if n % 2 == 1 and (sx, sy) in cells and (sx, sy) not in clear:
                plan.furniture.append((STOOL, sx, sy, L._facing(STOOL, OPPOSITE[back])))
        d = squares[0][1]
        span = [a for a, _ in squares]
        for n, a in enumerate(range(min(span), max(span) + 2)):
            for k in range(d + 1, frame.depth):
                occupied.add(frame.xy(a, k))                  # the staff's side, the flap
            x, y = frame.xy(a, frame.depth - 1)
            if back_bar and (x, y) in cells and (x, y) not in clear and a <= max(span):
                role = BACK_BAR[n % len(BACK_BAR)]
                plan.furniture.append((role, x, y, L._facing(role, back)))
        _tables(plan, cells, occupied)
        fitted += 1
    return fitted


def _tables(plan, cells: set, occupied: set) -> int:
    """Small tables, a stool either side, over the free floor (TABLE_SETS: along
    x or along y, TABLE_PITCH apart: an aisle is left between rows). The set's
    way and the grid are those that seat the most (a narrow bar has one row it can use)."""
    def lay(tset, ox, oy):
        px, py = TABLE_PITCH if tset[0][1] == 1 else TABLE_PITCH[::-1]
        taken, out = set(occupied), []
        for (x, y) in sorted(cells, key=lambda c: (c[1], c[0])):
            if (x - ox) % px or (y - oy) % py:
                continue
            sq = [(x + dx, y + dy) for _, dx, dy, _ in tset]       # (x, y): the set's first stool
            if not all(s in cells and s not in taken for s in sq):
                continue
            out.append((x, y))
            taken |= set(sq)
        return len(out), out, taken, tset
    _, spots, taken, tset = max((lay(tset, ox, oy) for tset in TABLE_SETS for oy in range(3) for ox in range(3)),
                                key=lambda got: got[0])
    for x, y in spots:
        for role, dx, dy, o in tset:
            plan.furniture.append((role, x + dx, y + dy, o))
    occupied |= taken
    return len(spots)


def _counter_run(plan, idx, cells, clear, street):
    """(the wall behind the counter, [(along, depth) of each counter square], whether
    a back bar stands behind it) for the deepest way the bar takes one (COUNTER_MODES),
    on the first wall that takes the run and its flap: the one the cellar is
    behind, then the one facing the street door, then the others; None if none does."""
    from . import interiors as I
    cellar = {i for i, r in enumerate(plan.rooms, 1) if r.kind == "barstorage"}

    def behind(side):
        dx, dy = STEP[side]
        return sum(1 for x, y in cells if 0 <= y + dy < len(plan.grid) and 0 <= x + dx < len(plan.grid[0])
                   and plan.grid[y + dy][x + dx] in cellar)
    order = sorted("NSEW", key=lambda s: (-behind(s), s != OPPOSITE.get(street or "", ""), s))
    for min_depth, back_bar, rows, min_run in COUNTER_MODES:
        for back in order:
            frame = I.Frame(cells, OPPOSITE[back])
            if frame.depth < min_depth:
                continue
            d = frame.depth - (3 if back_bar else 2)
            squares = []
            for a in range(frame.length):
                # the counter square, the staff's aisle (and the back bar) in the room, and the
                # rows in front of it to stand or sit (an L-shaped bar's short arm has none)
                ok = all(frame.xy(a, k) in cells and frame.xy(a, k) not in clear for k in range(d, frame.depth)) \
                    and all(frame.xy(a, k) in cells for k in range(d - rows, d))
                if ok:
                    squares.append((a, d))
                    if len(squares) >= COUNTER_MAX:
                        break
                elif squares:
                    break
            if len(squares) >= min_run:
                return back, squares[:-1], back_bar          # the last square is the flap: the staff's way in
    return None


def check(lay) -> list[str]:
    """What a pub's plan must have, beyond room_solver.check: each bar its own
    door from the street, the gents, and the cellar on the back wall."""
    from . import room_solver as R
    out = []
    st = lay.storeys[0]
    rooms = st["rooms"]
    bars = [r for r in rooms if r["kind"] == "bar_room"]
    if not bars:
        return ["no bar"]
    doors = set(map(tuple, st["doors"]))
    # (a snug or games room off a bar has no street door of its own)
    for i, bar in enumerate(b for b in bars if b["spec"].get("root")):
        mine = {R._edge(x, y, lay.house.street) for (x, y) in bar["squares"]
                if lay.house.outside_edge(0, x, y, lay.house.street)}
        if not mine & doors:
            out.append(f"bar {i + 1}: no door from the street")
    if not any(r["kind"] == "wc" for r in rooms):
        out.append("no toilets")
    back = R.OPPOSITE[lay.house.street]
    sides = (back,) + (("E", "W") if back in ("N", "S") else ("N", "S"))
    cellars = [r for r in rooms if r["kind"] == "cellar"]
    if not cellars:
        out.append("no cellar")
    elif any(R._segments(lay.house, 0, sd) for sd in sides) and not any(
            lay.house.outside_edge(0, x, y, sd) for r in cellars for (x, y) in r["squares"] for sd in sides):
        # (a pub with party walls all round has nowhere for one)
        out.append("the cellar has no outside wall for its drop door")
    return out
