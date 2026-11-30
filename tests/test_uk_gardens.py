"""The British layout's back gardens (knoxbuild/uk/garden_layout.py and gardens.py)."""
import importlib.util
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from generator import pz_colors as C
from knoxbuild.uk import garden_layout as L, gardens as G

ORTOOLS = importlib.util.find_spec("ortools") is not None


def garden(w=12, h=16, key="a", form="semi", trees=()):
    """A garden w x h south of its house, the back door in the middle."""
    shape = (h + 6, w)
    house, grass = np.zeros(shape, bool), np.zeros(shape, bool)
    house[:6] = True
    grass[6:] = True
    t = np.zeros(shape, bool)
    for x, y in trees:
        t[y, x] = True
    return {"key": key, "origin": (100, 200), "area": w * h, "form": form, "garden": grass, "house": house,
            "paved": np.zeros(shape, bool), "trees": t, "doors": [(w // 2, 6)]}


class Tables(unittest.TestCase):
    def test_every_zone_of_every_type_is_one_that_can_be_placed_and_dressed(self):
        for name, t in L.TABLES["types"].items():
            for zone in t["zones"]:
                self.assertIn(zone, L.TABLES["zones"], name)
        for rule in L.TABLES["choose"]:
            self.assertTrue(set(rule["weights"]) <= set(L.TABLES["types"]))

    def test_a_type_suits_its_garden(self):
        for k in range(60):
            self.assertIn(L.choose_type(garden(4, 10, str(k))), {"terrace_yard", "low_maint", "neglected", "new_build"})
            self.assertNotEqual(L.choose_type(garden(40, 40, str(k))), "terrace_yard")

    def test_the_same_house_gets_the_same_type(self):
        self.assertEqual(L.choose_type(garden(key="x")), L.choose_type(garden(key="x")))


@unittest.skipUnless(ORTOOLS, "needs OR-Tools")
class Laying(unittest.TestCase):
    def test_every_type_lays_out_without_overlap(self):
        for kind in L.TABLES["types"]:
            g = garden(16, 24, kind, trees=[(3, 12), (9, 20)])
            plan = L.layout(g, kind)
            taken = np.zeros(g["garden"].shape, int)
            for _zone, x, y, w, h in plan.zones:
                taken[y:y + h, x:x + w] += 1
            self.assertLessEqual(taken.max(), 1, kind)
            self.assertFalse((taken > 0)[~g["garden"]].any(), kind)
            self.assertFalse((taken > 0)[g["trees"]].any(), kind)
            for zone, (_least, most, _w) in L.TABLES["types"][kind]["zones"].items():
                n = sum(z[0] == zone for z in plan.zones)
                self.assertLessEqual(n, most, (kind, zone))
            self.assertTrue(((plan.ground > 0) == g["garden"]).all(), kind)

    def test_the_patio_is_at_the_door_and_nothing_else_in_the_doorway(self):
        plan = L.layout(garden(14, 20, "b"), "ornamental")
        for zone, x, y, w, h in plan.zones:
            at_door = x - 1 <= 7 < x + w + 1 and y - 1 <= 6 < y + h + 1
            self.assertTrue(zone in ("patio", "yard") or not at_door or
                            L.TABLES["zones"][zone]["at"] == "bed", (zone, x, y))
        self.assertIn("patio", [z[0] for z in plan.zones])

    def test_the_same_every_time(self):
        a, b = (L.layout(garden(14, 20, "c"), "family") for _ in range(2))
        self.assertEqual(a.zones, b.zones)
        self.assertTrue((a.ground == b.ground).all())

    def test_a_garden_bigger_than_the_model_takes(self):
        g = garden(50, 60, "d")
        plan = L.layout(g, "large")
        self.assertEqual(plan.ground.shape, g["garden"].shape)

    def test_dressed_only_inside_the_garden_and_never_on_the_doorstep(self):
        for kind in L.TABLES["types"]:
            g = garden(16, 24, kind)
            ground, veg, pieces = G.dress(L.layout(g, kind), g)
            at = [(t[0] - 100, t[1] - 200) for piece in pieces for t in piece]
            self.assertEqual(len(at), len(set(at)), kind)          # one piece a square
            self.assertNotIn((8, 6), at)
            for x, y in at + [(x - 100, y - 200) for x, y in list(ground) + list(veg)]:
                self.assertTrue(g["garden"][y, x], kind)
            self.assertEqual({t[3] for p in pieces for t in p} - {G.LAYER}, set())

    def test_the_second_time_comes_from_the_cache(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(G, "_cache_path", lambda: os.path.join(d, "c", "plans.json")):
            first = G.plans_for([garden(key="e")])
            with mock.patch.object(L, "layout", side_effect=AssertionError("solved again")):
                again = G.plans_for([garden(key="e")])
            self.assertEqual(first[0].zones, again[0].zones)
            self.assertTrue((first[0].ground == again[0].ground).all())


class Finding(unittest.TestCase):
    def setUp(self):
        self.ground = np.zeros((60, 60, 3), np.uint8)
        self.ground[:] = C.MEDIUM_GRASS
        self.veg = np.zeros((60, 60, 3), np.uint8)
        plot = np.zeros((60, 60), int)
        plot[10:55, 10:30], plot[10:55, 30:50] = 1, 2
        yy = np.mgrid[0:60, 0:60][0]
        self.plots = SimpleNamespace(shape=(60, 60), plot=plot, street=yy < 5, to_street=np.maximum(0, yy - 4.0))
        self.occupied = np.zeros((60, 60), bool)
        self.occupied[18:28, 14:26] = True
        self.rows = [{"file": "x.tbx", "kind": "house", "tile_x": 14, "tile_y": 18, "width": 12, "height": 10}]

    def find(self):
        with mock.patch.object(G.yards, "_outside_doors", lambda *_a: [(6, 10, 6, 9), (6, -1, 6, 0)]):
            return G.gardens_of(self.plots, self.rows, "", self.occupied, self.ground, self.veg)

    def test_the_back_of_its_own_plot(self):
        g, = self.find()
        x, y = g["origin"]
        ys, xs = np.nonzero(g["garden"])
        self.assertEqual((xs.min() + x, xs.max() + x, ys.max() + y), (10, 29, 54))
        self.assertGreaterEqual(ys.min() + y, 23)                     # behind the middle of the house
        self.assertEqual(g["doors"], [(20 - x, 28 - y)])              # the back door, not the front
        self.assertEqual(g["form"], "detached")

    def test_nothing_for_a_shop_or_a_house_off_any_plot(self):
        self.rows[0]["kind"] = "shop"
        self.assertEqual(self.find(), [])
        self.rows[0]["kind"] = "house"
        self.plots.plot[:] = 0
        self.assertEqual(self.find(), [])

    def test_without_a_plan_it_stays_lawn(self):
        before = self.ground.copy()
        with mock.patch.object(G, "plans_for", lambda gardens, _stop: [None] * len(gardens)), \
                mock.patch.object(G.yards, "_outside_doors", lambda *_a: []):
            tiles, kinds = G.lay(self.plots, self.rows, "", self.occupied, self.ground, self.veg,
                                 np.zeros((60, 60), bool))
        self.assertEqual((tiles, dict(kinds)), ([], {}))
        self.assertTrue((self.ground == before).all())


if __name__ == "__main__":
    unittest.main()
