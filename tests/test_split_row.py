"""A row cut into units still covers every tile of the building."""
import unittest

import numpy as np

from knoxbuild.footprint import Footprint, split_row


def row(width, depth):
    return Footprint(0, 0, np.ones((depth, width), dtype=bool), 0.0, depth, width)


class SplitRow(unittest.TestCase):
    def test_no_unit_is_left_out_of_the_row(self):
        for width, unit in ((14, 5), (9, 4), (23, 6), (40, 7)):
            parts = split_row(row(width, 8), unit, min_tiles=1, min_unit=1)
            covered = sum(int(p.mask.sum()) for p in parts)
            self.assertEqual(covered, width * 8, (width, unit))


if __name__ == "__main__":
    unittest.main()
