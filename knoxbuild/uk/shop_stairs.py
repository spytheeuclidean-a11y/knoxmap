"""The stairs of a shop or pub the room solver planned, made roomy (rooms.py).

The solver gives a flight five squares and as little hall as its doors need. A player
wants more, and knoxbuild/audit.py asks for it: a square of hall beside the stairs' head
on both floors, a square of landing past it, and no floor with a room cut off from the
rest. `roomy` gives a plan those: the hall and the landing take the squares they lack from
the rooms beside them, the flight moved along its line where its head is against a wall,
the doors and windows placed again by the solver's own rules, and a door put through from
the flat's lobby to the shop's back room. The first way that keeps every rule wins; a plan
nothing can be done for is left as it was.
"""
from __future__ import annotations

import copy

from .. import room_solver as R

SHIFTS = (0, 1, -1, 2, -2, 3, -3)     # squares the flight may move along its line
ASIDE = (1, -1, 2, -2)                # ...and across it
NOOKS = 2                             # squares of a room that may be left one square wide
# What a door put through from the flat's lobby or the other bar opens into, best first.
BACK_ROOMS = ("stockroom", "cellar", "shop_kitchen", "back_office", "store_room", "break_room", "consult",
              "shop_floor", "bar_room", "waiting", "wc")


def flight(stairs) -> list:
    x, y, d = stairs
    dx, dy = (0, 1) if d == "N" else (1, 0)
    return [(x + dx * i, y + dy * i) for i in range(R.STAIR_RUN)]


def roomy(lay: R.Layout, problems) -> R.Layout:
    """The plan with roomy stairs, or as it was. `problems(layout)` is what is wrong with one as
    Build would build it, nothing at best."""
    if not lay.stairs:
        return lay
    first = problems(lay)
    if not first:
        return lay
    best, fewest = lay, len(first)
    door = copy.deepcopy(lay)                     # at the least, the doors between its parts
    _join(door)
    found = problems(door)
    if not found:
        return door
    if len(found) < fewest:
        best, fewest = door, len(found)
    # a hall the stairs' whole length, else just at their head; else leaving a nook or two in the rooms
    for long_strip, nooks in ((True, 0), (False, 0), (False, NOOKS), (True, NOOKS)):
        for across in (0,) + ASIDE:
            for shift in SHIFTS:
                for side in (1, -1):
                    got = _with(lay, shift, across, side, long_strip, nooks)
                    if got is None:
                        continue
                    found = problems(got)
                    if not found:
                        return got
                    if len(found) < fewest:
                        best, fewest = got, len(found)
    return best


def _with(lay: R.Layout, shift: int, across: int, side: int, long_strip: bool,
          nooks: int = 0) -> R.Layout | None:
    """The plan with the flight moved and a strip of hall on one side of it; None if it breaks."""
    new = copy.deepcopy(lay)
    x, y, d = lay.stairs
    dx, dy = (0, 1) if d == "N" else (1, 0)
    px, py = dy * side, dx * side
    new.stairs = (x + dx * shift + dy * across, y + dy * shift + dx * across, d)
    run = flight(new.stairs)
    head, foot = run[0], run[-1]
    beside = [(a + px, b + py) for a, b in run]
    levels = len(new.storeys)
    for lvl, st in enumerate(new.storeys):
        hall = st["grid"][y][x]                   # the hall or landing the flight was in
        # (a plan from the cache keeps each room's windows, not the list they were placed from)
        st["owned"] = [(n, tuple(w)) for n, r in enumerate(st["rooms"], 1) for w in r.get("windows") or ()]
        want = set(run) | {beside[0]}
        if long_strip or 0 < lvl < levels - 1:    # (a middle floor: the way from one flight to the next)
            want |= set(beside)
        if lvl:
            want.add((head[0] - dx, head[1] - dy))
        steps = set(run) - ({foot} if lvl < levels - 1 else set()) - ({head} if lvl else set())
        if not _take(new.house, lvl, st, hall, want, nooks):
            return None
        _opens_off(new, lvl, steps)
        st["doors"], st["windows"] = [], []
        st.pop("shop_front", None)
        for room in st["rooms"]:
            room.pop("windows", None)
    new.front_door = new.back_door = None
    R._place_openings(new)
    if R.check(new) or not all(_every_door(st) for st in new.storeys):
        return None
    for lvl, st in enumerate(new.storeys):
        if not _walks(new, lvl):
            return None
    _join(new)
    return new


def _take(house, lvl, st, hall: int, want: set, nooks: int) -> bool:
    """The squares of `want` made the hall's; whether every room it took from is still a room."""
    grid = st["grid"]
    if not all(house.inside(lvl, *c) for c in want):
        return False
    lost: dict[int, set] = {}
    for a, b in want:
        if grid[b][a] and grid[b][a] != hall:
            lost.setdefault(grid[b][a], set()).add((a, b))
        elif not grid[b][a]:
            return False
    parents = {r["parent"] for r in st["rooms"]}
    small = []
    for n, squares in lost.items():
        room = st["rooms"][n - 1]
        left = set(room["squares"]) - squares
        if room["kind"] == "garage":
            return False
        if not left and room["kind"] == "cupboard" and n - 1 not in parents:
            room["squares"] = left                # a cupboard can go
            continue
        if not _joined(left):
            return False
        # (a strip one square wide left of it is a nook)
        if room["kind"] != "cupboard" and sum(_in_block(c, set(room["squares"])) and not _in_block(c, left)
                                              for c in left) > nooks:
            return False
        room["squares"] = left
        small += [n] if len(left) < _least(room) else []
    st["rooms"][hall - 1]["squares"] = set(st["rooms"][hall - 1]["squares"]) | want
    for a, b in want:
        grid[b][a] = hall
    if not all(_grow(st, n, hall) for n in small):
        return False
    st["owned"] = [(n, spot) for n, spot in st["owned"] if grid[spot[1]][spot[0]] == n]
    _drop_empty(st)
    return True


def _least(room) -> int:
    return room["spec"].get("area", R.KINDS[room["kind"]]["area"])[0]


def _grow(st, n: int, hall: int) -> bool:
    """A room left too small given a row of a neighbour's squares at a time; whether that did it."""
    grid, room = st["grid"], st["rooms"][n - 1]
    while len(room["squares"]) < _least(room):
        for dx, dy in R.STEP.values():
            row = {(x + dx, y + dy) for x, y in room["squares"]} - room["squares"]
            row = {(x, y) for x, y in row if 0 <= y < len(grid) and 0 <= x < len(grid[0])
                   and grid[y][x] not in (0, hall)}
            whose = {grid[y][x] for x, y in row}
            if len(whose) != 1:
                continue
            m = whose.pop()
            left = set(st["rooms"][m - 1]["squares"]) - row
            if st["rooms"][m - 1]["kind"] == "garage" or len(left) < _least(st["rooms"][m - 1]) or not _joined(left):
                continue
            st["rooms"][m - 1]["squares"] = left
            room["squares"] = room["squares"] | row
            for x, y in row:
                grid[y][x] = n
            break
        else:
            return False
    return True


def _drop_empty(st) -> None:
    """The rooms with no squares left gone, the others renumbered."""
    keep = [i for i, r in enumerate(st["rooms"]) if r["squares"]]
    if len(keep) == len(st["rooms"]):
        return
    number = {old: new for new, old in enumerate(keep)}
    st["rooms"] = [st["rooms"][i] for i in keep]
    for r in st["rooms"]:
        if r["parent"] is not None:
            r["parent"] = number[r["parent"]]
    st["grid"] = [[number[v - 1] + 1 if v else 0 for v in row] for row in st["grid"]]
    st["owned"] = [(number[n - 1] + 1, spot) for n, spot in st["owned"] if n - 1 in number]


def _opens_off(lay: R.Layout, lvl: int, steps: set) -> None:
    """A room that no longer touches the one it opened off made to open off another it may."""
    st = lay.storeys[lvl]
    rooms = st["rooms"]

    def touch(a, b) -> bool:
        there = set(b["squares"]) - steps
        return any((x + dx, y + dy) in there for x, y in set(a["squares"]) - steps for dx, dy in R.STEP.values())

    def under(i, j) -> bool:                      # whether room j opens, at some remove, off room i
        while j is not None:
            if j == i:
                return True
            j = rooms[j]["parent"]
        return False
    for i, r in enumerate(rooms):
        if r["parent"] is None or touch(r, rooms[r["parent"]]):
            continue
        for j, p in enumerate(rooms):
            if (j != i and p["kind"] in R._from(r["spec"]) and r.get("unit", 0) == p.get("unit", 0)
                    and [r["kind"], p["kind"]] not in R.RULES["no_door"]
                    and [p["kind"], r["kind"]] not in R.RULES["no_door"] and touch(r, p) and not under(i, j)):
                r["parent"] = j
                break


def _joined(squares) -> bool:
    if not squares:
        return False
    seen, todo = set(), [next(iter(squares))]
    while todo:
        c = todo.pop()
        if c in squares and c not in seen:
            seen.add(c)
            todo += [(c[0] + 1, c[1]), (c[0] - 1, c[1]), (c[0], c[1] + 1), (c[0], c[1] - 1)]
    return len(seen) == len(squares)


def _in_block(c, squares) -> bool:
    """Whether a square is in some 2 x 2 of them."""
    x, y = c
    return any(all((x + i + a, y + j + b) in squares for a in (0, 1) for b in (0, 1))
               for i in (0, -1) for j in (0, -1))


def _pair(door) -> tuple:
    x, y, d = door
    return ((x - 1, y), (x, y)) if d == "W" else ((x, y - 1), (x, y))


def _every_door(st) -> bool:
    """Whether each room still has its door to the one it opens off."""
    grid = st["grid"]

    def room(c):
        return grid[c[1]][c[0]] if 0 <= c[1] < len(grid) and 0 <= c[0] < len(grid[0]) else 0
    have = {frozenset(map(room, _pair(d))) for d in st["doors"]}
    return all(r["parent"] is None or r["kind"] == "garage" or frozenset((i + 1, r["parent"] + 1)) in have
               for i, r in enumerate(st["rooms"]))


def _walks(lay: R.Layout, lvl: int) -> bool:
    """Whether the hall's doors and the stairs' ends on this floor are joined, off the steps."""
    st, grid = lay.storeys[lvl], lay.storeys[lvl]["grid"]
    run = flight(lay.stairs)
    hall = grid[run[0][1]][run[0][0]]
    ends = ([run[-1]] if lvl < len(lay.storeys) - 1 else []) + ([run[0]] if lvl else [])
    open_ = {(x, y) for y, row in enumerate(grid) for x, v in enumerate(row) if v == hall} - (set(run) - set(ends))
    need = set(ends)
    for door in st["doors"]:
        need |= {c for c in _pair(door) if 0 <= c[1] < len(grid) and 0 <= c[0] < len(grid[0])
                 and grid[c[1]][c[0]] == hall}
    seen, todo = set(), [ends[0]]
    while todo:
        c = todo.pop()
        if c in open_ and c not in seen:
            seen.add(c)
            todo += [(c[0] + 1, c[1]), (c[0] - 1, c[1]), (c[0], c[1] + 1), (c[0], c[1] - 1)]
    return need <= seen


def _join(lay: R.Layout) -> None:
    """Doors between the parts of the ground floor that only meet in the street, until it is one:
    the flat's lobby into the shop's back room (the way the people over it go down to open up),
    a pub's one bar into the other's cellar or the bar itself."""
    st, house = lay.storeys[0], lay.house
    grid, rooms = st["grid"], st["rooms"]
    steps = set(flight(lay.stairs)[:-1]) if lay.stairs else set()
    order = {k: i for i, k in enumerate(BACK_ROOMS)}
    part = list(range(len(rooms) + 1))

    def root(n):
        while part[n] != n:
            n = part[n]
        return n
    for door in st["doors"]:
        a, b = (grid[y][x] if house.inside(0, x, y) else 0 for x, y in _pair(door))
        if a and b:
            part[root(a)] = root(b)
    ways: dict[tuple, list] = {}
    for y, row in enumerate(grid):
        for x, n in enumerate(row):
            for d, q in (("W", (x - 1, y)), ("N", (x, y - 1))):
                if n and house.inside(0, *q) and grid[q[1]][q[0]] not in (0, n) and not {(x, y), q} & steps:
                    ways.setdefault((n, grid[q[1]][q[0]]), []).append((x, y, d))

    def rank(pair):
        return sorted(order.get(rooms[n - 1]["kind"], -1 if rooms[n - 1]["kind"] == "hall" else len(order))
                      for n in pair)
    for pair in sorted(ways, key=lambda p: (rank(p)[::-1], p)):
        a, b = map(root, pair)
        if a != b:
            spots = ways[pair]
            st["doors"].append(spots[len(spots) // 2])
            part[a] = b
