"""The gun counter of a supercenter (knoxbuild/gun_counter.py)."""
import os
import tempfile
import unittest
from collections import Counter
from types import SimpleNamespace
from xml.etree import ElementTree

from knoxbuild import audit, build as B, catalog as C, grocery_stores as S, gun_counter as G, layout as L
from knoxbuild.settings import GUN_COUNTER_OPTIONS, Settings
from tests.test_grocery_stores import GUN_CONTAINERS, GUN_ROOMS, TABLES, job

BEFORE = []
# The lists the game draws a container there from (Distributions.lua), of those that are laid.
DRAWS = {("gunstore", "shop_case"): {"accessories", "ammunition", "knives", "handguns", "rifles", "shotguns"},
         ("armysurplus", "shop_case"): {"accessories", "knives", "rifles", "shotguns"},
         ("gunstore", "gs_gun_locker"): {"ammunition"}, ("gunstorestorage", "gs_gun_locker"): {"ammunition"},
         ("gunstorestorage", "gs_gun_crate"): {"ammunition"}, ("gunstore", "shop_shelf_white"): {"reading"}}
HOLDS = {"ammunition": {"reading", "ammunition"},
         "long_guns": {"reading", "ammunition", "accessories", "knives", "rifles", "shotguns"},
         "everything": {"reading", "ammunition", "accessories", "knives", "rifles", "shotguns", "handguns"}}
# what is laid there that holds nothing (the register, money)
EMPTY = {"register", *G.ART, "gs_grille", L.SWITCH}
COUNTER = ("gunstore", "armysurplus")


def setUpModule():
    BEFORE[:] = [dict(t) for t in TABLES]


def tearDownModule():
    for table, before in zip(TABLES, BEFORE):
        table.clear()
        table.update(before)


def shapes():
    """(width, height, mask): a square store, and one with each corner cut out of it."""
    yield 120, 110, None
    for left in (True, False):
        for top in (True, False):
            yield 130, 120, [[not ((x < 35) == left and (x >= 95) != left and (y < 35) == top and (y >= 85) != top)
                              for x in range(130)] for y in range(120)]


def rooms_at(ground, edge):
    x, y, d = edge
    return [ground.grid[b][a] if 0 <= a < ground.width and 0 <= b < ground.height else 0
            for a, b in ((x, y), (x - 1, y) if d == "W" else (x, y - 1))]


def edges_of(cells):
    return {S._edge(x, y, side) for x, y in cells for side, (dx, dy) in S.STEP.items() if (x + dx, y + dy) not in cells}


class Enclosure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plans = [((w, h, bool(mask), n, front), front,
                      S.layout(w, h, mask, front, 5, guns=option))
                     for n, (w, h, mask) in enumerate(shapes()) for k, front in enumerate("NSEW")
                     for option in (G.OPTIONS[1:] if not mask else [G.OPTIONS[1 + (n + k + 2) % 3]])]

    def each(self):
        for at, front, plan in self.plans:
            ground, = plan.storeys
            kinds = {i: r.kind for i, r in enumerate(ground.rooms, 1)}
            squares = [{(x, y) for y in range(ground.height) for x in range(ground.width)
                        if kinds.get(ground.grid[y][x]) in some} for some in (COUNTER, (G.STOCK_ROOM,))]
            yield at, ground, *squares

    def test_every_store_has_one(self):
        for at, _ground, guns, stock in self.each():
            self.assertEqual((len(guns), len(stock)), (G.WIDE * G.DEEP, G.WIDE * G.STOCK), at)

    def test_no_gap(self):
        for at, ground, guns, stock in self.each():
            inside = guns | stock
            hung = {(x, y, d) for role, x, y, d in ground.furniture if role == "gs_grille"}
            self.assertEqual(hung, ground.barred, at)
            doors = []
            for edge in edges_of(inside):
                if edge in ground.barred:
                    self.assertNotIn(edge, ground.doors, at)
                elif edge in ground.secure:
                    doors.append(edge)
                else:                            # a wall: the store's own, or the back of house's
                    beyond = next((n for n in rooms_at(ground, edge) if n not in
                                   {ground.grid[y][x] for x, y in inside}), 0)
                    self.assertNotIn(edge, set(ground.doors) | set(ground.windows), at)
                    self.assertTrue(not beyond or ground.rooms[beyond - 1].kind not in S.OPEN, (at, edge))
                self.assertNotIn(edge, ground.open_edge, at)
            self.assertEqual(len(doors), 1, at)

    def test_one_door_in_and_one_behind_it_both_locked(self):
        for at, ground, guns, stock in self.each():
            ids = {ground.grid[y][x] for x, y in guns}, {ground.grid[y][x] for x, y in stock}
            through = [(e, set(rooms_at(ground, e))) for e in ground.doors
                       if set(rooms_at(ground, e)) & (ids[0] | ids[1])]
            self.assertEqual({e for e, _r in through}, ground.secure, at)
            self.assertEqual(sum(bool(r & ids[0]) and bool(r & ids[1]) for _e, r in through), 1, at)
            self.assertEqual(sum(not r & ids[1] for _e, r in through), 1, at)

    def test_the_rest_of_the_store_is_as_sound_as_without_one(self):
        for at, _front, plan in self.plans:
            ground, = plan.storeys
            found = {k: v for k, v in audit.audit(plan, "shop").items() if not k.startswith("stat:")}
            self.assertEqual(found, {}, at)
            self.assertEqual(S.unreachable(ground), [], at)
            self.assertEqual(S._dark_rooms(ground), [], at)

    def test_only_its_door_lets_anyone_at_it(self):
        for at, ground, guns, stock in self.each():
            # with the way in shut, nothing in it can be reached
            shut, doors = [e for e in ground.secure if not set(map(tuple, stock)) & {
                (e[0], e[1]), (e[0] - 1, e[1]) if e[2] == "W" else (e[0], e[1] - 1)}], ground.doors
            self.assertEqual(len(shut), 1, at)
            ground.doors = [d for d in doors if d not in shut]
            try:
                lost = {(x, y) for _r, x, y in S.unreachable(ground)}
            finally:
                ground.doors = doors
            for role, x, y, _o in ground.furniture:
                if (x, y) in guns | stock and role in ("shop_case", "gs_gun_locker", "gs_gun_crate", "shop_shelf_white"):
                    self.assertIn((x, y), lost, (at, role))

    def test_each_run_is_one_kind_of_piece(self):
        for at, ground, guns, stock in self.each():
            on = {}
            for role, x, y, o in ground.furniture:
                if (x, y) in guns | stock and role not in EMPTY:
                    for c in L._cells_for(role, x, y, o):
                        on[c] = role
            for run in S._connected(set(on)):
                roles = {on[c] for c in run}
                self.assertEqual(len(roles), 1, (at, roles))
            lockers = [c for c, role in on.items() if c in stock and role == "gs_gun_locker"]
            self.assertEqual(len(S._connected(set(lockers))), 1, at)
            self.assertFalse({"shop_counter", "counter_2"} & set(on.values()), at)

    def test_the_front_and_the_back_are_lined(self):
        for at, front, plan in self.plans:
            ground, = plan.storeys
            kinds = {i for i, r in enumerate(ground.rooms, 1) if r.kind in (*COUNTER, G.STOCK_ROOM)}
            lined = Counter()
            for role, x, y, _o in ground.furniture:
                if ground.grid[y][x] in kinds and role in ("shop_case", "gs_gun_locker"):
                    lined[y if front in "NS" else x] += 1
            self.assertEqual(sorted(lined.values()), sorted(map(len, (G.RUN, G.LOCKERS, G.STOCK_LOCKERS))), at)

    def test_the_wall_art_is_on_walls_inside_it(self):
        for at, ground, guns, stock in self.each():
            inside, hung = guns | stock, []
            for role, x, y, side in ground.furniture:
                if role not in G.ART:
                    continue
                self.assertIn((x, y), inside, (at, role))
                self.assertIn(side, ("N", "W"), (at, role))
                edge = S._edge(x, y, side)
                here, beyond = rooms_at(ground, edge)
                self.assertNotEqual(here, beyond, (at, role))
                for what in (ground.barred, ground.doors, ground.windows, ground.open_edge):
                    self.assertNotIn(edge, what, (at, role))
                hung.append(edge)
            self.assertEqual(len(hung), len(set(hung)), at)
            self.assertGreaterEqual(len(hung), 2, at)
            switches = {S._edge(x, y, side) for role, x, y, side in ground.furniture
                        if role == L.SWITCH and side in S.STEP}
            self.assertFalse(switches & set(hung), at)

    def test_nothing_is_drawn_over_the_wall_art(self):
        for at, ground, _guns, _stock in self.each():
            tall = {c for f in ground.furniture if f[0] in ("shop_case", "gs_gun_locker", "shop_shelf_white", "register")
                    for c in L._cells_for(*f)}
            on_walls = {S._edge(*f[1:]): f[0] for f in ground.furniture if f[0] in (*G.ART, L.SWITCH) and f[3] in S.STEP}
            for role, x, y, side in ground.furniture:
                if role in G.ART:
                    dx, dy = (1, 0) if side == "N" else (0, 1)
                    for a, b, checked in ((x, y, True), (x + dx, y + dy, True),
                                          (x - dx, y - dy, role == "gs_deer_head")):
                        if not checked:
                            continue
                        self.assertNotIn((a, b), tall, (at, role))
                        self.assertNotIn(S._edge(a, b, side), ground.doors, (at, role))
                        if (a, b) != (x, y):
                            found = on_walls.get(S._edge(a, b, side))
                            self.assertNotIn(found, G.ART, (at, role))
                            if role == "gs_deer_head" and (a, b) == (x - dx, y - dy):
                                self.assertIsNone(found, (at, role))

    def test_no_wall_art_is_a_container(self):
        for role in G.ART:
            self.assertNotIn(role, S.CONTAINERS)

    def test_all_the_glass_is_in_one_room(self):   # (the army surplus lists are capped by the room)
        for at, ground, guns, _stock in self.each():
            rooms = {ground.grid[y][x] for role, x, y, _o in ground.furniture
                     if (x, y) in guns and role == "shop_case"}
            self.assertLessEqual(len(rooms), 1, at)

    def test_the_magazine_stand_is_whole_and_in_a_gun_stores_room(self):
        for at, ground, guns, _stock in self.each():
            stand, = [f for f in ground.furniture if f[0] == "shop_shelf_white" and (f[1], f[2]) in guns]
            cells = L._cells_for(*stand)
            self.assertEqual(len(cells), 2, at)
            room, = {ground.grid[y][x] for x, y in cells}
            self.assertEqual(ground.rooms[room - 1].kind, "gunstore", at)
            if any(r.kind == "armysurplus" for r in ground.rooms):      # ...with nothing else in it
                there = [f for f in ground.furniture if ground.grid[f[2]][f[1]] == room and f[0] not in EMPTY]
                self.assertEqual(there, [stand], at)

    def test_no_guns_outside_it(self):
        for at, ground, guns, stock in self.each():
            rooms = {r.kind for r in ground.rooms} - {*COUNTER, G.STOCK_ROOM}
            self.assertEqual(rooms & GUN_ROOMS, set(), at)
            for role, x, y, _o in ground.furniture:
                if (x, y) not in guns | stock:
                    self.assertFalse(any(k in role for k in (*GUN_CONTAINERS, "gun_locker", "gun_crate")), (at, role))

    def test_every_corner_of_an_l_and_its_mirror(self):
        self.assertEqual(len({at[:4] for at, _f, _p in self.plans if at[2]}), 4)


class Options(unittest.TestCase):
    def test_the_options(self):
        self.assertEqual(GUN_COUNTER_OPTIONS, G.OPTIONS)
        self.assertEqual(Settings().gun_counter, "ammunition")
        self.assertEqual(Settings.from_dict({"gun_counter": "bazookas"}).gun_counter, "ammunition")

    def test_each_holds_what_it_says_and_no_more(self):
        for option, holds in HOLDS.items():
            ground, = S.layout(120, 110, None, "S", 5, guns=option).storeys
            kinds = {i: r.kind for i, r in enumerate(ground.rooms, 1)
                     if r.kind in (*COUNTER, G.STOCK_ROOM)}
            can, n = set(), Counter()
            for role, x, y, _o in ground.furniture:
                kind = kinds.get(ground.grid[y][x])
                if kind and role not in EMPTY:
                    can |= DRAWS[kind, role]
                    n[role] += 1
            self.assertEqual(can, holds, option)
            self.assertEqual((n["shop_case"], n["gs_gun_locker"], n["gs_gun_crate"], n["shop_shelf_white"]),
                             (8 * (option != "ammunition"), 8 + 8 * (option == "ammunition"), 2, 1), option)

    def test_only_a_supercenter_in_the_united_states(self):
        def here(option="everything"):
            return SimpleNamespace(gun_counter=option)
        self.assertEqual(G.wanted(here(), "US", 12000), "everything")
        for settings, country, tiles in ((here("off"), "US", 12000), (here(), "GB", 12000), (here(), None, 12000),
                                         (here(), "", 12000), (here(), "CA", 12000), (here(), "US", 8999)):
            self.assertIsNone(G.wanted(settings, country, tiles))

    def test_without_one_the_store_is_what_it_was(self):
        ground, = S.layout(120, 110, None, "E", 5).storeys
        self.assertEqual((ground.barred, ground.secure, ground.keep_clear), (set(), set(), set()))
        self.assertFalse({r.kind for r in ground.rooms} & (GUN_ROOMS | {G.STOCK_ROOM}))

    def test_the_smaller_stores_have_no_room_for_one_and_stand(self):
        ground, = S.layout(60, 40, None, "S", 5, guns="everything").storeys
        self.assertFalse(ground.barred)


class Written(unittest.TestCase):
    def test_build_writes_the_grille_and_the_locked_doors(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "m_1.tbx")
            style = dict(C.HOUSE_STYLES[0], superstore=True, gun_counter="everything")
            self.assertIsNone(B._make_one(job(120, 110, style, path))[3])
            root = ElementTree.parse(path).getroot()
            entries = [e for e in root.iter("tile_entry")]
            locked = [i for i, e in enumerate(entries, 1)
                      if any(t.get("tile") == "fixtures_doors_01_032" for t in e.iter("tile"))]
            self.assertEqual(sum(int(o.get("Tile", 0)) in locked for o in root.iter("object")
                                 if o.get("type") == "door"), 2)
            names = [e.find("tile").get("tile") for e in entries]
            rooms = [r for r in root.iter("room") if r.get("InternalName") in (*COUNTER, G.STOCK_ROOM)]
            self.assertEqual({names[int(r.get("Floor")) - 1] for r in rooms}, set(G.FLOOR["tiles"].values()))
            self.assertEqual({names[int(r.get("InteriorWall")) - 1] for r in rooms}, {G.WALL["tiles"]["West"]})
            # (no wall object carries it out of those rooms)
            green = {i for i, t in enumerate(names, 1) if t == G.WALL["tiles"]["West"]}
            self.assertFalse([o for o in root.iter("object") if o.get("type") == "wall"
                              and int(o.get("InteriorTile", 0)) in green and int(o.get("Tile", 0)) == 0])
            self.assertIn("gunstorestorage", {r.get("InternalName") for r in root.iter("room")})
            with open(path, encoding="utf-8") as f:
                self.assertIn("location_shop_mall_01_18", f.read())


if __name__ == "__main__":
    unittest.main()
