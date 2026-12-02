"""Quarantine checkpoints on the roads that run off a Russian map."""
import os
import random
import tempfile
import unittest

import numpy as np
from PIL import Image

from generator import pz_colors as C
from knoxbuild import ru_street as R


def ground(size=120, roads=()):
    img = np.zeros((size, size, 3), dtype=np.uint8)
    img[:] = C.MEDIUM_GRASS
    for y0, y1, x0, x1 in roads:
        img[y0:y1, x0:x1] = C.MEDIUM_ASPHALT
    return img


def built(img, occupied=None):
    g = R._Grid(img, np.zeros(img.shape[:2], dtype=bool) if occupied is None else occupied)
    rng = random.Random(1)
    n = sum(R._checkpoint(g, *e, rng) for e in R._entrances(g))
    return g, n


class Checkpoints(unittest.TestCase):
    def test_a_road_off_each_edge_gets_a_line_with_a_lane_and_a_boom_but_no_board(self):
        # one road along x (off W and E), one along y (off N and S)
        g, n = built(ground(roads=((55, 62, 0, 120), (0, 120, 70, 77))))
        self.assertEqual(n, 4)
        names = " ".join(t[4] for t in g.tiles)
        for part in ("RUS_Street_01_04", "Dbarrier"):
            self.assertIn(part, names)
        # the КАРАНТИН board (RUS_SignCity 64-65 and 72-73) was taken off the checkpoints
        for part in ("RUS_SignCity_06", "RUS_SignCity_07"):
            self.assertNotIn(part, names)

    def test_the_lane_is_left_open(self):
        g, _ = built(ground(roads=((55, 62, 0, 120),)))
        # West line at x = CHECK_INSET: road rows 55..61, the middle three are the lane.
        on_line = {y for x, y, z, layer, tile in g.tiles
                   if x == R.CHECK_INSET and "Street_01_04" in tile}
        mid = 58
        self.assertFalse({mid - 1, mid, mid + 1} & on_line)
        self.assertTrue({55, 61} <= on_line)

    def test_a_path_or_a_wide_junction_is_not_stopped(self):
        self.assertEqual(built(ground(roads=((55, 57, 0, 120),)))[1], 0)       # 2 tiles
        self.assertEqual(built(ground(roads=((40, 80, 0, 120),)))[1], 0)       # 40 tiles

    def test_nothing_goes_on_an_occupied_tile(self):
        occ = np.zeros((120, 120), dtype=bool)
        occ[55:62, R.CHECK_INSET] = True
        g, _ = built(ground(roads=((55, 62, 0, 120),)), occ)
        self.assertFalse([t for t in g.tiles if t[0] == R.CHECK_INSET and 55 <= t[1] < 62])

    def test_only_with_the_mod(self):
        d = tempfile.mkdtemp()
        Image.fromarray(ground(roads=((55, 62, 0, 120),))).save(os.path.join(d, "m.bmp"), format="BMP")
        os.makedirs(os.path.join(d, "b"))
        for mod, expect in ((True, 2), (False, 0)):
            _, counts = R.place_ru_street(d, "m", os.path.join(d, "b"),
                                          np.zeros((120, 120), dtype=bool), [], 1.0, mod)
            self.assertEqual(counts["checkpoints"], expect)


if __name__ == "__main__":
    unittest.main()
