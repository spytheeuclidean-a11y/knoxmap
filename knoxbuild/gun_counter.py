"""The gun counter in a supercenter's sporting goods (knoxbuild/grocery_stores.py): United States
maps only, one to a store, and a setting (Settings.gun_counter). Drawn from the game's own: the
gun store at 13592x1522, the army surplus store at 5460x9488, and the gun store and army surplus
store side by side at 13550x1263, whose floor, green walls and wall art it has.

It is shut in by the security grille those have (location_shop_mall_01_18 and 19: floor to
ceiling, and nothing climbs it) with their always locked security doors (fixtures_doors_01_32 and
33), the gun stock room in the same enclosure behind it:

    front ->   #=#=#=#=#=#=#=#=#=D     the grille, the security door in a square of wall
               g g g g g g g g r .     the glass (or lockers), one run, the register at its end
               . . . . . . . . . .     the staff's aisle
               . . . . . . . . . .
               . m m . . . l l l .     the magazine stand, the ammunition's lockers
               ==================D     a wall, its own security door
               . . . . . . . . . .     the stock room
               . . . . . . . . . .
               l l l l l . c c . .     lockers, crates
               ===================     the store's back of house: a wall with no door here

Every glass case holds guns and every locker and crate ammunition; the stand, reading. What a
container holds is the game's, by its room's name and its type (Distributions.lua): this only
chooses those. A gun store's shelves and counters are not used (its gun cases come full).
"""
from __future__ import annotations

OPTIONS = ("off", "ammunition", "long_guns", "everything")
# The room the glass is in, by option. In a gun store a displaycase has handguns, rifles or
# shotguns (its first three, one of each); in an army surplus store one has rifles, one has
# shotguns, and the rest knives and accessories. (GunStoreRifles has the M14, so both can.)
ROOM = {"ammunition": "gunstore", "long_guns": "armysurplus", "everything": "gunstore"}
# What lines the front behind the grille, end to end but for the register: the glass, or with no
# guns the lockers.
FRONT = {"ammunition": "gs_gun_locker", "long_guns": "shop_case", "everything": "shop_case"}
WIDE = 10                       # squares along the front
DEEP, STOCK = 4, 3              # the counter's depth (front row, aisle of two, back row), the stock room's
CLEAR = 4                       # squares kept clear before it
RUN = range(WIDE - 2)           # the front row; then the register, then the door's square
# The back row, all in gun store rooms: a military locker there has ammunition and nothing else (an
# army surplus store's is gun cases), a magazine stand the gun store's reading. Each with the square
# beside it, for its room's light switch.
STAND, LOCKERS = range(1, 3), range(6, 9)
STAND_ROOM, LOCKER_ROOM = range(1, 4), range(4, 9)
STOCK_LOCKERS, STOCK_CRATES = range(0, 5), range(6, 8)
STOCK_ROOM = "gunstorestorage"

PIECES = {
    "gs_grille": {"W": {"0,0": "location_shop_mall_01_18"}, "N": {"0,0": "location_shop_mall_01_19"}},
    "gs_gun_locker": {"N": {"0,0": "location_military_generic_01_22"}, "W": {"0,0": "location_military_generic_01_23"},
                      "S": {"0,0": "location_military_generic_01_30"}, "E": {"0,0": "location_military_generic_01_31"}},
    "gs_gun_crate": {"N": {"0,0": "location_military_generic_01_0"}, "W": {"0,0": "location_military_generic_01_1"}},
    # wall art of the game's gun stores: none of it a container
    "gs_deer_head": {"N": {"0,0": "camping_01_18"}, "W": {"0,0": "camping_01_17"}},
    "gs_target": {"N": {"0,0": "location_military_generic_01_68"}, "W": {"0,0": "location_military_generic_01_70"}},
    "gs_bullseye": {"N": {"0,0": "location_military_generic_01_69"}, "W": {"0,0": "location_military_generic_01_71"}},
    "gs_hunting_poster": {"N": {"0,0": "walls_decoration_05_195"}, "W": {"0,0": "walls_decoration_05_199"}},
}
ART = ("gs_deer_head", "gs_target", "gs_bullseye", "gs_hunting_poster")
LAYERS = {"gs_grille": "Walls"} | dict.fromkeys(ART, "WallFurniture")
ROOMS = {"gunstorestorage": ("FLOOR_WOOD", "Gun Store Storage", ["metal_rack"], 150, 60, 60)}
# the gun store's floor and wall (13550x1263), for all of it
FLOOR = {"category": "floors", "tiles": {"Floor": "floors_interior_tilesandwood_01_041"}}
WALL = {"category": "interior_walls", "tiles": {
    enum: f"walls_interior_house_01_{n:03d}" for enum, n in (
        ("West", 48), ("North", 49), ("NorthWest", 50), ("SouthEast", 51), ("WestWindow", 56),
        ("NorthWindow", 57), ("WestDoor", 58), ("NorthDoor", 59))}}
# the always locked security door ("forceLocked"), indoors too, by the building's key
DOOR = {"category": "doors", "tiles": {"West": "fixtures_doors_01_032", "North": "fixtures_doors_01_033",
                                       "WestOpen": "fixtures_doors_01_034", "NorthOpen": "fixtures_doors_01_035"}}


def wanted(settings, country: str | None, tiles: int) -> str | None:
    """The option a store of this many squares gets, or None.

    Respects `settings.firearms_policy`:
    - `auto` / `realistic`: United States maps only (existing behavior).
    - `vanilla` / `armed`: allowed worldwide in supercenters.
    - `scarce`: disabled everywhere.
    """
    from .grocery_stores import tier
    policy = (getattr(settings, "firearms_policy", "auto") or "auto").lower()
    if settings.gun_counter not in OPTIONS[1:] or policy == "scarce":
        return None
    if policy in ("auto", "realistic") and (country or "").upper() != "US":
        return None
    return settings.gun_counter if tier(range(tiles))[1] == "supercenter" else None


def carve(frame, ad: dict, zone: dict, kind_of: dict, option: str):
    """Where it stands (a0, d0), its squares taken out of the sporting goods (`zone`),
    or None where there is no room: nearest the section's middle, its back to a wall (the back of
    house or the outside), floor to walk on before it and on each side that has any."""
    from .grocery_stores import AISLES
    spots = {ad[c] for c, z in zone.items() if z == "sports"}
    if not spots:
        return None
    floor = {ad[c] for c, z in zone.items() if z.removesuffix("_f").removesuffix("_b") in set(AISLES) | {"clothing"}}
    built = {ad[c] for c in zone} - {ad[c] for c, z in zone.items() if z == "boh"}
    middle = sum(a for a, _d in spots) / len(spots)
    end: dict = {}
    for a, d in spots:
        end[a] = max(end.get(a, d), d)

    def fits(a0):
        columns = range(a0, a0 + WIDE)
        d1 = end[a0]
        d0 = d1 + 1 - DEEP - STOCK
        beside = [(a, d) for a in (a0 - 1, a0 + WIDE) for d in range(d0 - CLEAR, d1 + 1)]
        return (all(end.get(a) == d1 and (a, d1 + 1) not in built for a in columns)
                and all((a, d) in spots for a in columns for d in range(d0, d1 + 1))
                and all((a, d) in floor for a in columns for d in range(d0 - CLEAR, d0))
                and all(s in floor for s in beside if s in built))
    a0 = next((a for a in sorted(end, key=lambda a: (abs(a + WIDE / 2 - middle), a)) if fits(a)), None)
    if a0 is None:
        return None
    d0 = end[a0] + 1 - DEEP - STOCK
    for a in range(WIDE):
        for d in range(DEEP + STOCK):
            # (what stands in the back row is a gun store's, whatever the glass is in)
            back = d == DEEP - 1 and ROOM[option] != "gunstore"
            zone[frame.xy(a0 + a, d0 + d)] = ("gunstock" if d >= DEEP else "gunrow" if back and a in STAND_ROOM else
                                              "gunbacks" if back and a in LOCKER_ROOM else "guns")
    kind_of.update(guns=ROOM[option], gunrow="gunstore", gunbacks="gunstore", gunstock=STOCK_ROOM)
    return a0, d0


ZONES = ("guns", "gunrow", "gunbacks", "gunstock")


def enclose(plan, frame, zone: dict, spot, front: str) -> None:
    """Its grille, its doors, and the floor kept clear round it."""
    from .grocery_stores import STEP, _edge
    a0, d0 = spot
    inside = {c for c, z in zone.items() if z in ZONES}
    way_in = _edge(*frame.xy(a0 + WIDE - 1, d0), front)
    behind = _edge(*frame.xy(a0 + WIDE - 1, d0 + DEEP), front)
    plan.barred = {_edge(x, y, side) for x, y in inside for side, (dx, dy) in STEP.items()
                   if (x + dx, y + dy) not in inside
                   and zone.get((x + dx, y + dy), "boh") != "boh"} - {way_in}
    plan.secure = {way_in, behind}
    plan.doors += [way_in, behind]
    plan.open_edge |= {_edge(x, y, side) for (x, y), z in zone.items() if z in ("gunrow", "gunbacks")
                       for side, (dx, dy) in STEP.items() if zone.get((x + dx, y + dy)) in {"guns", "gunrow", "gunbacks"} - {z}}
    plan.keep_clear = {frame.xy(a, d) for a in range(a0 - 1, a0 + WIDE + 1)
                       for d in range(d0 - CLEAR, d0 + DEEP + STOCK)} - inside


def fit(plan, frame, spot, front: str, option: str) -> None:
    """What stands in it: runs of one kind of piece."""
    from . import layout as L
    from .grocery_stores import OPPOSITE
    a0, d0 = spot
    back = OPPOSITE[front]
    inside = {frame.xy(a, d) for a in range(a0, a0 + WIDE) for d in range(d0, d0 + DEEP + STOCK)}
    plan.furniture = [f for f in plan.furniture if (f[1], f[2]) not in inside]  # (its switches come last)

    def put(role, a, d, long=1):
        x, y = min(frame.xy(a + k, d) for k in range(long))
        plan.furniture.append((role, x, y, L._facing(role, back)))
    row, last = d0 + DEEP - 1, d0 + DEEP + STOCK - 1
    for k in RUN:
        put(FRONT[option], a0 + k, d0)
    put("register", a0 + len(RUN), d0)
    put("shop_shelf_white", a0 + STAND[0], row, len(STAND))
    for role, columns, d in (("gs_gun_locker", LOCKERS, row), ("gs_gun_locker", STOCK_LOCKERS, last),
                             ("gs_gun_crate", STOCK_CRATES, last)):
        for k in columns:
            put(role, a0 + k, d)
    # The game has pictures for north and west walls, so the wall art is on those it has: the two
    # back walls, or the wall between the counter and the stock room, on the stock room's side. The
    # squares left clear, on both sides of that wall, are for the light switches (of the long guns'
    # three rooms, each needs one).
    if back in ("N", "W"):
        art = [("gs_deer_head", (4,), row) if ROOM[option] == "gunstore" else ("gs_bullseye", (4,), row),
               ("gs_hunting_poster", (5, 6), last), ("gs_target", (8,), last)]
    else:
        art = [("gs_deer_head", (7,), d0 + DEEP), ("gs_target", (2,), d0 + DEEP), ("gs_hunting_poster", (5,), d0 + DEEP)]
    for role, columns, d in art:
        _hang(plan, role, [frame.xy(a0 + k, d) for k in columns], back if back in ("N", "W") else front)


def _hang(plan, role: str, spots: list, side: str) -> None:
    """One piece of wall art on the first of `spots` where nothing is drawn over it, or left out.
    What stands against a wall is drawn over some of the wall before it, the next square south on
    a west wall or east on a north one; a deer head reaches past its own square the other way."""
    from . import catalog as C
    from . import layout as L
    from .grocery_stores import _edge
    dx, dy = (1, 0) if side == "N" else (0, 1)
    tall = {c for f in plan.furniture if f[0] in C.FURNITURE and f[0] not in ("gs_gun_crate", *ART, "gs_grille")
            for c in L._cells_for(*f)}
    hung = {_edge(*f[1:]) for f in plan.furniture if f[0] in ART}
    for x, y in spots:
        here, after, before = (_edge(a, b, side) for a, b in ((x, y), (x + dx, y + dy), (x - dx, y - dy)))
        clear = (x, y) not in tall and (x + dx, y + dy) not in tall and not {here, after} & (hung | set(plan.doors))
        if clear and role == "gs_deer_head":
            clear = (x - dx, y - dy) not in tall and before not in hung | set(plan.doors)
        if clear:
            plan.furniture.append((role, x, y, side))
            # (nor a light switch under its antlers)
            plan.no_switch |= {before} if role == "gs_deer_head" else set()
            return


def bar(plan) -> None:
    """The grille hung, and nothing else on it."""
    from . import catalog as C
    from .grocery_stores import STEP, _edge
    if not plan.barred:
        return
    line = plan.barred | plan.secure
    plan.furniture = [f for f in plan.furniture if C.FURNITURE_LAYERS.get(f[0], "Furniture") == "Furniture"
                      or f[3] not in STEP or _edge(f[1], f[2], f[3]) not in line]
    plan.furniture += [("gs_grille", x, y, d) for x, y, d in sorted(plan.barred)]


def finish(storey, entries: list, add, floors: dict, walls: dict) -> None:
    """Its one floor and one wall, by the room (tbx.py's `floors` and `walls`): a wall's face is the
    finish of the room it's in, so the store's side of a shared wall and of the doors stays the store's."""
    if getattr(storey, "secure", None):
        for room in storey.rooms:
            if room.kind in {*ROOM.values(), STOCK_ROOM}:
                floors[id(room)], walls[id(room)] = add(entries, FLOOR), add(entries, WALL)
