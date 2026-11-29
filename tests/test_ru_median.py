import unittest

import numpy as np
from PIL import Image

from generator import pz_colors as C
from generator.rendering.roads import _close_median_slivers

ASPHALT = (C.MEDIUM_ASPHALT, C.DARK_ASPHALT, C.DARKEST_ASPHALT, C.DARK_POTHOLE, C.LIGHT_POTHOLE)


def is_colour(ground, colours):
    mask = np.zeros(ground.shape[:2], dtype=bool)
    for c in colours:
        mask |= np.all(ground == c, axis=2)
    return mask


def road_with_median(gap, vertical=False):
    img = Image.new("RGB", (40, 40), C.MEDIUM_GRASS)
    px = img.load()
    for t in range(40):
        for a in list(range(10, 18)) + list(range(18 + gap, 26 + gap)):
            px[(t, a) if not vertical else (a, t)] = C.MEDIUM_ASPHALT
    _close_median_slivers(img, ASPHALT, is_colour)
    return img


class MedianSlivers(unittest.TestCase):
    def test_a_thin_median_is_closed_either_way_round(self):
        for gap in (1, 2):
            for vertical in (False, True):
                with self.subTest(gap=gap, vertical=vertical):
                    img = road_with_median(gap, vertical)
                    cell = (20, 18) if not vertical else (18, 20)
                    self.assertEqual(img.getpixel(cell), C.MEDIUM_ASPHALT)

    def test_a_real_median_stays_grass(self):
        img = road_with_median(4)
        self.assertEqual(img.getpixel((20, 19)), C.MEDIUM_GRASS)

    def test_grass_beside_one_road_is_left_alone(self):
        img = Image.new("RGB", (40, 40), C.MEDIUM_GRASS)
        for t in range(40):
            for a in range(10, 18):
                img.putpixel((t, a), C.MEDIUM_ASPHALT)
        _close_median_slivers(img, ASPHALT, is_colour)
        self.assertEqual(img.getpixel((20, 18)), C.MEDIUM_GRASS)


if __name__ == "__main__":
    unittest.main()
