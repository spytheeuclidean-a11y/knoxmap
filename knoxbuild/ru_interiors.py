"""Russian interiors: the profile that rides on BuildingProfile.interior.

Every role named here must be a key of catalog.FURNITURE, and validate()
drops the ones that are not. Wishlist keys are Plan.kind values ("apartment",
"house") and room kinds; roles come from the "Interiors" survey in
docs/RUSSIA_TILE_SURVEY.md, with stand-ins where it found none.
"""
from __future__ import annotations

import logging
import random
from dataclasses import dataclass, field, replace

from . import catalog, personas

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class InteriorProfile:
    # room kind -> floor entry from catalog.FLOOR_*
    floors: dict[str, int] = field(default_factory=dict)
    # building kind -> room kind -> {"add": [(role, chance)], "drop": [role],
    # "swap": {old: new}}, the shape knoxbuild/personas.py uses
    wishlists: dict[str, dict[str, dict]] = field(default_factory=dict)
    plan_rules: dict = field(default_factory=dict)
    placement: dict = field(default_factory=dict)
    # room kind -> name prefix of the RUS_INTERIOR_WALLS sets it is finished in
    walls: dict[str, str] = field(default_factory=dict)


def ru_interior(has_mod: bool) -> InteriorProfile:
    """The Russian interior profile; roles of the Project Russia mod (rus_*)
    are named only when has_mod."""
    wishlists = {b: {r: {k: v.copy() for k, v in wish.items()} for r, wish in rooms.items()}
                 for b, rooms in RU_WISHLISTS.items()}
    if has_mod:
        for room, role, chance in RU_MOD_ADDS:
            wishlists["house"][room]["add"].append((role, chance))
    return InteriorProfile(floors=dict(RU_FLOORS), wishlists=wishlists,
                           walls=dict(RU_WALLS) if has_mod else {},
                           plan_rules={s: dict(r) for s, r in RU_PLAN_RULES.items()},
                           placement={r: dict(v) for r, v in RU_PLACEMENT.items()
                                      if has_mod or not r.startswith("rus_")})


# Flat plans by series (regional.ru_series). kitchen_tiles: the separate
# kitchen's size in tiles, a tile being a metre, so m2: about 6 in the first
# series, up to 9 in the later ones. separate_wc: a WC room apart from the
# bathroom, else one combined room. walkthrough: a bedroom that opens off the
# living room. rooms: habitable rooms (living room and bedrooms) per flat.
RU_PLAN_RULES = {
    "khrushchyovka": {"kitchen_tiles": (8, 10), "kitchen_fallback": (5, 6), "separate_wc": False,
                      "walkthrough": True, "rooms": (1, 3)},
    "brezhnevka": {"kitchen_tiles": (9, 12), "kitchen_fallback": (6, 9), "separate_wc": False,
                   "walkthrough": False, "rooms": (1, 4)},
    "tower": {"kitchen_tiles": (9, 12), "kitchen_fallback": (6, 9), "separate_wc": False,
              "walkthrough": False, "rooms": (1, 3)},
}


# Lino in the working rooms, parquet in the rooms, small tile in the bathroom.
RU_FLOORS = {
    "kitchen": catalog.FLOOR_LINO,
    "hall": catalog.FLOOR_LINO,
    "livingroom": catalog.FLOOR_WOOD,
    "bedroom": catalog.FLOOR_WOOD,
    "kidsbedroom": catalog.FLOOR_WOOD,
    "bathroom": catalog.FLOOR_TILE_PALE,
}


# Wallpaper in the rooms, a painted shoulder-height panel in the kitchen and the
# hall; the bathroom keeps its wall (RUS_Walls_house_03, the ceramic tile, is a
# loose sheet with no door or window pieces). Matched by set-name prefix against
# catalog.RUS_INTERIOR_WALLS, so without the mod no room gets one.
_PAPER, _PANEL = "RUS_Interior_Walls_2", "podjezd_walls_loz"
RU_WALLS = {"livingroom": _PAPER, "bedroom": _PAPER, "kidsbedroom": _PAPER,
            "openplan": _PAPER, "kitchen": _PANEL, "hall": _PANEL}


# Wishlists: what a Russian home asks for beyond the generic one (the shape
# personas.py uses). The survey found no sofa-bed, wall unit, shoe rack or jar,
# so sofa_6 (the old-fashioned sofa persona "classic" uses), a wardrobe, a plain
# shelf and boxes stand in. A chance of 1.0 is certain. Not rendered: the
# stand-ins are picked by name and by what the personas already use them for.
RU_WISHLISTS = {
    "apartment": {
        "livingroom": {"add": [("wardrobe_oak", 1.0), ("clock", 0.4), ("rug_wide", 0.3)],
                       "drop": [], "swap": {"sofa": "sofa_6", "shag_rug": "rug"}},
        "kitchen": {"add": [("sofa_6", 0.6), ("wall_cabinet", 1.0), ("clock", 0.3)],
                    "drop": [], "swap": {}},
        "bathroom": {"add": [("hamper", 0.4)], "drop": [], "swap": {"shower": "bath"}},
        "hall": {"add": [("coat_rack", 1.0), ("shelf", 0.5)], "drop": ["plant"], "swap": {}},
        "bedroom": {"add": [("nightstand", 0.7), ("clock", 0.4), ("rug", 0.4)],
                    "drop": [], "swap": {}},
        "storage": {"add": [("box", 0.9), ("box_battered", 0.7), ("crate", 0.5),
                            ("metal_rack", 0.4)], "drop": [], "swap": {}},
    },
    "house": {
        "livingroom": {"add": [("table", 0.8), ("chair", 0.8), ("chair", 0.6)],
                       "drop": [], "swap": {"shag_rug": "rug"}},
        "kitchen": {"add": [("table", 0.7), ("chair", 0.7), ("chair", 0.5),
                            ("shelf", 0.5)], "drop": [], "swap": {}},
        "bedroom": {"add": [("nightstand", 0.5), ("rug", 0.5)],
                    "drop": [], "swap": {"double_bed": "bed_plain"}},
        "hall": {"add": [("coat_rack", 1.0), ("shelf", 0.5)], "drop": [], "swap": {}},
        # a small house's main room is one open-plan room; only the mod adds to it
        "openplan": {"add": [], "drop": [], "swap": {}},
    },
}
# Shops, schools, clinics, offices and garages: keyed by Plan.kind, as for homes,
# then by room kind. These are applied by the paths that furnish them
# (layout/furnishing.py, interiors.furnish_store and furnish_office), never by
# a home's for_household. A shop's spec lists (wall, back, front) go through the
# same table: a Russian shop has shelves behind the counter and no vending
# machine or open cooler. The survey found no blackboard, workbench, tyre,
# scale, queue rail or bench role: a portrait is a poster, a bench a chair, and
# school_desk is a wall clock, not a desk.
_RU_SHOP = {"add": [], "drop": ["vending", "vending_snacks"],
            "swap": {"shop_fridge": "shop_shelf", "shop_freezer": "shop_shelf_white"}}
RU_WISHLISTS["shop"] = {r: _RU_SHOP for r in (
    "grocery", "conveniencestore", "generalstore", "liquorstore")}
RU_WISHLISTS["retail"] = RU_WISHLISTS["shop"]
RU_WISHLISTS["school"] = {
    "classroom": {"add": [("poster_0", 1.0), ("clock", 0.6)], "drop": [], "swap": {}},
}
RU_WISHLISTS["medical"] = {
    "lobby": {"add": [("chair", 1.0), ("chair", 1.0), ("chair", 0.7)], "drop": [], "swap": {}},
    "hall": {"add": [("chair", 1.0), ("chair", 0.8)], "drop": [], "swap": {}},
    "clinic": {"add": [("chair", 1.0), ("chair", 0.7)], "drop": [], "swap": {}},
    "medical": {"add": [("chair", 1.0), ("chair", 0.7)], "drop": [], "swap": {}},
}
RU_WISHLISTS["civic"] = {
    "office": {"add": [("filing_cabinet", 1.0), ("filing_cabinet", 0.6), ("poster_1", 0.8),
                       ("plant", 0.6)],
               "drop": [], "swap": {}},
    # not a room: the desks furnish_office picks from, heavy ones only
    "office_desks": {"add": [], "drop": ["desk", "desk_long_pale"], "swap": {}},
}
RU_WISHLISTS["garage"] = {
    "garage": {"add": [("shelf", 1.0), ("crate", 0.8), ("box_battered", 0.8),
                       ("metal_rack", 0.6)],
               "drop": ["filing_cabinet"], "swap": {}},
}
# The mod's iron stove in the main room or the kitchen, and the woodpile beside
# it: (house room, role, chance). Named only when Project Russia is installed.
RU_MOD_ADDS = (
    ("livingroom", "rus_stove_iron_0", 0.5),
    ("livingroom", "rus_woodpile_0", 0.35),
    ("openplan", "rus_stove_iron_0", 0.5),
    ("openplan", "rus_woodpile_0", 0.35),
    ("kitchen", "rus_stove_iron_1", 0.3),
    ("kitchen", "rus_woodpile_1", 0.25),
)


# Where a piece goes: the wall unit stand-in on the long wall of the living
# room, the stove in a corner of the kitchen or main room, the coat rack by the
# hall's way in, the kitchen's table and stools wherever the floor has room.
# Roles not in catalog.FURNITURE are dropped by validate().
RU_PLACEMENT = {
    "wardrobe_oak": {"wall": "long"},
    "stove": {"wall": "corner"},
    "rus_stove_iron_0": {"wall": "corner"},
    "rus_stove_iron_1": {"wall": "corner"},
    "rus_stove_iron_2": {"wall": "corner"},
    "coat_rack": {"wall": "entry"},
    "table": {"wall": "any"},
    "bar_stool": {"wall": "any"},
    "sofa_6": {"wall": "any"},
    "round_table": {"wall": "any"},
    "chair": {"wall": "any"},
}
# The room kinds each kind of wall applies to; the same role elsewhere (a
# persona's oak wardrobe in a bedroom) keeps the furnisher's own choice.
# "any" is a piece with no wall of its own that may stand in the walkway's
# sleeve, which in a six-tile kitchen is all of the floor the stove leaves.
PLACEMENT_ROOMS = {"long": ("livingroom",), "corner": ("kitchen", "livingroom", "openplan"),
                   "entry": ("hall",), "any": ("kitchen",)}


def plan_rules_for(profile: object | None, series: str | None) -> dict:
    """The flat plan rules of a series (see RU_PLAN_RULES), as a copy, or {}
    with no profile, no series or no table for it."""
    rules = getattr(profile, "plan_rules", {}).get(series) if series else None
    return dict(rules) if rules else {}


def placement_for(profile: object | None, role: str) -> dict | None:
    """{"wall": "long" | "corner" | "entry"} for a role the profile places, else
    None (also with no profile, or an empty table)."""
    rule = getattr(profile, "placement", {}).get(role)
    return dict(rule) if rule else None


def apply_wishlist(profile: object | None, building_kind: str, room_kind: str,
                   pieces: list[str], rng: random.Random) -> list[str]:
    """`pieces` as the profile asks for this building and room kind. Returns
    `pieces` itself, with no draw from `rng`, when there is no profile or no
    table for the kind, so every other build is unchanged."""
    wish = getattr(profile, "wishlists", {}).get(building_kind, {}).get(room_kind)
    return personas.apply_part(pieces, wish, rng) if wish else pieces


def floor_for(profile: object | None, kind: str, default: int) -> int:
    """The profile's floor for a room kind, or `default`. The values are
    catalog.FLOOR_* constants, which are tile-table indexes in every .tbx."""
    return default if profile is None else profile.floors.get(kind, default)


def wall_for(profile: object | None, kind: str, seed: object) -> dict | None:
    """The interior wall entry the profile finishes a room kind in, or None.
    Kinds with the same prefix draw the same set for one `seed`, so a flat's
    living room and bedroom are papered alike."""
    prefix = getattr(profile, "walls", {}).get(kind)
    pool = [e["entry"] for e in catalog.RUS_INTERIOR_WALLS if prefix and e["name"].startswith(prefix)]
    return random.Random(f"{seed}:{prefix}").choice(pool) if pool else None


def attach_interior(profile, region: str | None, has_mod: bool):
    """The profile as build.py uses it: a Russian building gets the interior
    profile, any other region keeps its own profile untouched."""
    if region != "ru":
        return profile
    return replace(profile, interior=validate(ru_interior(has_mod)))


def validate(profile: InteriorProfile) -> InteriorProfile:
    """A copy without any role that is not in catalog.FURNITURE; each removal
    is logged."""
    def ok(role: str, where: str) -> bool:
        if role in catalog.FURNITURE:
            return True
        log.info("ru interior: dropping unknown role %r (%s)", role, where)
        return False

    wishlists = {}
    for kind, rooms in profile.wishlists.items():
        wishlists[kind] = {}
        for room, wish in rooms.items():
            where = f"{kind}/{room}"
            wishlists[kind][room] = {
                "add": [(r, c) for r, c in wish.get("add", ()) if ok(r, where)],
                "drop": [r for r in wish.get("drop", ()) if ok(r, where)],
                "swap": {o: n for o, n in wish.get("swap", {}).items()
                         if ok(o, where) and ok(n, where)},
            }
    placement = {r: v for r, v in profile.placement.items() if ok(r, "placement")}
    return replace(profile, wishlists=wishlists, placement=placement)
