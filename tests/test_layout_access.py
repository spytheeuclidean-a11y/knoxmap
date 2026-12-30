"""Layout regressions from a mixed urban extract, with synthetic footprints."""
import unittest
from dataclasses import replace

from knoxbuild.audit import audit
from knoxbuild.layout import Plan, Room, build_building
from knoxbuild.layout.access import door_sides, stair_tiles
from knoxbuild.layout.furnishing import _cells_for
from knoxbuild.layout.mixed_ground import ApartmentSite, Section, _allocate, build_site
from knoxbuild.layout.openings import _room_at
from knoxbuild.pedestrian_access import DoorApproach
from knoxbuild.settings import Settings
from knoxbuild.uses import GroundBusiness


class LayoutAccess(unittest.TestCase):
    settings = Settings(apartment_layout="auto")
    cafe = GroundBusiness("cafe", "cafekitchen", None)

    def test_perimeter_stairs_can_move_to_leave_a_lift_landing(self):
        block = build_building(17, 39, 6, kind="school", street="W", seed=1954, commercial=True)
        self.check_lift(block, "school")

    def test_bent_block_with_no_long_corridor_gets_buffered_lift(self):
        mask = [[0 <= x - (14 if y >= 17 else 0) < 16 for x in range(30)] for y in range(34)]
        block = build_building(30, 34, 6, kind="apartment", mask=mask, seed=10,
                               commercial=True, settings=self.settings)
        self.check_lift(block, "apartment")
        self.assertTrue(all(any(r.access_role == "lift_lobby" for r in s.rooms)
                            for s in block.storeys))

    def check_lift(self, block, kind):
        self.assertEqual(len(block.storeys), 6)
        for floor in block.storeys:
            self.assertEqual(len(floor.shafts), 1)
            self.assertEqual(floor.shafts, block.storeys[0].shafts)
        self.assertEqual({k: v for k, v in audit(block, kind).items()
                          if v and not k.startswith("stat:")}, {})

    def test_single_commercial_bay_keeps_its_venue(self):
        site = ApartmentSite((Section(0, 0, 4, 5, None, "N", ()),), (self.cafe,),
                             commercial_ground=True)
        block = build_site(site, 4, 5, 1, self.settings, None, {}, 53104, "N")
        self.assertFalse(block.unplaced_businesses)
        self.assertEqual([(r.kind, r.business) for r in block.rooms], [("cafe", 1)])
        self.assertTrue(block.storeys[0].doors)

    def test_only_inferred_empty_stair_tower_becomes_a_kiosk(self):
        rows = ("..##..", ".####.", "#####.", "#####.", "#####.", "######", ".###..", "..#...")
        mask = [[c == "#" for c in row] for row in rows]
        site = ApartmentSite((Section(0, 0, 6, 8, mask, "N", ()),), (self.cafe,),
                             commercial_ground=True)
        def plan(site):
            return build_site(site, 6, 8, 3, self.settings, None, {}, 55739, "N")

        self.assertEqual(len(plan(site).storeys), 3)
        kiosk = plan(replace(site, inferred_storeys=True))
        self.assertEqual(len(kiosk.storeys), 1)
        self.assertEqual(kiosk.rooms[0].kind, "cafe")
        self.assertFalse(kiosk.unplaced_businesses)

    def test_hall_storage_needs_a_real_door_and_no_surveyed_home(self):
        plan = Plan(5, 5, grid=[[1] * 5 for _ in range(5)],
                    rooms=[Room(0, 0, 4, 4, is_core=True), Room(1, 1, 3, 3, unit=1)])
        for y in range(1, 4):
            plan.grid[y][1:4] = [2] * 3

        def allocate():
            return _allocate(plan, (), None, 20, keep_home=False, runs=(), commercial_ground=True)[1]

        self.assertTrue(allocate())
        plan.doors.append((1, 2, "W"))
        plan.rooms[1].surveyed = True
        allocate()
        self.assertEqual(plan.rooms[1].unit, 1)
        plan.rooms[1].surveyed = False
        self.assertFalse(allocate())
        self.assertEqual((plan.rooms[1].unit, plan.rooms[1].kind), (0, "storage"))

    def test_shop_refit_keeps_both_mat_tiles_off_the_steps(self):
        approaches = (DoorApproach((5, 0, "N"), "N", 1, False, True),
                      DoorApproach((13, 0, "W"), "E", 2, True, True))
        site = ApartmentSite((Section(0, 0, 13, 4, None, "E", ()),), (self.cafe,),
                             approaches=approaches, commercial_ground=True)
        block = build_site(site, 13, 4, 5, self.settings, None, {}, 32520, "E")
        ground = block.storeys[0]
        self.assertFalse(block.unplaced_businesses)
        steps = set(stair_tiles(block.stairs_at(0)[0])[1:])
        mats = [f for f in ground.furniture if f[0] == "door_mat"]
        self.assertTrue(mats)
        self.assertTrue(all(steps.isdisjoint(_cells_for(*f)) for f in mats))

    def test_detached_service_wing_needs_its_own_door(self):
        mask = [[x < 14 or x >= 18 for x in range(34)] for _ in range(12)]
        party = {(x, 12, "N"): 1 for x in range(34)}
        block = build_building(34, 12, 1, kind="shed", mask=mask, commercial=True,
                               seed=23282, street="W", party=party)
        floor = block.storeys[0]
        self.assertTrue(set(floor.doors).isdisjoint(party))
        outside = [d for d in floor.doors if any(not _room_at(floor, *p) for p in door_sides(d))]
        self.assertTrue(any(x < 15 for x, y, d in outside))
        self.assertTrue(any(x >= 18 for x, y, d in outside))
        self.assertFalse(audit(block, "shed")["room with no way in"])
        floor.doors = [d for d in floor.doors if d not in outside or d[0] < 15]
        self.assertTrue(audit(block, "shed")["room with no way in"])
