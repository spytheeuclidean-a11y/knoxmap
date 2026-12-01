"""The Russian interior profile channel (knoxbuild/ru_interiors.py)."""
import re
import unittest
from dataclasses import replace

from knoxbuild import catalog, ru_interiors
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


class SurveyTests(unittest.TestCase):
    def test_survey_finds_a_known_role(self):
        r = survey(["stove", "zzz_nothing"])
        self.assertIn("stove", r["stove"])
        self.assertIn("rus_stove_iron_0", r["stove"])
        self.assertEqual(r["zzz_nothing"], [])


if __name__ == "__main__":
    unittest.main()
