"""Shops, offices and homes furnished the way Knox County's own are.

A room used to be furnished from a wishlist pushed against its walls, so a
grocery was a ring of bookcases round an empty floor and an office a table and
a chair - and since every flat drew on the same sofa, bed and wardrobe, a
block of flats was one flat repeated. What the game's own buildings do
instead, read off their compiled rooms (tools/building_stats.py and renders
of Muldraugh, West Point and Louisville):

- a shop's sales floor has rows of shelving standing out into the room, their
  ends to the shop front so you see down the aisles from the door, shelves or
  fridges along the other walls, and a counter with the till just inside the
  door; clothes shops have rails in rows and mannequins in the window;
- an office is desks with their chairs in rows, filing cabinets along a wall,
  a water cooler and a board on the wall;
- a home's living room is a sofa facing the television across a coffee
  table, a bedroom a bed with its head to the wall between bedside tables, and
  the furniture differs from home to home.
"""
from __future__ import annotations

import random

from . import catalog as C, personas, ru_interiors

OPPOSITE = {"N": "S", "S": "N", "W": "E", "E": "W"}
STEP = {"N": (0, -1), "S": (0, 1), "W": (-1, 0), "E": (1, 0)}

# What each kind of shop is fitted with. "rows" stand in the middle, one piece
# after another in lines running back from the shop front; "wall" goes along
# the side walls, "back" along the wall facing the front; "front" stands just
# inside the shop front; "counter" is the till counter by the door.
STORES = {
    "grocery": {"rows": "shop_aisle", "wall": ["shop_shelf", "shop_shelf_white"],
                "tills": 2, "back_counter": "shop_counter",
                "back": ["shop_fridge_open", "shop_fridge_double", "shop_freezer"],
                "counter": "shop_counter", "front": ["shop_bin"]},
    "conveniencestore": {"rows": "shop_aisle", "wall": ["shop_shelf_red", "shop_fridge"],
                         "back": ["shop_fridge", "shop_fridge", "shop_fridge_double"],
                         "counter": "shop_counter_red", "front": ["vending", "vending_snacks"],
                         "produce": 2},
    "generalstore": {"rows": "shop_aisle", "wall": ["shop_shelf_wood", "shop_shelf"],
                     "back": ["shop_shelf", "shop_fridge_double"],
                     "counter": "shop_counter", "front": ["shop_bin"]},
    "liquorstore": {"rows": "shop_aisle", "wall": ["shop_shelf_wood"],
                    "back": ["shop_fridge", "shop_fridge_white"],
                    "counter": "shop_counter", "front": []},
    "pharmacy": {"rows": "shop_aisle", "wall": ["shop_shelf_white"],
                 "back_counter": "shop_counter",
                 "back": ["shop_display", "shop_shelf_white"],
                 "counter": "shop_counter", "front": ["shop_case"]},
    "clothingstore": {"rows": "clothes_rack", "wall": ["clothes_rack", "shop_shelf_wood"],
                      "back": ["shop_shelf_wood", "mirror"],
                      "counter": "shop_counter", "front": ["mannequin", "mannequin_male",
                                                           "mannequin_dark"]},
    "bookstore": {"rows": "bookcases", "wall": ["bookshelf"], "back": ["bookshelf"], "nook": True,
                  "counter": "shop_counter", "front": []},
    "toolstore": {"rows": "metal_rack", "wall": ["metal_rack", "shop_shelf_wood"],
                  "back": ["metal_rack"], "counter": "shop_display", "front": ["shop_bin"]},
}
# Pieces that stand against a wall on any side, used where a piece above only
# has north and west sprites and the wall is a south or east one.
# The other shops OpenStreetMap names (knoxbuild/uses.py), fitted out like
# one of the above with a few pieces of their own.
_LIKE = {
    "giftstore": ("generalstore", {"front": ["plant"]}),
    "toystore": ("generalstore", {"wall": ["shop_shelf", "bookshelf"]}),
    "candystore": ("conveniencestore", {"front": ["shop_case"]}),
    # A forecourt shop: the drinks coolers along the back wall, snack shelving
    # down the sides and in short aisles, the counter by the door where the
    # cashier can see the pumps. Coolers on every wall was a cold room.
    "gasstore": ("conveniencestore", {"wall": ["shop_shelf_red", "shop_shelf_red", "shop_fridge"],
                                      "front": ["vending", "vending_snacks"], "produce": 1}),
    "butcher": ("grocery", {"back_counter": "shop_counter", "rows": "shop_display_butcher", "back": ["shop_fridge_double", "shop_freezer"]}),
    "bakery": ("generalstore", {"back_counter": "shop_counter", "rows": "shop_display_bakery", "back": ["shop_shelf_white"],
                                "front": ["shop_case"]}),
    "departmentstore": ("clothingstore", {"wall": ["shop_shelf", "clothes_rack"]}),
    "sportstore": ("clothingstore", {"wall": ["metal_rack", "shop_shelf"], "front": ["mannequin_male"]}),
    "jewelrystore": ("pharmacy", {"rows": "shop_display", "wall": ["shop_case"],
                                  "back": ["shop_display", "filing_cabinet_pale"],
                                  "front": ["mirror", "plant"]}),
    "camerastore": ("pharmacy", {"rows": "shop_display", "wall": ["shop_shelf_white"]}),
    "musicstore": ("bookstore", {"front": ["shop_case"]}),
    "movierental": ("bookstore", {"wall": ["shop_shelf"]}),
    "gunstore": ("toolstore", {"rows": "shop_display",
                               "wall": ["gun_locker", "shop_display", "metal_rack"],
                               "back": ["gun_locker", "crate"],
                               "counter": "shop_display", "front": ["mannequin_male"]}),
    "gardenstore": ("toolstore", {"front": ["plant", "plant"], "wall": ["shop_shelf_wood", "plant"]}),
    "armysurplus": ("toolstore", {"rows": "metal_rack", "wall": ["clothes_rack", "metal_rack"],
                                  "front": ["shop_display"]}),
    "hunting": ("toolstore", {"rows": "metal_rack", "wall": ["clothes_rack", "shop_shelf_wood"],
                              "front": ["shop_display"]}),
    "artstore": ("generalstore", {"wall": ["shop_shelf_wood", "metal_rack"], "front": ["painting"]}),
    "petstore": ("generalstore", {"wall": ["shop_shelf", "shop_shelf_wood"], "front": ["shop_bin"]}),
    "furniturestore": ("generalstore", {"rows": "bookcases", "wall": ["wardrobe", "dresser", "sofa"],
                                        "back": ["double_bed", "wardrobe2"], "front": ["armchair"]}),
    # The units Knox County's mall is let out to. clothesstore is the game's
    # own spelling - 158 rooms across the county against 9 for the
    # clothingstore we were writing - so it carries the better loot table.
    "clothesstore": ("clothingstore", {}),
    "shoestore": ("clothingstore", {"rows": "shop_shelf_wood",
                                    "wall": ["shop_shelf_wood", "shop_display"],
                                    "front": ["mirror"]}),
    "sewingstore": ("clothingstore", {"rows": "shop_display", "wall": ["shop_shelf_wood"]}),
    "electronicsstore": ("toolstore", {"rows": "shop_shelf", "wall": ["metal_rack", "shop_shelf_white"],
                                      "back": ["counter_2", "shop_fridge_white"],
                                      "counter": "shop_counter", "front": ["tv", "radio"]}),
    "housewarestore": ("generalstore", {"wall": ["shop_shelf_wood", "dresser"]}),
    "cornerstore": ("conveniencestore", {"produce": 2}),
    "optometrist": ("pharmacy", {"front": ["mirror"]}),
}
# Hanging rails: wall fittings, not aisle ones.
RACKS = {"clothes_rack", "clothes_rack_small"}
# What may stand in an aisle, besides the piece "rows" names.
#
# Every aisle used to be the same piece, so a supermarket or a mall came out
# as a perfectly regular grid of one shelf repeated forty times - "shopping
# malls generate repeated patterns of clothing racks and food shelves". Real
# shops mix their fittings, and a long aisle changes what it holds partway
# along, so the rows are drawn from these instead.
AISLE_MIX = {
    "grocery": ["shop_aisle", "shop_aisle", "shop_shelf"],
    "conveniencestore": ["shop_aisle", "shop_aisle_red", "shop_shelf_red"],
    "generalstore": ["shop_aisle", "shop_shelf", "shop_shelf_wood"],
    "liquorstore": ["shop_aisle", "shop_shelf_wood", "shop_shelf"],
    "pharmacy": ["shop_aisle", "shop_shelf_white"],
    "clothingstore": ["shop_shelf_wood", "shop_display", "shop_shelf_wood"],
    "toolstore": ["metal_rack", "shop_shelf_wood"],
}
for _kind, _mix in AISLE_MIX.items():
    STORES[_kind]["aisles"] = _mix
for _kind, (_base, _over) in _LIKE.items():
    STORES[_kind] = {**STORES[_base], **_over}
    # Fresh produce only where it is said: a candy store is not a greengrocer.
    if "produce" not in _over:
        STORES[_kind].pop("produce", None)
    # A shop given rows of its own does not keep the mix it was based on.
    if "rows" in _over and "aisles" not in _over:
        STORES[_kind]["aisles"] = [_over["rows"]]
ANY_WALL = {"shop_aisle": "shop_shelf", "shop_aisle_red": "shop_shelf_red",
            "shop_shelf_wood": "shop_shelf", "shop_fridge_open": "shop_fridge_double",
            "clothes_rack": "shop_shelf", "metal_rack": "shop_shelf", "mirror": "shop_shelf",
            "shop_display": "shop_counter"}
# The shops a ground floor may hold when OpenStreetMap does not say which,
# weighted roughly as Knox County's are.
STORE_WEIGHTS = {
    "generalstore": 3, "grocery": 2, "conveniencestore": 3, "clothingstore": 3,
    "liquorstore": 1, "pharmacy": 2, "bookstore": 1, "toolstore": 2,
    "departmentstore": 2, "electronicsstore": 2, "furniturestore": 1,
    "housewarestore": 2, "shoestore": 1, "sewingstore": 1, "sportstore": 2,
    "gardenstore": 1, "bakery": 2, "butcher": 1, "musicstore": 1,
    "movierental": 1, "giftstore": 1, "toystore": 1, "candystore": 1,
    "artstore": 1, "petstore": 1, "camerastore": 1, "jewelrystore": 1,
    "gunstore": 3, "hunting": 1, "armysurplus": 1,
}
# Rows of shelving need this much floor, and the rows this much space apart
# (the shelf and a two-tile aisle).
MIN_SALES_FLOOR = 20
ROW_EVERY = 3
BOOKCASE_ROW_EVERY = 4
CROSS_AISLE_EVERY = 8
# Mannequins, drinks machines or bins inside the shop front, at most.
FRONT_PIECES = 3
# Produce stands just inside the door of a grocery: as many as fit, to this.
MAX_STANDS = 6
# A bank of coolers takes this share of its wall; display cases, this many rows.
BANK_SHARE = 0.6
MAX_CASE_ROWS = 2
# Coolers in one shop, in tiles: a tile for every this many of the room's, and
# no more than a few for every this many of the whole building's, so a corner
# shop is not mostly fridge and a small unit in a big building is not either.
COOLER_PER_ROOM_TILES = 30
COOLER_PER_BUILDING_TILES = 200
COOLER_BASE = 4
MIN_COOLERS = 2


def is_cooler(role: str) -> bool:
    return "fridge" in role or "freezer" in role


def store_kind(rng: random.Random, hint: str | None = None) -> str:
    if hint in STORES:
        return hint
    kinds = list(STORE_WEIGHTS)
    return rng.choices(kinds, weights=[STORE_WEIGHTS[k] for k in kinds])[0]


def _layout():
    from . import layout
    return layout


def _cells(plan, idx: int, room) -> set[tuple[int, int]]:
    return {(x, y) for y in range(room.y0, room.y1 + 1) for x in range(room.x0, room.x1 + 1)
            if plan.grid[y][x] == idx}


def _front_side(plan, idx: int, cells: set, street: str | None) -> str:
    """The side of the room its shop front is on: the street side if it has an
    outside wall there, else the side with its outside door, else the side
    with the most outside wall."""
    L = _layout()
    counts = {s: 0 for s in STEP}
    edge = {"N": lambda x, y: (x, y, "N"), "S": lambda x, y: (x, y + 1, "N"),
            "W": lambda x, y: (x, y, "W"), "E": lambda x, y: (x + 1, y, "W")}
    for x, y in cells:
        for s, (dx, dy) in STEP.items():
            # A wall shared with the next building is no shop front.
            if not L._room_at(plan, x + dx, y + dy) and edge[s](x, y) not in plan.party:
                counts[s] += 1
    if street in counts and counts[street] >= 3:
        return street
    for x, y, d in plan.doors:
        for inside, outside, side in (((x, y), (x - 1, y) if d == "W" else (x, y - 1), "W" if d == "W" else "N"),
                                      ((x - 1, y) if d == "W" else (x, y - 1), (x, y), "E" if d == "W" else "S")):
            if inside in cells and not L._room_at(plan, *outside):
                return side
    return max(counts, key=lambda s: counts[s])


class Frame:
    """Room coordinates as (along the front, depth in from the front)."""

    def __init__(self, cells: set, front: str):
        self.front = front
        xs = [x for x, _ in cells]
        ys = [y for _, y in cells]
        self.x0, self.x1, self.y0, self.y1 = min(xs), max(xs), min(ys), max(ys)
        self.along_x = front in ("N", "S")
        self.length = (self.x1 - self.x0 + 1) if self.along_x else (self.y1 - self.y0 + 1)
        self.depth = (self.y1 - self.y0 + 1) if self.along_x else (self.x1 - self.x0 + 1)

    def xy(self, a: int, d: int) -> tuple[int, int]:
        if self.front == "S":
            return self.x0 + a, self.y1 - d
        if self.front == "N":
            return self.x0 + a, self.y0 + d
        if self.front == "W":
            return self.x0 + d, self.y0 + a
        return self.x1 - d, self.y0 + a


def _fits(plan, idx, role, x, y, orient, blocked) -> list[tuple[int, int]] | None:
    L = _layout()
    if orient not in C.FURNITURE[role]:
        return None
    cells = L._cells_for(role, x, y, orient)
    if any(c in blocked or L._room_at(plan, *c) != idx for c in cells):
        return None
    return cells


def _bay_lane_cells(plan, idx: int, cells: set[tuple[int, int]],
                    depth_limit: int | None = None) -> set[tuple[int, int]]:
    """Tiles forming the drive-in / loading lane behind a wide garage bay door."""
    L = _layout()
    garage_edges = getattr(plan, "garage_door_tiles", ()) or ()
    lane: set[tuple[int, int]] = set()
    for gx, gy, gd in garage_edges:
        # Step inward from the exterior roll-up edge into room `idx`.
        if gd == "N":
            candidates = (((gx, gy), (0, 1)), ((gx, gy - 1), (0, -1)))
        else:
            candidates = (((gx, gy), (1, 0)), ((gx - 1, gy), (-1, 0)))
        for start, (dx, dy) in candidates:
            if start in cells and L._room_at(plan, start[0] - dx, start[1] - dy) != idx:
                max_steps = depth_limit if depth_limit is not None else max(plan.width, plan.height)
                cx, cy = start
                for _ in range(max_steps):
                    if (cx, cy) not in cells:
                        break
                    lane.add((cx, cy))
                    cx += dx
                    cy += dy
                break
    return lane


def furnish_service_bay(plan, idx: int, room, rng: random.Random,
                        door_tiles: set, keep_clear: set,
                        mechanic: bool = False) -> bool:
    """Furnish a garage/service bay with workbenches, racks, lockers and a clear drive-in lane."""
    L = _layout()
    cells = _cells(plan, idx, room)
    if len(cells) < MIN_SALES_FLOOR or min(room.w, room.h) < 6:
        return False
    front = _front_side(plan, idx, cells, None)
    frame = Frame(cells, front)
    lane = _bay_lane_cells(plan, idx, cells)
    blocked = set(keep_clear) | set(door_tiles) | lane
    for x, y in door_tiles:
        if (x, y) in cells:
            blocked.update((x + dx, y + dy)
                           for dx in (-1, 0, 1) for dy in (-1, 0, 1))
    # Always keep the central vehicle bay zone unobstructed in addition to the door lane.
    if frame.length >= 8 and frame.depth >= 8:
        for a in range(2, frame.length - 2):
            for d in range(2, frame.depth - 2):
                blocked.add(frame.xy(a, d))
    placed: set[tuple[int, int]] = set()

    def put(role: str, along: int, depth: int, wall: str) -> bool:
        if role not in C.FURNITURE:
            return False
        if role in L.NORTH_WEST_ONLY and wall in ("S", "E"):
            return False
        x, y = frame.xy(along, depth)
        orient = L._facing(role, wall)
        ax, ay = L._wall_anchor(role, x, y, orient, wall)
        got = _fits(plan, idx, role, ax, ay, orient, blocked | placed)
        if got is None:
            return False
        plan.furniture.append((role, ax, ay, orient))
        placed.update(got)
        return True

    left, right = (("W", "E") if frame.along_x else ("N", "S"))
    # Side walls: alternating tool racking, stacked crates and (in fire bays) gear lockers.
    for depth in range(3, frame.depth - 2, 3):
        for along, side in ((0, left), (frame.length - 1, right)):
            if room.kind == "firegarage" and depth <= 4 and side in ("N", "W"):
                if put("wardrobe", along, depth, side):
                    continue
            role = rng.choice(("metal_rack", "crate") if side in ("N", "W")
                              else ("crate", "counter_2"))
            if put(role, along, depth, side) and role == "crate" and rng.random() < 0.55:
                cx, cy = frame.xy(along, depth)
                plan.furniture.append(("crate_top", cx, cy, L._facing("crate_top", side)))

    back = OPPOSITE[front]
    rear_depth = frame.depth - 1
    # Rear workbench run for mechanic/fire bays, staying clear of any centre door/bay lane.
    if mechanic and frame.length >= 7:
        for a in range(frame.length // 2 - 1, frame.length // 2 + 2):
            put("counter_2", a, rear_depth, back)
    for along, role in ((max(1, frame.length // 4), "metal_rack"),
                        (min(frame.length - 2, 3 * frame.length // 4), "crate")):
        if not put(role, along, rear_depth, back):
            put("crate", along, rear_depth, back)
    if mechanic and "water_cooler" in C.FURNITURE:
        for along, side in ((1, left), (frame.length - 2, right)):
            if put("water_cooler", along, rear_depth, back):
                break
    # Corkboard on a free N/W rear or side wall.
    for wall, a, d in ((back, 1, rear_depth), (left, 0, 2), (right, frame.length - 1, 2)):
        if wall in ("N", "W"):
            if _hang(plan, idx, "corkboard", *frame.xy(a, d), wall):
                break
    return True


class _StoreFloor:
    """Furniture placement and aisle clearance for a shop's sales floor."""

    def __init__(self, plan, idx: int, cells: set, front: str,
                 door_tiles: set, keep_clear: set):
        self.plan = plan
        self.idx = idx
        self.cells = cells
        self.frame = Frame(cells, front)
        self.placed: set[tuple[int, int]] = set()
        doors = cells.intersection(door_tiles)
        # A tile's clearance round every door into the room.
        self.blocked = set(keep_clear)
        self.blocked.update((x + dx, y + dy) for x, y in doors
                            for dx in (-1, 0, 1) for dy in (-1, 0, 1))
        self.door_along = next(
            (a for a in range(self.frame.length) if self.frame.xy(a, 0) in doors),
            self.frame.length // 2,
        )

    def fits(self, role, x, y, orient) -> list[tuple[int, int]] | None:
        return _fits(self.plan, self.idx, role, x, y, orient, self.blocked | self.placed)

    def put(self, role, x, y, orient, *, ring=False) -> bool:
        footprint = self.fits(role, x, y, orient)
        if footprint is None:
            return False
        self.plan.furniture.append((role, x, y, orient))
        self.placed.update(footprint)
        if ring:
            self.placed.update((x + dx, y + dy) for x, y in footprint
                               for dx in (-1, 0, 1) for dy in (-1, 0, 1))
        return True

    def place_checkouts(self, counter: str, *, wide_at: int = 9,
                        count: int = 1, chair: bool = False) -> None:
        """Place a short run parallel to the front, with space on both sides."""
        L = _layout()
        frame = self.frame
        back = OPPOSITE[frame.front]
        orient = L._facing(counter, back)
        run = 3 if frame.length >= wide_at else 2
        door = self.door_along
        for start in (door + 2, door - 1 - run, 1, frame.length - run - 1):
            spots = [frame.xy(start + k, 2) for k in range(run)]
            if not all(self.fits(counter, x, y, orient) for x, y in spots):
                continue
            for x, y in spots:
                self.put(counter, x, y, orient)
            middle = run // 2
            x, y = spots[middle]
            self.plan.furniture.append(("register", x, y, L._facing("register", back)))
            if chair:
                self.put("chair", *frame.xy(start + middle, 1), L._facing("chair", frame.front))
            self.placed.update(frame.xy(start + k, d)
                               for k in range(-1, run + 1) for d in (1, 3))
            count -= 1
            if count == 0:
                break


def _furnish_jewelrystore(floor: _StoreFloor) -> bool:
    """Boutique jewelry showroom: rows of glass cases across the floor, a back
    line of cases, appraisal/checkout counter, mirrors, plants and seating."""
    L = _layout()
    plan, idx = floor.plan, floor.idx
    frame = floor.frame
    front = frame.front
    back_to = OPPOSITE[front]
    left, right = (("W", "E") if frame.along_x else ("N", "S"))
    put = floor.put

    # 1. Checkout & appraisal counter near the front entrance.
    floor.place_checkouts("shop_counter", chair=True)

    # 2. Back vault/consultation line: display cases, safe/filing cabinet, seating.
    back_orient = L._facing("shop_display", back_to)
    for a in range(1, frame.length - 1):
        bx, by = frame.xy(a, frame.depth - 1)
        if a == 1 and put("filing_cabinet_pale", bx, by, back_orient):
            continue
        if a % 4 == 0 and put("armchair", bx, by, back_orient):
            continue
        if a % 4 != 3:      # runs of three, so the back wall is not one long case
            put("shop_display", bx, by, back_orient)
        ax, ay = frame.xy(a, frame.depth - 2)
        if (ax, ay) in floor.cells:
            floor.placed.add((ax, ay))

    # 3. Side walls stay bare but for mirrors and paintings on the N/W ones: a
    # shop with its cases down every wall is a corridor, not a showroom.
    for side, along in ((left, 0), (right, frame.length - 1)):
        if side in ("N", "W"):
            for d in range(2, frame.depth - 1, 3):
                _hang(plan, idx, "mirror" if d % 2 == 0 else "painting",
                      *frame.xy(along, d), side)

    # 4. Rows of glass cases across the floor, in short runs of four with a
    # two-tile cross-aisle between runs and two tiles of aisle between rows.
    # Rows stop a tile short of the side walls, so there is a walkway down both.
    # shortcut: a room too shallow for a row (depth < 8) just has none.
    row_orient = L._facing("shop_display", front)
    for d in range(4, frame.depth - 3, 3):
        for a in range(2, frame.length - 2):
            if (a - 2) % 6 >= 4:
                continue
            ix, iy = frame.xy(a, d)
            if put("shop_display", ix, iy, row_orient) and d == 4 and a == 2:
                plan.furniture.append(("register", ix, iy, L._facing("register", front)))

    # 5. Front window accents: indoor plants.
    for a in (1, frame.length - 2):
        px, py = frame.xy(a, 0)
        put("plant", px, py, L._facing("plant", front))
    return True


def _furnish_electronicsstore(floor: _StoreFloor) -> bool:
    """Electronics & appliance showroom: TV/audio wall stands, appliance row,
    central demo tables, tech-support desk, and media/accessory shelving."""
    L = _layout()
    plan = floor.plan
    frame = floor.frame
    front = frame.front
    back_to = OPPOSITE[front]
    left, right = (("W", "E") if frame.along_x else ("N", "S"))
    put = floor.put

    # 1. Checkout & tech-support counter near the front.
    floor.place_checkouts("shop_counter")

    # 2. Back wall: TV & audio demo stands alternating with metal inventory racks.
    back_orient = L._facing("counter_2", back_to)
    inward_orient = L._facing("tv", back_to)
    a = 1
    while a < frame.length - 1:
        bx, by = frame.xy(a, frame.depth - 1)
        if a % 3 == 1 and put("counter_2", bx, by, back_orient):
            top_role = "tv" if (a // 3) % 2 == 0 else "radio"
            if inward_orient in C.FURNITURE.get(top_role, {}):
                plan.furniture.append((top_role, bx, by, inward_orient))
            a += 1
        elif put("metal_rack", bx, by, L._facing("metal_rack", back_to)):
            a += len(C.FURNITURE["metal_rack"][L._facing("metal_rack", back_to)])
        else:
            a += 1

    # 3. Side walls: left wall = appliance line (washer, dishwasher, microwave, fridge);
    #    right wall = white display shelving & TV/audio stands.
    appliances = ["washer", "dishwasher", "shop_fridge_white", "counter_2"]
    for d in range(2, frame.depth - 1):
        lx, ly = frame.xy(0, d)
        app = appliances[(d - 2) % len(appliances)]
        orient = L._facing(app, left)
        if put(app, lx, ly, orient) and app == "counter_2":
            m_orient = L._facing("microwave", left)
            if m_orient in C.FURNITURE.get("microwave", {}):
                plan.furniture.append(("microwave", lx, ly, m_orient))
        rx, ry = frame.xy(frame.length - 1, d)
        r_role = "shop_shelf_white" if d % 2 == 0 else "shop_shelf"
        put(r_role, rx, ry, L._facing(r_role, right))

    # 4. Center floor: demo tables with TVs/radios in front, media shelving behind.
    if frame.length >= 7 and frame.depth >= 7:
        for a in range(2, frame.length - 2, 3):
            tx, ty = frame.xy(a, 4)
            t_orient = L._facing("table", front)
            if put("table", tx, ty, t_orient, ring=True):
                demo = "tv" if a % 2 == 0 else "radio"
                d_orient = L._facing(demo, front)
                if d_orient in C.FURNITURE.get(demo, {}):
                    plan.furniture.append((demo, tx, ty, d_orient))
        for a in range(2, frame.length - 2, 3):
            for d in range(6, frame.depth - 2):
                sx, sy = frame.xy(a, d)
                s_orient = L._facing("shop_shelf", left)
                put("shop_shelf", sx, sy, s_orient)

    # 5. Front tech-corner snack/accent piece.
    for role, a in (("vending_snacks", 1), ("plant", frame.length - 2)):
        fx, fy = frame.xy(a, 0)
        put(role, fx, fy, L._facing(role, front))
    return True


def _furnish_gunstore(floor: _StoreFloor, rng: random.Random) -> bool:
    """Firearms & ammo shop: gun lockers along walls, glass display counters,
    ammo/accessory shelving, crates, and a checkout register."""
    L = _layout()
    plan = floor.plan
    frame = floor.frame
    front = frame.front
    back_to = OPPOSITE[front]
    left, right = (("W", "E") if frame.along_x else ("N", "S"))
    put = floor.put

    # 1. Glass display checkout counter near the front.
    floor.place_checkouts("shop_display", wide_at=8)

    # 2. Back wall: bank of gun lockers + stacked crates.
    back_orient = L._facing("gun_locker", back_to)
    for a in range(1, frame.length - 1):
        bx, by = frame.xy(a, frame.depth - 1)
        if a == frame.length - 2 and put("crate", bx, by, L._facing("crate", back_to)):
            if rng.random() < 0.6:
                plan.furniture.append(("crate_top", bx, by, L._facing("crate_top", back_to)))
            continue
        put("gun_locker", bx, by, back_orient)

    # 3. Side walls: alternating gun lockers, glass cases, and metal/wood racks.
    for side, along in ((left, 0), (right, frame.length - 1)):
        for d in range(1, frame.depth - 1):
            sx, sy = frame.xy(along, d)
            if d % 3 == 1 and put("gun_locker", sx, sy, L._facing("gun_locker", side)):
                continue
            if d % 3 == 2 and put("shop_display", sx, sy, L._facing("shop_display", side)):
                continue
            rack = "metal_rack" if side in ("N", "W") else "shop_display"
            put(rack, sx, sy, L._facing(rack, side))

    # 4. Central glass display island in larger gun stores.
    if frame.length >= 7 and frame.depth >= 7:
        mid_a0 = max(2, frame.length // 2 - 1)
        mid_a1 = min(frame.length - 3, frame.length // 2 + 1)
        mid_d = frame.depth // 2
        for a in range(mid_a0, mid_a1 + 1):
            ix, iy = frame.xy(a, mid_d)
            put("shop_display", ix, iy, L._facing("shop_display", front))

    # 5. Front window display.
    fx, fy = frame.xy(max(1, frame.length - 2), 0)
    put("mannequin_male", fx, fy, L._facing("mannequin_male", back_to))
    return True


def furnish_store(plan, idx: int, room, rng: random.Random, door_tiles: set,
                  keep_clear: set, street: str | None) -> bool:
    """Fit out a shop's sales floor. False if the room is too small to."""
    kind = room.kind
    spec = STORES[kind]
    interior = getattr(plan.profile, "interior", None)
    if interior:
        spec = {k: ru_interiors.apply_wishlist(interior, plan.kind, kind, v, rng)
                if isinstance(v, list) else v for k, v in spec.items()}
    cells = _cells(plan, idx, room)
    if len(cells) < (12 if kind == "gunstore" else MIN_SALES_FLOOR):
        return False
    front = _front_side(plan, idx, cells, street)
    floor = _StoreFloor(plan, idx, cells, front, door_tiles, keep_clear)
    if kind == "jewelrystore":
        return _furnish_jewelrystore(floor)
    if kind == "electronicsstore":
        return _furnish_electronicsstore(floor)
    if kind == "gunstore":
        return _furnish_gunstore(floor, rng)

    L = _layout()
    frame = floor.frame
    back_to = OPPOSITE[front]
    placed = floor.placed
    put = floor.put
    # A wide supermarket has more than one till open.
    tills_wanted = 2 if spec.get("tills", 1) > 1 and frame.length >= 16 else 1
    floor.place_checkouts(spec["counter"], count=tills_wanted)

    # A service counter along the back wall - the deli, the pharmacist's, the
    # butcher's - with the staff's tile behind it and the customers' in front.
    service = spec.get("back_counter")
    if service and frame.length >= 10 and frame.depth >= 9 and service in C.FURNITURE:
        orient = L._facing(service, back_to)
        done = False
        # As long a counter as the back wall's doors leave room for.
        for span in (min(6, frame.length // 3), 4, 3):
            for start in [frame.length - span - 1, 1] + list(range(2, frame.length - span - 1)):
                spots = [frame.xy(start + k, frame.depth - 3) for k in range(span)]
                if all(floor.fits(service, x, y, orient)
                       for x, y in spots):
                    for x, y in spots:
                        put(service, x, y, orient)
                    placed.update(frame.xy(start + k, d) for k in range(-1, span + 1)
                                  for d in (frame.depth - 2, frame.depth - 4))
                    done = True
                    break
            if done:
                break

    building_tiles = sum(1 for row in plan.grid for v in row if v)
    coolers_left = max(MIN_COOLERS, min(len(cells) // COOLER_PER_ROOM_TILES,
                                        COOLER_BASE + building_tiles // COOLER_PER_BUILDING_TILES))

    # Along the walls. Each wall is walked tile by tile, fitting one piece after
    # another so they stand in a line.
    def fill_wall(side: str, roles: list[str]):
        nonlocal coolers_left
        if not roles:
            return
        # Coolers are not shelves: one kind, side by side along the wall, as in
        # a real shop, then the rest of the wall is shelving.
        coolers = [r for r in roles if is_cooler(r)]
        roles = [r for r in roles if not is_cooler(r)]
        bank_role = rng.choice(coolers) if coolers and coolers_left > 0 else None
        # Where the bank stops the wall goes on as shelving, not bare.
        roles = roles or [r for r in spec["wall"] if not is_cooler(r)] or ["shop_shelf"]
        line = sorted((c for c in cells if L._room_at(plan, c[0] + STEP[side][0], c[1] + STEP[side][1]) != idx),
                      key=lambda c: (c[0], c[1]))
        on_wall = set(line)
        ix, iy = STEP[OPPOSITE[side]]

        def put_on_wall(role, x, y, orient) -> bool:
            # A cooler is opened, and a shelf is browsed, from the tile in
            # front of it: that tile must be this room's floor, and it stays
            # free - no drinks machine in front of a fridge door, no fridge
            # facing the wall of a notch in the outline.
            front = [(cx + ix, cy + iy) for cx, cy in L._cells_for(role, x, y, orient)]
            if any(c not in cells or c in placed for c in front):
                return False
            if not put(role, x, y, orient):
                return False
            placed.update(front)
            return True
        bank_left = min(round(len(line) * BANK_SHARE), coolers_left) if bank_role else 0
        k = 0
        i = 0
        while i < len(line):
            x, y = line[i]
            if bank_left <= 0 and not roles:
                break
            role = bank_role if bank_left > 0 else roles[k % len(roles)]
            if role not in C.FURNITURE or side not in C.FURNITURE[role]:
                role = ANY_WALL.get(role, role)
            if role not in C.FURNITURE:
                i += 1
                continue
            orient = side if side in C.FURNITURE[role] else None
            if orient is None:
                i += 1
                continue
            # Pieces grow east or south from their anchor; on a south or east
            # wall the anchor is the piece's own first tile all the same.
            if L._is_wall_piece(role):
                piece_cells = L._cells_for(role, x, y, orient)
                edges = {L._wall_edge(cx, cy, orient) for cx, cy in piece_cells}
                if all(c in on_wall for c in piece_cells) and not (edges & plan.wall_pieces) and \
                        put(role, x, y, orient):
                    plan.wall_pieces.update(edges)
                    k += 1
                i += 1
                continue
            # The whole piece against this wall: past a corner or a doorway
            # it would stand out into the room.
            if all(c in on_wall for c in L._cells_for(role, x, y, orient)) and \
                    put_on_wall(role, x, y, orient):
                if role == bank_role and bank_left > 0:
                    size = len(C.FURNITURE[role][orient])
                    bank_left -= size
                    coolers_left -= size
                else:
                    k += 1
                i += len(C.FURNITURE[role][orient])
            else:
                i += 1

    # A shop too narrow for rows keeps its fridges along a side wall as well,
    # or it is one kind of shelf from the door to the back.
    narrow = frame.length < 2 + ROW_EVERY + 2
    sides = [s for s in STEP if s not in (front, back_to)]
    # The back wall first: it is where the coolers go, and they are limited.
    for side in sorted(STEP, key=lambda s: s != back_to):
        if side == front:
            continue
        if side == back_to:
            fill_wall(side, spec["back"])
        elif narrow and sides and side == sides[0]:
            # A few fridges and then shelves, not one fridge the whole length.
            fill_wall(side, spec["back"][:2] + spec["wall"] * 3)
        else:
            fill_wall(side, spec["wall"])

    # Rows back from the front, starting two tiles in from each side wall and
    # leaving the front and back free to walk along.
    row_role = spec["rows"]
    every = BOOKCASE_ROW_EVERY if row_role == "bookcases" else ROW_EVERY
    orient_row = "W" if frame.along_x else "N"
    # Bookcases stand back to back in pairs and are left alone; every other
    # shop draws each row, and each stretch of a row, from its mix.
    # A clothes rack stands against a wall, never out in the floor: the middle
    # of a clothes shop is tables of folded stock, as in a real one.
    if row_role in RACKS:
        row_role = "shop_shelf_wood"
    mix = [r for r in (spec.get("aisles") or [row_role]) if r in C.FURNITURE and r not in RACKS]
    mix = mix or [row_role]
    row_starts = list(range(2, frame.length - 2, every))
    is_display_cases = row_role in ("shop_display", "shop_display_butcher", "shop_display_bakery")
    if is_display_cases:
        # Display cases stand in a row or two, not a floor of aisles.
        row_starts = row_starts[::max(1, len(row_starts) // max(1, frame.length // 12))][:MAX_CASE_ROWS]
    placed_rows = 0
    aisle_fronts: set[tuple[int, int]] = set()
    for a in row_starts:
        lines = [(a, "E" if frame.along_x else "S"), (a + 1, "W" if frame.along_x else "N")] \
            if row_role == "bookcases" else [(a, orient_row)]
        if any(a2 > frame.length - 3 for a2, _ in lines):
            continue
        for a2, orient in lines:
            role = "bookshelf" if row_role == "bookcases" else rng.choice(mix)
            # Where the row breaks for a cross aisle, and how far along it
            # changes what it holds: both staggered, so a big shop is not a
            # grid of identical squares.
            cross_at = CROSS_AISLE_EVERY + rng.randint(-2, 3)
            change_at = rng.randint(4, 9)
            d = 3 if frame.depth <= 9 else 4
            since_cross = 0
            since_change = 0
            while d < frame.depth - 2:
                if since_cross >= cross_at:
                    d += 2
                    since_cross = 0
                    cross_at = CROSS_AISLE_EVERY + rng.randint(-2, 3)
                    continue
                if row_role != "bookcases" and since_change >= change_at:
                    role = rng.choice(mix)
                    since_change = 0
                    change_at = rng.randint(4, 9)
                x, y = frame.xy(a2, d)
                # A piece in a north-south row is anchored at its north end;
                # walking from a south front, step to that end first.
                size = len(C.FURNITURE[role][L._facing(role, orient)])
                if not frame.along_x and front == "E" or frame.along_x and front == "S":
                    ax, ay = frame.xy(a2, d + size - 1)
                    if frame.along_x:
                        x, y = x, ay
                    else:
                        x, y = ax, y
                facing_orient = L._facing(role, orient)
                if put(role, x, y, facing_orient):
                    fdx, fdy = STEP[OPPOSITE[facing_orient]]
                    aisle_fronts.update(
                        (cx + fdx, cy + fdy)
                        for cx, cy in L._cells_for(role, x, y, facing_orient))
                    placed_rows += 1
                    d += size
                    since_cross += size
                    since_change += size
                else:
                    d += 1

    # Wide, shallow stores (or stores where the front-to-back walkway cut the
    # middle) still need parallel-to-street aisles so the floor isn't bare.
    if not is_display_cases and len(cells) >= 80 and placed_rows < max(4, len(cells) // 28):
        horiz_orient = front
        for d in range(4, frame.depth - 2, every):
            role = "bookshelf" if row_role == "bookcases" else rng.choice(mix)
            a = 2
            since_cross = 0
            cross_at = 4 + rng.randint(0, 2)
            while a < frame.length - 2:
                if since_cross >= cross_at:
                    a += 2
                    since_cross = 0
                    cross_at = 4 + rng.randint(0, 2)
                    role = "bookshelf" if row_role == "bookcases" else rng.choice(mix)
                    continue
                x, y = frame.xy(a, d)
                facing = L._facing(role, horiz_orient)
                if role not in C.FURNITURE or facing not in C.FURNITURE[role]:
                    a += 1
                    continue
                fp = floor.fits(role, x, y, facing)
                if fp is None or any(pt in aisle_fronts for pt in fp):
                    a += 1
                    continue
                fdx, fdy = STEP[OPPOSITE[facing]]
                fronts = [(cx + fdx, cy + fdy) for cx, cy in fp]
                if not all(pt in cells and pt not in floor.placed and pt not in floor.blocked for pt in fronts):
                    a += 1
                    continue
                size = len(C.FURNITURE[role][facing])
                if put(role, x, y, facing):
                    floor.placed.update(fronts)
                    a += size
                    since_cross += size
                else:
                    a += 1

    # A place to sit and read, in the front corner away from the till.
    if spec.get("nook") and frame.length >= 12 and frame.depth >= 7:
        for a in (frame.length - 5, 3):
            parts = [("chair", frame.xy(a - 1, 3)), ("chair", frame.xy(a + 1, 3)),
                     ("round_table", frame.xy(a, 3))]
            sides = ["W" if frame.along_x else "N", "E" if frame.along_x else "S", "N"]
            if all(floor.fits(role, x, y, L._facing(role, side))
                   for (role, (x, y)), side in zip(parts, sides)):
                for (role, (x, y)), side in zip(parts, sides):
                    put(role, x, y, L._facing(role, side), ring=(role == "round_table"))
                break

    # Just inside the shop front: mannequins in a clothes shop's window, a
    # drinks machine, produce stands. A mannequin looks out at the street;
    # everything else stands with its back to the front and faces the shop -
    # a drinks machine turned to the window shows the shop its back.
    front_roles = spec.get("front") or []
    stands = bool(front_roles) and all(r == "shop_bin" for r in front_roles)
    wanted = (min(MAX_STANDS, frame.length // 3) if stands else FRONT_PIECES) if front_roles else 0
    queue = [front_roles[n % len(front_roles)] for n in range(wanted)]
    aside: list[str] = []
    # Fresh produce in a shop that is not a grocery: a few stands of it.
    queue += ["shop_bin"] * spec.get("produce", 0)
    for a in range(1, frame.length - 1, 2 if stands or not front_roles else 3):
        if not queue:
            break
        role = queue[0]
        side = back_to if role.startswith("mannequin") else front
        orient = L._facing(role, side)
        if orient != side:
            queue.pop(0)            # no sprite that way round: leave it out
            if role.startswith("vending"):
                aside.append(role)
            continue
        x, y = frame.xy(a, 1)
        if put(role, x, y, orient):
            queue.pop(0)
    # The game draws drinks machines facing east and south only, so a shop
    # fronting south or east cannot stand one at its window facing in. It gets
    # one against a west or north wall instead, as near the front as there is
    # room, rather than none.
    for role in aside[:1]:
        # nearest the front first: its step points out through the front wall
        fx, fy = STEP[front]
        spots = sorted(cells, key=lambda c: (-(c[0] * fx + c[1] * fy), c))
        for x, y in spots:
            o = next((o for o in ("W", "N")
                      if o in C.FURNITURE[role]
                      and (x + STEP[o][0], y + STEP[o][1]) not in cells
                      and (x - STEP[o][0], y - STEP[o][1]) in cells), None)
            if o and put(role, x, y, o):
                break
    return True


OFFICE_DESKS = ["desk", "desk_dark", "desk_long", "desk_long_pale"]


# Workstations stand a tile apart along a row, and the rows a tile of aisle
# apart; the room's edge is left a tile clear to walk round.
STATION_GAP = 1
STATION_AISLE = 1


def pack_stations(plan, idx: int, room, group, occupied: set, keep_clear: set,
                  keeps_open=None, gap: int = STATION_GAP,
                  aisle: int = STATION_AISLE):
    """Copies of `group` - [(role, dx, dy, orient)] - in rows across the room,
    stepping round the walkway and doorways, leaving the room's edge clear when
    that still holds some and its walls otherwise. Returns the rows as
    [row_y, x, x, ...] of the group's anchors, and the group's measures
    (gx0, gy0, gw, gh, pieces)."""
    L = _layout()
    pieces = [(role, dx, dy, L._facing(role, o)) for role, dx, dy, o in group]
    shape = [(dx + cx, dy + cy) for role, dx, dy, o in pieces
             for cx, cy in L._cells_for(role, 0, 0, o)]
    gx0, gy0 = min(x for x, _ in shape), min(y for _, y in shape)
    gw = max(x for x, _ in shape) - gx0 + 1
    gh = max(y for _, y in shape) - gy0 + 1
    solid = {(dx + cx, dy + cy) for role, dx, dy, o in pieces
             if C.FURNITURE_LAYERS.get(role, "Furniture") == "Furniture"
             for cx, cy in L._cells_for(role, 0, 0, o)}

    def clear(ox: int, oy: int) -> bool:
        cells = {(ox + x, oy + y) for x, y in shape}
        if any(L._room_at(plan, x, y) != idx or (x, y) in occupied for x, y in cells):
            return False
        return not ({(ox + x, oy + y) for x, y in solid} & keep_clear)

    def station_at(ox: int, oy: int) -> bool:
        mine = {(ox + x, oy + y) for x, y in solid}
        if not clear(ox, oy) or (keeps_open and not keeps_open(mine)):
            return False
        for role, dx, dy, o in pieces:
            plan.furniture.append((role, ox + dx, oy + dy, o))
        occupied.update((ox + x, oy + y) for x, y in shape)
        return True

    def lay(margin: int, shift: int, commit: bool):
        x_lo, x_hi = room.x0 + margin, room.x1 - margin
        y_lo, y_hi = room.y0 + margin, room.y1 - margin
        pitch = gw + gap
        slack = (x_hi - x_lo + 1 + gap) % pitch
        out = []
        oy = y_lo + shift - gy0
        while oy + gy0 + gh - 1 <= y_hi:
            row = []
            ox = x_lo + slack // 2 - gx0
            while ox + gx0 + gw - 1 <= x_hi:
                if (station_at(ox, oy) if commit else clear(ox, oy)):
                    row.append(ox)
                    ox += pitch
                else:
                    ox += 1
            if row:
                out.append([oy] + row)
            oy += gh + aisle
        return out

    def pack(margin: int):
        best = max(range(gh + aisle),
                   key=lambda sh: sum(len(r) - 1 for r in lay(margin, sh, False)))
        return lay(margin, best, True)

    rows = pack(1) or pack(0)
    return rows, (gx0, gy0, gw, gh, pieces)


def furnish_office(plan, idx: int, room, rng: random.Random, occupied: set,
                   keep_clear: set, keeps_open=None) -> tuple[list[str], bool]:
    """Workstations across the floor, a filing cabinet or a plant in the gaps
    between them. Returns what is left for the walls, and whether the floor
    was fitted out (a room too small for a desk in the open is not, and is
    furnished from its walls like any other)."""
    L = _layout()
    desk = rng.choice(ru_interiors.apply_wishlist(
        getattr(plan.profile, "interior", None), plan.kind, "office_desks", OFFICE_DESKS, rng))
    long_desk = len(C.FURNITURE[desk]["N"]) == 3
    group = [(desk, 0, 1, "S"), ("office_chair", 1 if long_desk else 0, 0, "N")]
    cabinet = rng.choice(["filing_cabinet", "filing_cabinet_pale"])
    plant = "plant"
    rows, (gx0, gy0, gw, gh, pieces) = pack_stations(
        plan, idx, room, group, occupied, keep_clear, keeps_open)
    if not rows:
        # Too small for a desk in the open: one against the wall, as before.
        walls = [desk, "office_chair", cabinet, cabinet, "water_cooler", "whiteboard",
                 plant, cabinet, "corkboard", "bookshelf"]
        return walls, False

    def put_extra(role: str, x: int, y: int, orient: str) -> bool:
        got = _fits(plan, idx, role, x, y, orient, occupied | keep_clear)
        if got is None or (keeps_open and not keeps_open(set(got))):
            return False
        plan.furniture.append((role, x, y, orient))
        occupied.update(got)
        return True

    # Between neighbours on a row, on the desk's line a filing cabinet and on
    # the chair's line a plant, and a cabinet at the end of the row.
    desk_dy = pieces[0][2]
    chair_dy = pieces[1][2]
    for oy, *xs in rows:
        for c, ox in enumerate(xs):
            gap = ox + gx0 + gw
            if c % 2 == 0:
                put_extra(cabinet, gap, oy + desk_dy, L._facing(cabinet, "S"))
            elif c % 3 == 1:
                put_extra(plant, gap, oy + chair_dy, "N")
    return ["water_cooler", "whiteboard", "corkboard", "bookshelf", cabinet, plant], True


# A classroom's desks face the board. Students sit at a table two wide with a
# chair to each place, in rows with an aisle between; what is left of the
# walls is bookshelves and a teacher's desk.
CLASS_DESK = [("dining_table", 0, 0, "W"), ("chair", 0, 1, "S"), ("chair", 1, 1, "S")]
_TURNED = {"W": "N", "N": "W", "E": "S", "S": "E"}


def furnish_classroom(plan, idx: int, room, rng: random.Random, occupied: set,
                      keep_clear: set, keeps_open=None) -> tuple[list[str], bool]:
    group = CLASS_DESK
    if (room.x1 - room.x0) < (room.y1 - room.y0):
        # A tall room faces its board on the west wall: the rows turn with it.
        group = [(role, dy, dx, _TURNED[o]) for role, dx, dy, o in group]
    rows, _measures = pack_stations(plan, idx, room, group, occupied, keep_clear,
                                    keeps_open, gap=1, aisle=1)
    if not rows:
        return ["whiteboard", "table", "chair", "chair", "desk", "bookshelf", "shelf"], False
    return ["whiteboard", "desk", "office_chair", "bookshelf", "bookshelf", "shelf"], True


SALON_TILES_PER_CHAIR = 25


def furnish_salon(plan, idx: int, room, rng: random.Random, occupied: set,
                  no_go: set, keeps_open=None) -> list[str]:
    """Styling stations (mirror + vanity counter + salon chair), wash basins,
    reception desk with register, waiting seating, hood dryers, and shelves."""
    L = _layout()
    cells = _cells(plan, idx, room)
    front = _front_side(plan, idx, cells, None)
    frame = Frame(cells, front)
    back = OPPOSITE[front]

    # 1. Reception desk near the front/side corner, with a register on top.
    for side in ("W", "N", "E", "S"):
        if side == back:
            continue
        wall_cells = _against(plan, idx, cells, side)[1:-1]
        placed_desk = False
        for i in range(len(wall_cells) - 1):
            x0, y0 = wall_cells[i]
            x1, y1 = wall_cells[i + 1]
            if abs(x0 - x1) + abs(y0 - y1) != 1:
                continue
            if _put(plan, idx, "shop_counter", x0, y0, side, occupied, no_go, keeps_open):
                _put(plan, idx, "shop_counter", x1, y1, side, occupied, no_go, keeps_open)
                plan.furniture.append(("register", x0, y0, L._facing("register", side)))
                placed_desk = True
                break
        if placed_desk:
            break

    # 2. Styling stations: vanity counter + mirror on the wall, salon chair a step out facing it.
    chair = "salon_chair" if "salon_chair" in C.FURNITURE else "office_chair"
    want = max(2, room.area // SALON_TILES_PER_CHAIR)
    chairs = 0
    station_walls = [w for w in ("W", "N", "E", "S") if w not in (front, back)]
    station_walls.append(back)
    for wall in station_walls:
        sx, sy = STEP[OPPOSITE[wall]]
        wall_cells = _against(plan, idx, cells, wall)[1:-1]
        for x, y in wall_cells[::2]:
            if chairs >= want:
                break
            cx, cy = x + sx, y + sy
            if (x, y) in occupied or (cx, cy) in occupied:
                continue
            pieces, walls_before = len(plan.furniture), set(plan.wall_pieces)
            if not _hang(plan, idx, "mirror", x, y, wall):
                continue
            if not _put(plan, idx, chair, cx, cy, OPPOSITE[wall], occupied, no_go, keeps_open):
                # no chair, no station: take the mirror back down
                del plan.furniture[pieces:]
                plan.wall_pieces.intersection_update(walls_before)
                continue
            # Vanity counter against the wall in front of the chair.
            _put(plan, idx, "shop_counter", x, y, wall, occupied, no_go, keeps_open)
            chairs += 1
        if chairs >= want:
            break

    # Fallback: if no wall had space, place chairs in the open floor.
    for d in range(frame.depth - 3, 1, -3):
        for a in range(2, frame.length - 1, 3):
            if chairs >= want:
                break
            x, y = frame.xy(a, d)
            chairs += _put(plan, idx, chair, x, y, L._facing(chair, back), occupied, no_go,
                           keeps_open)

    # 3. Wash basins along the back wall (or a side wall if the back is full).
    basin = rng.choice([s for s in ("sink", "sink_cream") if s in C.FURNITURE] or ["sink"])

    def wash_wall(frame, wall_side) -> int:
        run = [basin if n % 2 == 0 else "shop_counter" for n in range(frame.length)]
        basins = 0
        for a, role in enumerate(run):
            if basins >= 2 and role == basin:
                continue
            x, y = frame.xy(a, frame.depth - 1)
            orient = L._facing(role, wall_side)
            got = _fits(plan, idx, role, x, y, orient, no_go | occupied)
            if got is None or (keeps_open and not keeps_open(set(got))):
                continue
            plan.furniture.append((role, x, y, orient))
            occupied.update(got)
            basins += role == basin
        return basins

    washed = wash_wall(frame, back)
    for f in (f for f in ("N", "S", "E", "W") if f != front and f != OPPOSITE[front]):
        if washed >= 2:
            break
        washed += wash_wall(Frame(cells, f), OPPOSITE[f])

    # 4. Waiting area: a sofa or a row of chairs against a free wall, plus coffee table.
    waiting_placed = False
    for side in ("W", "N", "E", "S"):
        if side == back:
            continue
        wall_cells = _against(plan, idx, cells, side)[1:-1]
        for x, y in wall_cells:
            if _put(plan, idx, "sofa", x, y, side, occupied, no_go, keeps_open):
                sx, sy = STEP[OPPOSITE[side]]
                _put(plan, idx, "coffee_table", x + sx, y + sy, side, occupied, no_go, keeps_open)
                waiting_placed = True
                break
        if waiting_placed:
            break
    if not waiting_placed:
        placed_chairs = 0
        for side in ("W", "N", "E", "S"):
            for x, y in _against(plan, idx, cells, side)[1:-1]:
                if placed_chairs >= 3:
                    break
                if _put(plan, idx, "chair", x, y, side, occupied, no_go, keeps_open):
                    placed_chairs += 1
            if placed_chairs:
                break

    # 5. Hood dryers, product shelves, coat rack, bin, and plants.
    if chairs >= 2 and "hair_dryer" in C.FURNITURE:
        dryers = 0
        for side in (back, "W", "N", "E", "S"):
            if side == front:
                continue
            for x, y in _against(plan, idx, cells, side)[1:-1]:
                if dryers >= (2 if chairs >= 4 else 1):
                    break
                if _put(plan, idx, "hair_dryer", x, y, side, occupied, no_go, keeps_open):
                    dryers += 1
            if dryers >= (2 if chairs >= 4 else 1):
                break

    shelves = 0
    for side in ("W", "N", "E", "S"):
        if side == front:
            continue
        for x, y in _against(plan, idx, cells, side)[1:-1]:
            if shelves >= 2:
                break
            if _put(plan, idx, "shelf", x, y, side, occupied, no_go, keeps_open):
                shelves += 1
        if shelves >= 2:
            break

    for prop in ("coat_rack", "bin", "plant"):
        for side in ("W", "N", "E", "S"):
            if any(_put(plan, idx, prop, x, y, side, occupied, no_go, keeps_open)
                   for x, y in _against(plan, idx, cells, side)):
                break

    return ["mirror", "mirror_small", "plant", "clock", "painting"]


# A home's own furniture: one choice per flat (or per storey of a house) for
# each of these, so the flat next door has a different sofa, bed, wardrobe and
# kitchen. The sofa and armchair come as a matching pair.
SOFA_SETS = [("sofa", "armchair")] + [(f"sofa_{i}", f"armchair_{i}") for i in range(1, 15)]
CHOICES = {
    "double_bed": ["double_bed", "double_bed_alt", "double_bed_black"],
    "bed": ["bed", "bed_alt", "bed_plain"],
    "wardrobe": ["wardrobe", "wardrobe2", "wardrobe_pale", "wardrobe_black", "wardrobe_oak",
                 "wardrobe_tan"],
    "dresser": ["dresser", "dresser_alt", "dresser_black", "dresser_tan"],
    "counter": ["counter"] + [f"counter_{i}" for i in range(1, 8)],
    # Every kitchen in a town had the same steel double sink and every
    # bathroom the same white basin, which is what reads as institutional.
    # Vanilla spreads across nine sets; these are the ones whose facings we
    # could confirm off the map itself.
    "sink": ["sink", "sink_cream"],
    "kitchen_sink": ["kitchen_sink", "kitchen_sink_steel", "kitchen_sink_dark"],
}


def palette(rng: random.Random, profile=None) -> dict[str, str]:
    """Role -> the role this home uses for it."""
    def choose(options, weight):
        return rng.choices(options, weights=[weight(option) for option in options], k=1)[0]

    sofa_sets = [s for s in SOFA_SETS if s[0] in C.FURNITURE and s[1] in C.FURNITURE]
    if profile:
        sofa, armchair = choose(sofa_sets, lambda pair: (
            profile.furniture_weight(pair[0]) + profile.furniture_weight(pair[1])) / 2)
    else:
        sofa, armchair = rng.choice(sofa_sets)
    out = {"sofa": sofa, "armchair": armchair}
    for role, options in CHOICES.items():
        options = [o for o in options if o in C.FURNITURE]
        pick = choose(options, profile.furniture_weight) if profile else rng.choice(options)
        out[role] = pick
    # Both beds of a pair and both wardrobes follow the one choice.
    out["double_bed_alt"] = out["double_bed"]
    out["bed_alt"] = out["bed"]
    out["wardrobe2"] = out["wardrobe"]
    dressers = [o for o in CHOICES["dresser"] if o in C.FURNITURE]
    out["dresser_alt"] = (choose(dressers, profile.furniture_weight)
                           if profile else rng.choice(dressers))
    return out


# A home's wooden furniture is all one wood. The palette above picks the
# wardrobe, dresser and beds on their own, and the bookcase, tables and
# bedside chest were the same for everyone, so one bedroom had a black table,
# dark dressers and a pale bookcase. A house gets one wood throughout; a
# block of flats one per flat. Each kind of piece maps to the one in this
# home's wood; a kind a wood has no piece for is left as it is.
#
# A piece only changes to one of the same height (the game's Surface), or a
# lamp stood on it floats or sinks: a bedside chest is a 34 chest of drawers
# in every wood, never the 15 low table furniture_storage_01 also has.
TONE_KIND = {
    **{r: "wardrobe" for r in CHOICES["wardrobe"]},
    **{r: "dresser" for r in CHOICES["dresser"]},
    "nightstand": "nightstand",
    "bookshelf": "bookshelf", "shelf_1": "bookshelf", "shelf_2": "bookshelf",
    **{r: "double_bed" for r in CHOICES["double_bed"]},
    **{r: "bed" for r in CHOICES["bed"]},
    "coffee_table": "low_table", "sidetable": "low_table",
    "dining_table": "dining_table",
    # The mirrored vanity is light wood: in any other home it is that home's
    # chest of drawers, the same height.
    "vanity": "vanity",
}
TONES = {
    "white": {"wardrobe": "wardrobe", "dresser": "dresser", "nightstand": "dresser",
              "vanity": "dresser",
              "bookshelf": "shelf_2", "low_table": "low_table_white",
              "dining_table": "dining_table_white",
              # No bed is white: a painted room has the black metal frame.
              "double_bed": "double_bed_black", "bed": "bed"},
    "light": {"wardrobe": "wardrobe_tan", "dresser": "dresser_tan", "nightstand": "nightstand",
              "bookshelf": "shelf_2", "low_table": "low_table_tan",
              "dining_table": "dining_table_oak", "double_bed": "double_bed_alt", "bed": "bed_alt"},
    "dark": {"wardrobe": "wardrobe_pale", "dresser": "dresser_alt", "nightstand": "dresser_alt",
             "vanity": "dresser_alt",
             "bookshelf": "bookshelf", "double_bed": "double_bed", "bed": "bed_plain"},
    "black": {"wardrobe": "wardrobe_black", "dresser": "dresser_black",
              "nightstand": "dresser_black", "low_table": "low_table_black",
              "vanity": "dresser_black",
              "double_bed": "double_bed_black", "bed": "bed",
              # The game has no black bookcase: a black chest of drawers on
              # the same tile instead of a dark one in a black room.
              "bookshelf": "dresser_black"},
}
# Dark wood is drawn twice as often as each of the others.
TONE_WEIGHTS = {"white": 1, "light": 1, "dark": 2, "black": 1}
# A table looks the same from any side, so it may take whichever of the new
# piece's sprites fits where the old one stood.
_TONE_ANY_SIDE = {"low_table", "dining_table"}


def _in_tone(role: str, x: int, y: int, orient: str, tone: dict) -> tuple | None:
    """(role, orient) of the piece in this wood that fits on the old one's
    tiles, or None to leave it."""
    kind = TONE_KIND.get(role)
    new = tone.get(kind)
    if not new or new == role or new not in C.FURNITURE:
        return None
    cells = _layout()._cells_for
    under = set(cells(role, x, y, orient))
    sides = [orient] + ([o for o in C.FURNITURE[new] if o != orient]
                        if kind in _TONE_ANY_SIDE else [])
    for side in sides:
        if side in C.FURNITURE[new] and set(cells(new, x, y, side)) == under:
            return new, side
    return None


def one_wood(building, rng: random.Random) -> None:
    """Every home in `building` furnished in one wood: the whole building if
    it is a house, each flat of a block of flats."""
    L = _layout()
    tones: dict = {}
    for lvl, plan in enumerate(building.storeys):
        if plan.kind not in L.HOME_KINDS:
            continue
        flats = plan.kind == "apartment"
        out = []
        for role, x, y, orient in plan.furniture:
            room = plan.grid[y][x] if 0 <= y < plan.height and 0 <= x < plan.width else 0
            unit = plan.rooms[room - 1].unit if room else 0
            got = None
            # A bathroom keeps its shelves: the black wood has no bookcase and
            # turned a bathroom shelf into a chest of drawers.
            bathroom = room and plan.rooms[room - 1].kind == "bathroom"
            if role in TONE_KIND and not (flats and not unit) and not bathroom:
                key = (lvl, unit) if flats else None
                if key not in tones:
                    tones[key] = TONES[rng.choices(list(TONE_WEIGHTS),
                                                   weights=list(TONE_WEIGHTS.values()))[0]]
                got = _in_tone(role, x, y, orient, tones[key])
            out.append((got[0], x, y, got[1]) if got else (role, x, y, orient))
        plan.furniture = out


def bed_against_wall(plan, idx: int, room, slots, occupied: set, door_tiles: set,
                     bed: str, side_table: str | None, keeps_open=None,
                     rng: random.Random | None = None,
                     require_foot: bool = True) -> bool:
    """A bed with its head to a wall and a bedside table on each side, on the
    longest stretch of inside wall that takes it. A spot or a bedside table
    that keeps_open(tiles) refuses is skipped."""
    L = _layout()
    by_side: dict[str, list] = {}
    for x, y, facing in slots:
        by_side.setdefault(facing, []).append((x, y))
    order = list(by_side)
    if rng is not None:
        rng.shuffle(order)
    order.sort(key=lambda s: (any(not L._room_at(plan, x + STEP[s][0], y + STEP[s][1])
                                  for x, y in by_side[s]), -len(by_side[s])))
    has_tables = side_table and side_table in C.FURNITURE

    def table_fits(fx, fy, t_or, taken):
        tc = L._cells_for(side_table, fx, fy, t_or)
        return all(c not in taken and c not in door_tiles and L._room_at(plan, *c) == idx
                   for c in tc) and (keeps_open is None or keeps_open(tc))

    # Every spot that takes the bed, in order of preference, and then the
    # first with room for a table each side, else one, else none: the first
    # spot that took the bed was often in a corner with no room beside it,
    # and a bed with a table each side was one in five.
    spots = []
    for side in order:
        orient = L._facing(bed, side)
        if orient != side:
            continue
        # Try from either end of the wall in a flat, still preferring a spot
        # with space for the bedside tables.
        tiles = sorted(by_side[side], reverse=rng is not None and rng.random() < 0.5)
        for x, y in tiles[len(tiles) // 3:] + tiles[:len(tiles) // 3]:
            cells = L._cells_for(bed, 0, 0, orient)
            w = max(cx for cx, _ in cells)
            h = max(cy for _, cy in cells)
            ax = x - w if side == "E" else x
            ay = y - h if side == "S" else y
            got = L._cells_for(bed, ax, ay, orient)
            if any(c in occupied or c in door_tiles or L._room_at(plan, *c) != idx for c in got):
                continue
            # A row of floor at the foot of the bed, or it wall-to-walls a
            # narrow bedroom and the far side of the room cannot be reached.
            dx, dy = {"N": (0, 1), "S": (0, -1), "W": (1, 0), "E": (-1, 0)}[side]
            foot = {(cx + dx, cy + dy) for cx, cy in got} - set(got)
            if require_foot and any(c in occupied or L._room_at(plan, *c) != idx for c in foot):
                continue
            if keeps_open and not keeps_open(got):
                continue
            if side in ("N", "S"):
                flank = [(ax - 1, y), (ax + w + 1, y)]
            else:
                flank = [(x, ay - 1), (x, ay + h + 1)]
            t_or = L._facing(side_table, side) if has_tables else None
            fits = 0
            if has_tables and t_or == side:
                taken = occupied | set(got) | foot
                fits = sum(table_fits(fx, fy, t_or, taken) for fx, fy in flank)
            spots.append((fits, bed, ax, ay, orient, got, foot, flank, t_or))
            if fits == 2:
                break
        if spots and spots[-1][0] == 2:
            break
    if not spots:
        return False
    best = max(range(len(spots)), key=lambda i: (spots[i][0], -i))
    _fits_n, bed, ax, ay, orient, got, foot, flank, t_or = spots[best]
    plan.furniture.append((bed, ax, ay, orient))
    occupied.update(got)
    occupied.update(foot)
    # A bedside table with no sprite for this wall is left out rather than
    # drawn facing its own back; the bed still gets its wall.
    if has_tables and t_or == orient:
        for fx, fy in flank:
            if table_fits(fx, fy, t_or, occupied):
                plan.furniture.append((side_table, fx, fy, t_or))
                occupied.update(L._cells_for(side_table, fx, fy, t_or))
    return True


# Eating places. A dining room was chairs pushed against its walls - in a
# narrow shop, a corridor of chairs - and the kitchen behind a pizzeria a
# home kitchen. Knox County's own are booth sets and tables with their chairs,
# a counter across the back, and a kitchen of steel counters, commercial
# ovens, a griddle and fryers.
# The food court is a dining room the size of a car park, ringed by the
# kitchens that serve it - 1,601 tiles of it in Knox County's mall.
DINING_ROOMS = {"restaurantdining", "italianrestaurant", "chineserestaurant", "restaurant",
                "cafe", "icecream", "bar", "foodcourt"}
# A booth, its table and the facing booth, as the game's own set lays them.
BOOTH_SETS = {
    "diner": [("diner_booth", 0, 0, "W"), ("diner_table", 0, 1, "W"), ("diner_booth", 0, 2, "E")],
    "pizza": [("pizza_booth", 0, 0, "W"), ("pizza_table", 0, 1, "W"), ("pizza_booth", 0, 2, "E")],
}
TABLE_SET = [("dining_table", 1, 1, "W"), ("chair", 0, 1, "W"), ("chair", 3, 1, "E"),
             ("chair", 1, 0, "N"), ("chair", 2, 2, "S")]
SMALL_TABLE_SET = [("round_table", 1, 0, "W"), ("chair", 0, 0, "W"), ("chair", 2, 0, "E")]
# The counter across the back of the room, by style: (pieces left to right).
BACK_COUNTERS = {
    "diner": ["diner_counter", "diner_counter", "diner_counter", "diner_counter"],
    "pizza": ["pizza_display", "pizza_counter", "pizza_counter"],
    "tables": ["counter_2", "counter_2", "counter_2"],
    "cafe": ["shop_display", "counter_1", "counter_1"],
    "bar": ["counter_4", "counter_4", "counter_4", "counter_4", "counter_4"],
    "icecream": ["shop_freezer", "shop_counter", "shop_counter", "shop_freezer"],
}
# What a commercial kitchen is fitted with, set into steel counters.
KITCHEN_KIT = {
    "pizzakitchen": ["oven_commercial", "oven_commercial", "hot_counter", "shop_fridge_double",
                     "kitchen_sink", "dishwasher", "metal_rack"],
    "burgerkitchen": ["griddle", "fryer", "fryer", "oven_steel", "shop_fridge_double",
                      "kitchen_sink", "dishwasher", "metal_rack"],
    "dinerkitchen": ["griddle", "fryer", "oven_steel", "oven_steel_alt", "shop_fridge_double",
                     "kitchen_sink", "dishwasher", "metal_rack"],
    "cafekitchen": ["oven_steel", "shop_fridge_double", "kitchen_sink", "dishwasher", "metal_rack"],
    "bakerykitchen": ["oven_commercial", "oven_commercial", "hot_counter", "kitchen_sink",
                      "metal_rack", "crate"],
    "icecreamkitchen": ["shop_freezer", "shop_freezer", "kitchen_sink", "metal_rack"],
}
DEFAULT_KITCHEN_KIT = ["oven_steel", "oven_steel_alt", "griddle", "fryer", "shop_fridge_double",
                       "kitchen_sink", "dishwasher", "metal_rack"]
COMMERCIAL_KITCHENS = {"restaurantkitchen", "pizzakitchen", "burgerkitchen", "dinerkitchen",
                       "chinesekitchen", "sushikitchen", "mexicankitchen", "seafoodkitchen",
                       "cafekitchen", "bakerykitchen", "icecreamkitchen"}
# Tiles along a wall per booth set or table set, with the gap to the next.
WALL_SET_EVERY = 4
MIN_CENTRE_SIDE = 6


def eatery_style(plan, idx: int, room) -> str:
    """How a dining room is fitted: from the kitchen it serves."""
    if room.kind in ("cafe", "bar", "icecream"):
        return room.kind
    L = _layout()
    near = {plan.rooms[j - 1].kind for j in L._neighbours(plan).get(idx, {})}
    if "pizzakitchen" in near:
        return "pizza"
    if near & {"dinerkitchen", "burgerkitchen"}:
        return "diner"
    return "tables"


MIN_PACK_SIDE = 4


def _pack_sets(plan, idx: int, frame, group, occupied: set, blocked: set,
               keeps_open=None) -> int:
    """As many of a seating set as the floor holds, a tile of aisle between
    one set and the next but the aisle shared, so a dining room is rows of
    booths and not three sets with a ring of floor round each. Filled from the
    back of the room, so the way in stays open."""
    L = _layout()
    pieces = [(role, dx, dy, L._facing(role, o)) for role, dx, dy, o in group]
    shape = [(dx + cx, dy + cy) for role, dx, dy, o in pieces
             for cx, cy in L._cells_for(role, 0, 0, o)]
    solid = [(dx + cx, dy + cy) for role, dx, dy, o in pieces
             if C.FURNITURE_LAYERS.get(role, "Furniture") == "Furniture"
             for cx, cy in L._cells_for(role, 0, 0, o)]
    ring = {(x + i, y + j) for x, y in shape for i in (-1, 0, 1) for j in (-1, 0, 1)} - set(shape)
    spot = {frame.xy(a, d): (a, d) for a in range(frame.length) for d in range(frame.depth)}
    origins = sorted(spot, key=lambda c: (-spot[c][1], abs(spot[c][0] - frame.length / 2), c))
    aisle: set = set()
    n = 0
    for ox, oy in origins:
        cells = [(ox + x, oy + y) for x, y in shape]
        if any(L._room_at(plan, *c) != idx or c in occupied or c in blocked or c in aisle
               for c in cells):
            continue
        if keeps_open and not keeps_open({(ox + x, oy + y) for x, y in solid}):
            continue
        for role, dx, dy, o in pieces:
            plan.furniture.append((role, ox + dx, oy + dy, o))
        occupied.update(cells)
        aisle.update((ox + x, oy + y) for x, y in ring)
        n += 1
    return n


def _wall_sets(plan, idx: int, room, group, placed_cells: set, blocked: set) -> int:
    """Sets stood against a long wall one after another, leaving the rest of a
    narrow room as the aisle."""
    L = _layout()
    along_x = room.w >= room.h
    # Laid along x the set is turned so its length runs along the wall.
    pieces = group if not along_x else [(r, dy, dx, L._TURN[o]) for r, dx, dy, o in group]
    pieces = [(r, dx, dy, L._facing(r, o)) for r, dx, dy, o in pieces]
    cells_of = [(dx + cx, dy + cy) for r, dx, dy, o in pieces for cx, cy in L._cells_for(r, 0, 0, o)]
    span = max(x for x, _ in cells_of) + 1 if along_x else max(y for _, y in cells_of) + 1
    n = 0
    start = room.x0 if along_x else room.y0
    end = room.x1 if along_x else room.y1
    depth = max(y for _, y in cells_of) + 1 if along_x else max(x for x, _ in cells_of) + 1
    # Against one long wall, then the other if the room is wide enough to
    # keep an aisle between them.
    across = room.h if along_x else room.w
    walls = [room.y0 if along_x else room.x0]
    if across >= 2 * depth + 2:
        walls.append((room.y1 if along_x else room.x1) - depth + 1)
    for wall in walls:
        t = start
        while t + span - 1 <= end:
            ox, oy = (t, wall) if along_x else (wall, t)
            cells = [(ox + x, oy + y) for x, y in cells_of]
            if all(L._room_at(plan, *c) == idx and c not in placed_cells and c not in blocked
                   for c in cells):
                for r, dx, dy, o in pieces:
                    plan.furniture.append((r, ox + dx, oy + dy, o))
                placed_cells.update(cells)
                n += 1
                t += WALL_SET_EVERY
            else:
                t += 1
    return n


def furnish_dining(plan, idx: int, room, rng: random.Random, occupied: set,
                   keep_clear: set, door_tiles: set, street: str | None,
                   keeps_open=None) -> list[str]:
    """Fit out a dining room, café or bar. Returns what is left for the walls."""
    L = _layout()
    style = eatery_style(plan, idx, room)
    cells = _cells(plan, idx, room)
    # The doorways and the tile either side of each: a small café cannot give
    # a whole ring of floor to every door.
    blocked = set(keep_clear) | set(door_tiles)
    for x, y, d in plan.doors:
        blocked |= {(x - 1, y), (x + 1, y)} if d == "N" else {(x, y - 1), (x, y + 1)}

    # The counter across the back, away from the street door.
    front = _front_side(plan, idx, cells, street)
    frame = Frame(cells, front)
    counter = BACK_COUNTERS.get(style, BACK_COUNTERS["tables"])
    counter = [c for c in counter if c in C.FURNITURE]
    def lay_counter(frame, back) -> bool:
        depth = frame.depth - 1
        if not counter or frame.depth < 5:
            return False
        # An unbroken run: the back wall has doors to the kitchen and
        # storerooms, so the whole run goes where there is clear wall, nearest
        # the middle, and a shorter one when there is none that long.
        run = None
        shorter = []
        for n in range(len(counter), 1, -1):
            for roles in (counter[:n], counter[-n:]):
                if roles not in shorter:
                    shorter.append(roles)
        for roles in shorter:
            n = len(roles)
            for start in sorted(range(frame.length - n + 1),
                                key=lambda s0: abs(s0 + n / 2 - frame.length / 2)):
                a, used, laid = start, set(), []
                for role in roles:
                    x, y = frame.xy(a, depth)
                    orient = L._facing(role, back)
                    got = _fits(plan, idx, role, x, y, orient, blocked | occupied | used)
                    if got is None:
                        laid = None
                        break
                    laid.append((role, x, y, orient))
                    used.update(got)
                    a += len(got)
                if laid:
                    run = (start, a, laid, used)
                    break
            if run:
                break
        if not run:
            return False
        start, a, laid, used = run
        plan.furniture.extend(laid)
        occupied.update(used)
        # Room behind the counter to stand, and in front to queue.
        occupied.update(frame.xy(a2, depth - 1) for a2 in range(start - 1, a + 1))
        return True

    # Across from the street door; failing that along a side wall, as a
    # back wall with doors all down it has no stretch long enough.
    sides = [front] + [f for f in ("N", "S", "E", "W")
                       if f != front and f != OPPOSITE[front]]
    for f in sides:
        if lay_counter(frame if f == front else Frame(cells, f), OPPOSITE[f]):
            break

    # Seating: sets out in the floor where there is room for an aisle all
    # round, else against the long wall.
    if style in BOOTH_SETS:
        group = BOOTH_SETS[style]
    elif style in ("cafe", "icecream", "bar"):
        group = SMALL_TABLE_SET
    else:
        group = TABLE_SET
    group = [g for g in group if g[0] in C.FURNITURE]
    placed = 0
    if min(room.w, room.h) >= MIN_PACK_SIDE:
        placed = _pack_sets(plan, idx, frame, group, occupied, blocked, keeps_open)
    if not placed:
        placed = _wall_sets(plan, idx, room, group, occupied, blocked)
    if not placed:
        # Too small even for that: one small table and its chairs.
        L._place_group(plan, idx, room, [g for g in SMALL_TABLE_SET if g[0] in C.FURNITURE],
                       1, occupied, set(door_tiles), keeps_open)
    return ["plant", "painting", "plant"]


# ---- trades with a layout of their own --------------------------------------
#
# Bars, laundromats, gyms and churches used to get the generic wishlist round
# the walls: a bar with three shelves and a painting, a church with two chairs
# and a table. Each is laid out here the way the trade is, from pieces read off
# the game's own tiles (tools/game_pieces.py). A function returns what is left
# for the walls, or None when the room is too small, and the room is then
# furnished the old way.

def _against(plan, idx: int, cells: set, side: str) -> list[tuple[int, int]]:
    """This room's tiles with a wall on `side`, in order along that wall."""
    L = _layout()
    dx, dy = STEP[side]
    tiles = [(x, y) for x, y in cells if L._room_at(plan, x + dx, y + dy) != idx]
    return sorted(tiles, key=lambda t: (t[0], t[1]) if side in ("N", "S") else (t[1], t[0]))


def _put(plan, idx, role, x, y, orient, occupied: set, no_go: set, keeps_open=None) -> bool:
    if role not in C.FURNITURE or orient not in C.FURNITURE[role]:
        return False
    got = _fits(plan, idx, role, x, y, orient, no_go | occupied)
    if got is None or (keeps_open and not keeps_open(set(got))):
        return False
    plan.furniture.append((role, x, y, orient))
    occupied.update(got)
    return True


def _hang(plan, idx, role, x, y, wall: str) -> bool:
    """A wall piece on (x, y) against `wall`, unless something hangs or opens there."""
    L = _layout()
    if wall not in ("N", "W") and role in L.NORTH_WEST_ONLY:
        return False
    if role not in C.FURNITURE:
        return False
    orient = L._facing(role, wall)
    cells = L._cells_for(role, x, y, orient)
    if any(L._room_at(plan, cx, cy) != idx for cx, cy in cells):
        return False
    edges = {L._wall_edge(cx, cy, wall) for cx, cy in cells}
    blocked_edges = (plan.wall_pieces | set(plan.doors) | set(plan.open_edge)
                     | set(getattr(plan, "garage_door_tiles", ())))
    if edges & blocked_edges:
        return False
    plan.furniture.append((role, x, y, orient))
    plan.wall_pieces.update(edges)
    return True


def _put_group(plan, idx: int, group: list[tuple[str, int, int, str]], ox: int, oy: int,
               occupied: set, no_go: set, keeps_open=None) -> bool:
    """Atomically place a relative group of pieces at `(ox, oy)` inside room `idx`."""
    L = _layout()
    placed: list[tuple[str, int, int, str]] = []
    cells_used: set[tuple[int, int]] = set()
    rug_used: set[tuple[int, int]] = set()
    solid_used: set[tuple[int, int]] = set()
    blocked = no_go | occupied
    for role, dx, dy, wanted in group:
        if role not in C.FURNITURE:
            return False
        orient = L._facing(role, wanted)
        if orient not in C.FURNITURE[role]:
            return False
        x, y = ox + dx, oy + dy
        extra = cells_used if L._blocks(role) else (cells_used | rug_used)
        got = _fits(plan, idx, role, x, y, orient, blocked | extra)
        if got is None:
            return False
        placed.append((role, x, y, orient))
        if L._blocks(role):
            cells_used.update(got)
            solid_used.update(got)
        else:
            rug_used.update(got)
    if keeps_open and solid_used and not keeps_open(solid_used):
        return False
    plan.furniture.extend(placed)
    occupied.update(cells_used)
    return True


def _counter_with_register(plan, idx: int, tiles: list[tuple[int, int]], wall_side: str,
                           occupied: set, no_go: set, keeps_open=None,
                           role: str = "shop_counter", add_register: bool = True,
                           add_chair: bool = True) -> bool:
    """Place a short service counter run with optional register and staff chair behind it."""
    L = _layout()
    if role not in C.FURNITURE or not tiles:
        return False
    orient = L._facing(role, wall_side)
    if orient not in C.FURNITURE[role]:
        return False
    blocked = no_go | occupied
    if any(_fits(plan, idx, role, x, y, orient, blocked) is None for x, y in tiles):
        return False
    if keeps_open and not keeps_open(set(tiles)):
        return False
    for x, y in tiles:
        plan.furniture.append((role, x, y, orient))
    occupied.update(tiles)
    if add_register and "register" in C.FURNITURE:
        rx, ry = tiles[len(tiles) // 2]
        reg_o = L._facing("register", wall_side)
        if reg_o in C.FURNITURE["register"]:
            plan.furniture.append(("register", rx, ry, reg_o))
    if add_chair and "office_chair" in C.FURNITURE:
        bx, by = STEP[wall_side]
        chair_o = L._facing("office_chair", wall_side)
        for x, y in tiles:
            cx, cy = x + bx, y + by
            if _put(plan, idx, "office_chair", cx, cy, chair_o, occupied, no_go, keeps_open):
                break
    return True


def _put_desk_set(plan, idx: int, desk_role: str, x: int, y: int, wall_back: str,
                  occupied: set, no_go: set, keeps_open=None) -> bool:
    """Place a desk with its office_chair facing it on its open side."""
    L = _layout()
    if desk_role not in C.FURNITURE:
        return False
    orient = L._facing(desk_role, wall_back)
    if orient not in C.FURNITURE[desk_role]:
        return False
    got = _fits(plan, idx, desk_role, x, y, orient, no_go | occupied)
    if got is None or (keeps_open and not keeps_open(set(got))):
        return False
    sx, sy = STEP[OPPOSITE[orient]]
    chair_o = L._facing("office_chair", OPPOSITE[orient])
    chair_spot = next(((cx + sx, cy + sy) for cx, cy in got
                       if _fits(plan, idx, "office_chair", cx + sx, cy + sy, chair_o,
                                no_go | occupied | set(got)) is not None), None)
    if chair_spot is None:
        return False
    if keeps_open and not keeps_open(set(got) | {chair_spot}):
        return False
    plan.furniture.append((desk_role, x, y, orient))
    plan.furniture.append(("office_chair", chair_spot[0], chair_spot[1], chair_o))
    occupied.update(got)
    occupied.add(chair_spot)
    return True


BAR_MIN_TILES = 30


def furnish_bar(plan, idx: int, room, rng: random.Random, occupied: set, no_go: set,
                keeps_open=None) -> list[str] | None:
    """The bar along the back: bottle shelves on the wall, a step for whoever
    serves, the counter open at both ends, and stools along its front. A pool
    table in the floor if there is room for it and the players, a jukebox and
    an arcade cabinet against the walls."""
    cells = _cells(plan, idx, room)
    if len(cells) < BAR_MIN_TILES:
        return None
    front = _front_side(plan, idx, cells, None)
    frame = Frame(cells, front)
    back = OPPOSITE[front]
    if frame.depth < 6 or frame.length < 5:
        return None
    d_shelf, d_counter, d_stool = frame.depth - 1, frame.depth - 3, frame.depth - 4
    counters = 0
    for a in range(1, frame.length - 1):
        x, y = frame.xy(a, d_counter)
        counters += _put(plan, idx, "bar_counter", x, y, back, occupied, no_go, keeps_open)
    if counters < 2:
        return None
    for a in range(1, frame.length - 1):
        _put(plan, idx, "bar_shelf", *frame.xy(a, d_shelf), back, occupied, no_go, keeps_open)
        # The serving step stays floor.
        occupied.add(frame.xy(a, frame.depth - 2))
    for a in range(1, frame.length - 1, 2):
        _put(plan, idx, "bar_stool", *frame.xy(a, d_stool), front, occupied, no_go, keeps_open)
    # A pool table needs a cue's length round it: a clear ring of two.
    if frame.depth >= 11 and frame.length >= 7:
        orient = "N" if frame.along_x else "W"
        for a in range(2, frame.length - 3):
            x, y = frame.xy(a, 3)
            ring = {(x + dx, y + dy) for dx in range(-2, 4) for dy in range(-2, 4)}
            if all(c in cells and c not in occupied and c not in no_go for c in ring) \
                    and _put(plan, idx, "pool_table", x, y, orient, occupied, no_go, keeps_open):
                occupied.update(ring)
                break
    for role in ("jukebox", "arcade"):
        done = False
        for side in ("N", "W", "E", "S"):
            if done or side == front or side not in C.FURNITURE.get(role, {}):
                continue
            done = any(_put(plan, idx, role, x, y, side, occupied, no_go, keeps_open)
                       for x, y in _against(plan, idx, cells, side)[1:-1])
    return ["plant", "painting"]


def furnish_laundromat(plan, idx: int, room, rng: random.Random, occupied: set, no_go: set,
                       keeps_open=None) -> list[str] | None:
    """Washers down one long wall and dryers down the other, a folding table
    in the middle, a chair or two to wait on."""
    cells = _cells(plan, idx, room)
    if len(cells) < 20:
        return None
    long_a = max(STEP, key=lambda s: len(_against(plan, idx, cells, s)))
    placed = 0
    for side, role in ((long_a, "coin_washer"), (OPPOSITE[long_a], "coin_dryer")):
        fx, fy = STEP[OPPOSITE[side]]
        for x, y in _against(plan, idx, cells, side):
            front = (x + fx, y + fy)
            if front in occupied or front not in cells:
                continue
            if _put(plan, idx, role, x, y, side, occupied, no_go, keeps_open):
                occupied.add(front)      # its door opens onto the floor
                placed += 1
    if placed < 3:
        return None
    return ["table", "chair", "chair", "plant", "shelf"]


def furnish_gym(plan, idx: int, room, rng: random.Random, occupied: set, no_go: set,
                keeps_open=None) -> list[str] | None:
    """Treadmills in one unbroken row facing a mirrored wall, and the weights
    in evenly spaced rows behind them, every machine on the same line as the
    ones in the row in front of it."""
    cells = _cells(plan, idx, room)
    if len(cells) < 30:
        return None
    # Mirrors on a north or west wall, the treadmills facing it.
    wall = max(("N", "W"), key=lambda s: len(_against(plan, idx, cells, s)))
    line = _against(plan, idx, cells, wall)
    for x, y in line[1:-1]:
        _hang(plan, idx, "mirror", x, y, wall)
    # A treadmill is drawn facing west or north only: it stands with its
    # back to the east or south, running towards the mirrors.
    run_orient = "E" if wall == "W" else "S"
    sx, sy = STEP[OPPOSITE[wall]]
    machines = 0
    # One row with no gaps: a treadmill is a tile wide, so its neighbour stands
    # flush beside it as they do along a real gym wall. Dropping every other
    # one left a treadmill, a space, a treadmill - which is what reads as a
    # gym floor with machines stood about at random.
    for x, y in line[1:-1]:
        machines += _put(plan, idx, "treadmill", x + sx, y + sy, run_orient, occupied,
                         no_go, keeps_open)
    # The weights behind them, in rows square to that line and evenly spaced,
    # one model to a row and each machine in line with the row in front. They
    # used to go down on a 3x3 lattice with a coin tossed for the model, which
    # is what scattered them: three machines in a whole gym, at odd angles to
    # each other.
    weights = [w for w in ("weight_machine", "weight_machine_alt") if w in C.FURNITURE]
    frame = Frame(cells, wall)
    for row, d in enumerate(range(4, frame.depth - 1, 3)):
        role = weights[row % len(weights)]
        for a in range(1, frame.length - 1, 2):
            x, y = frame.xy(a, d)
            machines += _put(plan, idx, role, x, y, wall, occupied, no_go, keeps_open)
    if machines < 2:
        return None
    return ["shelf", "plant", "water_cooler"]


def furnish_church(plan, idx: int, room, rng: random.Random, occupied: set, no_go: set,
                   keeps_open=None) -> list[str] | None:
    """The altar at the far end from the door, and pews in rows facing it
    either side of an aisle down the middle."""
    cells = _cells(plan, idx, room)
    if len(cells) < 30:
        return None
    door = _front_side(plan, idx, cells, None)
    # The altar faces the door when it can; the game draws it facing south
    # or east only, so where the far wall is a south or east one it goes on
    # a north or west wall instead and the pews turn to face it.
    altars = C.FURNITURE.get("altar", {})
    back = OPPOSITE[door]
    if back not in altars:
        back = next((w for w in ("N", "W") if w in altars and w != door), back)
    front = OPPOSITE[back]
    frame = Frame(cells, front)
    if frame.length < 9 or frame.depth < 7:
        return None
    mid = frame.length // 2
    if back in altars:
        _put(plan, idx, "altar", *frame.xy(mid, frame.depth - 2), back, occupied, no_go,
             keeps_open)
    else:
        _put(plan, idx, "table", *frame.xy(mid, frame.depth - 2),
             "N" if frame.along_x else "W", occupied, no_go, keeps_open)
    # Pews have their backs to the door and face the altar: three seats each,
    # an aisle down the middle and along both walls.
    pews = 0
    for d in range(2, frame.depth - 4, 2):
        for a0 in (mid - 4, mid + 2):
            if a0 < 1 or a0 + 2 > frame.length - 2:
                continue
            x, y = min(frame.xy(a0 + k, d) for k in range(3))
            pews += _put(plan, idx, "pew", x, y, front, occupied, no_go, keeps_open)
    if pews < 2:
        return None
    return ["plant", "painting", "shelf"]


def furnish_library(plan, idx: int, room, rng: random.Random, occupied: set, no_go: set,
                    keeps_open=None) -> list[str] | None:
    """Book stack aisles, a circulation desk by the entrance, and study tables."""
    L = _layout()
    cells = _cells(plan, idx, room)
    if len(cells) < 24 or min(room.w, room.h) < 5:
        return None
    front = _front_side(plan, idx, cells, None)
    frame = Frame(cells, front)
    back = OPPOSITE[front]

    # 1. Circulation / checkout counter near the entry end.
    placed_desk = False
    if frame.length >= 6 and frame.depth >= 6:
        run = 3 if frame.length >= 9 else 2
        for start in (2, frame.length - run - 2, frame.length // 2 - run // 2):
            if start < 1 or start + run > frame.length - 1:
                continue
            tiles = [frame.xy(start + k, 2) for k in range(run)]
            if _counter_with_register(plan, idx, tiles, back, occupied, no_go, keeps_open):
                placed_desk = True
                break

    # 2. Reading tables toward the bright front/windows or inner half.
    table_role = "dining_table_oak" if "dining_table_oak" in C.FURNITURE else "dining_table"
    study_group = [(table_role, 1, 1, "W"), ("chair", 0, 1, "W"), ("chair", 3, 1, "E"),
                   ("chair", 1, 0, "N"), ("chair", 2, 2, "S")]
    if not frame.along_x:
        study_group = [(r, dy, dx, L._TURN[o]) for r, dx, dy, o in study_group]

    tables_placed = 0
    for d in range(2 if not placed_desk else 4, min(frame.depth - 3, 7), 4):
        for a in range(1, frame.length - 4, 5):
            ox, oy = min(frame.xy(a + dx, d + dy) for dx in (0, 3) for dy in (0, 2))
            if _put_group(plan, idx, study_group, ox, oy, occupied, no_go, keeps_open):
                tables_placed += 1

    # 3. Parallel bookshelf stacks in the deeper half of the floor.
    stacks = 0
    stack_start_d = 6 if tables_placed else 3
    shelf_orient = "W" if frame.along_x else "N"
    for d in range(stack_start_d, frame.depth - 1, 3):
        for a in range(2, frame.length - 2):
            if a == frame.length // 2 and frame.length >= 9:
                continue  # Keep a central cross-aisle down the stacks.
            x, y = frame.xy(a, d)
            stacks += _put(plan, idx, "bookshelf", x, y, shelf_orient, occupied, no_go, keeps_open)

    if stacks + tables_placed < 3:
        return None
    return ["bookshelf", "bookshelf", "plant", "clock"]


def furnish_theatre(plan, idx: int, room, rng: random.Random, occupied: set, no_go: set,
                    keeps_open=None) -> list[str] | None:
    """Auditorium rows facing a screen/stage wall with a central aisle and entry counter."""
    cells = _cells(plan, idx, room)
    if len(cells) < 28 or min(room.w, room.h) < 6:
        return None
    front = _front_side(plan, idx, cells, None)
    frame = Frame(cells, front)
    back = OPPOSITE[front]
    mid = frame.length // 2

    # Optional concession / ticket counter just inside the entrance when deep enough.
    if frame.depth >= 9 and frame.length >= 7:
        tiles = [frame.xy(a, 1) for a in range(1, min(4, frame.length - 3))]
        _counter_with_register(plan, idx, tiles, back, occupied, no_go, keeps_open,
                               add_chair=False)

    # Leave the stage/screen apron at depth frame.depth - 2..frame.depth - 1 clear,
    # and walk rows forward leaving a 2-tile central aisle (mid - 1, mid).
    aisle = {mid} if frame.length < 9 else {mid - 1, mid}
    seats = 0
    start_d = 3 if frame.depth >= 9 else 2
    for d in range(start_d, frame.depth - 2, 2):
        for a in range(1, frame.length - 1):
            if a in aisle:
                continue
            x, y = frame.xy(a, d)
            seats += _put(plan, idx, "chair", x, y, front, occupied, no_go, keeps_open)
    if seats < 6:
        return None
    return ["plant", "painting", "bin"]


def furnish_clinic(plan, idx: int, room, rng: random.Random, occupied: set, no_go: set,
                   keeps_open=None) -> list[str] | None:
    """Exam bays / hospital wards with off-wall beds, washup counter, and doctor desk."""
    L = _layout()
    cells = _cells(plan, idx, room)
    if len(cells) < 18 or min(room.w, room.h) < 4:
        return None
    front = _front_side(plan, idx, cells, None)
    frame = Frame(cells, front)
    back = OPPOSITE[front]

    bed_role = "bed_plain" if "bed_plain" in C.FURNITURE else "bed"
    bed_orient = "W" if frame.along_x else "N"
    if bed_orient not in C.FURNITURE.get(bed_role, {}):
        bed_orient = next(iter(C.FURNITURE[bed_role]))

    is_ward = room.kind == "medical" and room.area >= 40
    beds_placed = 0
    if is_ward:
        # Spaced hospital ward beds with a bedside table each, keeping central aisles open.
        for d in range(2, frame.depth - 1, 3):
            for a in range(1, frame.length - 2, 3):
                x, y = frame.xy(a, d)
                if _put(plan, idx, bed_role, x, y, bed_orient, occupied, no_go, keeps_open):
                    beds_placed += 1
                    _put(plan, idx, "sidetable" if frame.along_x else "table",
                         *frame.xy(a + 2 if frame.along_x else a, d),
                         bed_orient, occupied, no_go, keeps_open)
    else:
        # Exam couch in the interior of the room so clinicians can reach both sides.
        cx, cy = frame.xy(max(1, frame.length // 2 - (1 if bed_orient == "W" else 0)),
                          max(1, frame.depth // 2 - (1 if bed_orient == "N" else 0)))
        for ox, oy in ((cx, cy), (cx - 1, cy), (cx, cy - 1), (cx + 1, cy)):
            if room.x0 < ox < room.x1 and room.y0 < oy < room.y1:
                if _put(plan, idx, bed_role, ox, oy, bed_orient, occupied, no_go, keeps_open):
                    beds_placed += 1
                    break

    # Consultation desk + chair on a corner/wall opposite the exam couch.
    desk_role = "desk" if "desk" in C.FURNITURE else "desk_dark"
    desk_placed = False
    for wall in (back, "W", "N", "E", "S"):
        if desk_placed:
            break
        line = _against(plan, idx, cells, wall)[1:-1]
        for wx, wy in line:
            orient = L._facing(desk_role, wall)
            ax, ay = L._wall_anchor(desk_role, wx, wy, orient, wall)
            if _put_desk_set(plan, idx, desk_role, ax, ay, wall, occupied, no_go, keeps_open):
                desk_placed = True
                break

    # Clinical washup counter + sink along an open wall.
    for wall in ("N", "W", back):
        line = _against(plan, idx, cells, wall)[1:-1]
        for i in range(len(line) - 1):
            x0, y0 = line[i]
            x1, y1 = line[i + 1]
            if abs(x0 - x1) + abs(y0 - y1) != 1:
                continue
            if _put(plan, idx, "counter_2", x0, y0, L._facing("counter_2", wall),
                    occupied, no_go, keeps_open):
                plan.furniture.append(("sink", x0, y0, L._facing("sink", wall)))
                _put(plan, idx, "counter_2", x1, y1, L._facing("counter_2", wall),
                     occupied, no_go, keeps_open)
                break

    if not beds_placed and not desk_placed:
        return None
    return ["filing_cabinet", "chair", "chair", "corkboard", "bin"]


def furnish_bank(plan, idx: int, room, rng: random.Random, occupied: set, no_go: set,
                 keeps_open=None) -> list[str] | None:
    """Teller / post counter across the middle, customer waiting seats in front, desks behind."""
    L = _layout()
    cells = _cells(plan, idx, room)
    if len(cells) < 24 or min(room.w, room.h) < 5:
        return None
    front = _front_side(plan, idx, cells, None)
    frame = Frame(cells, front)
    back = OPPOSITE[front]

    counter_d = max(2, min(frame.depth - 3, frame.depth // 2))
    span = min(5, max(2, frame.length - 4))
    start_a = max(1, (frame.length - span) // 2)
    tiles = [frame.xy(start_a + k, counter_d) for k in range(span)]
    teller_ok = _counter_with_register(plan, idx, tiles, back, occupied, no_go, keeps_open,
                                       add_register=True, add_chair=True)
    if not teller_ok:
        return None

    # Customer waiting seating in the public front zone.
    for a in range(1, frame.length - 2, 3):
        wx, wy = frame.xy(a, 1)
        if _put(plan, idx, "sofa", wx, wy, front, occupied, no_go, keeps_open):
            break
    else:
        for a in range(1, min(frame.length - 1, 5), 2):
            _put(plan, idx, "chair", *frame.xy(a, 1), front, occupied, no_go, keeps_open)

    # Manager / clerk desk in the back office zone if depth allows.
    if frame.depth >= 7:
        for a in range(1, frame.length - 2):
            dx, dy = frame.xy(a, frame.depth - 1)
            orient = L._facing("desk_dark", back)
            ax, ay = L._wall_anchor("desk_dark", dx, dy, orient, back)
            if _put_desk_set(plan, idx, "desk_dark", ax, ay, back, occupied, no_go, keeps_open):
                break

    if room.kind == "post":
        return ["metal_rack", "crate", "filing_cabinet", "corkboard"]
    return ["filing_cabinet", "water_cooler", "plant", "corkboard"]


def furnish_police(plan, idx: int, room, rng: random.Random, occupied: set, no_go: set,
                   keeps_open=None) -> list[str] | None:
    """Police hall dispatch counter + waiting bench, or squad desk bullpen with lockers."""
    L = _layout()
    cells = _cells(plan, idx, room)
    if len(cells) < 20 or min(room.w, room.h) < 5:
        return None
    front = _front_side(plan, idx, cells, None)
    frame = Frame(cells, front)
    back = OPPOSITE[front]

    if room.kind == "policehall":
        span = min(4, max(2, frame.length - 4))
        start_a = max(1, (frame.length - span) // 2)
        d = max(2, frame.depth // 2)
        tiles = [frame.xy(start_a + k, d) for k in range(span)]
        if not _counter_with_register(plan, idx, tiles, back, occupied, no_go, keeps_open):
            return None
        for a in range(1, min(frame.length - 1, 6), 2):
            _put(plan, idx, "chair", *frame.xy(a, 1), front, occupied, no_go, keeps_open)
        return ["corkboard", "water_cooler", "filing_cabinet", "bin"]

    # policeoffice / security: squad workstations + filing/gun lockers.
    desk = "desk_dark" if "desk_dark" in C.FURNITURE else "desk"
    group = [(desk, 0, 1, "S"), ("office_chair", 0, 0, "N")]
    rows, _ = pack_stations(plan, idx, room, group, occupied, no_go, keeps_open)
    if not rows:
        for wall in (back, "N", "W"):
            for wx, wy in _against(plan, idx, cells, wall)[1:-1]:
                orient = L._facing(desk, wall)
                ax, ay = L._wall_anchor(desk, wx, wy, orient, wall)
                if _put_desk_set(plan, idx, desk, ax, ay, wall, occupied, no_go, keeps_open):
                    break
            else:
                continue
            break
    if "gun_locker" in C.FURNITURE:
        for wall in (back, "W", "N"):
            if any(_put(plan, idx, "gun_locker", x, y, L._facing("gun_locker", wall),
                        occupied, no_go, keeps_open)
                   for x, y in _against(plan, idx, cells, wall)[1:-1]):
                break
    return ["filing_cabinet", "corkboard", "water_cooler", "bin"]


def furnish_daycare(plan, idx: int, room, rng: random.Random, occupied: set, no_go: set,
                    keeps_open=None) -> list[str] | None:
    """Central play mat & activity tables, supervisor desk, bookshelves and resting cribs."""
    L = _layout()
    cells = _cells(plan, idx, room)
    if len(cells) < 20 or min(room.w, room.h) < 5:
        return None
    front = _front_side(plan, idx, cells, None)
    frame = Frame(cells, front)

    activity = [("shag_rug", 0, 0, "W"), ("round_table", 1, 0, "W"),
                ("chair", 0, 0, "W"), ("chair", 2, 0, "E")]
    mid_a, mid_d = max(1, frame.length // 2 - 1), max(1, frame.depth // 2 - 1)
    ox, oy = frame.xy(mid_a, mid_d)
    placed = _put_group(plan, idx, activity, ox, oy, occupied, no_go, keeps_open)

    # Crib(s) tucked against an E or S wall where crib sprites exist.
    cribs = 0
    if "crib" in C.FURNITURE:
        for wall in ("S", "E"):
            if wall not in C.FURNITURE["crib"] or cribs >= 2:
                continue
            for x, y in _against(plan, idx, cells, wall)[1:-1:2]:
                ax, ay = L._wall_anchor("crib", x, y, wall, wall)
                if _put(plan, idx, "crib", ax, ay, wall, occupied, no_go, keeps_open):
                    cribs += 1
                    if cribs >= 2:
                        break
    if not placed and not cribs:
        return None
    return ["bookshelf", "shelf_2", "desk", "office_chair", "plant", "bin"]


def furnish_lobby(plan, idx: int, room, rng: random.Random, occupied: set, no_go: set,
                  keeps_open=None, street: str | None = None) -> list[str] | None:
    """Front reception counter zoned separately from lounge/waiting seating."""
    L = _layout()
    cells = _cells(plan, idx, room)
    if len(cells) < 24 or min(room.w, room.h) < 5:
        return None
    front = _front_side(plan, idx, cells, street)
    frame = Frame(cells, front)
    back = OPPOSITE[front]

    # 1. Reception counter facing the street/entrance side.
    counter_len = 3 if frame.length >= 9 else 2
    rec_placed = False
    for d in (min(frame.depth - 2, max(2, frame.depth // 2)), 2):
        for a in (max(1, frame.length // 2 - counter_len // 2), 1, frame.length - counter_len - 1):
            if a < 1 or a + counter_len > frame.length - 1:
                continue
            tiles = [frame.xy(a + k, d) for k in range(counter_len)]
            if _counter_with_register(plan, idx, tiles, back, occupied, no_go, keeps_open,
                                       add_register=True, add_chair=True):
                rec_placed = True
                break
        if rec_placed:
            break

    # 2. Lounge seating cluster offset toward a corner/opposite side from reception.
    lounge = [("rug_wide", 0, 1, "W"), ("sofa", 0, 0, "N"), ("coffee_table", 0, 2, "N"),
              ("armchair", 2, 1, "E")]
    lounge_placed = False
    for d in range(1, max(2, frame.depth - 3), 2):
        for a in (1, max(1, frame.length - 4)):
            lx, ly = frame.xy(a, d)
            if _put_group(plan, idx, lounge, lx, ly, occupied, no_go, keeps_open):
                lounge_placed = True
                break
        if lounge_placed:
            break
    if not lounge_placed:
        # Compact waiting bench along a free side wall.
        for a in range(1, min(frame.length - 1, 6), 2):
            _put(plan, idx, "chair", *frame.xy(a, 1), front, occupied, no_go, keeps_open)

    if not rec_placed and not lounge_placed:
        return None
    wishlist = ["plant", "water_cooler", "vending" if frame.length >= 6 else "chair", "bin"]
    if plan.kind not in L.ART_FREE_KINDS:
        wishlist.append("painting")
    return wishlist


def furnish_diningroom(plan, idx: int, room, rng: random.Random, occupied: set, no_go: set,
                       keeps_open=None) -> list[str] | None:
    """Institutional cafeteria: tray serving counter at one end, long table rows across the hall."""
    L = _layout()
    cells = _cells(plan, idx, room)
    if len(cells) < 28 or min(room.w, room.h) < 6:
        return None
    front = _front_side(plan, idx, cells, None)
    frame = Frame(cells, front)
    back = OPPOSITE[front]

    # 1. Serving / hot-food counter run along the back end.
    placed_serve = False
    if frame.depth >= 7:
        # The hot counter is three tiles long, so the steel counters start after it.
        serve = [("hot_counter", 0), ("counter_2", 3), ("counter_2", 4), ("counter_2", 5)]
        span = 6
        for start in (max(1, frame.length // 2 - 2), 1):
            if start + span > frame.length - 1:
                continue
            put = [(r, *frame.xy(start + k, frame.depth - 1), L._facing(r, back))
                   for r, k in serve]
            parts = [_fits(plan, idx, r, x, y, o, no_go | occupied) for r, x, y, o in put]
            if all(parts):
                tiles = {c for part in parts for c in part}
                if not keeps_open or keeps_open(tiles):
                    for r, x, y, o in put:
                        plan.furniture.append((r, x, y, o))
                    occupied.update(tiles)
                    placed_serve = True
                    break

    # 2. Canteen table rows via pack_stations.
    group = [("dining_table", 1, 1, "W"), ("chair", 0, 1, "W"), ("chair", 3, 1, "E"),
             ("chair", 1, 0, "N"), ("chair", 2, 2, "S")]
    if not frame.along_x:
        group = [(r, dy, dx, L._TURN[o]) for r, dx, dy, o in group]
    rows, _ = pack_stations(plan, idx, room, group, occupied, no_go, keeps_open, gap=1, aisle=1)
    if not rows and not placed_serve:
        return None
    return ["vending", "water_cooler", "bin", "plant"]


def furnish_industrial_floor(plan, idx: int, room, rng: random.Random, occupied: set, no_go: set,
                             keeps_open=None) -> list[str] | None:
    """Warehouse / factory floor: loading lane behind bay doors, foreman desk zone, pallet racking."""
    L = _layout()
    cells = _cells(plan, idx, room)
    if len(cells) < 12 or min(room.w, room.h) < 3:
        return None
    lane = _bay_lane_cells(plan, idx, cells)
    blocked = set(no_go) | lane
    front = _front_side(plan, idx, cells, None)
    frame = Frame(cells, front)

    # 1. Foreman / shipping desk near an interior corner away from bay lane.
    desk_placed = False
    stock = room.kind in ("storage", "officestorage")       # shelving and crates only
    for wall in () if stock else ("N", "W", OPPOSITE[front]):
        if desk_placed:
            break
        for wx, wy in _against(plan, idx, cells, wall)[1:-1]:
            if (wx, wy) in blocked:
                continue
            orient = L._facing("desk_dark", wall)
            ax, ay = L._wall_anchor("desk_dark", wx, wy, orient, wall)
            if _put_desk_set(plan, idx, "desk_dark", ax, ay, wall, occupied, blocked, keeps_open):
                desk_placed = True
                break

    # 2. Shelving the way the game's warehouses have it: unbroken runs against the
    # back and end walls, then double rows back to back with a two-tile aisle
    # between them. Each unit is two tiles; the bay lane stays bare.
    along = "N" if frame.along_x else "W"          # the way a unit lies: +x, or +y
    racks = 0
    ends = ("W", "E") if frame.along_x else ("N", "S")
    for wall in (OPPOSITE[front], *ends):
        run = [t for t in _against(plan, idx, cells, wall) if t not in blocked]
        tiles = set(run)
        i = 0
        placed_in_run = 0
        while i < len(run):
            x, y = run[i]
            second = (x + 1, y) if wall in ("N", "S") else (x, y + 1)
            if second in tiles and _put(plan, idx, "metal_rack", x, y,
                                        "N" if wall in ("N", "S") else "W",
                                        occupied, blocked, keeps_open):
                racks += 1
                placed_in_run += 1
                i += 2
                if placed_in_run % 4 == 0:
                    i += 1                      # a one-tile gap to cut through every fourth
            else:
                i += 1
    cross = range(frame.length // 2 - 1, frame.length // 2 + 1) if frame.length >= 12 else ()
    d = 3
    while d + 1 <= frame.depth - 5:
        for a in range(1, frame.length - 2, 2):
            if a in cross or a + 1 in cross:
                continue
            placed_pair = 0
            for row in (d, d + 1):
                x, y = frame.xy(a, row)
                placed_pair += _put(plan, idx, "metal_rack", x, y, along, occupied, blocked,
                                    keeps_open)
            racks += placed_pair
        d += 4                                  # two rows and a two-tile aisle

    # 3. Crates stacked in the corners and gaps, as the game leaves them.
    free = [(a, dd) for dd in range(frame.depth) for a in range(frame.length)
            if frame.xy(a, dd) in cells and frame.xy(a, dd) not in occupied
            and frame.xy(a, dd) not in blocked]
    rng.shuffle(free)
    stacks = 0
    for a, dd in free:
        if stacks >= max(3, len(cells) // 18):
            break
        x, y = frame.xy(a, dd)
        if _put(plan, idx, "crate", x, y, "N", occupied, blocked, keeps_open):
            stacks += 1
            racks += 1
            if "crate_top" in C.FURNITURE and rng.random() < 0.6:
                plan.furniture.append(("crate_top", x, y, "N"))
            # a second beside it: crates come in groups
            nx, ny = frame.xy(a + 1, dd)
            if rng.random() < 0.5 and _put(plan, idx, "crate", nx, ny, "N", occupied, blocked,
                                           keeps_open):
                racks += 1

    # 4. Somewhere to sit: a folding table with a chair, and a filing cabinet by the desk.
    for a, dd in () if stock else free:
        x, y = frame.xy(a, dd)
        if (x, y) in occupied or (x, y) in blocked:
            continue
        if _put_group(plan, idx, [("table", 0, 0, "N"), ("chair", 0, 1, "S")], x, y,
                      occupied, blocked, keeps_open):
            break

    if racks + int(desk_placed) < 2:
        return None
    # The cooler stands where a person could reach it, off the bay lane.
    for a, dd in () if stock else free:
        x, y = frame.xy(a, dd)
        if _put(plan, idx, "water_cooler", x, y, "N", occupied, blocked, keeps_open):
            break
    return ["corkboard"]


def furnish_terminal(plan, idx: int, room, rng: random.Random, occupied: set, no_go: set,
                     keeps_open=None) -> list[str] | None:
    """Airport terminal concourse: check-in counter banks, gate podiums,
    back-to-back rows of gate waiting seating, baggage counter, and amenities."""
    cells = _cells(plan, idx, room)
    if len(cells) < 24 or min(room.w, room.h) < 5:
        return None
    front = _front_side(plan, idx, cells, None)
    back = OPPOSITE[front]
    frame = Frame(cells, front)

    # 1. Check-in / ticket counter bank(s) toward the back/airside wall and
    # gate boarding podium(s) near the front/airside doors.
    counters_placed = 0
    counter_d = max(2, frame.depth - 3)
    counter_len = min(6, max(3, frame.length // 4))
    bank_starts = [max(2, frame.length // 2 - counter_len // 2)]
    if frame.length >= 16:
        bank_starts = [2, max(2, frame.length - counter_len - 2)]
    for start_a in bank_starts:
        if start_a + counter_len > frame.length - 1:
            continue
        tiles = [frame.xy(start_a + k, counter_d) for k in range(counter_len)]
        if _counter_with_register(plan, idx, tiles, back, occupied, no_go, keeps_open,
                                   add_register=True, add_chair=True):
            counters_placed += 1

    # 2. Baggage drop / claim counter strip near one side of the concourse.
    if frame.length >= 14 and frame.depth >= 7:
        bag_a = frame.length - 3
        for d in range(2, min(frame.depth - 3, 6)):
            x, y = frame.xy(bag_a, d)
            if _put(plan, idx, "counter", x, y, back, occupied, no_go, keeps_open):
                if d % 2 == 0 and bag_a + 1 < frame.length - 1:
                    _put(plan, idx, "crate", *frame.xy(bag_a + 1, d), "N",
                         occupied, no_go, keeps_open)

    # 3. Back-to-back rows of gate waiting chairs across the concourse floor,
    # leaving perimeter walkways and a central concourse aisle.
    seats_placed = 0
    mid = frame.length // 2
    max_seat_d = max(3, counter_d - 1)
    row_idx = 0
    for d in range(2, max_seat_d, 2):
        # Pairs of rows every 3rd step (gap at row_idx % 3 == 2 for walking aisles).
        if row_idx % 3 == 2:
            row_idx += 1
            continue
        facing = front if row_idx % 3 == 0 else back
        for a in range(2, frame.length - 3):
            if frame.length >= 12 and mid - 1 <= a <= mid + 1:
                continue  # Central concourse walkway.
            if a % 6 == 0 and a > 2:
                continue  # Cross-aisles between gate seating blocks.
            x, y = frame.xy(a, d)
            if _put(plan, idx, "chair", x, y, facing, occupied, no_go, keeps_open):
                seats_placed += 1
        row_idx += 1

    # 4. Terminal vending, water cooler, plants, and bins along side walls.
    for a in (1, frame.length - 2):
        for d, kind in ((1, "plant"), (2, "vending"), (3, "vending_snacks"),
                        (max(2, counter_d - 1), "water_cooler"), (counter_d, "bin")):
            if 0 < a < frame.length - 1 and 0 < d < frame.depth - 1:
                _put(plan, idx, kind, *frame.xy(a, d), front, occupied, no_go, keeps_open)

    if counters_placed == 0 and seats_placed < 3:
        return None
    return ["vending", "vending_snacks", "water_cooler", "plant", "bin", "tv", "clock"]


def furnish_hangar(plan, idx: int, room, rng: random.Random, occupied: set, no_go: set,
                   keeps_open=None) -> list[str] | None:
    """Aircraft hangar: perimeter maintenance racks/crates plus organized floor
    work islands (workbenches, parts racks, cargo pallets) with rolling aisles."""
    L = _layout()
    cells = _cells(plan, idx, room)
    if len(cells) < 24 or min(room.w, room.h) < 5:
        return None
    front = _front_side(plan, idx, cells, None)
    back = OPPOSITE[front]
    frame = Frame(cells, front)
    blocked = set(no_go) | _bay_lane_cells(plan, idx, cells)

    placed = 0
    # 1. Maintenance log desk in one back corner.
    desk_placed = False
    for wall in (back, "N", "W"):
        if desk_placed:
            break
        for wx, wy in _against(plan, idx, cells, wall)[1:4]:
            if (wx, wy) in blocked:
                continue
            orient = L._facing("desk_dark", wall)
            ax, ay = L._wall_anchor("desk_dark", wx, wy, orient, wall)
            if _put_desk_set(plan, idx, "desk_dark", ax, ay, wall, occupied, blocked, keeps_open):
                desk_placed = True
                placed += 1
                break

    # 2. Aviation maintenance bays along the back and side walls.
    side_walls = [w for w in ("N", "S", "E", "W") if w != front]
    kit = ("metal_rack", "counter", "crate", "metal_rack", "crate")
    for wall in side_walls:
        run = _against(plan, idx, cells, wall)
        for i, (wx, wy) in enumerate(run[1:-1]):
            if i % 3 == 2:
                continue  # Keep breathing room between tool/storage bays.
            if (wx, wy) in blocked:
                continue
            item = kit[i % len(kit)]
            item_orient = L._facing(item, wall) if item != "crate" else "N"
            if _put(plan, idx, item, wx, wy, item_orient, occupied, blocked, keeps_open):
                placed += 1
                if item == "crate" and rng.random() < 0.5 and "crate_top" in C.FURNITURE:
                    plan.furniture.append(("crate_top", wx, wy, "N"))

    # 3. Interior floor maintenance & cargo islands with a central rolling aisle
    # for large wide maintenance hangars. Smaller T-hangar bays (<= 320 tiles or
    # narrow <= 20 tiles) keep their center clear for parked aircraft.
    if len(cells) > 320 and min(room.w, room.h) > 20 and frame.length >= 10 and frame.depth >= 8:
        rack_orient = "W" if frame.along_x else "N"
        mid = frame.length // 2
        row_idx = 0
        for d in range(3, frame.depth - 3, 4):
            mode = row_idx % 3
            for a in range(3, frame.length - 3):
                # Keep a central rolling aisle down the middle of wide hangars.
                if frame.length >= 16 and mid - 2 <= a <= mid + 2:
                    continue
                # Leave cross-walkways between floor islands.
                if (a - 3) % 5 >= 3:
                    continue
                x, y = frame.xy(a, d)
                if (x, y) in blocked:
                    continue
                if mode == 0:
                    if _put(plan, idx, "metal_rack", x, y, rack_orient, occupied, blocked, keeps_open):
                        placed += 1
                elif mode == 1:
                    if _put(plan, idx, "counter", x, y, front, occupied, blocked, keeps_open):
                        placed += 1
                else:
                    if _put(plan, idx, "crate", x, y, "N", occupied, blocked, keeps_open):
                        placed += 1
                        if rng.random() < 0.65 and "crate_top" in C.FURNITURE:
                            plan.furniture.append(("crate_top", x, y, "N"))
            row_idx += 1

    if placed < 2:
        return None
    return ["metal_rack", "crate", "counter", "bin", "clock", "water_cooler"]


# ---- who lives here -----------------------------------------------------------
#
# A home's rooms used to be the same whoever lived in them. A household is
# drawn once per home (per flat, or per house: the building's own seed, so
# every storey agrees) and changes what its rooms hold: a child's room gets a
# poster and, with a brother or sister, a bunk bed; a teenager's a desk and
# posters instead of a plant and a picture; an older couple's living room a
# second armchair and plants.

FAMILY_SHARE = {None: 0.55, "house": 0.55, "apartment": 0.35}
RETIRED_SHARE = 0.18
# An older building has more of its first owners still in it.
RETIRED_OLD_BUILDING = 0.14
OLD_BUILDING_YEARS = 40
TEEN_SHARE = 0.45
SIBLINGS_SHARE = 0.4
# A family with a baby: the first child's room that is not the teenager's
# gets a cot instead of a bed.
BABY_SHARE = 0.25
# A bunk bed and room to climb into it.
BUNK_MIN_TILES = 12
# A bedroom this small in a family home is a child's.
CHILD_ROOM_MAX_TILES = 14


def household(rng: random.Random, plan) -> dict:
    """{"kind": "family" | "retired" | "adults", "teen": bool, "siblings": bool}."""
    age = getattr(plan.profile, "age", 0) or 0
    retired = RETIRED_SHARE + (RETIRED_OLD_BUILDING if age >= OLD_BUILDING_YEARS else 0)
    roll = rng.random()
    family = FAMILY_SHARE.get(plan.kind, 0.3)
    kind = "family" if roll < family else "retired" if roll < family + retired else "adults"
    home = {"kind": kind, "teen": kind == "family" and rng.random() < TEEN_SHARE,
            "siblings": kind == "family" and rng.random() < SIBLINGS_SHARE,
            "baby": kind == "family" and rng.random() < BABY_SHARE}
    # And how they live (knoxbuild/personas.py): a pianist, a hoarder, a gamer.
    profile = plan.profile
    who = {"household": kind, "plan_kind": plan.kind,
           "wealth": getattr(profile, "wealth", 0.5), "wear": getattr(profile, "wear", 0.4),
           "setting": getattr(profile, "setting", "suburban"), "age": age}
    home["persona"] = personas.pick(rng, who)
    home["persona2"] = personas.second(rng, who, home["persona"])
    # The Russian wishlists (ru_interiors) are keyed by building kind; no draw.
    home["building"] = plan.kind or "house"
    home["interior"] = getattr(profile, "interior", None)
    return home


def _russian(out: list[str], room_kind: str, home: dict, rng: random.Random) -> list[str]:
    return ru_interiors.apply_wishlist(home.get("interior"), home.get("building", "house"),
                                       room_kind, out, rng)


def for_household(base: list[str], room, home: dict, kid_rooms: dict,
                  rng: random.Random) -> list[str]:
    """The room's wishlist for who lives there, and how they live."""
    if room.wc:
        return base      # a flat's WC holds a toilet and a basin, whoever lives there
    out = _for_family(base, room, home, kid_rooms, rng)
    if room.kind == "hall":
        return _russian(out, "hall", home, rng)   # a hall's pieces are chosen by hall_pieces
    for name in (home.get("persona"), home.get("persona2")):
        out = personas.apply(out, room.kind, name, rng)
    return _russian(out, room.kind, home, rng)


def hall_pieces(pieces: tuple, home: dict, rng: random.Random) -> tuple:
    """A hall's pieces, with what the household adds."""
    out = list(pieces)
    for name in (home.get("persona"), home.get("persona2")):
        out = personas.apply(out, "hall", name, rng)
    out = _russian(out, "hall", home, rng)
    # A piece the hall already tries is not tried twice: more pieces than the
    # hall was sized for leave a pocket of floor no one can reach.
    return tuple(dict.fromkeys(out))


def _for_family(base: list[str], room, home: dict, kid_rooms: dict,
                rng: random.Random) -> list[str]:
    posters = list(getattr(C, "POSTERS", ()))
    kind = room.kind
    if home["kind"] == "retired":
        if kind == "livingroom":
            return base + ["armchair", "plant", "plant"]
        return base
    if home["kind"] != "family":
        return base
    child = kind == "kidsbedroom" or (kind == "bedroom" and room.area <= CHILD_ROOM_MAX_TILES)
    if not child:
        return base
    nth = kid_rooms.get(room.unit, 0)
    kid_rooms[room.unit] = nth + 1
    out = list(base)
    if home["teen"] and nth == 0:
        # The eldest's room: a desk to work at, and posters on the walls.
        out = [r for r in out if r not in ("plant", "painting")]
        out += ["desk", "office_chair"] + ([rng.choice(posters), rng.choice(posters)] if posters else [])
        return out
    if home.get("baby") and not home.get("cot") and "crib" in C.FURNITURE:
        home["cot"] = True
        out = ["crib" if r in ("bed", "double_bed") else r for r in out]
    elif home["siblings"] and room.area >= BUNK_MIN_TILES and "bunk_bed" in C.FURNITURE:
        out = ["bunk_bed" if r in ("bed", "double_bed") else r for r in out]
    if posters:
        out = [rng.choice(posters) if r == "painting" else r for r in out]
    return out


# The small things a home has, measured over the houses of Muldraugh, West
# Point, Riverside and Rosewood: a waste bin in 24% of kitchens and 8% of
# bathrooms, a coffee maker in 13% of kitchens and a toaster in 10%, a small
# mirror over the basin in about one bathroom in five, cardboard boxes in 14%
# of closets, an air vent on the wall of 12-16% of bedrooms and living rooms.
# Each is a share of rooms, so not every kitchen is the same kitchen.
KITCHEN_BIN = 0.3
BATHROOM_BIN = 0.15
COFFEE_MAKER = 0.35
TOASTER = 0.25
KITCHEN_CLOCK = 0.3
BASIN_MIRROR = 0.5
LIVING_RADIO = 0.3
LIVING_CLOCK = 0.2
WALL_VENT = 0.14
HAMPER = 0.2
LAUNDRY_HAMPER = 0.5
CLOSET_BOXES = 0.4
HALL_PHONE = 0.4
DOOR_MAT = 0.7
SALE_SIGN = 0.5
# A bedroom's second chest is a mirrored vanity this often (TONES makes it
# the home's own chest where the home is not light wood).
VANITY = 0.3
# What a toaster or a coffee maker stands on (Surface 34, as they need).
WORKTOPS = ("counter",)
# A bedside chest: what bed_against_wall puts beside a bed, in any wood.
BEDSIDE = ("dresser", "nightstand", "vanity")
BEDS = ("double_bed", "bed", "bunk_bed", "crib")
# Kinds of building whose store rooms get boxes: homes, and shops' stockrooms.
BOXED_KINDS = {None, "house", "apartment", "shop", "retail", "mall"}


def extras(base: list[str], room, rng: random.Random) -> list[str]:
    """A home room's wishlist with its vanity."""
    if room.kind == "bedroom" and rng.random() < VANITY:
        return ["vanity" if r == "dresser_alt" else r for r in base]
    return base


def dress_room(plan, idx: int, room, rng: random.Random, door_edges: set,
               no_go: set, keeps_open, walk: set, stairs=()) -> None:
    """Small things on what the room already has: a coffee maker and a
    toaster on the worktop and a clock on the wall above it, a mirror over
    the basin, a radio or a telephone in place of a spare lamp, a lamp on
    every bedside chest, a mat inside the front door. What does stand on the
    floor - a bin, a hamper, boxes, a coat rack, a shop's sale sign - goes
    only on a square against a wall that keeps_open allows: on the wishlist
    a bin took the wall an essential wanted, and the clear-up threw out six
    more sinks, stoves and counters."""
    L = _layout()
    home = plan.kind in L.HOME_KINDS
    mine = L._pieces_in(plan, idx)
    topped = {(x, y) for role, x, y, _o in mine
              if L._needs_surface(role) and not L._is_wall_piece(role)}
    walls = set(door_edges) | set(plan.wall_pieces)
    # Only what hangs near enough to have a tile on this room's walls.
    reach = L._reach() + 1
    x0, y0, x1, y1 = room.x0 - reach, room.y0 - reach, room.x1 + reach, room.y1 + reach
    for role, x, y, o in plan.furniture:
        if x0 <= x <= x1 and y0 <= y <= y1 and L._is_wall_piece(role):
            walls |= {L._wall_edge(cx, cy, o) for cx, cy in L._cells_for(role, x, y, o)}
    cells = [(x, y) for y in range(room.y0, room.y1 + 1)
             for x in range(room.x0, room.x1 + 1) if plan.grid[y][x] == idx]
    entries = []
    for x, y, d in plan.doors:
        a, b = ((x, y - 1), (x, y)) if d == "N" else ((x - 1, y), (x, y))
        rooms = (L._room_at(plan, *a), L._room_at(plan, *b))
        if idx in rooms:
            entries.append((a if rooms[0] == idx else b, d, 0 in rooms))

    def free(starts):
        return [(x, y, o) for role, x, y, o in mine
                if role.startswith(starts) and (x, y) not in topped]

    def stand(item, spots) -> None:
        spots = [s for s in spots if s[2] in C.FURNITURE.get(item, {})]
        if spots:
            x, y, o = rng.choice(spots)
            plan.furniture.append((item, x, y, o))
            topped.add((x, y))

    def hang(item, spots) -> None:
        if item not in C.FURNITURE:
            return
        candidates = []
        for x, y, o in spots:
            if o not in C.FURNITURE[item]:
                continue
            if item in L.NORTH_WEST_ONLY and o in ("S", "E"):
                continue
            cells = L._cells_for(item, x, y, o)
            if any(L._room_at(plan, cx, cy) != idx or (cx, cy) in stairs for cx, cy in cells):
                continue
            edges = {L._wall_edge(cx, cy, o) for cx, cy in cells}
            if not (edges & walls):
                candidates.append((x, y, o, edges))
        if candidates:
            x, y, o, edges = rng.choice(candidates)
            plan.furniture.append((item, x, y, o))
            walls.update(edges)
            plan.wall_pieces.update(edges)

    def on_walls(sides=tuple(STEP)) -> list:
        """Every square of this room against one of its walls, with the wall."""
        return [(x, y, side) for x, y in cells for side in sides
                if L._room_at(plan, x + STEP[side][0], y + STEP[side][1]) != idx]

    def floor_spot(item, near=()) -> bool:
        """`item` on a free square against a wall, its back to the wall,
        nearest to `near` if given."""
        if item not in C.FURNITURE:
            return False
        here = L._pieces_in(plan, idx)
        taken = {c for role, x, y, o in here
                 if L._blocks(role)
                 for c in L._cells_for(role, x, y, o)}
        # Nor in front of anything opened from the front: a cooler's door, a
        # fridge, a wardrobe - or of a toilet, sat on from there.
        taken |= {(cx + STEP[OPPOSITE[o]][0], cy + STEP[OPPOSITE[o]][1])
                  for role, x, y, o in here
                  if L._needs_front(role) or role == "toilet" or role.startswith("shop_shelf")
                  for cx, cy in L._cells_for(role, x, y, o)}
        spots = [(x, y, side) for x, y, side in on_walls()
                 if side in C.FURNITURE[item] and (x, y) not in taken
                 and (x, y) not in no_go and not L._narrow(plan.grid, x, y)
                 and not (item in L.NORTH_WEST_ONLY and side in ("S", "E"))]
        rng.shuffle(spots)
        if near:
            spots.sort(key=lambda s: min(abs(s[0] - a) + abs(s[1] - b) for a, b in near))
        for x, y, side in spots:
            if keeps_open is None or keeps_open([(x, y)]):
                plan.furniture.append((item, x, y, side))
                return True
        return False

    def swap_lamp(item, keep: int = 1) -> None:
        """`item` in place of one of this room's lamps, leaving it `keep`."""
        lamps = [n for n, f in enumerate(plan.furniture)
                 if f[0] == "lamp" and L._room_at(plan, f[1], f[2]) == idx]
        if len(lamps) > keep and item in C.FURNITURE:
            n = rng.choice(lamps)
            _role, x, y, o = plan.furniture[n]
            plan.furniture[n] = (item, x, y, L._facing(item, o))

    if not home:
        entry_pts = [t for t, _d, _out in entries]
        bay_lane = _bay_lane_cells(plan, idx, set(cells))
        if bay_lane:
            no_go = set(no_go) | bay_lane
        nw_walls = on_walls(("N", "W"))
        interior_nw = [(x, y, side) for x, y, side in nw_walls
                       if L._room_at(plan, x + STEP[side][0], y + STEP[side][1]) > 0]
        nw_hang = interior_nw
        counters = ("counter", "shop_counter", "diner_counter")
        has_role = {f[0] for f in mine}

        if room.kind in STORES and rng.random() < SALE_SIGN:
            floor_spot("sale_sign", near=entry_pts)
        if room.kind in STORES and "register" not in has_role:
            stand("register", free(("shop_counter",)))
        if room.kind in DINING_ROOMS | COMMERCIAL_KITCHENS | {"breakroom", "bakery"}:
            if rng.random() < 0.65:
                stand("coffee_maker", free(counters))
            if room.kind in {"bakery", "cafe", "cafekitchen", "bakerykitchen", "breakroom"} \
                    and rng.random() < 0.45:
                stand("toaster", free(counters))
        if room.kind in {"lobby", "bank", "post", "policehall", "policeoffice", "office"}:
            if "phone" not in has_role and rng.random() < 0.65:
                stand("phone", free(("shop_counter",)))
        if room.kind in {"clinic", "medical", "medicaloffice", "dentist"}:
            if not any(f[0].startswith("mirror") for f in mine):
                hang("mirror_small", [(x, y, o) for role, x, y, o in mine if L._is_sink(role)])

        # Clock, corkboard and wall vents on bare N/W interior walls when available
        # so facade window bays keep their columns across floors.
        if "clock" not in has_role and room.kind not in {"bathroom", "closet", "elevator"}:
            chance = 0.7 if room.kind in {
                "classroom", "secondaryclassroom", "schoollab", "library", "diningroom",
                "office", "bank", "post", "policeoffice", "clinic", "medical",
            } else 0.35
            if rng.random() < chance:
                hang("clock", nw_hang)
        if "corkboard" not in has_role and room.kind in {
            "office", "bank", "post", "policeoffice", "policehall", "breakroom",
            "library", "workshop", "warehouse",
        } and rng.random() < 0.5:
            hang("corkboard", nw_hang)
        if "wall_vent" not in has_role and rng.random() < 0.25:
            hang("wall_vent", nw_hang)

        # Waste bins and storage boxes kept off walkways and vehicle bays.
        if "bin" not in has_role and room.kind not in {
            "garage", "mechanic", "firegarage", "elevator", "concourse",
        } and rng.random() < 0.6:
            floor_spot("bin", near=entry_pts)
        if (room.kind.endswith("storage") or room.kind in {"warehouse", "factory", "workshop"}) \
                and (plan.kind in BOXED_KINDS or plan.kind in {"industrial", "shop", "commercial", "medical"}):
            for _ in range(rng.randint(1, 3)):
                floor_spot(rng.choice(("box", "box_battered")))

        if room.kind in {"lobby", "cafe", "restaurantdining", "bakery", "bookstore"} | set(STORES):
            for (ix, iy), d, outside in entries:
                if outside and rng.random() < DOOR_MAT:
                    _door_mat(plan, idx, ix, iy, d)
        return

    if room.kind in ("kitchen", "openplan"):
        if rng.random() < KITCHEN_BIN:
            floor_spot("bin")
        worktop = [(x, y, o) for role, x, y, o in mine if role.startswith(WORKTOPS)]
        if rng.random() < COFFEE_MAKER:
            stand("coffee_maker", free(WORKTOPS))
        if rng.random() < TOASTER:
            stand("toaster", free(WORKTOPS))
        if rng.random() < KITCHEN_CLOCK:
            hang("clock", worktop)
    elif room.kind == "bathroom":
        if rng.random() < BATHROOM_BIN:
            floor_spot("bin")
        if rng.random() < HAMPER:
            floor_spot("hamper")
        if rng.random() < BASIN_MIRROR and not any(f[0].startswith("mirror") for f in mine):
            hang("mirror_small", [(x, y, o) for role, x, y, o in mine if L._is_sink(role)])
    elif room.kind == "laundry":
        if rng.random() < LAUNDRY_HAMPER:
            floor_spot("hamper")
    elif room.kind == "livingroom":
        # Every chest in a living room is there to hold a lamp or the
        # television, so the radio takes the place of a second lamp.
        if rng.random() < LIVING_RADIO:
            swap_lamp("radio")
        if rng.random() < LIVING_CLOCK:
            hang("clock", on_walls(("N", "W")))
        if rng.random() < WALL_VENT:
            hang("wall_vent", on_walls(("N", "W")))
    elif room.kind in ("bedroom", "kidsbedroom"):
        _bedside_lamps(plan, idx, mine, topped, walk)
        if rng.random() < WALL_VENT:
            hang("wall_vent", on_walls(("N", "W")))
    elif room.kind in ("closet", "storage"):
        if rng.random() < CLOSET_BOXES:
            for _ in range(rng.randint(1, 2)):
                floor_spot(rng.choice(("box", "box_battered")))
    elif room.kind == "hall" and rng.random() < HALL_PHONE:
        # The telephone table in the hall: the phone takes the chest a hall
        # lamp stood on.
        swap_lamp("phone", keep=0)

    # Inside every outside door: a mat, and a coat rack beside it where the
    # door opens into a hall or a living room.
    for (ix, iy), d, outside in entries:
        if not outside:
            continue
        if rng.random() < DOOR_MAT:
            _door_mat(plan, idx, ix, iy, d)


def _door_mat(plan, idx: int, x: int, y: int, d: str) -> None:
    """A two-tile mat on the floor inside a door in wall `d`, along the wall,
    where both its tiles are this room's and no other rug is down."""
    L = _layout()
    if "door_mat" not in C.FURNITURE:
        return
    rugs = {c for role, fx, fy, o in plan.furniture
            if C.FURNITURE_LAYERS.get(role) == "FloorFurniture"
            for c in L._cells_for(role, fx, fy, o)}
    for ax, ay in ((x, y), (x - 1, y) if d == "N" else (x, y - 1)):
        got = L._cells_for("door_mat", ax, ay, d)
        if all(L._room_at(plan, *c) == idx and c not in rugs for c in got):
            plan.furniture.append(("door_mat", ax, ay, d))
            return


def _bedside_lamps(plan, idx: int, mine: list, topped: set, walk: set) -> None:
    """A lamp on every bedside chest. A lamp of this room standing on a chest
    of its own away from the beds moves to the bedside instead, and the chest
    it stood on (put there only to hold it) goes, so the room is no fuller."""
    L = _layout()
    beds = [f for f in mine if f[0].startswith(BEDS)]
    if not beds:
        return
    by_bed = set()
    for f in beds:
        under = set(L._tiles_under(*f))
        by_bed |= {(x + dx, y + dy) for x, y in under for dx, dy in STEP.values()} - under
    bare = [(x, y, o) for role, x, y, o in mine
            if role.startswith(BEDSIDE) and (x, y) in by_bed and (x, y) not in topped]
    for x, y, o in bare:
        away = [n for n, f in enumerate(plan.furniture)
                if f[0] == "lamp" and L._room_at(plan, f[1], f[2]) == idx
                and (f[1], f[2]) not in by_bed]
        if not away:
            return
        _l, lx, ly, _lo = plan.furniture[away[0]]
        held = [m for m, f in enumerate(plan.furniture)
                if (f[1], f[2]) == (lx, ly) and f[0].startswith(L.NIGHTSTANDS)]
        drop = {away[0]} | set(held[:1])
        if held:
            from .furnish_rules import keeps_floor_open
            cells = {(x, y) for y, row in enumerate(plan.grid)
                     for x, value in enumerate(row) if value == idx}
            blocked = {cell for n, (role, x, y, orient) in enumerate(plan.furniture)
                       if n not in drop and L._blocks(role)
                       for cell in L._cells_for(role, x, y, orient)}
            if not keeps_floor_open(cells, blocked & cells, walk, set(), L.POCKET_TILES):
                drop.remove(held[0])
        plan.furniture[:] = [f for m, f in enumerate(plan.furniture) if m not in drop]
        plan.furniture.append(("lamp", x, y, L._facing("lamp", o)))
        topped.add((x, y))
