"""The Russian interior profile channel (knoxbuild/ru_interiors.py)."""
import random
import re
import unittest
from dataclasses import replace

from knoxbuild import catalog, layout, ru_interiors
from knoxbuild.layout import build_building
from knoxbuild.layout.core import ROOM_STYLE
from knoxbuild.profile import BuildingProfile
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

    def test_non_russian_build_is_byte_identical(self):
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
        self.assertIn("bar_stool", _wishlist(profile, "apartment", "kitchen"))
        self.assertIn("coat_rack", _wishlist(profile, "apartment", "hall"))
        for seed in range(20):
            if "washer" in _wishlist(profile, "apartment", "bathroom", seed=seed):
                break
        else:
            self.fail("no flat bathroom ever asks for a washer")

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


class SurveyTests(unittest.TestCase):
    def test_survey_finds_a_known_role(self):
        r = survey(["stove", "zzz_nothing"])
        self.assertIn("stove", r["stove"])
        self.assertIn("rus_stove_iron_0", r["stove"])
        self.assertEqual(r["zzz_nothing"], [])


if __name__ == "__main__":
    unittest.main()
