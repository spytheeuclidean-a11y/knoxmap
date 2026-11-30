"""The British layout's shops and pubs (knoxbuild/uk/rooms.py, shop_stairs.py, pub_uk.py)."""
import importlib.util
import json
import unittest
from types import SimpleNamespace
from unittest import mock

from knoxbuild import build as B, catalog as C, pub_uk, room_solver as R
from knoxbuild.settings import Settings
from knoxbuild.uk import rooms, shop_stairs

ORTOOLS = importlib.util.find_spec("ortools") is not None
PUB, SHOP, MARKET = ("bar", "barstorage"), ("generalstore", "storage"), ("grocery", "grocerystorage")


def job(w, h, levels, kind, uses, style=None, path="x.tbx", street="S"):
    return (w, h, levels, True, 7, kind, None, Settings(), style or {"name": "brick"}, "x", path, street, False, uses,
            False, [], None, [], False, None, {})


def mark(jobs, tags=None, homes=None):
    layout = SimpleNamespace(job_feature=list(range(len(jobs))), placed=SimpleNamespace(homes=homes or {}))
    geo = {"features": [{"properties": (tags or {})} for _ in jobs]}
    return rooms.mark(layout, geo, jobs, {})


class Marking(unittest.TestCase):
    def test_a_pub_and_a_shop_are_planned(self):
        out, n = mark([job(13, 15, 2, "restaurant", [PUB]), job(7, 12, 1, "shop", [SHOP])])
        self.assertEqual(n, 2)
        self.assertEqual([j[8]["uk_rooms"]["dwelling"] for j in out], ["shop_flats", "shop"])
        self.assertTrue(all(j[7].room_solver for j in out))

    def test_as_many_homes_over_it_as_it_has_addresses(self):
        out, _n = mark([job(9, 14, 3, "shop", [SHOP])], {"uk:placed": 4}, {4: 3})
        self.assertEqual(out[0][8]["uk_rooms"]["homes"], 3)

    def test_what_is_not_a_shop_is_left_alone(self):
        jobs = [job(9, 9, 2, None, []), job(9, 9, 2, "church", []), job(20, 20, 2, "shop", [SHOP, MARKET]),
                job(9, 9, 2, "shop", [SHOP], street=None)]
        out, n = mark(jobs)
        self.assertEqual(out, jobs)
        self.assertEqual(n, 0)

    def test_houses_keep_the_maps_own_setting(self):
        out, _n = mark([job(9, 9, 2, None, [])])
        self.assertEqual(out[0][7].room_solver, 0)

    def test_a_grocery_store_is_left_to_its_own_module(self):
        j = job(8, 14, 2, "shop", [MARKET], {"name": "brick", "superstore": True})
        self.assertEqual(mark([j]), ([j], 0))

    def test_the_planned_jobs_are_what_the_room_solver_takes(self):
        out, _n = mark([job(13, 15, 2, "restaurant", [PUB]), job(9, 12, 2, "shop", [SHOP])])
        self.assertEqual(R.house_from_job(out[0])[1], "shop_house@pub")
        self.assertEqual(R.house_from_job(out[1])[1], "shop_house")

    def test_a_map_without_it_never_reaches_the_commercial_programmes(self):
        j = list(job(13, 15, 2, "restaurant", [PUB]))
        j[7] = Settings(room_solver=1)
        self.assertIsNone(R.house_from_job(tuple(j)))


@unittest.skipUnless(ORTOOLS, "needs OR-Tools")
class Pubs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        m = [[True] * 13 for _ in range(15)]
        cls.lay = R.solve(R.House(13, 15, [m, [r[:] for r in m]], "S"), "shop_house@pub", seconds=20)

    def test_a_pub_has_a_bar_a_cellar_and_its_toilets(self):
        self.assertIsNotNone(self.lay)
        self.assertEqual(pub_uk.check(self.lay), [])
        kinds = [r["kind"] for r in self.lay.storeys[0]["rooms"]]
        self.assertIn("bar_room", kinds)
        self.assertIn("cellar", kinds)

    def test_its_bars_are_fitted_out(self):
        building = R.to_building(self.lay, uses=[PUB])
        ground = building.storeys[0].furniture
        self.assertTrue(any(f[0] == pub_uk.COUNTER for f in ground))
        self.assertTrue(any(f[0] == "round_table" for f in ground))

    def test_the_use_among_others(self):
        self.assertEqual(pub_uk.pub_use([SHOP, PUB]), PUB)
        self.assertIsNone(pub_uk.pub_use([SHOP]))


@unittest.skipUnless(ORTOOLS, "needs OR-Tools")
class Stairs(unittest.TestCase):
    """What the audit asks of a flight, given to the solver's own plans (shop_stairs.py)."""
    cases = ((8, 12, 2, SHOP, "shop_house"), (13, 15, 2, PUB, "shop_house@pub"), (8, 11, 3, SHOP, "shop_house"))

    @classmethod
    def setUpClass(cls):
        cls.plans = []
        for w, h, levels, use, programme in cls.cases:
            lay = R.solve(R.House(w, h, [[[True] * w for _ in range(h)] for _ in range(levels)], "S"), programme,
                          seconds=10)
            j = job(w, h, levels, "shop", [use], {"name": "brick", "uk_rooms": {"dwelling": "shop_flats", "homes": 1}})
            problems = rooms._problems(j)
            cls.plans.append((lay, shop_stairs.roomy(lay, problems), problems))

    def test_never_worse_and_mostly_clean(self):
        left = [len(problems(new)) for _lay, new, problems in self.plans]
        for (lay, _new, problems), n in zip(self.plans, left):
            self.assertLess(n, len(problems(lay)))
        self.assertGreaterEqual(left.count(0), 2)

    def test_it_is_still_a_plan(self):
        for lay, new, _problems in self.plans:
            self.assertEqual(R.check(new), [])
            for a, b in zip(lay.storeys, new.storeys):
                self.assertEqual([[bool(v) for v in row] for row in a["grid"]], [[bool(v) for v in row] for row in b["grid"]])
                for n, room in enumerate(b["rooms"], 1):
                    squares = {(x, y) for y, row in enumerate(b["grid"]) for x, v in enumerate(row) if v == n}
                    self.assertEqual(set(room["squares"]), squares)
                    self.assertTrue(shop_stairs._joined(squares), room["kind"])
                    if room["kind"] != "hall" and room["kind"] != "landing":
                        self.assertGreaterEqual(len(squares), shop_stairs._least(room), room["kind"])

    def test_the_solvers_plan_is_not_touched(self):
        lay, _new, problems = self.plans[0]
        before = R._to_json(lay)
        shop_stairs.roomy(lay, problems)
        self.assertEqual(R._to_json(lay), before)

    def test_every_room_of_the_ground_floor_can_be_walked_to_indoors(self):
        for _lay, new, _problems in self.plans:
            st, links = new.storeys[0], {}
            for door in st["doors"]:
                a, b = (st["grid"][y][x] if new.house.inside(0, x, y) else 0 for x, y in shop_stairs._pair(door))
                if a and b:
                    links.setdefault(a, set()).add(b)
                    links.setdefault(b, set()).add(a)
            seen, todo = set(), [1]
            while todo:
                n = todo.pop()
                if n not in seen:
                    seen.add(n)
                    todo += links.get(n, ())
            self.assertEqual(len(seen), len(st["rooms"]))

    def test_survives_the_cache(self):
        for _lay, new, problems in self.plans:
            back = R._from_json(json.loads(json.dumps(R._to_json(new))), new.house)
            self.assertEqual(problems(back), problems(new))

    def test_a_plan_with_nothing_wrong_is_left_alone(self):
        lay = self.plans[0][0]
        self.assertIs(shop_stairs.roomy(lay, lambda _lay: []), lay)

    def test_build_lays_out_the_plan_in_the_job(self):
        _lay, new, _problems = self.plans[0]
        j = job(8, 12, 2, "shop", [SHOP], dict(C.HOUSE_STYLES[0], uk_rooms={
            "dwelling": "shop_flats", "homes": 1, "plan": R._to_json(new)}))
        self.assertEqual(rooms.plan_for_job(j).stairs, [new.stairs])
        self.assertIsNone(rooms.plan_for_job(j[:8] + (dict(j[8], uk_rooms={"plan": {}}),) + j[9:]))


class Planning(unittest.TestCase):
    def test_without_a_layout_it_is_builds_own(self):
        jobs, _n = mark([job(8, 12, 2, "shop", [SHOP]), job(9, 9, 2, None, [])])
        with mock.patch.object(R, "prepare", lambda _j: None), mock.patch.object(R, "layout_for", lambda *_a, **_k: None):
            out, n = rooms.plan(jobs)
        self.assertEqual(n, 0)
        self.assertNotIn("uk_rooms", out[0][8])
        self.assertEqual(out[0][7].room_solver, 0)
        self.assertEqual(out[1], jobs[1])


class Fingerprint(unittest.TestCase):
    def test_the_building_cache_knows_this_code(self):
        real = open

        def changed(path, *a, **k):
            f = real(path, *a, **k)
            if str(path).endswith("shop_stairs.py"):
                f.read()
            return f
        before = B._code_fingerprint()
        with mock.patch("builtins.open", changed):
            self.assertNotEqual(B._code_fingerprint(), before)


if __name__ == "__main__":
    unittest.main()
