"""Grocery stores and supercenters (knoxbuild/grocery_stores.py)."""
import os
import tempfile
import unittest
from unittest import mock
from xml.etree import ElementTree

import numpy as np

from knoxbuild import audit, build as B, catalog as C, grocery_stores as S, layout as L
from knoxbuild.settings import LIMITS, Settings
from knoxbuild.tbx import render_tbx
from tools import validate_tbx

GROCERY = ("grocery", "grocerystorage")
# The game's rooms with a list of guns or ammunition (Distributions.lua), and the containers that
# get one in a room with no list of its own.
GUN_ROOMS = {"all", "armory", "armystorage", "armysurplus", "bar", "barkitchen", "barstorage", "bedroom",
             "captainoffice", "changeroom", "closet", "detectiveoffice", "evidenceroom", "garagestorage", "gunstore",
             "gunstorestorage", "hall", "hunting", "livingroom", "motelroomoccupied", "office", "outdoorsupply",
             "pawnshop", "pawnshopoffice", "pawnshopstorage", "policearchive", "policeoffice", "policestorage",
             "prisonstorage", "security", "storageunit"}
GUN_CONTAINERS = ("dresser", "wardrobe", "locker", "military")
TABLES = (L.ROOM_STYLE, C.ROOM_COLORS, C.FURNITURE, C.FURNITURE_LAYERS)
BEFORE = []


def setUpModule():
    BEFORE[:] = [dict(t) for t in TABLES]


def tearDownModule():          # a store adds the Gigamart's rooms and pieces: not for other tests
    for table, before in zip(TABLES, BEFORE):
        table.clear()
        table.update(before)


def job(w, h, style=None, path="x.tbx", street="S", mask=None, preset=None):
    return (w, h, 1, True, 7, "shop", mask, Settings(), style or {"name": "brick"}, "x", path, street, False,
            [GROCERY], False, [], None, [], False, preset, {})


def store(tags, points=(), w=60, h=50, tiles=None):
    return S.is_store(tags, list(points), w, h, tiles or w * h)


def problems(plan):
    return {k: v for k, v in audit.audit(plan, "shop").items() if not k.startswith("stat:")}


class Which(unittest.TestCase):
    def test_on_by_default_with_a_switch(self):
        self.assertEqual(Settings().grocery_stores, 1)
        self.assertEqual(LIMITS["grocery_stores"], (0, 1))

    def test_a_supermarket_big_enough(self):
        self.assertTrue(store({"building": "retail", "shop": "supermarket"}))
        self.assertFalse(store({"building": "retail", "shop": "supermarket"}, w=25, h=20))
        self.assertFalse(store({"building": "retail", "shop": "supermarket"}, w=60, h=15))
        self.assertFalse(store({"building": "retail", "shop": "supermarket"}, w=300, h=200))

    def test_a_department_store_only_where_it_sells_groceries(self):
        for brand, wikidata in (("Walmart", "Q483551"), ("Target", "Q1046951")):
            self.assertTrue(store({"building": "yes", "shop": "department_store", "brand:wikidata": wikidata}))
            self.assertTrue(store({"building": "yes", "shop": "department_store", "name": brand}))
        for brand, wikidata in (("Macy's", "Q629269"), ("Kohl's", "Q967265"), ("Big Lots", "Q4905973")):
            self.assertFalse(store({"building": "yes", "shop": "department_store", "brand": brand,
                                    "brand:wikidata": wikidata}))

    def test_a_wholesaler_only_where_it_sells_groceries(self):
        self.assertTrue(store({"building": "yes", "shop": "wholesale", "brand": "Costco", "brand:wikidata": "Q715583"}))
        self.assertFalse(store({"building": "yes", "shop": "wholesale", "name": "Ohio Valley Tile"}))

    def test_the_brand_alone_is_nothing(self):
        for tags in ({"shop": "garden_centre"}, {"shop": "car_repair"}, {"amenity": "fuel"}, {}):
            self.assertFalse(store({"building": "yes", "brand": "Walmart", "brand:wikidata": "Q483551", **tags}))

    def test_homes_or_storeys_over_it(self):
        self.assertFalse(store({"building": "apartments", "shop": "supermarket"}))
        self.assertFalse(store({"building": "yes", "shop": "supermarket", "building:levels": "5"}))
        self.assertTrue(store({"building": "yes", "shop": "supermarket", "building:levels": "2"}))

    def test_a_point_in_a_building_of_its_own(self):
        kroger, pharmacy = {"shop": "supermarket", "name": "Kroger"}, {"amenity": "pharmacy", "name": "Kroger Pharmacy"}
        self.assertTrue(store({"building": "retail"}, [kroger, pharmacy]))
        self.assertFalse(store({"building": "retail"}, [pharmacy]))

    def test_a_row_of_shops_stays_one(self):
        kroger = {"shop": "supermarket", "name": "Kroger"}
        self.assertFalse(store({"building": "retail"}, [kroger, {"shop": "shoes", "name": "Shoe Show"}]))
        self.assertFalse(store({"building": "retail"}, [kroger, {"shop": "supermarket", "name": "ALDI"}]))
        self.assertFalse(store({"building": "retail"}, [kroger], w=140, h=50))
        self.assertFalse(store({"building": "retail", "shop": "mall"}, [kroger]))


class Front(unittest.TestCase):
    def fronts(self, lot=None):
        with tempfile.TemporaryDirectory() as d:
            f = S.Fronts(d, "none")
        f.lot = lot
        return f

    def test_its_mapped_doors_first(self):
        doors = [(20, 0.2, {"entrance": "main"}), (39.8, 10, {"entrance": "emergency"})]
        self.assertEqual(self.fronts(np.ones((200, 200), bool)).side(50, 50, 40, 30, doors, "S"), "N")

    def test_then_the_parking_lot(self):
        lot = np.zeros((200, 200), bool)
        lot[90:130, 50:90] = True      # (40 squares out, of 60)
        self.assertEqual(self.fronts(lot).side(50, 50, 40, 30, [], "N"), "S")

    def test_a_lot_too_small_to_be_one_is_not_it(self):
        lot = np.zeros((200, 200), bool)
        lot[85:105, 50:90] = True
        self.assertEqual(self.fronts(lot).side(50, 50, 40, 30, [], "N"), "N")

    def test_then_the_street_at_the_edge_of_the_map_too(self):
        self.assertEqual(self.fronts(np.zeros((90, 90), bool)).side(0, 0, 40, 30, [], "W"), "W")
        self.assertEqual(self.fronts().side(0, 0, 40, 30, [], None), "S")


class Layout(unittest.TestCase):
    sizes = ((24, 23), (30, 62), (50, 36), (82, 42), (110, 90))

    @classmethod
    def setUpClass(cls):
        cls.plans = [((w, h, front), S.layout(w, h, None, front, 5)) for w, h in cls.sizes for front in "NSEW"]

    def test_every_size_and_front(self):
        for at, plan in self.plans:
            ground, = plan.storeys
            self.assertEqual(problems(plan), {}, at)
            kinds = {r.kind for r in ground.rooms}
            self.assertTrue({"gigamart", "grocery", "bakery", "butcher", "grocerystorage", "bathroom"} <= kinds, at)
            self.assertEqual(S._dark_rooms(ground), [], at)
            self.assertTrue(any(f[0].startswith("gs_t:") for f in ground.furniture))    # the checkouts

    def test_a_switch_with_no_wall_hangs_on_a_panel_on_a_shelf_runs_end(self):
        for at, plan in self.plans:
            ground, = plan.storeys
            if at[:2] != (110, 90):
                continue
            solid = {c for r, x, y, o in ground.furniture if r in S.END_PANELS for c in L._cells_for(r, x, y, o)}
            hung = {S._edge(x, y, d) for r, x, y, o in ground.furniture if r == L.SWITCH for d in S.STEP
                    if L._facing(L.SWITCH, d) == o}
            self.assertGreater(len(ground.piers), 5, at)
            for x, y, d in ground.piers:
                near = (x - 1, y) if d == "W" else (x, y - 1)
                self.assertEqual(ground.grid[near[1]][near[0]], ground.grid[y][x], at)
                self.assertEqual(len({near, (x, y)} & solid), 1, at)
                self.assertIn((x, y, d), hung, at)

    def test_its_panels_are_one_finish_and_valid(self):
        _at, plan = next(p for p in self.plans if p[0] == (110, 90, "S"))
        with tempfile.TemporaryDirectory() as out:
            path = os.path.join(out, "x.tbx")
            with open(path, "w", encoding="utf-8") as f:
                f.write(render_tbx(plan, "x"))
            self.assertEqual(validate_tbx.check(path, knoxlots=False), [])
            walls = {(int(e.get("x")), int(e.get("y")), "W" if e.get("dir") == "N" else "N"): e.get("InteriorTile")
                     for e in ElementTree.parse(path).iter("object") if e.get("type") == "wall"}
        piers = plan.storeys[0].piers
        self.assertTrue(piers)
        self.assertEqual(len({walls[e] for e in piers}), 1)

    def test_everything_can_be_walked_up_to(self):
        for at, plan in self.plans:
            self.assertEqual(S.unreachable(plan.storeys[0]), [], at)

    def test_the_bigger_has_more_departments(self):
        small, large, biggest = ({r.kind for r in plan.storeys[0].rooms} for at, plan in self.plans
                                 if at in ((24, 23, "S"), (82, 42, "S"), (110, 90, "S")))
        self.assertTrue({"cafe", "pharmacy", "clothingstore"} <= large - small)
        self.assertTrue({"toystore", "electronicsstore", "sportstore", "toolstore", "gardenstore",
                         "departmentstorage"} <= biggest - large)

    def test_the_sales_floor_is_cut_into_rooms(self):
        for at, plan in self.plans:
            ground, = plan.storeys
            sizes = [sum(row.count(i) for row in ground.grid) for i in range(1, len(ground.rooms) + 1)]
            self.assertLessEqual(max(sizes), S.ROOM_MAX, at)

    def test_a_wide_store_has_two_ways_in(self):
        for at, plan in self.plans:
            outside = [d for d in plan.storeys[0].doors if d in plan.storeys[0].shop_front]
            length = at[0] if at[2] in "NS" else at[1]
            self.assertEqual(len(outside), 2 if length >= S.SECOND_DOOR else 1, at)

    def test_its_main_door_is_where_it_is_mapped(self):
        for x, door in ((10, 10), (70, 70), (200, 81)):
            ground, = S.layout(82, 42, None, "S", 5, entrances=[(x + .5, 42.2, {"entrance": "main"})]).storeys
            self.assertEqual([d for d in ground.doors if d in ground.shop_front], [(door, 42, "N")])
            self.assertEqual(S.unreachable(ground), [])

    def test_an_outline_that_is_not_a_rectangle(self):
        mask = [[not (x < 12 and y < 12) for x in range(50)] for y in range(40)]
        plan = S.layout(50, 40, mask, "S", 5)
        ground, = plan.storeys
        self.assertTrue(all(bool(ground.grid[y][x]) == mask[y][x] for y in range(40) for x in range(50)))
        self.assertEqual(problems(plan), {})

    def test_the_fittings_shut_no_part_of_it_off(self):
        # a 20-square wing on the side of the garden, opening off it in the line of a run of shelves
        for neck in range(20, 27):
            mask = [[x >= neck or 70 <= y < 90 for x in range(140)] for y in range(110)]
            ground, = S.layout(140, 110, mask, "N", 5).storeys
            solid, link, starts = S._floor(ground)
            seen, todo = set(), list(starts)
            while todo:
                c = todo.pop()
                if c in seen or c in solid:
                    continue
                seen.add(c)
                todo += [n for n in ((c[0] + 1, c[1]), (c[0] - 1, c[1]), (c[0], c[1] + 1), (c[0], c[1] - 1))
                         if link(c, n)]
            wing = {(x, y) for y in range(70, 90) for x in range(neck)} - set(solid)
            self.assertGreater(len(wing & seen), 0.9 * len(wing), neck)

    def test_a_room_has_no_more_shelves_than_the_game_stocks_in_one(self):
        seen = set()
        for at, plan in self.plans:
            ground, = plan.storeys
            for (room, kind), n in S._stock(ground).items():
                name = ground.rooms[room - 1].kind
                most = S.STOCKED.get(name, {}).get(kind)
                if most is not None:
                    seen.add(name)
                    self.assertLessEqual(n, most, (at, name, kind))
        self.assertEqual(seen, set(S.STOCKED))

    def test_a_shelf_is_only_where_its_room_has_lists_for_it(self):
        for at, plan in self.plans:
            ground, = plan.storeys
            for role, x, y, _o in ground.furniture:
                if role == "shop_shelf_white":
                    self.assertEqual(ground.rooms[ground.grid[y][x] - 1].kind, "pharmacy", at)
                self.assertNotEqual(role, "shop_freezer", at)        # (the game fills none in a shop)

    def test_no_guns_but_in_a_secured_room(self):
        secured: set = set()             # there is no gun counter: none
        rooms = {r.kind for _at, plan in self.plans for r in plan.storeys[0].rooms} | set(S.CONCESSIONS)
        self.assertEqual((rooms & GUN_ROOMS) - secured, set())
        for at, plan in self.plans:
            for f in plan.storeys[0].furniture:
                self.assertFalse(any(k in f[0] for k in GUN_CONTAINERS), (at, f))

    def test_the_produce_stands_in_rows_with_walkways(self):
        for at, plan in self.plans:
            ground, = plan.storeys
            full = {c for f in ground.furniture if f[0] in ("shop_bin", "gs_produce_stand")
                    and ground.rooms[ground.grid[f[2]][f[1]] - 1].kind == "grocery" for c in L._cells_for(*f)}
            for part in S._connected(full):
                wide, deep = (max(v) - min(v) + 1 for v in zip(*part))
                self.assertTrue(wide <= 4 and deep <= 2 or deep == 1 or wide == 1, (at, wide, deep))

    def test_its_sign_is_the_games_own_grocery_sign(self):
        for at, plan in self.plans:
            sign = S.sign_over(plan.storeys[0])
            self.assertEqual(sorted(sign.values()), sorted(S.SIGN[{"S": "N", "E": "W"}[at[2]]])
                             if at[2] in "SE" else [], at)

    def test_the_same_every_time(self):
        a, b = (S.layout(50, 36, None, "E", 9).storeys[0] for _ in range(2))
        self.assertEqual((a.grid, a.furniture, a.doors), (b.grid, b.furniture, b.doors))

    def test_thinned_for_the_save_buffer_it_keeps_its_rooms(self):
        plan = S.layout(50, 36, None, "S", 5)
        n = len(plan.rooms)
        L.thin_building(plan, 6)
        self.assertEqual(len(plan.rooms), n)


class Build(unittest.TestCase):
    def test_build_writes_it(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "m_1.tbx")
            result = B._make_one(job(50, 40, dict(C.HOUSE_STYLES[0], superstore=True), path))
            self.assertIsNone(result[3])
            names = {r.get("InternalName") for r in ElementTree.parse(path).getroot().iter("room")}
            self.assertIn("gigamart", names)

    def test_a_floor_too_shallow_for_aisles_is_builds_own(self):
        self.assertIsNotNone(S.plan_for_job(job(30, 60)))
        self.assertIsNone(S.plan_for_job(job(30, 30)))

    def test_a_shape_it_does_not_go_into_is_builds_own(self):
        with mock.patch.object(S, "layout", side_effect=ValueError("no")):
            self.assertIsNone(S.plan_for_job(job(40, 30)))

    def test_no_other_shops_name_is_on_it(self):
        for street in "NSEW":
            with tempfile.TemporaryDirectory() as d:
                path = os.path.join(d, "m_1.tbx")
                for seed in range(3):
                    B._make_one(job(50, 40, dict(C.HOUSE_STYLES[0], superstore=True), f"{path[:-4]}{seed}.tbx", street))
                    with open(f"{path[:-4]}{seed}.tbx", encoding="utf-8") as f:
                        text = f.read()
                    self.assertNotIn("signs_erika", text)
                    self.assertEqual("signs_miscbrands_01" in text, street in "SE")

    def test_the_guaranteed_rifle_is_never_in_one(self):
        from knoxbuild import guns

        def row(file, kind, side):
            return {"file": file, "kind": kind, "tile_x": 0, "tile_y": 0, "width": side, "height": side}
        shed, store = row("shed.tbx", "industrial", 10), row("store.tbx", "shop", 60)
        self.assertEqual(guns.choose([shed, store], set())["file"], "store.tbx")
        self.assertEqual(guns.choose([shed, store], {"store.tbx"}, {"store.tbx"})["file"], "shed.tbx")
        self.assertIsNone(guns.choose([store], set(), {"store.tbx"}))

    def test_a_building_made_by_hand_is_used_as_it_is(self):
        with tempfile.TemporaryDirectory() as d:
            preset, path = os.path.join(d, "p.tbx"), os.path.join(d, "m_1.tbx")
            with open(preset, "w", encoding="utf-8") as f:
                f.write("<building/>")
            B._make_one(job(50, 40, dict(C.HOUSE_STYLES[0], superstore=True), path, preset=preset))
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "<building/>")


if __name__ == "__main__":
    unittest.main()
