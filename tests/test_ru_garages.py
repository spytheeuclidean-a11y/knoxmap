"""Russian garage cooperatives: building=garages cut at 3.5 m
(docs/REGIONAL_PROFILES.md, RU step 5), modelled on test_gb_parking."""
import unittest

import numpy as np

from knoxbuild.build import row_units
from knoxbuild.footprint import MIN_ROOM_SIDE, place
from knoxbuild.regional import RU_GARAGE_FRONTAGE_M

GRID = np.zeros((300, 300), dtype=bool)


def footprint(w: int, h: int):
    ring = [(10.0, 10.0), (10.0 + w, 10.0), (10.0 + w, 10.0 + h),
            (10.0, 10.0 + h), (10.0, 10.0)]
    fp, reason = place(ring, GRID.copy(), max_side=1e9)
    assert fp is not None, reason
    return fp


def shape(units):
    return [(u.width, u.height, int(u.mask.sum())) for u in units]


class RussianGarages(unittest.TestCase):
    def test_a_garage_row_is_cut_at_three_and_a_half_metres(self):
        # 35 x 6 m at half a metre a tile: 7-tile doors, ten of them.
        self.assertEqual(RU_GARAGE_FRONTAGE_M, 3.5)
        units = row_units(footprint(70, 12), "garage", "garages", 0, 0.5, region="ru")
        self.assertEqual(len(units), 10)
        self.assertTrue(all(u.width == 7 for u in units))

    def test_nothing_narrower_than_a_room(self):
        # At a metre a tile 3.5 m is 4 tiles, under MIN_ROOM_SIDE: split_at
        # would drop every piece and leave the row whole, so the cut is held
        # to a room's width. 35 m gives seven garages, not ten.
        for length in (14, 35):
            units = row_units(footprint(length, 6), "garage", "garages", 0, 1.0,
                              region="ru")
            self.assertGreater(len(units), 1)
            self.assertTrue(all(u.width >= MIN_ROOM_SIDE for u in units))
        self.assertEqual(len(row_units(footprint(35, 6), "garage", "garages", 0, 1.0,
                                       region="ru")), 7)
        self.assertEqual(len(row_units(footprint(14, 6), "garage", "garages", 0, 1.0,
                                       region="ru")), 2)

    def test_gb_still_five_metres(self):
        # Recorded from the code before the Russian branch went in.
        self.assertEqual(shape(row_units(footprint(35, 6), "garage", "garages", 0, 1.0,
                                         region="gb")), [(5, 6, 30)] * 7)
        self.assertEqual(shape(row_units(footprint(60, 8), "garage", "garages", 0, 1.0,
                                         region="gb")), [(5, 8, 40)] * 12)
        # 14 tiles used to be 5 + (4, dropped) + 5, a hole in the row (bug hunt #24).
        self.assertEqual(shape(row_units(footprint(14, 6), "garage", "garages", 0, 1.0,
                                         region="gb")), [(7, 6, 42)] * 2)

    def test_no_region_is_unchanged(self):
        self.assertEqual(shape(row_units(footprint(35, 6), "garage", "garages", 0, 1.0)),
                         [(35, 6, 210)])
        self.assertEqual(shape(row_units(footprint(20, 6), "house", "terrace", 0, 1.0)),
                         [(20, 6, 120)])
        self.assertEqual(shape(row_units(footprint(35, 6), "shop", "retail", 0, 1.0)),
                         [(12, 6, 72), (11, 6, 66), (12, 6, 72)])
        self.assertEqual(shape(row_units(footprint(20, 6), "house", "terrace", 0, 1.0,
                                         region="gb")),
                         [(7, 6, 42), (6, 6, 36), (7, 6, 42)])

    def test_other_kinds_not_cut(self):
        for special, btag in (("garage", "garage"), ("shop", "retail")):
            self.assertEqual(len(row_units(footprint(35, 6), special, btag, 0, 1.0,
                                           region="ru")),
                             1 if btag == "garage" else 3)
        self.assertEqual(len(row_units(footprint(35, 6), "garage", "garage", 0, 1.0,
                                       region="ru")), 1)


if __name__ == "__main__":
    unittest.main()
