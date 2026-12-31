"""Russian private plots: deep, fenced solid, a shed far back (spec step 4)."""
import hashlib
import unittest
from unittest import mock

from generator import pz_colors as C
from generator.rendering import infill
from generator.rendering.infill import _back_sheds
from knoxbuild import yards
from knoxbuild.yards import RU_YARD_DEPTH, yard_plan
from tests.test_gb_back import terrace
from tests.test_gb_boundaries import front_runs, street
from tests.test_infill import PROJ, polys, row
from tests.test_infill import street as road


def _h(obj):
    return hashlib.sha1(repr(obj).encode()).hexdigest()[:16]


def back_fences(fences):
    return [f for f in fences if not all(y == 28 for _x, y in f[0])]


class RussianYards(unittest.TestCase):
    def test_back_fence_is_tall_and_nearly_universal(self):
        plans = [yard_plan(6 + 10 * n, 6 + 7 * n, region="ru") for n in range(200)]
        styles = [p[0] for p in plans]
        self.assertTrue(set(styles) <= {"tall_wooden", "short_wooden"}, set(styles))
        self.assertTrue(0.6 < styles.count("tall_wooden") / len(styles) < 0.8)
        self.assertGreaterEqual(sum(p[1] for p in plans) / len(plans), 0.95)

    def test_garden_is_deep(self):
        self.assertEqual(RU_YARD_DEPTH, 24)
        fences, *_ = street("ru")
        backs = back_fences(fences)
        self.assertTrue(backs)
        # The back wall is at y = 14; a plot runs back to y = 14 - depth at most.
        depths = [14 - min(y for _x, y in f[0]) for f in backs]
        self.assertGreater(min(depths), 9)                   # deeper than the default 9
        self.assertLessEqual(max(depths), RU_YARD_DEPTH)

    def test_front_is_a_solid_fence_with_a_gate(self):
        fences, ground, _veg = street("ru")
        runs = front_runs(fences)
        self.assertEqual({r[1] for r in runs}, {"tall_wooden"})
        fenced = {x for pts, *_ in runs for x in range(min(p[0] for p in pts),
                                                         max(p[0] for p in pts))}
        for n in range(8):                                   # none open-plan, all gated
            bx = 4 + 13 * n
            span = range(bx - 2, bx + 8)
            self.assertTrue(fenced & set(span), f"house {n} has a front fence")
            # Where the path or drive meets the pavement the fence has a gap.
            gap = {x for x in span if tuple(ground[27, x]) != tuple(C.MEDIUM_GRASS)}
            self.assertTrue(gap, f"house {n} has a way through")
            self.assertFalse(gap & fenced)

    def test_garden_depth_is_read_from_the_constant(self):
        def depth(f):
            return 14 - min(y for _x, y in f[0])
        default = max(map(depth, back_fences(street(None)[0])))
        self.assertLessEqual(default, 9)
        with mock.patch.object(yards, "RU_YARD_DEPTH", 7):
            self.assertLessEqual(max(map(depth, back_fences(street("ru")[0]))), 7)

    def test_extras_wait_for_the_overhaul(self):
        # The catalog has the woodpile and greenhouse tiles since the tile survey
        # (docs/RUSSIA_TILE_SURVEY.md), but no yard uses them until overhaul step 9.
        from knoxbuild import catalog
        self.assertIn("rus_woodpile_0", catalog.RUS_FURNITURE)
        self.assertTrue(catalog.RUS_OBJECTS["rus_greenhouse_wall"])
        self.assertFalse(hasattr(yards, "RU_EXTRAS_SHARE"))


class RussianSheds(unittest.TestCase):
    def sheds(self, houses, country):
        return polys(_back_sheds({"road_minor": [road()]}, [], houses, PROJ, country=country))

    def houses(self):                            # 7 x 6 m: 42 m2, spaced out
        return row(40, 14, 18, 7, 156, 162) + row(40, 14, 18, 7, 120, 126)

    def test_sheds_are_bigger_and_further_back(self):
        houses = self.houses()
        sheds = self.sheds(houses, "RU")
        self.assertGreater(len(sheds), len(houses) / 2)
        near = [s for s in sheds if s.bounds[1] > 150]       # the row behind the street
        self.assertTrue(near)
        for s in near:
            self.assertGreaterEqual(s.bounds[1] - 162, 8 - 0.01)
            self.assertLessEqual(s.bounds[1] - 162, 14 + 0.01)
            self.assertGreaterEqual(s.bounds[2] - s.bounds[0], 3 - 0.01)
        self.assertGreater(max(s.bounds[2] - s.bounds[0] for s in sheds), 3.5)

    def test_the_setback_is_metres_at_two_metres_a_tile(self):
        from shapely.geometry import Polygon
        from generator.rendering.projection import Projector
        proj2 = Projector.build(35.90, -84.00, 35.92, -83.97, 2.0)
        made = _back_sheds({"road_minor": [road()]}, [], self.houses(), proj2, country="RU")
        near = [Polygon([proj2.to_px(la, lo) for la, lo in f.geometry]) for f in made]
        near = [p for p in near if p.bounds[1] * 2 > 150]
        self.assertTrue(near)
        for p in near:
            # 2 m a tile: the gap behind the 162 m back wall, in metres
            self.assertLessEqual(p.bounds[1] * 2 - 162, 14 + 2.01)

    def test_most_houses_get_one(self):
        houses = row(40, 14, 18, 7, 156, 162)
        self.assertGreater(len(self.sheds(houses, "RU")), 7)
        self.assertEqual(len(self.sheds(houses, "BY")), len(self.sheds(houses, "RU")))
        self.assertEqual(self.sheds(houses, None), [])       # 42 m2 is under the default floor

    def test_country_codes_match_roads(self):
        from generator.rendering import infill, roads
        self.assertIs(infill.RU_COUNTRIES, roads.RU_COUNTRIES)


class Unchanged(unittest.TestCase):
    """Values recorded before the Russian branches went in. The streets again on
    2026-12-31: no tree is planted near a wall any more (1.8.8.1), and what is
    dressed after a tree left out draws other numbers."""

    def test_gb_and_default_unchanged(self):
        self.assertEqual(_h([yard_plan(6 + 10 * n, 6 + 7 * n) for n in range(12)]),
                         "551cc3af65194d0f")
        self.assertEqual(_h([yard_plan(6 + 10 * n, 6 + 7 * n, "gb") for n in range(12)]),
                         "914b9010bc6ca999")
        for region in ("gb", None):
            for alley in (False, True):
                f, g, v = street(region, alley=alley)
                self.assertEqual(
                    hashlib.sha1(repr(f).encode() + g.tobytes() + v.tobytes()).hexdigest()[:16],
                    STREETS[(region, alley)], (region, alley))
        # Sheds are shapely floats, which differ between machines, so a pinned
        # digest is not portable. Instead: wrecking the Russian numbers must not
        # move a British or default shed.
        def sheds(country):
            return [p.bounds for p in polys(_back_sheds(
                {"road_minor": [road()]}, [], terrace(), PROJ, country=country))]
        before = {c: sheds(c) for c in ("GB", None)}
        with mock.patch.multiple(infill, RU_SHED_HOUSE_M2=(0.0, 1e9), RU_SHED_SHARE=100,
                                 RU_SHED_SIZE_M=((9.0, 9.0), (9.0, 9.0)),
                                 RU_SHED_SETBACKS=(1, 1, 1)):
            for country in ("GB", None):
                self.assertEqual(sheds(country), before[country], country)


STREETS = {("gb", False): "e9c61fc9d72f3fd5", ("gb", True): "7f7e3621de335eed",
           (None, False): "952b13c6aa7ff94b", (None, True): "dc0702f0c115eabf"}


if __name__ == "__main__":
    unittest.main()
