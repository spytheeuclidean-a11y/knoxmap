"""A British terraced house four or five tiles wide keeps its upper floor: its
stairs run against the party wall with a one-tile hall beside them
(knoxbuild/layout/furnishing.py NARROW_CORE_WIDE). Anfield had 2,396 such
houses built as bungalows."""
import unittest
from dataclasses import replace

from knoxbuild.layout.assemble import build_building
from knoxbuild.profile import BuildingProfile

BASE = BuildingProfile.infer({}, None, 0.3, 50.0, 2, 1)
GB = replace(BASE, narrow_stairs=True)


def houses(width, height, profile):
    return [build_building(width, height, levels=2, seed=seed, street="S", profile=profile)
            for seed in range(12)]


def kinds(b):
    return {r.kind for st in b.storeys for r in st.rooms}


class NarrowStairs(unittest.TestCase):
    def test_a_british_house_five_wide_has_two_storeys_and_a_whole_home(self):
        for height in (8, 10, 12):
            for b in houses(5, height, GB):
                self.assertEqual(len(b.storeys), 2)
                self.assertIn("bathroom", kinds(b))
                self.assertTrue({"kitchen", "livingroom"} <= kinds(b) or "openplan" in kinds(b),
                                kinds(b))
                self.assertTrue(kinds(b) & {"bedroom", "kidsbedroom"}, kinds(b))

    def test_four_wide_has_two_storeys_a_living_room_and_a_bedroom(self):
        # Too shallow for a bathroom as well, short ones go without, as many
        # did with the toilet out the back.
        for height in (9, 11, 12, 14):
            for b in houses(4, height, GB):
                self.assertEqual(len(b.storeys), 2)
                self.assertTrue({"kitchen", "livingroom"} <= kinds(b) or "openplan" in kinds(b),
                                kinds(b))
                self.assertTrue(kinds(b) & {"bedroom", "kidsbedroom"}, kinds(b))

    def test_three_wide_has_its_stairs_in_the_room(self):
        # Too short for a stair hall: the flight rises out of the room along
        # the wall, as in a two-up two-down (Anfield: 99 such houses).
        from knoxbuild.audit import audit
        for width, height, street in ((3, 7, "S"), (3, 8, "N"), (8, 3, "E"), (7, 3, "W")):
            for seed in range(30):
                b = build_building(width, height, levels=2, seed=seed, street=street,
                                   profile=GB)
                self.assertEqual(len(b.storeys), 2, (width, height, street))
                self.assertTrue(kinds(b) & {"bedroom", "kidsbedroom"}, kinds(b))
                self.assertEqual(len(b.stairs), 1)
                found = {k: v for k, v in audit(b, "house").items()
                         if v and not k.startswith("stat:")}
                self.assertEqual(found, {}, (width, height, street, seed))

    def test_the_flight_can_be_climbed_from_its_foot_whichever_side_the_street_is(self):
        # A flight is entered from its high end. With the street to the north
        # or west it stood against the back wall, so no one could step onto
        # it from the ground floor; and a bin or a sofa beside the foot shut
        # it in, because the walkway was drawn straight down the flight.
        from knoxbuild.layout.core import STAIR_RUN
        from knoxbuild.layout.furnishing import _blocks, _is_wall_piece, _tiles_under
        for width, height, street in ((3, 7, "S"), (3, 8, "N"), (8, 3, "E"), (7, 3, "W"),
                                      (3, 7, "N"), (7, 3, "W")):
            ww, hh = (width, height) if street in "SN" else (height, width)
            for seed in range(25):
                b = build_building(ww, hh, levels=2, seed=seed, street=street, profile=GB)
                x, y, d = b.stairs[0]
                dx, dy = (0, 1) if d == "N" else (1, 0)
                foot = (x + dx * STAIR_RUN, y + dy * STAIR_RUN)
                ground = b.storeys[0]
                rows, cols = len(ground.grid), len(ground.grid[0])
                inside = lambda p: 0 <= p[1] < rows and 0 <= p[0] < cols and ground.grid[p[1]][p[0]]
                solid = {t for role, fx, fy, o in ground.furniture
                         if _blocks(role) and not _is_wall_piece(role)
                         for t in _tiles_under(role, fx, fy, o)}
                flight = {(x + dx * i, y + dy * i) for i in range(STAIR_RUN)}
                where = (width, height, street, seed)
                self.assertTrue(inside(foot), where)
                self.assertNotIn(foot, solid, where)
                step = [(foot[0] + a, foot[1] + c) for a, c in ((1, 0), (-1, 0), (0, 1), (0, -1))]
                self.assertTrue(any(inside(p) and p not in solid and p not in flight
                                    for p in step), where)

    def test_nothing_stands_at_either_end_of_a_flight_or_beside_it(self):
        # Furniture sat diagonal from the foot, leaving a gap too tight to
        # climb through: the tile at each end of the flight and the one
        # either side of it stay empty, upstairs and down.
        from knoxbuild.layout.core import STAIR_RUN
        from knoxbuild.layout.furnishing import _blocks, _is_wall_piece, _tiles_under
        for width, height in ((3, 7), (4, 9), (4, 11), (5, 8), (5, 10), (5, 12)):
            for street in "SNEW":
                ww, hh = (width, height) if street in "SN" else (height, width)
                for seed in range(8):
                    b = build_building(ww, hh, levels=2, seed=seed, street=street, profile=GB)
                    x, y, d = b.stairs[0]
                    dx, dy = (0, 1) if d == "N" else (1, 0)
                    ends = ((x - dx, y - dy), (x + dx * STAIR_RUN, y + dy * STAIR_RUN))
                    land = {c for ex, ey in ends for c in ((ex, ey), (ex + dy, ey + dx), (ex - dy, ey - dx))}
                    for storey in b.storeys:
                        stood = {t for role, fx, fy, o in storey.furniture
                                 if _blocks(role) and not _is_wall_piece(role)
                                 for t in _tiles_under(role, fx, fy, o)}
                        self.assertFalse(stood & land, (width, height, street, seed))

    def test_elsewhere_nothing_changes(self):
        for width in (4, 5):
            for b in houses(width, 10, BASE) + houses(width, 10, None):
                self.assertEqual(len(b.storeys), 1)
        for b in houses(3, 8, BASE):
            self.assertEqual(len(b.storeys), 1)

    def test_wider_british_houses_are_built_as_before(self):
        for gb, base in zip(houses(7, 10, GB), houses(7, 10, BASE)):
            self.assertEqual([[r.kind for r in st.rooms] for st in gb.storeys],
                             [[r.kind for r in st.rooms] for st in base.storeys])


if __name__ == "__main__":
    unittest.main()
