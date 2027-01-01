"""The Russian interior profile channel (knoxbuild/ru_interiors.py)."""
import random
import re
import unittest
from dataclasses import replace
from unittest import mock

from knoxbuild import catalog, layout, ru_interiors
from knoxbuild.layout import build_building
from knoxbuild.layout.core import ROOM_STYLE
from knoxbuild.profile import BuildingProfile
from knoxbuild.settings import Settings
from knoxbuild.ru_interiors import InteriorProfile
from knoxbuild.tbx import render_tbx
from tools.survey_interior_roles import survey


def _profile():
    return BuildingProfile.infer({}, "house", 0.3, 80.0, 2, 7)


def _roles(interior):
    roles = set()
    for rooms in interior.wishlists.values():
        for wish in rooms.values():
            roles.update(role for role, _chance in wish.get("add", ()))
            roles.update(wish.get("drop", ()))
            for old, new in wish.get("swap", {}).items():
                roles.update((old, new))
    return roles


class RuInteriorsTests(unittest.TestCase):
    def test_validate_drops_unknown_roles(self):
        profile = InteriorProfile(wishlists={"flat": {"living": {
            "add": [("no_such_role", 0.5), ("sofa", 0.5)],
            "drop": ["no_such_role", "sofa"],
            "swap": {"no_such_role": "sofa", "sofa": "no_such_role"}}}})
        with self.assertLogs("knoxbuild.ru_interiors", level="INFO") as logs:
            wish = ru_interiors.validate(profile).wishlists["flat"]["living"]
        self.assertEqual(wish, {"add": [("sofa", 0.5)], "drop": ["sofa"],
                                "swap": {}})
        self.assertEqual(len(logs.records), 4)
        # the input is not changed
        self.assertEqual(len(profile.wishlists["flat"]["living"]["add"]), 2)

    def test_no_mod_profile_has_no_mod_roles(self):
        self.assertFalse({r for r in _roles(ru_interiors.ru_interior(False))
                          if r.startswith("rus_")})
        self.assertFalse({r for r in ru_interiors.ru_interior(False).placement
                          if r.startswith("rus_")})

    def test_non_russian_profile_is_untouched(self):
        # Lowest level: the build.py wiring is ru_interiors.attach_interior, and
        # it hands any non-Russian profile back as the very same object, so
        # nothing downstream of BuildingProfile can differ from before.
        profile = _profile()
        self.assertIsNone(profile.interior)
        for region in (None, "gb", "cn", "us"):
            self.assertIs(ru_interiors.attach_interior(profile, region, True), profile)
            self.assertIsNone(profile.interior)

    def test_russian_building_gets_the_profile(self):
        profile = _profile()
        for has_mod in (False, True):
            got = ru_interiors.attach_interior(profile, "ru", has_mod)
            self.assertIsInstance(got.interior, InteriorProfile)
        self.assertIsNone(profile.interior)


def _kitchen_floors(text):
    return set(re.findall(r'<room Name="kitchen"[^>]*? Floor="(\d+)"', text))


def _built(kind, w, h, levels, interior, **fields):
    profile = replace(BuildingProfile.infer({}, kind, 0.3, 300.0, levels, 5),
                      interior=interior, **fields)
    b = build_building(w, h, levels=levels, kind=kind, seed=4, street="S",
                       profile=profile)
    return render_tbx(b, "t")


class FloorTests(unittest.TestCase):
    def test_floor_for_returns_default_without_a_profile(self):
        self.assertEqual(ru_interiors.floor_for(None, "kitchen", 99), 99)
        self.assertEqual(ru_interiors.floor_for(InteriorProfile(), "kitchen", 99), 99)

    def test_russian_kitchen_and_hall_get_lino(self):
        profile = ru_interiors.ru_interior(False)
        for kind in ("kitchen", "hall"):
            self.assertEqual(ru_interiors.floor_for(profile, kind, 99), catalog.FLOOR_LINO)
        for kind in ("livingroom", "bedroom", "kidsbedroom"):
            self.assertEqual(ru_interiors.floor_for(profile, kind, 99), catalog.FLOOR_WOOD)
        self.assertEqual(ru_interiors.floor_for(profile, "bathroom", 99),
                         catalog.FLOOR_TILE_PALE)

    def test_floor_keys_are_room_kinds(self):
        self.assertLessEqual(set(ru_interiors.ru_interior(True).floors), set(ROOM_STYLE))

    def test_empty_or_absent_interior_profile_changes_no_bytes(self):
        for kind, w, h, levels in (("apartment", 24, 10, 3), ("house", 14, 10, 2)):
            none = _built(kind, w, h, levels, None)
            self.assertEqual(none, _built(kind, w, h, levels, InteriorProfile()))
            ru = _built(kind, w, h, levels, ru_interiors.ru_interior(False))
            self.assertNotEqual(none, ru)
            self.assertEqual(_kitchen_floors(ru), {str(catalog.FLOOR_LINO)})
            self.assertNotEqual(_kitchen_floors(none), _kitchen_floors(ru))


def _wishlist(profile, building, room, pieces=None, seed=1):
    pieces = list(layout.ROOM_STYLE[room][2] if pieces is None else pieces)
    return ru_interiors.apply_wishlist(profile, building, room, pieces, random.Random(seed))


class WishlistTests(unittest.TestCase):
    def test_apply_wishlist_is_a_no_op_without_a_profile(self):
        pieces = ["sofa", "shag_rug", "tv"]
        # no profile, an empty one, or no table for the building or room kind
        for profile, building, room in (
                (None, "apartment", "livingroom"),
                (InteriorProfile(), "apartment", "livingroom"),
                (ru_interiors.ru_interior(False), "garage", "livingroom"),
                (ru_interiors.ru_interior(False), "apartment", "no_such_room")):
            rng = random.Random(1)
            before = rng.getstate()
            out = ru_interiors.apply_wishlist(profile, building, room, pieces, rng)
            self.assertIs(out, pieces)
            self.assertEqual(out, ["sofa", "shag_rug", "tv"])
            self.assertEqual(rng.getstate(), before)

    def test_russian_flat_living_room_asks_for_a_wall_unit_and_sofa_bed(self):
        # The survey has no sofa_bed and no wall unit: sofa_6 (the old-fashioned
        # sofa) and a wardrobe stand in for them.
        profile = ru_interiors.validate(ru_interiors.ru_interior(False))
        out = _wishlist(profile, "apartment", "livingroom")
        self.assertIn("wardrobe_oak", out)
        self.assertIn("sofa_6", out)
        self.assertNotIn("sofa", out)
        self.assertNotIn("shag_rug", out)
        self.assertEqual(out, _wishlist(profile, "apartment", "livingroom"))

    def test_russian_flat_rooms_get_their_things(self):
        profile = ru_interiors.validate(ru_interiors.ru_interior(False))
        self.assertIn("wall_cabinet", _wishlist(profile, "apartment", "kitchen"))
        self.assertIn("coat_rack", _wishlist(profile, "apartment", "hall"))
        for seed in range(20):
            if "hamper" in _wishlist(profile, "apartment", "bathroom", seed=seed):
                break
        else:
            self.fail("no flat bathroom ever asks for a hamper")
        # A washer asked for in a flat's bathroom never landed (0 of 525), so none is asked for.
        self.assertFalse(any("washer" in _wishlist(profile, "apartment", "bathroom", seed=seed)
                             for seed in range(20)))
        # And the table and stools are placed, not only asked for: in a room with floor
        # for them (no profile puts none in a kitchen).
        ru = ru_interiors.ru_interior(False)
        placed = [_furnished("apartment", "kitchen", 5, 3, ru, seed) for seed in range(1, 21)]
        self.assertGreaterEqual(sum("round_table" in roles for roles in placed), 16)
        self.assertGreaterEqual(sum("chair" in roles for roles in placed), 16)
        self.assertFalse(any("table" in roles for roles in placed))     # the low table read as a worktop
        self.assertFalse(any("table" in _furnished("apartment", "kitchen", 5, 3, None, seed)
                             for seed in range(1, 21)))

    def test_no_mod_flat_wishlist_uses_only_catalog_roles(self):
        profile = ru_interiors.ru_interior(False)
        self.assertTrue(profile.wishlists["apartment"])
        self.assertLessEqual(_roles(profile), set(catalog.FURNITURE))

    def test_the_iron_stove_needs_the_mod(self):
        stoves = {"rus_stove_iron_0", "rus_stove_iron_1", "rus_stove_iron_2"}
        self.assertFalse(_roles(ru_interiors.ru_interior(False)) & stoves)
        with_mod = ru_interiors.ru_interior(True)
        self.assertTrue(_roles(with_mod) & stoves)
        self.assertLessEqual(_roles(with_mod), set(catalog.FURNITURE))
        self.assertFalse(_roles(replace(with_mod, wishlists={
            "apartment": with_mod.wishlists["apartment"]})) & stoves)

    def test_a_house_has_a_bed_a_table_and_chairs(self):
        profile = ru_interiors.validate(ru_interiors.ru_interior(True))
        self.assertIn("bed_plain", _wishlist(profile, "house", "bedroom"))
        living = set()
        for seed in range(20):
            living |= set(_wishlist(profile, "house", "livingroom", seed=seed))
        self.assertTrue({"table", "chair", "rus_stove_iron_0"} <= living, living)

    def test_russian_house_main_room_has_a_stove_when_the_mod_is_on(self):
        # The main room is the living room, or the open-plan room a small house has.
        def stoves(has_mod, room):
            wish = ru_interiors.ru_interior(has_mod).wishlists["house"][room]
            return {r for r, _c in wish["add"] if r.startswith("rus_stove_iron_")}
        for room in ("livingroom", "openplan"):
            self.assertTrue(stoves(True, room), room)
            self.assertFalse(stoves(False, room), room)

    def test_the_iron_stove_stands_in_a_corner_of_a_house(self):
        ru = ru_interiors.validate(ru_interiors.ru_interior(True))
        stoves = 0
        for seed in range(1, 9):
            b = _flats(seed, ru, kind="house", w=14, h=10, levels=2)
            for room_kind in ("livingroom", "kitchen", "openplan"):
                for room, walls in _placed(b, "rus_stove_iron", room_kind):
                    stoves += 1
                    self.assertGreaterEqual(len(walls), 2, (room_kind, walls))
        self.assertGreater(stoves, 3)

    def test_russian_house_entrance_hall_gets_a_coat_rack(self):
        # No porch room kind exists: the hall by the front door is the vestibule.
        # The survey found no bench role, so none is asked for.
        ru = ru_interiors.validate(ru_interiors.ru_interior(True))
        self.assertIn("coat_rack", _wishlist(ru, "house", "hall"))
        self.assertFalse({r for r in _roles(ru) if "bench" in r})
        racks = 0
        for seed in range(1, 7):
            b = _flats(seed, ru, kind="house", w=14, h=10, levels=2)
            racks += len({id(r) for r, _w in _placed(b, "coat_rack", "hall")})
        self.assertGreater(racks, 0)

    def test_a_house_without_the_mod_names_no_mod_role(self):
        self.assertNotIn("rus_", _built("house", 14, 10, 2, ru_interiors.ru_interior(False)))

    def test_a_room_too_small_for_a_piece_still_builds(self):
        wish = {"add": [(r, 1.0) for r in ("sofa", "table", "bar_stool", "fridge", "bath",
                                           "wardrobe_oak", "double_bed")] * 6}
        profile = InteriorProfile(wishlists={k: {r: wish for r in ("kitchen", "livingroom", "hall")}
                                             for k in ("apartment", "house")})
        room = layout.Room(0, 0, 1, 1, kind="kitchen", unit=1)      # four tiles
        plan = layout.Plan(3, 3, rooms=[room], grid=[[1] * 3 for _ in range(3)],
                           kind="apartment",
                           profile=replace(BuildingProfile.infer({}, "apartment", 0.3, 300.0, 1, 5),
                                           interior=profile))
        layout._furnish(plan, random.Random(1))
        self.assertTrue(plan.furniture)
        for kind, w, h in (("apartment", 8, 6), ("house", 8, 6)):
            self.assertIn("<", _built(kind, w, h, 1, profile))


    def test_wishlists_change_a_russian_build_and_only_a_russian_one(self):
        for kind, w, h, levels in (("apartment", 24, 10, 3), ("house", 14, 10, 2)):
            ru = ru_interiors.ru_interior(False)
            self.assertNotEqual(_built(kind, w, h, levels, ru),
                                _built(kind, w, h, levels, replace(ru, wishlists={})))
            self.assertEqual(_built(kind, w, h, levels, None),
                             _built(kind, w, h, levels, InteriorProfile()))


def _flats(seed, interior, kind="apartment", w=24, h=10, levels=3):
    profile = replace(BuildingProfile.infer({}, kind, 0.3, 300.0, levels, 5), interior=interior)
    return build_building(w, h, levels=levels, kind=kind, seed=seed, street="S",
                          profile=profile)


def _placed(building, role, room_kind):
    """(room, touching walls) for each piece of `role` (a name prefix: the
    building's one-wood pass renames wardrobe_oak) standing in a `room_kind`."""
    from knoxbuild.layout.furnishing import _cells_for
    for st in building.storeys:
        for r, x, y, o in st.furniture:
            idx = st.grid[y][x]
            if not r.startswith(role) or not idx or st.rooms[idx - 1].kind != room_kind:
                continue
            cells = _cells_for(r, x, y, o)
            walls = {side for cx, cy in cells
                     for side, (dx, dy) in (("N", (0, -1)), ("S", (0, 1)),
                                            ("W", (-1, 0)), ("E", (1, 0)))
                     if not (0 <= cy + dy < st.height and 0 <= cx + dx < st.width)
                     or st.grid[cy + dy][cx + dx] != idx}
            yield st.rooms[idx - 1], walls


class PlacementTests(unittest.TestCase):
    def test_placement_for_is_none_without_a_profile(self):
        for profile in (None, InteriorProfile()):
            for role in ("wardrobe_oak", "stove", "coat_rack"):
                self.assertIsNone(ru_interiors.placement_for(profile, role))
        ru = ru_interiors.validate(ru_interiors.ru_interior(True))
        self.assertEqual(ru_interiors.placement_for(ru, "wardrobe_oak"), {"wall": "long"})
        self.assertEqual(ru_interiors.placement_for(ru, "stove"), {"wall": "corner"})
        self.assertEqual(ru_interiors.placement_for(ru, "rus_stove_iron_0"), {"wall": "corner"})
        self.assertEqual(ru_interiors.placement_for(ru, "coat_rack"), {"wall": "entry"})
        self.assertEqual(ru_interiors.placement_for(ru, "sofa_6"), {"wall": "any"})
        no_mod = ru_interiors.validate(ru_interiors.ru_interior(False))
        self.assertIsNone(ru_interiors.placement_for(no_mod, "rus_stove_iron_0"))

    def test_every_room_the_mod_adds_a_stove_to_has_a_corner_rule(self):
        for room, role, _chance in ru_interiors.RU_MOD_ADDS:
            if "stove" in role:
                self.assertIn(room, ru_interiors.PLACEMENT_ROOMS["corner"], role)

    def test_wall_unit_sits_on_the_long_wall(self):
        ru = ru_interiors.validate(ru_interiors.ru_interior(False))
        seen = 0
        for seed in range(1, 9):
            for room, walls in _placed(_flats(seed, ru), "wardrobe", "livingroom"):
                if min(room.w, room.h) < 3 or max(room.w, room.h) < 4:
                    continue
                seen += 1
                long_walls = {"N", "S"} if room.w > room.h else {"W", "E"}
                if room.w == room.h:
                    long_walls = {"N", "S", "W", "E"}
                self.assertTrue(walls & long_walls, (room.w, room.h, walls))
        self.assertGreater(seen, 0)

    def test_wall_unit_and_coat_rack_are_placed_in_small_flats(self):
        ru = ru_interiors.validate(ru_interiors.ru_interior(True))
        living = halls = n_living = n_halls = 0
        for seed in range(1, 9):
            b = _flats(seed, ru)
            living += len({id(r) for r, _w in _placed(b, "wardrobe", "livingroom")})
            halls += len({id(r) for r, _w in _placed(b, "coat_rack", "hall")})
            for st in b.storeys:
                n_living += sum(1 for r in st.rooms if r.kind == "livingroom" and r.unit)
                n_halls += sum(1 for r in st.rooms if r.kind == "hall" and r.unit)
        # Measured over these seeds: 23 of 27 living rooms (85%) and 15 of 15
        # halls; none of either before the rules (0 of 27, 0 of 15).
        self.assertGreaterEqual(living / n_living, 0.7, (living, n_living))
        self.assertGreaterEqual(halls / n_halls, 0.8, (halls, n_halls))

    def test_no_placement_rules_change_no_bytes(self):
        ru = ru_interiors.ru_interior(False)
        bare = replace(ru, placement={})
        for kind, w, h, levels in (("apartment", 24, 10, 3), ("house", 14, 10, 2)):
            self.assertNotEqual(_built(kind, w, h, levels, ru), _built(kind, w, h, levels, bare))
        self.assertEqual(_built("apartment", 24, 10, 3, None),
                         _built("apartment", 24, 10, 3, InteriorProfile(placement={})))


def _flat_reach(plan):
    """{unit: (rooms of the flat, rooms the flood fill from its entrance reaches)}.
    The entrance is a room of the flat with a door or open passage to a room
    that is not part of it (the landing, or the outdoors); rooms join through
    doors and open edges."""
    from knoxbuild.layout.access import door_sides
    from knoxbuild.layout.openings import _room_at

    def at(p):
        return _room_at(plan, *p) or None
    links, outside = {}, {}
    for edge in (*plan.doors, *plan.open_edge):
        a, b = (at(p) for p in door_sides(edge))
        for me, other in ((a, b), (b, a)):
            if me and (not other or plan.rooms[other - 1].unit != plan.rooms[me - 1].unit):
                outside.setdefault(plan.rooms[me - 1].unit, set()).add(me)
            elif me and other:
                links.setdefault(me, set()).add(other)
    out = {}
    for unit in {r.unit for r in plan.rooms if r.unit}:
        members = {i for i, r in enumerate(plan.rooms, 1) if r.unit == unit}
        seen, todo = set(), list(outside.get(unit, ()) & members)
        while todo:
            i = todo.pop()
            if i not in seen:
                seen.add(i)
                todo.extend(links.get(i, ()))
        out[unit] = (members, seen)
    return out


def _flat_tiles(plan, unit):
    """(kitchen tile counts, WC rooms, other bathrooms, bedrooms) of a flat."""
    tiles = {}
    for row in plan.grid:
        for i in row:
            if i:
                tiles[i] = tiles.get(i, 0) + 1
    rooms = [(r, tiles.get(i, 0)) for i, r in enumerate(plan.rooms, 1) if r.unit == unit]
    return ([n for r, n in rooms if r.kind == "kitchen"],
            [r for r, _ in rooms if r.kind == "bathroom" and r.wc],
            [r for r, _ in rooms if r.kind == "bathroom" and not r.wc],
            [r for r, _ in rooms if r.kind in ("bedroom", "kidsbedroom")])


def _block(seed, interior, w=24, h=10, levels=5):
    """A block as build.py makes a Russian one: the sections layout, whose
    flats replan_flats cuts, and loggias from nine storeys."""
    tall = levels >= 9
    profile = replace(BuildingProfile.infer({}, "apartment", 0.3, 300.0, levels, 5),
                      interior=interior, apartment_balconies=tall, street_balconies=tall)
    return build_building(w, h, levels=levels, kind="apartment", seed=seed, street="S",
                          profile=profile, settings=Settings(apartment_layout="auto"))


# The blocks the flat plan tests look at: (levels, footprints, seeds).
BLOCKS = ((5, ((24, 10), (36, 12), (48, 12), (30, 14)), (1, 2)),
          (9, ((36, 12), (48, 12)), (1,)), (14, ((36, 12), (48, 12)), (1,)))
_RU_BLOCKS = {}


def _ru_blocks(want):
    """The Russian blocks of BLOCKS with `want` storeys, built once: (key, building)."""
    ru = ru_interiors.validate(ru_interiors.ru_interior(False))
    for levels, shapes, seeds in BLOCKS:
        for (w, h), seed in ((s, n) for s in shapes for n in seeds):
            if levels == want:
                key = levels, w, h, seed
                if key not in _RU_BLOCKS:
                    _RU_BLOCKS[key] = _block(seed, ru, w, h, levels)
                yield key, _RU_BLOCKS[key]


class FlatPlanTests(unittest.TestCase):
    def test_plan_rules_are_empty_without_a_profile(self):
        for profile in (None, InteriorProfile()):
            for series in (None, "khrushchyovka", "tower"):
                self.assertEqual(ru_interiors.plan_rules_for(profile, series), {})
        ru = ru_interiors.validate(ru_interiors.ru_interior(False))
        self.assertEqual(ru_interiors.plan_rules_for(ru, None), {})
        self.assertEqual(ru_interiors.plan_rules_for(ru, "no_such_series"), {})
        khr = ru_interiors.plan_rules_for(ru, "khrushchyovka")
        self.assertEqual(set(khr), {"kitchen_tiles", "kitchen_fallback", "separate_wc", "walkthrough",
                                    "rooms"})
        self.assertEqual(khr["kitchen_tiles"], (8, 10))
        self.assertEqual(khr["kitchen_fallback"], (5, 6))
        self.assertFalse(khr["separate_wc"])
        self.assertTrue(khr["walkthrough"])
        brezh = ru_interiors.plan_rules_for(ru, "brezhnevka")
        self.assertEqual(brezh["kitchen_tiles"], (9, 12))
        self.assertFalse(brezh["separate_wc"])
        self.assertFalse(brezh["walkthrough"])
        tower = ru_interiors.plan_rules_for(ru, "tower")
        self.assertEqual(tower["kitchen_tiles"], (9, 12))
        self.assertFalse(tower["separate_wc"])
        # a copy: changing it does not change the profile
        khr["rooms"] = (9, 9)
        self.assertNotEqual(ru_interiors.plan_rules_for(ru, "khrushchyovka")["rooms"], (9, 9))

    def test_khrushchyovka_flat_has_a_small_separate_kitchen_and_one_bathroom(self):
        # A flat passes when its kitchen is 5 to 6 tiles and it has one combined
        # bathroom and no WC room. Flats that fall back to the old plan fail.
        good = total = roomy = 0
        for _, building in _ru_blocks(5):
            plan = building.storeys[1]
            for unit in {r.unit for r in plan.rooms if r.unit}:
                kitchens, wcs, baths, _ = _flat_tiles(plan, unit)
                total += 1
                good += (len(kitchens) == 1 and 5 <= kitchens[0] <= 10
                         and len(wcs) == 0 and len(baths) == 1)
                roomy += len(kitchens) == 1 and 8 <= kitchens[0] <= 10
        self.assertGreater(total, 30)
        self.assertGreaterEqual(good / total, 0.8, (good, total))
        self.assertGreaterEqual(roomy / total, 0.6, (roomy, total))

    def test_a_tiny_flat_keeps_a_bedroom_and_a_kitchen(self):
        # Too small for a living room, a flat is a hall, a bathroom, a kitchen and a
        # bedroom, not a one-room studio with no kitchen.
        tiny = 0
        plans = [plan for _, building in _ru_blocks(5) for plan in building.storeys]
        for plan in plans:
            for unit in {r.unit for r in plan.rooms if r.unit}:
                kitchens, _wcs, baths, beds = _flat_tiles(plan, unit)
                size = sum(1 for row in plan.grid for i in row
                           if i and plan.rooms[i - 1].unit == unit)
                if size < 30:
                    tiny += 1
                    self.assertEqual(len(kitchens), 1, (unit, size))
                    self.assertTrue(beds, (unit, size))
                    self.assertEqual(len(baths), 1, (unit, size))
        self.assertGreater(tiny, 2)

    def test_series_rules_shape_the_flats(self):
        ru = ru_interiors.validate(ru_interiors.ru_interior(False))
        for levels, series in ((9, "brezhnevka"), (14, "tower")):
            rules = ru_interiors.plan_rules_for(ru, series)
            lo, hi = rules["kitchen_tiles"]
            seen = total = 0
            for _, building in _ru_blocks(levels):
                plan = building.storeys[1]
                for unit in {r.unit for r in plan.rooms if r.unit}:
                    kitchens, wcs, baths, _ = _flat_tiles(plan, unit)
                    total += 1
                    if len(kitchens) == 1 and lo <= kitchens[0] <= hi:
                        seen += 1
                        self.assertEqual(len(wcs), 1 if rules["separate_wc"] else 0)
                        self.assertEqual(len(baths), 1)
            self.assertGreaterEqual(seen / total, 0.7, (series, seen, total))

    def test_every_room_of_every_flat_is_reachable(self):
        flats = 0
        for levels in (5, 9, 14):
            for key, building in _ru_blocks(levels):
                for plan in building.storeys:
                    for unit, (members, seen) in _flat_reach(plan).items():
                        flats += 1
                        self.assertEqual(members, seen, (key, unit))
        self.assertGreater(flats, 150)

    def test_a_thirty_tile_flat_is_a_hall_bathroom_kitchen_and_bedroom(self):
        from knoxbuild.layout import Plan, Room
        from knoxbuild.layout.flat_planning import replan_flats

        def thirty():
            plan = Plan(9, 8, rooms=[Room(1, 1, 6, 5, kind="openplan", unit=1)],
                        doors=[(3, 1, "N")], private_flats=True)
            plan.grid = [[int(1 <= x <= 6 and 1 <= y <= 5) for x in range(9)]
                         for y in range(8)]
            return plan

        rules = ru_interiors.plan_rules_for(
            ru_interiors.validate(ru_interiors.ru_interior(False)), "khrushchyovka")
        old, new = thirty(), thirty()
        replan_flats(old, set())
        replan_flats(new, set(), rules=rules)
        self.assertNotIn("kitchen", [r.kind for r in old.rooms])
        kinds = sorted(r.kind for r in new.rooms)
        self.assertEqual(kinds, ["bathroom", "bedroom", "hall", "kitchen"])
        self.assertFalse(any(r.wc for r in new.rooms))
        (members, seen), = _flat_reach(new).values()
        self.assertEqual(members, seen)
        self.assertGreater(len(members), 1)

    def test_no_plan_rules_change_no_bytes(self):
        ru = ru_interiors.ru_interior(False)
        bare = replace(ru, plan_rules={})
        def text(interior, levels=5):
            return render_tbx(_block(2, interior, 36, 12, levels), "t")
        self.assertNotEqual(text(ru), text(bare))
        self.assertEqual(text(None), text(InteriorProfile(plan_rules={})))
        self.assertEqual(text(None, 9), text(InteriorProfile(), 9))


def _room_roles(plan):
    """{room index (1-based): roles furnishing put in it}."""
    out = {}
    for r, x, y, _o in plan.furniture:
        out.setdefault(plan.grid[y][x], []).append(r)
    return out


class FlatBathroomTests(unittest.TestCase):
    def test_a_flat_has_one_bathroom_with_a_tub_and_no_wc_room(self):
        rooms = tubs = toilets = 0
        for levels in (5, 9, 14):
            for _, building in _ru_blocks(levels):
                for plan in building.storeys:
                    roles = _room_roles(plan)
                    for i, r in enumerate(plan.rooms, 1):
                        self.assertFalse(r.wc)
                        if r.kind == "bathroom" and r.unit:
                            rooms += 1
                            tubs += "bath" in roles.get(i, ())
                            toilets += "toilet" in roles.get(i, ())
                            self.assertNotIn("shower", roles.get(i, ()))
        self.assertGreater(rooms, 100)
        self.assertEqual(tubs, rooms)
        self.assertGreaterEqual(toilets / rooms, 0.8, (toilets, rooms))

    def test_a_flat_without_a_wc_keeps_the_toilet_in_its_bathroom(self):
        toilets = rooms = 0
        for _, building in _ru_blocks(14):         # towers: one combined bathroom
            for plan in building.storeys:
                roles = _room_roles(plan)
                for i, r in enumerate(plan.rooms, 1):
                    if r.kind == "bathroom" and r.unit and not r.wc:
                        rooms += 1
                        toilets += "toilet" in roles.get(i, ())
        self.assertGreater(rooms, 50)
        self.assertGreaterEqual(toilets / rooms, 0.8, (toilets, rooms))

    def test_a_khrushchyovka_bedroom_opens_off_the_living_room(self):
        from knoxbuild.layout.access import door_sides
        from knoxbuild.layout.openings import _room_at

        through = flats = 0
        for _, building in _ru_blocks(5):
            for plan in building.storeys:
                links = {}
                for edge in (*plan.doors, *plan.open_edge):
                    a, b = (_room_at(plan, *p) or None for p in door_sides(edge))
                    if a and b:
                        links.setdefault(a, set()).add(b)
                        links.setdefault(b, set()).add(a)
                for unit in {r.unit for r in plan.rooms if r.unit}:
                    members = {i: r for i, r in enumerate(plan.rooms, 1) if r.unit == unit}
                    beds = [i for i, r in members.items() if r.kind in ("bedroom", "kidsbedroom")]
                    if not beds:
                        continue
                    flats += 1
                    through += any(links.get(i) and all(
                        members[j].kind == "livingroom" for j in links[i] if j in members)
                        for i in beds)
        self.assertGreater(flats, 30)
        self.assertGreaterEqual(through / flats, 0.9, (through, flats))


def _kitchens(levels=(5, 9, 14)):
    """(tiles, roles) of every flat kitchen of the BLOCKS builds."""
    for want in levels:
        for _, building in _ru_blocks(want):
            for plan in building.storeys:
                tiles = {}
                for row in plan.grid:
                    for i in row:
                        if i:
                            tiles[i] = tiles.get(i, 0) + 1
                roles = _room_roles(plan)
                for i, r in enumerate(plan.rooms, 1):
                    if r.kind == "kitchen" and r.unit:
                        yield tiles[i], roles.get(i, [])


def _share(kitchens, prefix):
    return sum(any(prefix in role for role in roles) for _t, roles in kitchens) / len(kitchens)


class KitchenEquipmentTests(unittest.TestCase):
    def test_a_small_kitchen_has_a_sink_a_stove_and_a_fridge(self):
        # Kitchens of six tiles or fewer, BLOCKS builds (331). Before
        # _kitchen_corner: sink 3%, stove 89%, fridge 56%. After: sink 92%, stove
        # 89%, fridge 79%.
        small = [k for k in _kitchens() if k[0] <= 6]
        self.assertGreater(len(small), 30)     # most kitchens are bigger now
        self.assertGreaterEqual(_share(small, "sink"), 0.8)
        self.assertGreaterEqual(_share(small, "stove"), 0.75)     # 80% since the roomy kitchens
        self.assertGreaterEqual(_share(small, "fridge"), 0.6)     # 66% since the roomy kitchens

    def test_a_roomy_kitchen_has_the_run_the_cabinets_and_a_table(self):
        # Nine tiles and up, the size the series rules now ask for: 100% fridge, stove
        # and wall cabinets, 90% table in BLOCKS builds.
        roomy = [k for k in _kitchens() if k[0] >= 9]
        self.assertGreater(len(roomy), 150)
        for role in ("fridge", "stove"):
            self.assertGreaterEqual(_share(roomy, role), 0.9, role)
        self.assertGreaterEqual(_share(roomy, "wall_cabinet"), 0.8)
        self.assertGreaterEqual(_share(roomy, "round_table"), 0.85)
        self.assertGreaterEqual(_share(roomy, "chair"), 0.85)


    def test_a_kitchen_has_a_small_table_with_chairs_facing_it(self):
        # The table is a real (high, round) table, not the low `table` that read as a
        # worktop; its chairs stand on opposite sides and face it.
        tables = seated = chairs_ok = pairs = 0
        for levels in (5, 9):
            for _, building in _ru_blocks(levels):
                for plan in building.storeys:
                    for i, room in enumerate(plan.rooms, 1):
                        if room.kind != "kitchen" or not room.unit:
                            continue
                        mine = [f for f in plan.furniture if plan.grid[f[2]][f[1]] == i]
                        self.assertNotIn("table", [f[0] for f in mine])
                        for role, x, y, _o in mine:
                            if role != "round_table":
                                continue
                            tables += 1
                            near = [f for f in mine if f[0] == "chair"
                                    and abs(f[1] - x) + abs(f[2] - y) == 1]
                            seated += bool(near)
                            for _r, cx, cy, orient in near:
                                side = {(-1, 0): "W", (1, 0): "E", (0, -1): "N",
                                        (0, 1): "S"}[(cx - x, cy - y)]
                                pairs += 1
                                chairs_ok += orient == layout.furnishing._facing("chair", side)
        self.assertGreater(tables, 100)
        self.assertGreaterEqual(seated / tables, 0.8, (seated, tables))
        self.assertGreaterEqual(chairs_ok / pairs, 0.9, (chairs_ok, pairs))
        self.assertGreater(pairs, tables)       # most tables have two


class SurveyTests(unittest.TestCase):
    def test_survey_finds_a_known_role(self):
        r = survey(["stove", "zzz_nothing"])
        self.assertIn("stove", r["stove"])
        self.assertIn("rus_stove_iron_0", r["stove"])
        self.assertEqual(r["zzz_nothing"], [])


def _furnished(kind, room_kind, w, h, interior, seed=1):
    """The roles furnishing puts in one room of a building of `kind`."""
    room = layout.Room(0, 0, w - 1, h - 1, kind=room_kind)
    profile = replace(BuildingProfile.infer({}, kind, 0.3, 300.0, 1, 5), interior=interior)
    plan = layout.Plan(w, h, rooms=[room], grid=[[1] * w for _ in range(h)], kind=kind,
                       profile=profile)
    layout._furnish(plan, random.Random(seed))
    return [f[0] for f in plan.furniture]


def _over_seeds(kind, room_kind, w, h, interior, seeds=range(1, 7)):
    return [_furnished(kind, room_kind, w, h, interior, s) for s in seeds]


# The roles the table for each type is allowed to name, by the survey's
# "Interiors" section. No blackboard, workbench, tyre, scale, queue rail or
# bench role exists, and school_desk is a wall clock.
_NOT_FOUND = {"blackboard", "workbench", "tyres", "tires", "scale", "bench", "school_desk",
              "radio", "sofa_bed", "samovar"}


class ShopSchoolClinicOfficeGarageTests(unittest.TestCase):
    ru = ru_interiors.validate(ru_interiors.ru_interior(False))

    def test_no_not_found_role_is_named(self):
        for building in ("shop", "retail", "school", "medical", "civic", "garage"):
            for wish in self.ru.wishlists[building].values():
                named = {r for r, _c in wish["add"]} | set(wish["drop"]) | set(wish["swap"].values())
                self.assertFalse(named & _NOT_FOUND, (building, named))

    def test_russian_shop_has_a_counter_shelves_and_no_vending_machine(self):
        for building in ("shop", "retail"):
            for room_kind in ("conveniencestore", "grocery"):
                base = _furnished(building, room_kind, 14, 10, None)
                ru = _furnished(building, room_kind, 14, 10, self.ru)
                self.assertTrue({"vending", "vending_snacks"} & set(base) or room_kind == "grocery")
                self.assertFalse({"vending", "vending_snacks"} & set(ru), (building, room_kind))
                self.assertTrue([r for r in ru if r.startswith("shop_counter")], ru)
                self.assertTrue([r for r in ru if r.startswith("shop_shelf")], ru)
                self.assertFalse([r for r in ru if r.startswith("shop_fridge")], ru)

    def test_russian_classroom_has_desks_a_board_and_a_portrait(self):
        base = _furnished("school", "classroom", 8, 6, None)
        ru = _furnished("school", "classroom", 8, 6, self.ru)
        self.assertGreaterEqual(ru.count("dining_table"), 2)      # the two-seat desks
        self.assertGreaterEqual(ru.count("chair"), 4)
        self.assertIn("whiteboard", ru)                             # the only board there is
        self.assertTrue([r for r in ru if r.startswith("poster_")], ru)
        self.assertFalse([r for r in base if r.startswith("poster_")], base)
        self.assertIn("clock", ru)
        self.assertNotIn("school_desk", ru)

    def test_russian_clinic_waiting_areas_have_chairs_along_the_walls(self):
        for room_kind, w, h in (("lobby", 6, 5), ("hall", 8, 3), ("clinic", 7, 6)):
            base = sum(r.count("chair") for r in _over_seeds("medical", room_kind, w, h, None))
            ru = sum(r.count("chair") for r in _over_seeds("medical", room_kind, w, h, self.ru))
            self.assertGreater(ru, base, room_kind)
        # the reception counter the lobby has anyway
        for roles in _over_seeds("medical", "lobby", 6, 5, self.ru):
            self.assertIn("shop_counter", roles)

    def test_russian_office_has_heavy_desks_cabinets_a_wall_item_and_a_plant(self):
        light = {"desk", "desk_long_pale"}
        base = _over_seeds("civic", "office", 8, 6, None)
        ru = _over_seeds("civic", "office", 8, 6, self.ru)
        self.assertTrue(any(light & set(roles) for roles in base))
        for roles in ru:
            self.assertFalse(light & set(roles), roles)
            self.assertTrue({"desk_dark", "desk_long"} & set(roles), roles)
        self.assertGreater(sum(r.count("filing_cabinet") + r.count("filing_cabinet_pale")
                               for r in ru),
                           sum(r.count("filing_cabinet") + r.count("filing_cabinet_pale")
                               for r in base))
        self.assertTrue(any(r.startswith("poster_") for roles in ru for r in roles))
        self.assertTrue(all("plant" in roles for roles in ru))

    def test_russian_garage_has_shelves_and_crates_and_no_filing_cabinets(self):
        base = _over_seeds("garage", "garage", 4, 5, None)
        ru = _over_seeds("garage", "garage", 4, 5, self.ru)
        self.assertTrue(any("filing_cabinet" in roles for roles in base))
        for roles in ru:
            self.assertNotIn("filing_cabinet", roles)
        flat = {r for roles in ru for r in roles}
        self.assertTrue({"shelf", "metal_rack"} <= flat, flat)
        self.assertTrue({"crate", "box_battered"} & flat, flat)

    def test_unlisted_ru_kinds_build_as_before(self):
        # A hotel is a block of flats with hotel rooms, a church a church: neither
        # has a table, so the profile changes nothing in either.
        ru = ru_interiors.ru_interior(False)
        for kind, w, h, levels, extra in (("church", 14, 12, 1, {}),
                                          ("apartment", 24, 10, 3, {"hotel": True})):
            profile = replace(BuildingProfile.infer({}, kind, 0.3, 300.0, levels, 5))
            texts = [render_tbx(build_building(w, h, levels=levels, kind=kind, seed=4, street="S",
                                               profile=replace(profile, interior=i), **extra), "t")
                     for i in (None, ru)]
            self.assertEqual(texts[0], texts[1], kind)

    def test_ru_floors_leave_other_building_kinds_alone(self):
        # Halls of a castle, a barn or a factory are not somebody's hallway, and a
        # station's bathroom is not a flat's: floors apply to homes and the kinds
        # with a table of their own only.
        floors = replace(ru_interiors.ru_interior(False), wishlists={}, plan_rules={},
                         placement={})
        for kind, w, h, levels in (("police", 18, 12, 1), ("fire", 18, 12, 1),
                                   ("military", 18, 12, 1), ("castle", 24, 20, 2),
                                   ("barn", 16, 12, 1), ("industrial", 24, 16, 1),
                                   ("church", 14, 12, 1), ("church", 20, 16, 1),
                                   ("library", 20, 14, 1), ("restaurant", 16, 12, 1)):
            for seed in (1, 2, 3, 4, 5, 6):
                texts = [render_tbx(build_building(
                    w, h, levels=levels, kind=kind, seed=seed, street="S",
                    profile=replace(BuildingProfile.infer({}, kind, 0.3, 300.0, levels, 5),
                                    interior=i)), "t") for i in (None, floors)]
                self.assertEqual(texts[0], texts[1], (kind, w, h, seed))

    def test_other_regions_keep_their_own_furnishing(self):
        # No profile, or an empty one, changes no bytes in any of the five types.
        for kind, w, h, levels in (("shop", 14, 10, 1), ("school", 24, 16, 2), ("medical", 20, 14, 1),
                                   ("civic", 20, 12, 2), ("garage", 6, 7, 1)):
            self.assertEqual(_built(kind, w, h, levels, None),
                             _built(kind, w, h, levels, InteriorProfile()), kind)


class WallTests(unittest.TestCase):
    def _walls(self, text, room):
        """The West tile of the interior wall set each `room` kind is finished in."""
        entries = re.findall(r'<tile_entry category="[^"]*">(.*?)</tile_entry>', text, re.S)
        west = [re.search(r'enum="West" tile="([^"]*)"', e) for e in entries]
        return {west[int(i) - 1].group(1) if west[int(i) - 1] else None
                for i in re.findall(rf'<room Name="{room}" [^>]*?InteriorWall="(\d+)"', text)}

    def test_wall_for_is_none_without_a_profile_or_a_kind(self):
        self.assertIsNone(ru_interiors.wall_for(None, "kitchen", "s"))
        self.assertIsNone(ru_interiors.wall_for(ru_interiors.ru_interior(True), "bathroom", "s"))
        self.assertIsNone(ru_interiors.wall_for(ru_interiors.ru_interior(False), "kitchen", "s"))
        self.assertIsNone(ru_interiors.wall_for(ru_interiors.ru_interior(False), "livingroom", "s"))

    def test_wall_for_is_stable_and_shared_by_a_prefix(self):
        ru = ru_interiors.ru_interior(True)
        self.assertEqual(ru_interiors.wall_for(ru, "bedroom", "f1"),
                         ru_interiors.wall_for(ru, "livingroom", "f1"))
        self.assertEqual(ru_interiors.wall_for(ru, "kitchen", "f1"),
                         ru_interiors.wall_for(ru, "hall", "f1"))

    def test_flats_get_wallpaper_and_a_panelled_kitchen(self):
        text = _built("apartment", 24, 12, 5, ru_interiors.ru_interior(True))
        self.assertTrue(self._walls(text, "kitchen"), text[:200])
        for tile in self._walls(text, "kitchen"):
            self.assertTrue(tile.startswith("podjezd_walls_loz"), tile)
        for tile in self._walls(text, "bedroom"):
            self.assertTrue(tile.startswith("RUS_Interior_Walls_2"), tile)

    def test_no_mod_never_emits_project_russia_wall_sheets(self):
        for kind, w, h, levels in (("apartment", 24, 12, 5), ("house", 14, 10, 2)):
            text = _built(kind, w, h, levels, ru_interiors.ru_interior(False))
            self.assertFalse(catalog.uses_project_russia(text.encode("utf-8")), kind)

    def test_bathroom_walls_are_left_as_they_were(self):
        ru, base = (_built("apartment", 24, 12, 5, i)
                    for i in (ru_interiors.ru_interior(True), None))
        for tile in self._walls(ru, "bathroom"):
            self.assertFalse(str(tile).startswith(("podjezd", "RUS_Interior")), tile)

    def test_a_lamp_or_plant_beside_a_ru_wall_stays(self):
        """Counting the mod's wall sheets as structure took every lamp and
        plant off their squares, and saved no wall."""
        from knoxbuild import buildtiles
        house = buildtiles.Building(1, 1, {}, [], [], [buildtiles.Floor([[0]])])
        for wall in ("RUS_Walls_house_08_1", "RUS_Exterior_Walls_22_0",
                     "podjezd_walls_outside_1_1", "location_trailer_01_3"):
            for prop in ("lighting_outdoor_01_2", "f_bushes_1_0"):
                stack = {(0, 0): [("walls_north", wall), ("wall_furniture_nw", prop)]}
                with mock.patch.object(buildtiles, "level_layers", return_value=stack):
                    self.assertEqual(buildtiles.compose_lots([(house, 0, 0, 0)])[(0, 0, 0)],
                                     [wall, prop])

    def test_workers_propagate_mod_tile_flags_across_spawn(self):
        from knoxbuild import build as B
        from knoxbuild.layout import furnishing as F
        saved = (list(F._ERIKA_ALLOWED), list(F._MELOS_ALLOWED), list(F._PROJECT_RUSSIA_ALLOWED))
        w = B.Workers()
        try:
            F.use_mod_tiles(False)
            F.use_project_russia_tiles(False)
            pool = w.start(1)
            self.assertEqual(pool.submit(B._worker_tile_flags).result(), (False, False, False))
            F.use_project_russia_tiles(True)
            pool2 = w.start(1)
            self.assertIsNot(pool2, pool)
            self.assertEqual(pool2.submit(B._worker_tile_flags).result(), (False, False, True))
        finally:
            w.close()
            F._ERIKA_ALLOWED[:] = saved[0]
            F._ERIKA.clear()
            F._MELOS_ALLOWED[:] = saved[1]
            F._MELOS.clear()
            F._PROJECT_RUSSIA_ALLOWED[:] = saved[2]
            F._PROJECT_RUSSIA.clear()


if __name__ == "__main__":
    unittest.main()
