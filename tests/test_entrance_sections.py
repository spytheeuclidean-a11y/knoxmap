import unittest

import numpy as np

from knoxbuild.apartment_sections import access_layout, section_entrances
from knoxbuild.footprint import Footprint, split_at


class SectionEntranceTests(unittest.TestCase):
    def test_outlying_points_follow_the_exterior_wall_once(self):
        fp = Footprint(10, 20, np.ones((12, 24), dtype=bool), 0, 12, 24)
        parts = split_at(fp, [0, 12, 24], along_x=True)
        tags = {"entrance": "staircase", "ref": "2"}
        points = [(22.5, 18.25, tags), (14, 34, tags), (28, 17.99, tags),
                  (10, 25, tags), (35.75, 26, tags)]
        self.assertEqual(section_entrances(fp, points, parts), [
            [(4, 14, tags), (0, 5, tags)],
            [(0.5, -1.75, tags), (13.75, 6, tags)],
        ])

    def test_main_and_staircase_share_a_hall(self):
        main = (0, 16, {"entrance": "main"})
        stair = (15, 10, {"entrance": "staircase"})
        access = access_layout(15, 19, None, 6, "auto", "W", [main, stair])
        self.assertEqual(access.entries, ((15, 10, "W"), (0, 16, "W")))

    def test_secondary_main_cannot_replace_a_missing_staircase(self):
        points = [(0, 16, {"entrance": "main"}), (30, 10, {"entrance": "staircase"})]
        self.assertIsNone(access_layout(15, 19, None, 6, "auto", "W", points))

    def test_closed_and_upper_floor_doors_stay_excluded(self):
        for tags in ({"locked": "yes"}, {"level": "1"}):
            points = [(0, 16, {"entrance": "main", **tags}), (15, 10, {"entrance": "staircase"})]
            access = access_layout(15, 19, None, 6, "auto", "W", points)
            self.assertEqual(access.entries, ((15, 10, "W"),))

    def test_door_on_a_one_tile_step_can_turn_into_the_hall(self):
        mask = [[y < 11 or x < 12 for x in range(13)] for y in range(24)]
        points = [(12.5, 11, {"entrance": "staircase"})]
        access = access_layout(13, 24, mask, 6, "auto", "E", points)
        self.assertEqual(access.entries, ((12, 11, "N"),))
