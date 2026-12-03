"""Grocery stores and supercenters, from the game's own Gigamarts (seven in Knox County:
their rooms, furniture and sprites read from the map files).

`is_store` says which buildings are one. A template rather than a solver's plan: a grocery
store is a closed pattern. In the store's own frame (its front the parking lot, `a` along
the front, `d` in from it):

    d   0..   the entrance: carts and baskets by the doors, the customer service desk,
              the restrooms at the far end
        +2    the checkouts across the store (counter and register, two squares of belt)
        +6    the sales floor in blocks (BLOCKS): produce, the grocery aisles, drinks,
              frozen, household; a bigger one's pharmacy, cafe and clothes; a
              supercenter's toys, electronics, hardware, sporting goods and garden
        back  the counters (butcher, bakery, deli), open along their displays
        back  the stock room, the cold store, the janitor and the staff's rooms

One storey. The sales floor's rooms have no walls between them; each is its own game
room, so each takes its own loot (the game caps loot per room). Every piece of shelving
can be walked up to: what cannot is taken out (`_free_the_way`).
"""
from __future__ import annotations

import collections
import os
import random

from . import catalog as C
from . import gun_counter
from . import layout as L

# ---- which buildings ----------------------------------------------------------

MIN_TILES = 900              # a store at least this big is laid out here...
MIN_SIDE = 28                # ...and this deep and wide
BARE = 0.08                  # one whose shelves and cases come to less of its floor is Build's own
MAX_TILES = 30000            # (the biggest supercenters are 23,000 m2)
MAX_LEVELS = 2               # mapped taller, it is a store under something else
ROW_RATIO = 2.2              # a building this much longer than deep, its store only a point in it, is a row
# Shops OSM has as a department store or a wholesaler that sell groceries: by
# brand:wikidata, or by brand or name where a mapper gave no wikidata. Every other
# department store or wholesaler is what it was.
BIG_BOX_SHOPS = {"department_store", "wholesale", "general", "variety_store"}
BIG_BOX_IDS = {"Q483551": "Walmart", "Q1046951": "Target", "Q1917753": "Meijer", "Q5495932": "Fred Meyer",
               "Q715583": "Costco", "Q1972120": "Sam's Club", "Q4835754": "BJ's", "Q704606": "Makro",
               "Q13610282": "Metro", "Q297410": "Asda"}
BIG_BOX_NAMES = {"walmart", "walmart supercenter", "target", "super target", "supertarget", "meijer", "fred meyer",
                 "costco", "costco wholesale", "sam's club", "sam\u2019s club", "bj's wholesale club",
                 "bj\u2019s wholesale club"}
# What may stand as a point in a store's building without the building being a row of shops.
IN_STORE = {"grocery", "pharmacy", "bank", "cafe", "post", "liquorstore", "bakery", "butcher", "camerastore",
            "gardenstore"}
PLAIN = {"", "yes", "retail", "commercial", "supermarket", "shop", "store"}       # building=
HOMES = {"apartments", "residential", "house", "hotel", "dormitory"}


def _grocer(tags: dict) -> bool:
    shop = (tags.get("shop") or "").strip().lower()
    if shop in ("supermarket", "grocery"):
        return True
    return shop in BIG_BOX_SHOPS and (
        tags.get("brand:wikidata") in BIG_BOX_IDS
        or any((tags.get(k) or "").strip().lower() in BIG_BOX_NAMES for k in ("brand", "name")))


def is_store(tags: dict, points: list, w: int, h: int, tiles: int) -> bool:
    """Whether a building is a grocery store big enough to be laid out here. `points`: the
    tags of what is mapped as a point inside it."""
    from .uses import use_of
    if not (MIN_TILES <= tiles <= MAX_TILES and min(w, h) >= MIN_SIDE):
        return False
    building = (tags.get("building") or "").strip().lower()
    try:
        levels = float(str(tags.get("building:levels") or 1).split(";")[0])
    except ValueError:
        levels = 1
    if building in HOMES or levels > MAX_LEVELS or tags.get("tourism") or tags.get("building:flats"):
        return False
    if _grocer(tags):
        return True
    # only a point in it: the building's one shop, less what stands inside a grocery store
    if any(tags.get(k) for k in ("shop", "amenity", "office")) or building not in PLAIN \
            or max(w, h) > ROW_RATIO * min(w, h):
        return False
    stores = {(p.get("name") or "").strip().lower() for p in points if _grocer(p)}
    others = {use[0] for use in map(use_of, (p for p in points if not _grocer(p))) if use}
    return len(stores) == 1 and others <= IN_STORE


# The parking lot's side is the front: how far out it is looked for, and the least share of
# the ground out there that is it (less is a service yard, or the lot of the shop next door).
LOT_LOOK, LOT_SHARE = 60, 0.4


class Fronts:
    """Which side of a store is its front: the one its mapped doors are on, else the one with
    the parking lot, else the street's."""

    def __init__(self, out_dir: str, map_name: str):
        from generator import pz_colors as PC

        from .bitmaps import read_rgb, same_colour
        self.lot = None
        path = next((p for p in (os.path.join(out_dir, f"{map_name}{s}.bmp") for s in ("_ground_base", ""))
                     if os.path.exists(p)), None)
        if path:
            self.lot = same_colour(read_rgb(path), PC.DARK_ASPHALT)

    def side(self, x0: int, y0: int, w: int, h: int, entrances: list, street: str | None) -> str:
        """`entrances`: (x, y, tags), in the building's own squares."""
        doors: collections.Counter = collections.Counter()
        for x, y, tags in entrances:
            if tags.get("entrance") in ("main", "yes", "shop"):
                near = {"N": abs(y), "S": abs(h - y), "W": abs(x), "E": abs(w - x)}
                doors[min(near, key=lambda s: near[s])] += 2 if tags["entrance"] == "main" else 1
        if doors:
            return max(doors, key=lambda s: (doors[s], s))
        if self.lot is not None:
            out = LOT_LOOK
            lot = {"N": self.lot[max(0, y0 - out):y0, x0:x0 + w], "S": self.lot[y0 + h:y0 + h + out, x0:x0 + w],
                   "W": self.lot[y0:y0 + h, max(0, x0 - out):x0], "E": self.lot[y0:y0 + h, x0 + w:x0 + w + out]}
            share = {s: float(v.mean()) if v.size else 0.0 for s, v in lot.items()}
            best = max(share, key=lambda s: (share[s], s == street, s))
            if share[best] >= LOT_SHARE:
                return best
        return street or "S"


# ---- tables -------------------------------------------------------------------

# By floor area (m2): what a store of that size has. A Gigamart is 600-1,100 m2.
# (floor area, tier, its counters along the back, in order from the entrance's end)
TIERS = [(0, "grocery", ["bakery", "butcher"]),
         (2500, "large", ["bakery", "butcher", "deli"]),
         (9000, "supercenter", ["bakery", "butcher", "deli"])]
# The sales floor as department blocks: (block, its game room, from, to - shares of the floor's length from the
# entrance's end, by floor area (an L-shaped store's narrow arm is a small share) - and
# which half of the floor's depth: front, back or all).
BLOCKS = {
    "grocery": [("produce", "grocery", 0, .22, "front"), ("household", "kitchenwares", 0, .22, "back"),
                ("aisles", "gigamart", .22, .66, "all"), ("drinks", "liquorstore", .66, .84, "all"),
                ("frozen", "gigamart", .84, 1, "all")],
    "large": [("produce", "grocery", 0, .14, "front"), ("pharmacy", "pharmacy", 0, .14, "back"),
              ("aisles", "gigamart", .14, .49, "all"), ("drinks", "liquorstore", .49, .62, "all"),
              ("frozen", "gigamart", .62, .76, "all"),
              ("household", "kitchenwares", .76, .89, "front"),
              ("cafe", "cafe", .89, 1, "front"), ("clothing", "clothingstore", .76, 1, "back")],
    "supercenter": [("produce", "grocery", 0, .12, "front"), ("frozen", "gigamart", 0, .12, "back"),
                    ("aisles", "gigamart", .12, .40, "all"), ("drinks", "liquorstore", .40, .47, "all"),
                    ("pharmacy", "pharmacy", .47, .58, "front"), ("household", "kitchenwares", .47, .58, "back"),
                    ("toys", "toystore", .58, .70, "front"), ("clothing", "clothingstore", .58, .76, "back"),
                    ("electronics", "electronicsstore", .70, .82, "front"), ("sports", "sportstore", .76, .87, "back"),
                    ("hardware", "toolstore", .82, .92, "front"), ("garden", "gardenstore", .87, 1, "back"),
                    ("cafe", "cafe", .92, 1, "front")],
}
# Each block's fittings: the runs standing in it (in turn, run by run), and what lines its walls.
# (The white magazine stand is only where its room has lists for one; the game's own chest
# freezer for a shop is the popsicle one: no other is filled in a shop.)
AISLES = {"aisles": ["shop_shelf", "shop_shelf", "shop_shelf", "shop_shelf", "gs_freezer"],
          "drinks": ["shop_shelf", "shop_fridge_white", "shop_fridge_white", "shop_fridge_white"],
          "household": ["shop_shelf"], "pharmacy": ["shop_shelf", "shop_shelf", "shop_shelf_white"],
          "frozen": ["gs_freezer", "shop_fridge_white"], "toys": ["shop_shelf"], "electronics": ["shop_shelf", "shop_case"],
          "sports": ["shop_shelf"], "hardware": ["shop_shelf"], "garden": ["shop_shelf", "crate"]}
WALLS = {"aisles": ["shop_fridge_open", "shop_shelf"],
         "drinks": ["shop_fridge_double", "shop_fridge_white", "shop_shelf", "shop_fridge_double"],
         "frozen": ["shop_fridge_double", "shop_fridge_white"], "household": ["shop_shelf"],
         "pharmacy": ["shop_shelf"], "produce": ["shop_fridge_open"], "clothing": ["shop_shelf"],
         "toys": ["shop_shelf"], "electronics": ["shop_shelf"], "sports": ["shop_shelf"],
         "hardware": ["shop_shelf"], "garden": ["shop_shelf"]}
# How many containers the game stocks in one room, by the room and the container's type, where it
# is few: each of a room's lists (Distributions.lua) is used at most its `max` times there, and
# what is left over stays empty. A room here is no bigger (SECTION) than what it stocks.
STOCKED = {"liquorstore": {"shelves": 45, "fridge": 99}, "kitchenwares": {"shelves": 111},
           "pharmacy": {"shelves": 112, "shelvesmag": 109}, "toystore": {"shelves": 105},
           "electronicsstore": {"shelves": 216, "displaycase": 99}, "sportstore": {"shelves": 115},
           "gardenstore": {"any": 208}, "clothingstore": {"shelves": 198},
           "departmentstorage": {"metal_shelves": 20}}
SECTION = {"liquorstore": 420, "kitchenwares": 260, "pharmacy": 300, "toystore": 240, "electronicsstore": 600,
           "sportstore": 270, "gardenstore": 500, "departmentstorage": 150}
CONTAINERS = {"shop_shelf": "shelves", "shop_shelf_white": "shelvesmag", "shop_fridge": "fridge",
              "shop_fridge_white": "fridge", "shop_fridge_double": "fridge", "shop_fridge_open": "fridge",
              "shop_case": "displaycase", "metal_rack": "metal_shelves", "crate": "cardboardbox",
              "shelf": "shelves", "shelf_1": "shelves", "shelf_2": "shelves", "bookshelf": "shelves"}
BAND = 18            # squares deep: a section deeper than one and a half of these has a cross aisle
ENDS = ["gs_sale_sign", "shop_bin", "gs_price_sign", "crate"]   # at the end of each run: the promotions
# Each counter: its game room, its width, its display, and its kit along its back wall
# (the game's Gigamart bakery: deck ovens, steel worktops and tables, a sink, a steel fridge).
COUNTERS = {
    "bakery": ("bakery", 9, "gs_bakery_case",
               ["oven_commercial", "oven_commercial", "counter_2", "counter_2", "kitchen_sink_dark",
                "gs_steel_fridge", "counter_2"]),
    "butcher": ("butcher", 9, "shop_display",
                ["counter_2", "counter_2", "kitchen_sink_dark", "gs_steel_fridge", "counter_2", "gs_steel_fridge"]),
    "deli": ("gigamartkitchen", 8, "shop_display",
             ["counter_2", "oven_commercial", "counter_2", "kitchen_sink_dark", "gs_steel_fridge"]),
}
ENTRANCE = 2         # squares deep: the doors, carts, baskets, the service desk
CHECKOUT = 6         # ...then the checkouts (CHECKOUTS: up to 5 squares deep) and a row to queue in
COUNTER_DEPTH = 5    # the counter rooms: the display, the staff's aisle, the kit
BOH = (8, 16)        # the back of house, squares deep (a fifth of the store's depth)
CAFE_DEPTH = 18      # squares: a deep store's cafe is no deeper, kitchen and all
CAFE_KITCHEN = 3     # squares deep: the cafe's kitchen, the block's whole width along its back
# ...then its servery: the back counter against the kitchen wall, the staff's aisle, the front
# counter facing the tables (a flap at its wall end), and a row to queue in
CAFE_BACK = ["counter_2", "gs_coffee", "counter_2", "kitchen_sink_dark", "gs_steel_fridge", "counter_2"]
CAFE_FRONT = ["counter_2", "gs_bakery_case", "counter_2", "counter_2"]
DOOR_TO = {"cafekitchen": "cafe"}     # a room's door into the one it serves
# What may be taken out when it stands in the way.
DROPPABLE = {"crate", "shelf", "shelf_1", "shelf_2", "metal_rack", "bookshelf", "shop_shelf", "shop_shelf_white",
             "gs_freezer", "shop_fridge", "shop_fridge_white", "shop_fridge_double", "shop_fridge_open", "gs_bin",
             "shop_bin", "gs_sale_sign", "gs_price_sign", "counter", "counter_6", "gs_produce_stand", "clothes_rack",
             "clothes_rack_small", "mannequin", "shop_case",
             "crate_top", "box", "box_battered", "sink_public"}
CAFE_WAY = 2         # squares kept clear along the cafe's open sides
TOILETS = 6          # squares of the entrance band at its far end
SECOND_DOOR = 90     # squares of front from which a store has two ways in
ROOM_MAX = 1100      # m2: a sales room bigger than this is cut in two (a Gigamart's floor is up to 1,130)
STAFF_ROOMS = ["breakroom", "officestorage", "bathroom"]     # (an office's desk may hold a revolver)
STAFF_WIDE = 6
CART_BAYS = 4     # rails of the cart bay inside the doors
POSTER_EVERY = 7     # squares of wall between posters
OPEN = {"gigamart", "grocery", "liquorstore", "kitchenwares", "pharmacy", "clothingstore", "cafe",
        "toystore", "electronicsstore", "sportstore", "toolstore", "gardenstore"}
COUNTER_ROOMS = {"bakery", "butcher", "gigamartkitchen"}   # walled, open only along their counter

# Rooms the game has that Build did not (the Gigamart's own: its loot tables)
NEW_ROOMS = {
    "gigamart": ("FLOOR_TILE_PALE", "Gigamart", ["shop_shelf"], 28, 150, 176),
    "gigamartkitchen": ("FLOOR_TILE_PALE", "Gigamart Kitchen", ["counter", "kitchen_sink", "shop_fridge_double"], 200, 160, 120),
    "kitchenwares": ("FLOOR_TILE_PALE", "Kitchenware Store", ["shop_shelf"], 150, 120, 200),
}
# Gigamart pieces Build's catalog lacked (sprites, how they run, from the game's maps)
NEW_PIECES = {
    "gs_belt": {"N": {"0,0": "industry_02_41"}, "W": {"0,0": "industry_02_40"}},          # checkout belt (41 runs along x)
    "gs_cart_rail": {"W": {"0,0": "fixtures_railings_01_48"}, "N": {"0,0": "fixtures_railings_01_49"}},
    "gs_baskets": {"N": {"0,0": "location_shop_greenes_01_37"}, "W": {"0,0": "location_shop_greenes_01_38"}},
    "gs_produce_stand": {"N": {"0,0": "location_shop_generic_01_94", "1,0": "location_shop_generic_01_93"},
                         "W": {"0,0": "location_shop_generic_01_95", "0,1": "location_shop_generic_01_92"}},
    "gs_bakery_case": {"N": {"0,0": "location_shop_generic_01_34", "1,0": "location_shop_generic_01_35"}},
    # (it faces east or south only)
    "gs_freezer": {"W": {"0,0": "appliances_refrigeration_01_21", "0,1": "appliances_refrigeration_01_20"},
                   "N": {"0,0": "appliances_refrigeration_01_38", "1,0": "appliances_refrigeration_01_39"}},
    "gs_sale_sign": {"N": {"0,0": "location_shop_generic_01_70"}},
    "gs_price_sign": {"N": {"0,0": "location_shop_greenes_01_45"}, "W": {"0,0": "location_shop_greenes_01_46"}},
    "gs_scale": {"N": {"0,0": "location_shop_greenes_01_6"}},                               # the produce scale
    # (the game's sprites in the order N, W, S, E)
    "gs_steel_fridge": {"N": {"0,0": "appliances_refrigeration_01_8"}, "W": {"0,0": "appliances_refrigeration_01_9"},
                        "S": {"0,0": "appliances_refrigeration_01_10"}, "E": {"0,0": "appliances_refrigeration_01_11"}},
    "gs_poster": {"N": {"0,0": "location_shop_accessories_01_27"}, "W": {"0,0": "location_shop_accessories_01_26"}},
    "gs_atm": {"N": {"0,0": "location_business_bank_01_64"}, "W": {"0,0": "location_business_bank_01_65"}},
    "gs_bin": {"N": {"0,0": "trashcontainers_01_20"}, "W": {"0,0": "trashcontainers_01_20"}},
    "gs_litter_bin": {"N": {"0,0": "trashcontainers_01_21"}, "W": {"0,0": "trashcontainers_01_21"}},
    "gs_coffee": {"N": {"0,0": "appliances_cooking_01_56"}, "W": {"0,0": "appliances_cooking_01_57"},
                  "E": {"0,0": "appliances_cooking_01_58"}, "S": {"0,0": "appliances_cooking_01_59"}},
}
# The game's own checkout unit, square by square, by the store's front (the side its
# doors are on): (along the front, in from the front, [sprites]), repeated every 4
# squares along the front. North: the Gigamart at cell 46,26 (a counter and register at
# lane's end by the doors, two squares of belt, the cashier's stool, a rail down the
# lane); south: the same turned round; east: the north Rosewood Giga Mart (cell 31,43:
# grey lane barriers, a steel desk and register, three squares of belt). A west front takes
# the east unit's pieces mirrored.
CHECKOUTS = {
    "N": [(0, 0, ["fixtures_railings_01_114", "location_shop_generic_01_20"]),
          (1, 0, ["fixtures_railings_01_113", "location_shop_generic_01_21", "location_shop_accessories_01_1"]),
          (2, 0, ["fixtures_railings_01_112"]), (0, 1, ["industry_02_41"]),
          (1, 1, ["furniture_seating_indoor_01_51"]), (2, 1, ["fixtures_railings_01_112"]),
          (0, 2, ["industry_02_41"]), (2, 2, ["fixtures_railings_01_112"]), (2, 3, ["fixtures_railings_01_115"])],
    "S": [(0, 0, ["location_shop_generic_01_17"]),
          (1, 0, ["location_shop_generic_01_17", "location_shop_accessories_01_2"]),
          (2, 0, ["fixtures_railings_01_112"]), (0, 1, ["industry_02_41"]),
          (1, 1, ["furniture_seating_indoor_01_51"]), (2, 1, ["fixtures_railings_01_112"]),
          (0, 2, ["industry_02_41"]), (2, 2, ["fixtures_railings_01_112"])],
    "E": [(0, 0, ["construction_01_45", "fixtures_counters_01_39", "location_shop_accessories_01_3"]),
          (0, 1, ["construction_01_44", "furniture_seating_indoor_01_48"]), (0, 3, ["construction_01_45"]),
          (0, 4, ["construction_01_44", "construction_01_34", "fixtures_counters_01_35"]),
          (1, 0, ["industry_02_40"]), (1, 1, ["industry_02_45"]), (1, 2, ["industry_02_45"]),
          (1, 3, ["fixtures_counters_01_33"]), (1, 4, ["construction_01_33", "fixtures_counters_01_34"])],
    "W": [(0, 0, ["construction_01_45", "fixtures_counters_01_35", "location_shop_accessories_01_0"]),
          (0, 1, ["construction_01_44", "furniture_seating_indoor_01_48"]), (0, 3, ["construction_01_45"]),
          (0, 4, ["construction_01_44", "construction_01_34", "fixtures_counters_01_39"]),
          (1, 0, ["industry_02_40"]), (1, 1, ["industry_02_45"]), (1, 2, ["industry_02_45"]),
          (1, 3, ["fixtures_counters_01_33"]), (1, 4, ["construction_01_33", "fixtures_counters_01_34"])],
}
CHECKOUT_EVERY = 4
# A small outcrop of the footprint in front of the store's main line is a concession of the
# kind a store lets by its doors: the game's room whose loot suits it.
CONCESSIONS = ("toolstore", "laundry", "camerastore", "gardenstore", "conveniencestore", "pharmacy")
CONCESSION_M2 = (6, 150)
ATMS = 3             # standing ATMs on a wall between the checkouts and the doors
PANEL = C._wall_style("walls_interior_house_03", 32)         # plain cream, as the shelves' boards
END_PANELS = {"shop_shelf", "shop_fridge_open", "shop_freezer"}   # a run of these takes a panel on its end (_pier)
# hung on a wall, not standing on the floor
WALL_PIECES = {"gs_poster": "WallFurniture"}

# The game's own sign for one, strip by strip: along a south wall, along an east wall (both read
# from the street; a sign on a north or west wall would be drawn on its inner side).
SIGN = {"N": [f"signs_miscbrands_01_{n:03d}" for n in (8, 9, 10, 11, 12, 13, 14, 15, 7)],
        "W": [f"signs_miscbrands_01_{n:03d}" for n in (71, 63, 62, 61, 60, 59, 58, 57, 56)]}

OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E"}
STEP = {"N": (0, -1), "S": (0, 1), "W": (-1, 0), "E": (1, 0)}


def sign_over(storey) -> dict:
    """{(x, y): tile}: the game's own sign a storey up over the longest stretch of a store's
    front the street sees (a south or an east wall), or {}."""
    g = storey.grid
    h, w = len(g), len(g[0])
    best: list = []
    for d, fixed, along in {(d, *((y, x) if d == "N" else (x, y))) for x, y, d in storey.shop_front}:
        run, t = [], along
        while True:
            x, y = (t, fixed) if d == "N" else (fixed, t)
            if (x, y, d) not in storey.shop_front or (y < h and x < w and g[y][x]):
                break
            run.append((x, y))
            t += 1
        best = max(best, [d, *run] if len(run) >= len(SIGN[d]) else [], key=lambda r: (len(r), r))
    if not best:
        return {}
    d, *run = best
    first = (len(run) - len(SIGN[d])) // 2
    return dict(zip(run[first:], SIGN[d]))


def register() -> None:
    """The Gigamart's rooms and pieces into Build's tables (in each worker too)."""
    for kind, (floor, label, wish, r, g, b) in (NEW_ROOMS | gun_counter.ROOMS).items():
        L.ROOM_STYLE.setdefault(kind, (getattr(C, floor), label, wish))
        C.ROOM_COLORS.setdefault(kind, f"{r} {g} {b}")
    for role, tiles in (NEW_PIECES | gun_counter.PIECES).items():
        C.FURNITURE.setdefault(role, tiles)
    for role, layer in (WALL_PIECES | gun_counter.LAYERS).items():
        C.FURNITURE_LAYERS.setdefault(role, layer)


# ---- the store's frame --------------------------------------------------------


class Frame:
    """(a along the front, d in from it) <-> the building's (x, y)."""

    def __init__(self, w: int, h: int, front: str):
        self.w, self.h, self.front = w, h, front
        self.length = w if front in ("N", "S") else h
        self.depth = h if front in ("N", "S") else w

    def xy(self, a: int, d: int):
        f = self.front
        if f == "S":
            return a, self.h - 1 - d
        if f == "N":
            return a, d
        if f == "E":
            return self.w - 1 - d, a
        return d, a

    def ad(self, x: int, y: int):
        f = self.front
        if f == "S":
            return x, self.h - 1 - y
        if f == "N":
            return x, y
        if f == "E":
            return y, self.w - 1 - x
        return y, x


def _cells(mask, w, h):
    return {(x, y) for y in range(h) for x in range(w) if mask is None or mask[y][x]}


def lines(frame: Frame, cells: set):
    """The main front line and back line (in d): where most of the store's front
    and back stand (a lobby standing proud, or a wing behind, is off them)."""
    first, last = {}, {}
    for x, y in cells:
        a, d = frame.ad(x, y)
        first[a] = min(first.get(a, d), d)
        last[a] = max(last.get(a, d), d)
    front = collections.Counter(first.values()).most_common(1)[0][0]
    back = collections.Counter(last.values()).most_common(1)[0][0]
    return front, back


def boh_from(frame: Frame, cells: set) -> int:
    """The d from which the back of house runs (to the back wall and past it)."""
    front, back = lines(frame, cells)
    deep = back - front + 1
    return back - max(BOH[0], min(BOH[1], round(deep / 5))) + 1


def tier(cells: set):
    """(floor area, tier name, counters) for a store of this many squares."""
    area = len(cells)
    return [t for t in TIERS if area >= t[0]][-1]


# ---- the layout ---------------------------------------------------------------

def plan_for_job(job: tuple):
    """A store's Building (Build's _make_one), or None to leave it to Build."""
    w, h, seed, mask, street, profile, party = job[0], job[1], job[4], job[6], job[11], job[16], job[20]
    try:
        plan = layout(w, h, mask, street or "S", seed, profile, party, job[15], (job[8] or {}).get("gun_counter"))
        ground, = plan.storeys
        shelves = sum(len(L._cells_for(*f)) for f in ground.furniture
                      if f[0].startswith("shop_") and f[0] not in ("shop_bin", "shop_counter"))
        return plan if shelves >= BARE * sum(map(bool, sum(ground.grid, []))) else None
    except Exception:      # noqa: BLE001 - a shape the template does not go into: Build's own layout
        return None


def layout(w, h, mask, front, seed=0, profile=None, party=None, entrances=(), guns=None):
    """The store's Building. `entrances`: the mapped ones, (x, y, tags) in its own squares.
    `guns`: gun_counter.py's option."""
    register()
    frame = Frame(w, h, front)
    cells = _cells(mask, w, h)
    f_line, _b_line = lines(frame, cells)
    d_boh = boh_from(frame, cells)
    d_counter = d_boh - COUNTER_DEPTH
    d_check = f_line + ENTRANCE
    d_sales = d_check + CHECKOUT
    _area, name, counters = tier(cells)
    d_mid = (d_sales + d_boh) // 2

    # the entrance: where the main one is mapped, else the middle of the longest stretch of front wall
    ad = {c: frame.ad(*c) for c in cells}
    shared = {e for e, n in (party or {}).items() if n > 0}       # walls with the building next door
    front_cells = [a for (x, y), (a, d) in ad.items() if d < d_check and _outside(cells, x, y, front)
                   and _edge(x, y, front) not in shared]
    door_a = _middle_of_longest(front_cells)
    for x, y, tags in entrances:
        a, d = frame.ad(int(x), int(y))
        if tags.get("entrance") == "main" and d < d_check and front_cells:
            door_a = min(front_cells, key=lambda b: (abs(b - a), b))
            break
    length = frame.length
    toward_low = door_a < length / 2

    # each `a` by the share of the sales floor's area before it, from the entrance's end
    per_a = collections.Counter(a for (a, d) in ad.values() if d_sales <= d < d_boh)
    order = sorted(per_a) if toward_low else sorted(per_a, reverse=True)
    total, seen, share = sum(per_a.values()) or 1, 0, {}
    for a in order:
        share[a] = seen / total
        seen += per_a[a]

    def span(lo, hi):
        """The `a` whose share of the floor from the entrance's end is lo..hi (lo inclusive)."""
        inside = [a for a in order if lo <= share[a] < hi] or [order[min(len(order) - 1, int(lo * len(order)))]]
        return min(inside), max(inside) + 1

    def far(a, lo, hi):
        """How far `a` is in from the far end of lo..hi (0 at the far end)."""
        return hi - 1 - a if toward_low else a - lo
    blocks = [(b, k, *span(lo, hi), half) for b, k, lo, hi, half in BLOCKS[name]]
    whole = {b for b, _k, _lo, _hi, half in blocks if half == "all"}
    # the counters along the back of the sales floor, from the aisles' entrance end
    aisles = next(((lo, hi) for b, _k, lo, hi, _h in blocks if b == "aisles"), (0, length))
    cbounds, at = {}, (aisles[0] if toward_low else aisles[1])
    for c in counters:
        wide = COUNTERS[c][1]
        cbounds[c] = (at, at + wide) if toward_low else (at - wide, at)
        at = at + wide if toward_low else at - wide         # side by side (a gap between was a pocket)
    band = [a for (a, d) in ad.values() if f_line <= d < d_sales]
    band_lo, band_hi = (min(band), max(band) + 1) if band else (0, length)

    d_cafe = min(d_mid, d_sales + CAFE_DEPTH)

    def block_of(a, d):
        half = "front" if d < d_mid else "back"
        for b, k, lo, hi, h_ in blocks:
            if b == "cafe" and half == "front" and d >= d_cafe:
                return blocks[-2][:2] + (lo, hi)         # behind it, its neighbor's
            if lo <= a < hi and h_ in (half, "all"):
                return b, k, lo, hi
        return blocks[-1][:4]

    zone, kind_of = {}, {"boh": "grocerystorage", "entrance": "gigamart", "toilets": "bathroom",
                         "changing": "dressingrooms", "cafekitchen": "cafekitchen"}
    for n, part in enumerate(outcrops(frame, cells, ad, frame.xy(door_a, ad_first(ad, door_a)), d_boh)):
        z = f"concession{n}"
        kind_of[z] = CONCESSIONS[(seed + n) % len(CONCESSIONS)]
        for c in part:
            zone[c] = z
    for c, (a, d) in ad.items():
        if c in zone:
            continue
        if d >= d_boh:
            zone[c] = "boh"
        elif d < d_sales:
            zone[c] = "toilets" if far(a, band_lo, band_hi) < TOILETS else "entrance"
        elif d >= d_counter and any(lo <= a < hi for lo, hi in cbounds.values()):
            z = next(k for k, (lo, hi) in cbounds.items() if lo <= a < hi)
            zone[c] = z
            kind_of[z] = COUNTERS[z][0]
        else:
            b, k, lo, hi = block_of(a, d)
            if b == "cafe" and d >= d_cafe - CAFE_KITCHEN:
                zone[c] = "cafekitchen"
            elif b == "clothing" and far(a, lo, hi) < 6 and d >= d_boh - 2:
                zone[c] = "changing"
            else:
                # a block over the floor's whole depth is two rooms, front and back (the cross aisle)
                z = b + ("" if b not in whole else "_f" if d < d_mid else "_b")
                zone[c] = z
                kind_of[z] = k

    counter = gun_counter.carve(frame, ad, zone, kind_of, guns) if guns else None

    # rooms: each zone joined up and cut where it must be (ROOM_MAX, toilets, cubicles)
    groups = collections.defaultdict(set)
    for c, z in zone.items():
        groups[z].add(c)
    pieces = []                                 # (kind, cells, zone)
    for z, cs in groups.items():
        if z == "boh":
            pieces += _back_of_house(cs, ad, cbounds, d_boh, toward_low, name == "supercenter")
            continue
        if z in ("toilets", "changing"):
            pieces += [(kind_of[z], p, z) for p in _cut_along(cs, ad, 3 if z == "toilets" else 2)]
            continue
        sales = z.removesuffix("_f").removesuffix("_b") in set(AISLES) | {"clothing"}
        for part in _connected(cs):
            for p in (_sections(part, ad, SECTION.get(kind_of[z], ROOM_MAX)) if sales
                      else _cut_to(part, ad, ROOM_MAX)):
                pieces.append((kind_of[z], p, z))
    ground = _plan(w, h, pieces)
    # ways through: open edges on the sales floor, doors elsewhere
    open_ids = {i for i, r in enumerate(ground.rooms, 1) if r.kind in OPEN}
    _open(ground, open_ids)
    # a counter room opens onto the floor along its counter only, as the Rosewood Giga Mart's
    counter_ids = {i for i, r in enumerate(ground.rooms, 1) if r.kind in COUNTER_ROOMS}
    for (x, y), (a, d) in ad.items():
        if ground.grid[y][x] in counter_ids and d == d_counter:
            fx, fy = frame.xy(a, d - 1)
            if 0 <= fy < h and 0 <= fx < w and ground.grid[fy][fx] in open_ids:
                ground.open_edge.add(_edge(x, y, front))
    open_ids |= counter_ids
    entrance_room = ground.grid[frame.xy(door_a, f_line)[1]][frame.xy(door_a, f_line)[0]] or \
        next(iter(open_ids))
    ground.barred, ground.secure, ground.keep_clear, ground.no_switch = set(), set(), set(), set()
    ground.piers = set()              # a square of wall each, with a switch on it (_pier)
    if counter:
        gun_counter.enclose(ground, frame, zone, counter, front)
    _doors(ground, {entrance_room} | open_ids, {i for i, z in ground.zones.items() if z in gun_counter.ZONES})
    # the shop front: the front band's outside wall on the street side, its door
    ground.shop_front = {_edge(x, y, front) for (x, y) in cells if _outside(cells, x, y, front)
                         and ad[(x, y)][1] < d_check} - shared
    dx, dy = frame.xy(door_a, ad_first(ad, door_a))
    door = _edge(dx, dy, front)
    if door in ground.shop_front:
        ground.doors.append(door)
    # a wide store's second way in, toward the other end of its front
    if length >= SECOND_DOOR:
        ahead = sorted({a for a in front_cells if (a - door_a if toward_low else door_a - a) >= length // 4})
        for a in ahead[len(ahead) // 2:len(ahead) // 2 + 1]:
            other = _edge(*frame.xy(a, ad_first(ad, a)), front)
            if other in ground.shop_front and zone[frame.xy(a, ad_first(ad, a))] == "entrance":
                ground.doors.append(other)
    ground.kind = "shop"
    ground.windows = []
    ground.drawn = True
    ground.profile = profile
    ground.party = shared
    ground.mask = [[(x, y) in cells for x in range(w)] for y in range(h)]

    building = L.Building(width=w, height=h, storeys=[ground], profile=profile)
    L._furnish(ground, random.Random(seed), None, front)
    _fit(ground, frame, ad, front, door_a, d_check, d_sales, d_counter, d_boh, f_line, d_mid)
    # whatever still can't be reached (a stock room's crate behind its racks...) is taken out:
    # a shelf no one can get to is no use
    _free_the_way(ground)
    _clear_the_way(building)
    _free_the_way(ground)
    _no_bare_shelves(ground)
    if counter:
        gun_counter.fit(ground, frame, counter, front, guns)
        gun_counter.bar(ground)
    _uncover_switches(ground)
    _light_every_room(ground)
    for _round in range(3):                       # whatever is boxed in still goes, whatever it is
        gone = set(unreachable(ground))
        ground.furniture = [f for f in ground.furniture if (f[0], f[1], f[2]) not in gone]
    return building


def _stock(plan) -> collections.Counter:
    """Containers by (room, type), as STOCKED counts them."""
    n: collections.Counter = collections.Counter()
    for role, x, y, o in plan.furniture:
        if role in CONTAINERS:
            room = plan.grid[y][x]
            kinds = STOCKED.get(plan.rooms[room - 1].kind, {})
            n[room, "any" if "any" in kinds else CONTAINERS[role]] += len(L._cells_for(role, x, y, o))
    return n


def _no_bare_shelves(plan) -> None:
    """The last of what a room has more of than the game stocks in one (STOCKED) taken out."""
    over = _stock(plan)
    if not any(n > STOCKED.get(plan.rooms[room - 1].kind, {}).get(k, n) for (room, k), n in over.items()):
        return
    keep = []
    for f in reversed(plan.furniture):
        role, x, y, o = f
        room = plan.grid[y][x]
        kinds = STOCKED.get(plan.rooms[room - 1].kind, {}) if room else {}
        key = "any" if "any" in kinds else CONTAINERS.get(role)
        if role in CONTAINERS and key in kinds and over[room, key] > kinds[key]:
            over[room, key] -= len(L._cells_for(role, x, y, o))
        else:
            keep.append(f)
    plan.furniture = keep[::-1]


def _uncover_switches(plan) -> None:
    """A light switch a fitting stands on taken down, its room hung again (_light_every_room):
    Build's furnishing lays a public toilet's stalls and a kitchen's worktop wall to wall after
    hanging the switch, so they could stand on it."""
    solid = {c for r, x, y, o in plan.furniture
             if r != L.SWITCH and C.FURNITURE_LAYERS.get(r, "Furniture") == "Furniture"
             and r in C.FURNITURE and o in C.FURNITURE[r] for c in L._cells_for(r, x, y, o)}
    plan.furniture = [f for f in plan.furniture if not (f[0] == L.SWITCH and (f[1], f[2]) in solid)]


def _light_every_room(plan) -> None:
    """Every room its light switch: the game lights a room only from a switch in it, and
    the blocks in the middle of the sales floor, open on every side, had no wall for Build
    to hang one on. A room with none gets one on any wall that is no open edge, door,
    window or shop front, and not hung already, on a square kept clear (a droppable piece
    standing there is taken out). Failing that the room is joined into a neighboring one
    it opens onto, which has its switch - if that is of its own kind and the two are no
    bigger than ROOM_MAX; else it gets a square of wall of its own (_pier)."""
    no_wall: set = set()              # the rooms with nowhere to hang one (by their Room: they are renumbered)
    for _round in range(len(plan.rooms)):
        dark = _dark_rooms(plan)
        if not dark:
            return
        changed = False
        for idx in dark:
            if id(plan.rooms[idx - 1]) in no_wall:
                continue
            if _hang_switch(plan, idx):
                changed = True
            else:
                no_wall.add(id(plan.rooms[idx - 1]))
        for idx in sorted(_dark_rooms(plan), reverse=True):
            into = _open_neighbor(plan, idx)
            if into and not _may_join(plan, idx, into) and _pier(plan, idx):
                changed = True
                continue
            if into:
                _join(plan, idx, into)
                changed = True
                break                   # (the rooms renumbered: look again)
        if not changed:
            return


def _dark_rooms(plan) -> list:
    lit = {plan.grid[y][x] for r, x, y, _o in plan.furniture if r == L.SWITCH
           if 0 <= y < len(plan.grid) and 0 <= x < len(plan.grid[0])}
    present = {v for row in plan.grid for v in row if v}
    return sorted(i for i in present - lit
                  if not plan.rooms[i - 1].is_shaft)


def _hang_switch(plan, idx) -> bool:
    g = plan.grid
    h, w = len(g), len(g[0])

    def room(c):
        return g[c[1]][c[0]] if 0 <= c[0] < w and 0 <= c[1] < h else 0

    def cells(f):
        role, x, y, o = f
        return L._cells_for(role, x, y, o) if role in C.FURNITURE and o in C.FURNITURE[role] else [(x, y)]
    blocked = set(plan.doors) | set(plan.open_edge) | plan.barred | plan.no_switch | set(plan.windows)
    blocked |= set(getattr(plan, "shop_front", None) or ())
    hung, solid = set(), {}
    for f in plan.furniture:
        if C.FURNITURE_LAYERS.get(f[0], "Furniture") == "Furniture":
            for c in cells(f):
                solid[c] = f
        elif f[3] in STEP:
            hung |= {_edge(*c, f[3]) for c in cells(f)}
    slots = []
    for y in range(h):
        for x in range(w):
            if g[y][x] != idx:
                continue
            for side, (dx, dy) in STEP.items():
                n = (x + dx, y + dy)
                e = _edge(x, y, side)
                if room(n) == idx or e in blocked or e in hung:
                    continue
                piece = solid.get((x, y))
                if piece is not None and piece[0] not in DROPPABLE | {"bin", "chair"}:
                    continue
                slots.append(((piece is not None, y, x), x, y, side, piece))
    if not slots:
        return False
    _key, x, y, side, piece = min(slots)
    if piece is not None:
        plan.furniture.remove(piece)
    plan.furniture.append((L.SWITCH, x, y, L._facing(L.SWITCH, side)))
    return True


def _may_join(plan, a, b) -> bool:
    size = sum(row.count(a) + row.count(b) for row in plan.grid)
    kind = plan.rooms[a - 1].kind
    if kind != plan.rooms[b - 1].kind or size > SECTION.get(kind, ROOM_MAX):
        return False
    have = _stock(plan)
    return all(have[a, k] + have[b, k] <= most for k, most in STOCKED.get(kind, {}).items())


def _pier(plan, idx) -> bool:
    """A square of wall with a room's switch on it (PANEL), no wall of the room's own being
    free: on the end of one of its shelf runs; with none, on the open
    edge nearest its corner that is clear of any fitting on both sides."""
    solid = {c: (r, o) for r, x, y, o in plan.furniture
             if C.FURNITURE_LAYERS.get(r, "Furniture") == "Furniture"
             and r in C.FURNITURE and o in C.FURNITURE[r] for c in L._cells_for(r, x, y, o)}
    g, room = plan.grid, plan.rooms[idx - 1]
    cells = {(x, y) for y, row in enumerate(g) for x, v in enumerate(row) if v == idx}
    taken = {(x, y) for _r, x, y, _o in plan.furniture}
    spots = []

    def corner(c):
        return min(abs(c[0] - a) + abs(c[1] - b) for a in (room.x0, room.x1) for b in (room.y0, room.y1))
    for c in cells - taken - set(solid):
        for side, (dx, dy) in STEP.items():
            end, run = (c[0] + dx, c[1] + dy), (c[0] + 2 * dx, c[1] + 2 * dy)
            # (the run goes away from us, and its shelves face to the sides)
            if end in cells and run in cells and solid.get(end) == solid.get(run) \
                    and solid.get(end, ("", ""))[0] in END_PANELS and side not in (solid[end][1], OPPOSITE[solid[end][1]]):
                spots.append((side not in "NW", corner(c), _edge(*c, side), c, side))
    if not spots:
        for e in plan.open_edge:
            x, y, d = e
            near, far = ((x - 1, y), (x, y)) if d == "W" else ((x, y - 1), (x, y))
            for c, other, side in ((far, near, d), (near, far, OPPOSITE[d])):
                if c in cells and not {c, other} & set(solid):
                    spots.append((False, corner(c), e, c, side))
    if not spots:
        return False
    _hidden, _corner, e, (x, y), side = min(spots)
    plan.open_edge.discard(e)
    plan.piers.add(e)
    plan.furniture.append((L.SWITCH, x, y, L._facing(L.SWITCH, side)))
    return True


def _open_neighbor(plan, idx) -> int:
    """The room `idx` shares the most open edges with, one of its own kind first (0: none)."""
    g = plan.grid
    kind = plan.rooms[idx - 1].kind
    shared = collections.Counter()
    for x, y, d in plan.open_edge:
        a, b = ((x - 1, y), (x, y)) if d == "W" else ((x, y - 1), (x, y))
        if not all(0 <= q[1] < len(g) and 0 <= q[0] < len(g[0]) for q in (a, b)):
            continue
        ra, rb = g[a[1]][a[0]], g[b[1]][b[0]]
        other = rb if ra == idx else ra if rb == idx else 0
        if other and other != idx:
            shared[other] += 1
    return max(shared, key=lambda o: (plan.rooms[o - 1].kind == kind, shared[o], -o)) if shared else 0


def _join(plan, a, b) -> None:
    """Room `a` into room `b` (their open edges between gone), the rooms renumbered."""
    g = plan.grid
    h, w = len(g), len(g[0])

    def between(e):
        x, y, d = e
        p, q = ((x - 1, y), (x, y)) if d == "W" else ((x, y - 1), (x, y))
        if not all(0 <= c[1] < h and 0 <= c[0] < w for c in (p, q)):
            return False
        return {g[p[1]][p[0]], g[q[1]][q[0]]} == {a, b}
    plan.open_edge = {e for e in plan.open_edge if not between(e)}
    ra, rb = plan.rooms[a - 1], plan.rooms[b - 1]
    rb.x0, rb.y0 = min(ra.x0, rb.x0), min(ra.y0, rb.y0)
    rb.x1, rb.y1 = max(ra.x1, rb.x1), max(ra.y1, rb.y1)
    del plan.rooms[a - 1]
    for y in range(h):
        row = g[y]
        for x in range(w):
            v = row[x]
            if v == a:
                v = b
            row[x] = v - 1 if v > a else v
    zones = getattr(plan, "zones", None)
    if zones is not None:
        plan.zones = {(i - 1 if i > a else i): z for i, z in zones.items() if i != a}


def outcrops(frame: Frame, cells: set, ad: dict, lobby, d_boh: int) -> list:
    """Small parts of the footprint off the store's main body, each joined up: squares in
    front of its main front line or beyond its main side lines (where most of its front
    and sides stand), not behind the back of house's line, not the part holding the
    entrance (the lobby), CONCESSION_M2 in area. A store's shape alone says it: no list."""
    f_line, _b = lines(frame, cells)
    first, last = {}, {}
    for (a, d) in ad.values():
        first[d] = min(first.get(d, a), a)
        last[d] = max(last.get(d, a), a)
    a_lo = collections.Counter(first.values()).most_common(1)[0][0]
    a_hi = collections.Counter(last.values()).most_common(1)[0][0]
    off = {c for c, (a, d) in ad.items() if d < d_boh and (d < f_line or a < a_lo or a > a_hi)}
    out = []
    for part in _connected(off):
        if lobby in part or not CONCESSION_M2[0] <= len(part) <= CONCESSION_M2[1]:
            continue
        if min(max(x for x, _ in part) - min(x for x, _ in part), max(y for _, y in part) - min(y for _, y in part)) < 2:
            continue                        # a strip a square or two wide is the wall's line, not a shop
        out.append(part)
    return out


def ad_first(ad, a):
    """The front-most d of column a (the lobby's front where it stands proud)."""
    return min(d for (aa, d) in ad.values() if aa == a)


def _outside(cells, x, y, side):
    dx, dy = STEP[side]
    return (x, y) in cells and (x + dx, y + dy) not in cells


def _edge(x, y, side):
    return {"N": (x, y, "N"), "W": (x, y, "W"), "S": (x, y + 1, "N"), "E": (x + 1, y, "W")}[side]


def _middle_of_longest(values):
    best, run = [], []
    for v in sorted(set(values)) + [None]:
        if run and v is not None and v == run[-1] + 1:
            run.append(v)
            continue
        if len(run) > len(best):
            best = run
        run = [v] if v is not None else []
    return best[len(best) // 2] if best else 0


def _connected(cs: set):
    left, out = set(cs), []
    while left:
        todo, part = [next(iter(left))], set()
        while todo:
            c = todo.pop()
            if c in part or c not in left:
                continue
            part.add(c)
            x, y = c
            todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        left -= part
        out.append(part)
    return out


def _cut_to(cs: set, ad, most: int):
    """A room no bigger than `most`: cut along `a` into equal pieces, each joined up."""
    n = max(1, -(-len(cs) // most))
    if n == 1:
        return [cs]
    by_a = sorted(cs, key=lambda c: ad[c][0])
    size = -(-len(by_a) // n)
    out = []
    for k in range(n):
        out += _connected(set(by_a[k * size:(k + 1) * size]))
    return [p for p in out if p]


def _sections(cs: set, ad, most: int):
    """A part of the sales floor cut into rooms no bigger than `most`: bands BAND deep (a cross
    aisle between), each cut along `a` every so many runs of shelves (4 squares a run)."""
    ds = [ad[c][1] for c in cs]
    deep = max(ds) - min(ds) + 1
    bands = max(1, round(deep / BAND))
    out = []
    for k in range(bands):
        lo, hi = min(ds) + deep * k // bands, min(ds) + deep * (k + 1) // bands
        for part in _connected({c for c in cs if lo <= ad[c][1] < hi}):
            across = [ad[c][0] for c in part]
            wide = max(4, int(most * (max(across) - min(across) + 1) / len(part)) // 4 * 4)
            pieces = max(1, round((max(across) - min(across) + 1) / wide + .49))
            wide = -(-(max(across) - min(across) + 1) // pieces)
            cols = collections.defaultdict(set)
            for c in part:
                cols[(ad[c][0] - min(across)) // wide].add(c)
            for cells in cols.values():
                out += _connected(cells)
    # a sliver is its neighbor's
    for p in sorted(out, key=len):
        beside = [q for q in out if q is not p and len(p) < 24 and any(
            (x + dx, y + dy) in q for x, y in p for dx, dy in STEP.values())]
        if beside:
            min(beside, key=len).update(p)
            out = [q for q in out if q is not p]
    return out


def _cut_along(cs: set, ad, wide: int):
    """Cut along `a` into pieces `wide` squares across (toilets, cubicles)."""
    cols = collections.defaultdict(set)
    for c in cs:
        cols[ad[c][0]].add(c)
    keys = sorted(cols)
    out = []
    for k in range(0, len(keys), wide):
        part = set().union(*(cols[a] for a in keys[k:k + wide]))
        out += _connected(part)
    return out


def _back_of_house(cs, ad, cbounds, d_boh, toward_low, merchandise=False):
    """[(kind, cells, zone)]: the stock room (racking), cut to 300 m2 rooms; the cold store
    behind the butcher (freezers round its walls: _fit); a janitor's cupboard beside it; the
    staff's rooms at the end away from the entrance. `merchandise`: the half of the stock
    rooms at that end hold what that half of the store sells, not groceries."""
    lo, hi = cbounds["butcher"]
    cold = {c for c in cs if lo <= ad[c][0] < lo + 4 and ad[c][1] < d_boh + 4}
    lo, hi = list(cbounds.values())[-1]
    janitor = {c for c in cs if hi <= ad[c][0] < hi + 3 and ad[c][1] < d_boh + 3} - cold
    every = [ad[c][0] for c in cs]
    wide = min(STAFF_WIDE * len(STAFF_ROOMS), (max(every) - min(every) + 1) // 3)
    staff = {c for c in cs if (ad[c][0] > max(every) - wide if toward_low else ad[c][0] < min(every) + wide)}
    staff -= cold | janitor
    out = []
    for n, part in enumerate(_cut_along(staff, ad, STAFF_WIDE)):
        out.append((STAFF_ROOMS[n % len(STAFF_ROOMS)], part, "staff"))
    for part in _connected(cs - cold - janitor - staff):
        for p in _cut_to(part, ad, 300) if not merchandise else _cut_to(part, ad, 150):
            at = sum(ad[c][0] for c in p) / len(p)
            other_half = (at > sum(every) / len(every)) == toward_low
            out.append(("departmentstorage" if merchandise and other_half else "grocerystorage", p, "boh"))
    # the cold store: the game's groceryfreezer has no loot table; grocerystorage's fills freezers
    out += [("grocerystorage", p, "cold") for p in _connected(cold)]
    out += [("janitor", p, "boh") for p in _connected(janitor)]
    return out


def _plan(w, h, pieces):
    grid = [[0] * w for _ in range(h)]
    rooms = []
    zones = {}
    for kind, cs, z in pieces:
        if not cs:
            continue
        zones[len(rooms) + 1] = z
        rooms.append(L.Room(min(x for x, _ in cs), min(y for _, y in cs), max(x for x, _ in cs),
                            max(y for _, y in cs), kind=kind, fixed=True,
                            is_core=kind == "hall"))
        for x, y in cs:
            grid[y][x] = len(rooms)
    plan = L.Plan(width=w, height=h, rooms=rooms, grid=grid, drawn=True)
    plan.zones = zones              # each room's strip (produce, frozen, aisles...): _fit
    return plan


def _open(plan, open_ids):
    """No wall between two sales-floor rooms."""
    g = plan.grid
    h, w = len(g), len(g[0])
    for y in range(h):
        for x in range(w):
            a = g[y][x]
            if a not in open_ids:
                continue
            if x > 0 and g[y][x - 1] in open_ids and g[y][x - 1] != a:
                plan.open_edge.add((x, y, "W"))
            if y > 0 and g[y - 1][x] in open_ids and g[y - 1][x] != a:
                plan.open_edge.add((x, y, "N"))


def _doors(plan, reached: set, apart: set = frozenset()):
    """A door into every room from one already reached, until all are: the middle of
    their shared wall. Not into or from the rooms set `apart`, which have theirs."""
    g = plan.grid
    h, w = len(g), len(g[0])
    reached = set(reached) - {0}
    rooms = set(range(1, len(plan.rooms) + 1)) - apart
    for _ in range(len(rooms)):
        todo = rooms - reached
        if not todo:
            break
        grew = False
        for r in sorted(todo):
            edges = collections.defaultdict(list)
            for y in range(h):
                for x in range(w):
                    if g[y][x] != r:
                        continue
                    for nx, ny, e in ((x - 1, y, (x, y, "W")), (x + 1, y, (x + 1, y, "W")),
                                      (x, y - 1, (x, y, "N")), (x, y + 1, (x, y + 1, "N"))):
                        if 0 <= nx < w and 0 <= ny < h and g[ny][nx] in reached:
                            edges[g[ny][nx]].append(e)
            if edges:
                # a room's door into the room it serves where it has one (DOOR_TO: the cafe's
                # kitchen into its servery), else its longest shared wall
                want = DOOR_TO.get(plan.rooms[r - 1].kind)
                served = [es for n, es in edges.items() if plan.rooms[n - 1].kind == want]
                best = max(served or edges.values(), key=len)
                best.sort()
                plan.doors.append(best[len(best) // 2])
                reached.add(r)
                grew = True
        if not grew:
            break


# ---- the fittings -------------------------------------------------------------


def _fit(plan, frame, ad, front, door_a, d_check, d_sales, d_counter, d_boh, f_line, d_mid):
    """The store's fittings, in place of Build's (its switches stay): the checkouts,
    carts, baskets and service desk; each block by what it sells (AISLES, WALLS,
    ENDS); the counters' displays and kit; the cafe; the cold store's freezers; posters."""
    g = plan.grid
    zones = {i: z[:-2] if z.endswith(("_f", "_b")) else z for i, z in plan.zones.items()}
    fitted = {i for i, z in zones.items() if z in set(AISLES) | set(WALLS) | set(COUNTERS)
              | {"entrance", "produce", "cafe", "clothing", "cold"}}
    fit_cells = {c for c in ad if g[c[1]][c[0]] in fitted}
    plan.furniture = [f for f in plan.furniture
                      if (f[1], f[2]) not in fit_cells or C.FURNITURE_LAYERS.get(f[0], "Furniture") != "Furniture"]
    taken = set(plan.keep_clear)
    doors = set(plan.doors)
    for x, y, d in plan.doors:
        for c in (((x - 1, y), (x, y), (x - 2, y), (x + 1, y)) if d == "W" else ((x, y - 1), (x, y), (x, y - 2), (x, y + 1))):
            taken.add(c)

    def room(c):
        x, y = c
        return g[y][x] if 0 <= y < len(g) and 0 <= x < len(g[0]) else 0

    def free(c):
        return c in fit_cells and c not in taken

    # a light switch's square stays clear
    taken.update((f[1], f[2]) for f in plan.furniture if f[0] == L.SWITCH)

    def walled(c, side):
        """A wall on this side of c (not an open edge or a door)."""
        dx, dy = STEP[side]
        e = _edge(*c, side)
        return room((c[0] + dx, c[1] + dy)) != room(c) and e not in plan.open_edge and e not in doors

    def put(role, x, y, orient):
        cs = L._cells_for(role, x, y, orient) if orient in C.FURNITURE[role] else None
        if not cs or not all(free(c) for c in cs):
            return False
        if len({room(c) for c in cs}) > 1:
            return False            # a piece stands in one room (the game's rule: validate_tbx)
        plan.furniture.append((role, x, y, orient))
        taken.update(cs)
        return True

    along_depth = "W" if front in ("N", "S") else "N"      # pieces running in from the front
    across = "N" if front in ("N", "S") else "W"            # pieces running along it
    back_side = OPPOSITE[front]

    # the checkouts: the game's own unit (CHECKOUTS), every CHECKOUT_EVERY squares along
    # the front, clear of the doors; a bin at the end of each lane
    unit = CHECKOUTS[front]
    for a in range(2, frame.length - 6, CHECKOUT_EVERY):
        if abs(a - door_a) <= 5:
            continue
        spots = [(frame.xy(a + u, d_check + v), tiles) for u, v, tiles in unit]
        lane = [frame.xy(a + 3, d_check + v) for v in range(5)]
        if not all(free(c) for c, _t in spots) or len({room(c) for c, _t in spots}) > 1:
            continue
        for (x, y), tiles in spots:
            for t in tiles:
                plan.furniture.append((_raw(t), x, y, "N"))
            taken.add((x, y))
        taken.update(lane)
        if free(frame.xy(a + 3, d_check - 1)):
            put("gs_bin", *frame.xy(a + 3, d_check - 1), "N")
    # the cart bay inside the doors, the baskets beside it, the service desk across
    for k in range(CART_BAYS):
        a = door_a + 2 + 2 * k
        for d in range(ad_first(ad, a) if any(aa == a for aa, _ in ad.values()) else f_line, d_check):
            put("gs_cart_rail", *frame.xy(a, d), along_depth)
    for a in range(door_a + 3 + 2 * CART_BAYS, door_a + 6 + 2 * CART_BAYS):
        put("gs_baskets", *frame.xy(a, d_check - 1), across if across in C.FURNITURE["gs_baskets"] else "N")
    desk = [frame.xy(door_a - k, f_line + 1) for k in range(3, 6)]
    if all(free(c) for c in desk):
        for c in desk:
            put("shop_counter", *c, L._facing("shop_counter", front))
        plan.furniture.append(("register", *desk[1], L._facing("register", front)))
    # ATMs on a north or west wall of the entrance band (the sprites the game has), the
    # nearest the doors; litter bins either side of the doors
    # (not in a lobby that stands out of the front: its sides are glass, an ATM stood free there)
    band = sorted((c for c in fit_cells if f_line <= ad[c][1] < d_check and zones.get(room(c)) == "entrance"),
                  key=lambda c: abs(ad[c][0] - door_a))
    atms = 0
    for c in band:
        if atms >= ATMS:
            break
        for side in ("N", "W"):
            dx, dy = STEP[side]
            e = _edge(*c, side)
            if side != front and room((c[0] + dx, c[1] + dy)) != room(c) and e not in plan.open_edge \
                    and e not in doors and put("gs_atm", *c, side):
                atms += 1
                break
    for k in (-2, 2):
        put("gs_litter_bin", *frame.xy(door_a + k, ad_first(ad, door_a)), "N")

    # the counters (open to the floor, as the game's): the display along the front, the
    # staff's aisle behind it with the register, the trade's kit along the back wall
    for i, z in zones.items():
        if z not in COUNTERS:
            continue
        cs = {c for c in fit_cells if room(c) == i}
        _kind, _w, display, kit = COUNTERS[z]
        row = sorted((c for c in cs if ad[c][1] == d_counter), key=lambda c: ad[c][0])
        if row:
            taken.add(row[-1])              # the flap: the staff's way in from the floor, kept clear
            fa = ad[row[-1]][0]             # ...and the floor in front of it
            taken.update(frame.xy(fa, d_counter - k) for k in (1, 2))
        for c in row[:-1]:
            o = "N" if display == "gs_bakery_case" else L._facing(display, back_side)
            if not put(display, *c, o):
                put("counter_2", *c, L._facing("counter_2", back_side))
        aisle = sorted((c for c in cs if ad[c][1] == d_counter + 1), key=lambda c: ad[c][0])
        if row[:-1]:
            # the register on the first counter (the far end from the flap), the bin by it
            plan.furniture.append(("register", *row[0], L._facing("register", back_side)))
        if aisle:
            put("gs_bin", *aisle[0], "N")
        taken.update(aisle)                                     # the staff's aisle stays clear
        n = 0
        for c in sorted((c for c in cs if ad[c][1] == d_boh - 1), key=lambda c: ad[c][0]):
            role = kit[n % len(kit)]
            if put(role, *c, L._facing(role, back_side)):
                n += 1

    # a walkway into the cafe along each of its open sides: CAFE_WAY squares of the
    # neighboring blocks kept clear
    cafe = {c for c in ad if zones.get(room(c)) == "cafe"}
    for (x, y) in cafe:
        for dx, dy in STEP.values():
            for k in range(1, CAFE_WAY + 1):
                n = (x + dx * k, y + dy * k)
                if n in cafe or room(n) == 0 or zones.get(room(n)) in ("cafekitchen", None):
                    break
                taken.add(n)
    # each block: its walls lined with its fittings, backs to the wall (WALLS); then its floor
    for i, z in zones.items():
        cs = {c for c in fit_cells if room(c) == i}
        if not cs or z in COUNTERS or z in ("entrance", "cafe", "cold"):
            continue
        roles = WALLS.get(z, [])
        n = 0
        for c in sorted(cs, key=lambda c: ad[c]):
            for side, (dx, dy) in STEP.items():
                e = _edge(*c, side)
                if room((c[0] + dx, c[1] + dy)) == i or e in plan.open_edge or e in doors:
                    continue
                # (a fitting with no sprite for this wall - the open chiller has N and W
                # only - would face it: the next in the list that has one, else none)
                fits = [r for r in roles[n % len(roles):] + roles[:n % len(roles)] if side in C.FURNITURE[r]]
                if fits and put(fits[0], *c, side):
                    n += 1
                break
        if z == "clothing":
            _grid_of(put, cs, [("clothes_rack", across), ("clothes_rack", across), ("mannequin", "N"),
                               ("clothes_rack_small", across)], 3)
        elif z == "produce":
            _produce(put, cs)
        elif z in AISLES:
            _aisles(put, cs, front, AISLES[z], ENDS, walled)
    # the cafe: a servery along its kitchen (the back counter, the staff's aisle, the front
    # counter with the register and the cakes), a row to queue in, small tables over the rest
    for i, z in zones.items():
        if z != "cafe":
            continue
        cs = {c for c in fit_cells if room(c) == i}
        if not cs:
            continue
        d_top = max(ad[c][1] for c in cs)                      # the row against the kitchen

        def row(d):
            return sorted((c for c in cs if ad[c][1] == d), key=lambda c: ad[c][0])
        n = 0
        for c in row(d_top):                                    # the back counter
            role = CAFE_BACK[n % len(CAFE_BACK)]
            if put(role, *c, L._facing(role, back_side)):
                n += 1
        taken.update(row(d_top - 1))                            # the staff's aisle
        front_row = row(d_top - 2)
        if front_row:
            # the flap: the end against the store's wall (no floor beyond it), else the far end
            lo, hi = front_row[0], front_row[-1]
            a_lo = ad[lo][0]
            gap = lo if frame.xy(a_lo - 1, ad[lo][1]) not in ad else hi
            n = 0
            for c in front_row:
                if c == gap:
                    taken.add(c)
                    continue
                role = CAFE_FRONT[n % len(CAFE_FRONT)]
                o = "N" if role == "gs_bakery_case" else L._facing(role, back_side)
                if not put(role, *c, o):
                    role = "counter_2"
                    if not put(role, *c, L._facing(role, back_side)):
                        continue
                if n == 0:
                    plan.furniture.append(("register", *c, L._facing("register", back_side)))
                n += 1
        taken.update(row(d_top - 3))                            # the queue
        dining = {c for c in cs if ad[c][1] < d_top - 3}
        if dining:
            ends = sorted(dining, key=lambda c: ad[c])
            for c in ends[:1] + ends[-1:]:
                put("gs_bin", *c, "N")
            xs = sorted({x for x, _ in dining})
            ys = sorted({y for _, y in dining})
            for y in range(min(ys) + 1, max(ys), 3):
                for x in range(min(xs) + 2, max(xs) - 1, 3):
                    if put("round_table", x, y, "N"):
                        put("chair", x - 1, y, "W")
                        put("chair", x + 1, y, "E")
    # the cold store: chest freezers round its walls, in place of Build's racking
    for i, z in zones.items():
        if z != "cold":
            continue
        for (x, y) in sorted(c for c in fit_cells if room(c) == i):
            for side, (dx, dy) in STEP.items():
                if room((x + dx, y + dy)) != i and side in "WN" and put("gs_freezer", x, y, side):
                    break
    # posters, on the north and west walls (the game's own hang only there)
    sales = {i for i, z in zones.items() if z not in COUNTERS and z != "cold"}
    n = 0
    for c in sorted((c for c in fit_cells if room(c) in sales), key=lambda c: ad[c]):
        for side in ("N", "W"):
            dx, dy = STEP[side]
            e = _edge(*c, side)
            if room((c[0] + dx, c[1] + dy)) == room(c) or e in plan.open_edge or e in doors:
                continue
            n += 1
            if n % POSTER_EVERY == 0:
                plan.furniture.append(("gs_poster", c[0], c[1], side))


def _raw(sprite: str) -> str:
    """A sprite as a furniture role of its own (a piece of the game's checkout unit)."""
    role = f"gs_t:{sprite}"
    C.FURNITURE.setdefault(role, {"N": {"0,0": sprite}})
    return role


def _clear_the_way(building) -> None:
    """Build's _clear_the_way less _make_way_for_windows, which stands whatever is in an open
    edge's clearance against another wall: the counters stand along theirs on purpose."""
    L._doors_off_stairs(building)
    for level, storey in enumerate(building.storeys):
        starts = L._ways_in(building, level, storey)
        if not starts:
            continue
        for _round in range(6):
            gone = L._open_up(storey, starts)
            if not gone:
                break
            under = {(f[1], f[2]) for i, f in enumerate(storey.furniture)       # a cabinet goes with
                     if i in gone and f[0].startswith("counter")}              # the counter under it
            gone |= {i for i, f in enumerate(storey.furniture)
                     if f[0] in ("wall_cabinet", "microwave") and (f[1], f[2]) in under}
            storey.furniture = [f for i, f in enumerate(storey.furniture) if i not in gone]
    L._off_narrow_spots(building)
    L._thin_clutter(building)
    L._seat_the_desks(building)


def _free_the_way(plan) -> None:
    """Take out what can't be reached, and what boxes in what must stay (an oven in a corner
    behind a rack) or stands on a light switch's square: DROPPABLE pieces only, a few rounds."""

    def cells(f):
        role, x, y, o = f
        return L._cells_for(role, x, y, o) if role in C.FURNITURE and o in C.FURNITURE[role] else [(x, y)]
    switches = {(f[1], f[2]) for f in plan.furniture if f[0] == L.SWITCH}
    plan.furniture = [f for f in plan.furniture
                      if not (f[0] in DROPPABLE and C.FURNITURE_LAYERS.get(f[0], "Furniture") == "Furniture"
                              and set(cells(f)) & switches)]
    while _open_a_way(plan):
        pass
    for _round in range(4):
        bad = unreachable(plan)
        if not bad:
            return
        drop = {p for p in bad if p[0] in DROPPABLE}
        keep = [p for p in bad if p[0] not in DROPPABLE]
        near = set()
        for role, x, y in keep:
            for f in plan.furniture:
                if (f[0], f[1], f[2]) == (role, x, y):
                    near |= {(cx + dx, cy + dy) for cx, cy in cells(f) for dx, dy in STEP.values()}
        plan.furniture = [f for f in plan.furniture if (f[0], f[1], f[2]) not in drop
                          and not (f[0] in DROPPABLE and set(cells(f)) & near)]


SEALED = 20          # squares of floor shut off by fittings that are worth a way in


def _open_a_way(plan) -> bool:
    """A part of the floor the fittings shut off (a run across the neck of an L) given a way
    in: the fewest DROPPABLE pieces between it and the rest taken out. Whether one was."""
    solid, link, starts = _floor(plan)
    h, w = len(plan.grid), len(plan.grid[0])

    def near(c):
        x, y = c
        return [n for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))
                if 0 <= n[0] < w and 0 <= n[1] < h and plan.grid[n[1]][n[0]] and link(c, n)]
    came, todo = {c: None for c in starts}, collections.deque(starts)
    queue = collections.deque()
    while todo:                                   # what can be walked to
        c = todo.popleft()
        for n in near(c):
            if n in solid:
                queue.append((n, c))
            elif n not in came:
                came[n] = c
                todo.append(n)
    sealed = {(x, y) for y in range(h) for x in range(w) if plan.grid[y][x]} - set(solid) - set(came)
    goal = {c for part in _connected(sealed) if len(part) >= SEALED for c in part}
    while queue and goal:                         # ...and from there through what may go, nearest first
        c, frm = queue.popleft()
        if c in came or (c in solid and solid[c][0] not in DROPPABLE):
            continue
        came[c] = frm
        if c in goal:
            gone = set()
            while c is not None:
                if c in solid:
                    gone.add(solid[c])
                c = came[c]
            plan.furniture = [f for f in plan.furniture if (f[0], f[1], f[2]) not in gone]
            return bool(gone)
        for n in near(c):
            if n not in came:
                queue.append((n, c))
    return False


def _floor(plan):
    """({square: the piece on it}, link(a, b): no wall between two neighbors, the squares
    inside the doors to the outside)."""
    g = plan.grid
    h, w = len(g), len(g[0])
    solid = {}
    for role, x, y, o in plan.furniture:
        if C.FURNITURE_LAYERS.get(role, "Furniture") != "Furniture" or role not in C.FURNITURE \
                or o not in C.FURNITURE[role] or role in ("register",) or role.startswith("gs_t:"):
            continue
        for c in L._cells_for(role, x, y, o):
            solid[c] = (role, x, y)
    passes = set(plan.doors) | set(plan.open_edge)

    def room(c):
        x, y = c
        return g[y][x] if 0 <= x < w and 0 <= y < h else 0

    def link(a, b):
        """No wall between neighboring squares a and b."""
        if room(a) == room(b):
            return bool(room(a))
        (ax, ay), (bx, by) = a, b
        e = (max(ax, bx), ay, "W") if ay == by else (ax, max(ay, by), "N")
        return e in passes

    starts = []
    for x, y, d in plan.doors:
        for c in ((x, y), (x - 1, y) if d == "W" else (x, y - 1)):
            if room(c) and c not in solid and not all(map(room, ((x, y), (x - 1, y) if d == "W" else (x, y - 1)))):
                starts.append(c)
    return solid, link, starts


def unreachable(plan) -> list:
    """Fittings a shopper cannot get to: a walk from the outside doors over the floor - through doors and open edges
    only between rooms, round every piece on the Furniture layer - and each
    piece with no square beside it (across no wall) that the walk reached. (role, x, y)."""
    solid, link, starts = _floor(plan)
    seen, todo = set(), list(starts)
    while todo:
        c = todo.pop()
        if c in seen or c in solid or not link(c, c):
            continue
        seen.add(c)
        x, y = c
        for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if n not in seen and link(c, n):
                todo.append(n)
    pieces = {}
    for c, piece in solid.items():
        pieces.setdefault(piece, []).append(c)
    out = []
    for piece, cells in pieces.items():
        if not any(n in seen and link(c, n) for c in cells
                   for n in ((c[0] + 1, c[1]), (c[0] - 1, c[1]), (c[0], c[1] + 1), (c[0], c[1] - 1))):
            out.append(piece)
    return out


def _grid_of(put, cs, pieces, pitch):
    """Islands on a grid `pitch` squares apart (an aisle round each), the pieces in turn."""
    xs = sorted({x for x, _ in cs})
    ys = sorted({y for _, y in cs})
    n = 0
    for y in range(min(ys) + 2, max(ys) - 1, pitch):
        for x in range(min(xs) + 2, max(xs) - 1, pitch):
            role, orient = pieces[n % len(pieces)]
            if put(role, x, y, orient):
                n += 1


# Vanilla's produce: islands four long and two deep, crates back to back or a row of stands, a
# walkway two wide round each, a scale by some of them.
ISLANDS = ["crates", "crates", "stands", "crates", "stands"]


def _produce(put, cs) -> None:
    xs, ys = sorted({x for x, _ in cs}), sorted({y for _, y in cs})
    n = 0
    for y in range(ys[0] + 2, ys[-1] - 1, 4):
        for x in range(xs[0] + 2, xs[-1] - 1, 7):
            if not {(x + k, y + j) for k in range(4) for j in (0, 1)} <= cs:
                continue
            kind = ISLANDS[n % len(ISLANDS)]
            for k in range(4):
                if kind == "stands":
                    put("gs_produce_stand", x + k, y, "W")
                else:
                    put("shop_bin", x + k, y, "S")
                    put("shop_bin", x + k, y + 1, "N")
            if n % 6 == 1 and (x + 4, y) in cs:
                put("gs_scale", x + 4, y, "N")
            n += 1


def _aisles(put, cs, front, mix, ends, walled=None):
    """Long runs of back-to-back fittings running in from the front, the game's way: two
    squares of fitting and an aisle of two (a run every 4 squares across), each run one
    fitting from `mix` in turn, a promotion (`ends`) at each end. A run along y is the
    fitting facing E beside the one facing W; along x, facing S over facing N."""
    along_y, firsts, t0, t1 = _runs(cs, front, walled)
    n = 0
    for k, s in enumerate(firsts):
        role = mix[k % len(mix)]
        both = {"W", "E"} if along_y else {"N", "S"}
        one = not both <= set(C.FURNITURE[role])          # (it faces one way only: both rows do)
        step = 1 if len(C.FURNITURE[role].get("W" if along_y else "N", {})) == 1 else 2
        laid = []
        # (where the floor is narrower than the block - the neck of an L - a way past both ends)
        here = [y if along_y else x for x, y in cs if s <= (x if along_y else y) <= s + 1]
        lo, hi = (max(t0, min(here) + 2), min(t1, max(here) - 2)) if here else (t0, t1)
        for t in range(lo, hi - step + 2, step):
            if along_y:
                ok = put(role, s, t, "W" if one else "E") and put(role, s + 1, t, "W")
            else:
                ok = put(role, t, s, "N" if one else "S") and put(role, t, s + 1, "N")
            if ok:
                laid.append(t)
        if laid:
            for t in (min(laid) - 1, max(laid) + step):
                piece = ends[n % len(ends)]
                x, y = (s, t) if along_y else (t, s)
                if put(piece, x, y, "N" if "N" in C.FURNITURE[piece] else next(iter(C.FURNITURE[piece]))):
                    n += 1


def _runs(cs, front, walled=None):
    """Where _aisles lays a block's runs: (along_y, each run's first line - the run is
    that line and the next -, the first and last square along a run)."""
    xs = [x for x, _ in cs]
    ys = [y for _, y in cs]
    along_y = front in ("N", "S")
    lo_a, hi_a = (min(xs), max(xs)) if along_y else (min(ys), max(ys))
    lo_r, hi_r = (min(ys), max(ys)) if along_y else (min(xs), max(xs))
    # from a lined wall, its fittings and
    # an aisle of two before a run (3); from an open edge one, the neighbor's aisle adding
    # to it; and at a run's ends a promotion as well (4 from a wall, 2 from an open edge)
    lo_side, hi_side = ("W", "E") if along_y else ("N", "S")
    lo_t_side, hi_t_side = ("N", "S") if along_y else ("W", "E")

    def edge_walled(side, k, axis_a):
        return walled is not None and any(walled(c, side) for c in cs
                                          if (c[0] if axis_a == along_y else c[1]) == k)
    m_lo = 3 if edge_walled(lo_side, lo_a, True) else 1
    m_hi = 3 if edge_walled(hi_side, hi_a, True) else 1
    t_lo = 4 if edge_walled(lo_t_side, lo_r, False) else 2
    t_hi = 4 if edge_walled(hi_t_side, hi_r, False) else 2
    room_for = (hi_a - m_hi) - (lo_a + m_lo) + 1
    runs = max(0, (room_for + 2) // 4)
    first = lo_a + m_lo + (room_for - (4 * runs - 2)) // 2
    return along_y, list(range(first, first + 4 * runs, 4)), lo_r + t_lo, hi_r - t_hi
