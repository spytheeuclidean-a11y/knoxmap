"""Tests for seating orientation alignment (_align_seating)."""
import unittest

from knoxbuild.layout import Building, Plan, Room
from knoxbuild.layout.furnishing import _align_seating


def _make_room(w: int, h: int, furniture: list[tuple[str, int, int, str]]) -> Building:
    grid = [[1] * w for _ in range(h)]
    room = Room(x0=0, y0=0, x1=w - 1, y1=h - 1, kind="livingroom")
    plan = Plan(width=w, height=h, grid=grid, rooms=[room], furniture=list(furniture))
    return Building(width=w, height=h, storeys=[plan])


class SeatingAlignmentTests(unittest.TestCase):
    def test_armchairs_adjacent_to_coffee_table_face_it(self):
        b = _make_room(6, 6, [
            ("coffee_table", 2, 2, "W"),
            ("armchair_5", 3, 2, "W"),   # facing E (away from coffee_table at x=2)
            ("armchair_5", 3, 3, "W"),   # facing E (away from coffee_table at x=2)
        ])
        turned = _align_seating(b)
        self.assertEqual(turned, 2)
        self.assertEqual(b.storeys[0].furniture[1][3], "E")  # back to E, facing W toward table
        self.assertEqual(b.storeys[0].furniture[2][3], "E")

    def test_armchair_next_to_sofa_follows_sofa_orientation(self):
        b = _make_room(6, 6, [
            ("sofa_5", 1, 1, "W"),       # back to W, facing E
            ("armchair_5", 1, 3, "N"),   # beside sofa along W wall, wrong facing N
        ])
        turned = _align_seating(b)
        self.assertEqual(turned, 1)
        self.assertEqual(b.storeys[0].furniture[1][3], "W")

    def test_a_chair_in_front_of_a_sofa_is_not_turned_away_from_it(self):
        b = _make_room(8, 7, [
            ("sofa", 2, 2, "N"),        # back to N, facing S
            ("chair", 2, 3, "S"),       # in front of it, already facing it
        ])
        _align_seating(b)
        self.assertEqual(b.storeys[0].furniture[1][3], "S")

    def test_side_by_side_armchairs_align_and_never_face_into_wall(self):
        b = _make_room(5, 5, [
            ("armchair", 0, 4, "S"),     # at S wall, facing N
            ("armchair", 1, 4, "N"),     # beside it, facing S into the wall!
        ])
        _align_seating(b)
        self.assertEqual(b.storeys[0].furniture[0][3], "S")
        self.assertEqual(b.storeys[0].furniture[1][3], "S")

    def test_dining_chairs_keep_table_facing(self):
        b = _make_room(6, 6, [
            ("dining_table", 2, 2, "W"),
            ("chair", 1, 2, "W"),        # facing E toward dining_table
            ("chair", 3, 2, "E"),        # facing W toward dining_table
        ])
        turned = _align_seating(b)
        self.assertEqual(turned, 0)
        self.assertEqual(b.storeys[0].furniture[1][3], "W")
        self.assertEqual(b.storeys[0].furniture[2][3], "E")


if __name__ == "__main__":
    unittest.main()
