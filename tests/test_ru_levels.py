import hashlib
import random

import unittest
from itertools import product

from knoxbuild.build import DEFAULT_LEVELS, building_levels
from knoxbuild.regional import AREA_LEVEL_TABLE, area_level_pool
from knoxbuild.settings import Settings


class RuLevels(unittest.TestCase):
    def test_apartment_pools_follow_the_measured_towns(self):
        # Footprint to storeys, read off Magnitogorsk, Dolgoprudny and Tomsk.
        def mode(area):
            pool = area_level_pool("apartment", area, "ru")
            return max(set(pool), key=pool.count)
        self.assertEqual(mode(211), 2)           # Tomsk: small blocks are two storeys
        self.assertEqual(mode(880), 5)           # Magnitogorsk: the long slab is five
        self.assertEqual(mode(1250), 9)          # Dolgoprudny: nine
        self.assertTrue(set(area_level_pool("apartment", 2000, "ru")) & {12, 16, 17})
        # The slab that was once a tower: nothing under 1000 m2 is over nine.
        self.assertLessEqual(max(area_level_pool("apartment", 900, "ru")), 9)

    def test_houses_are_one_or_two(self):
        self.assertLessEqual(set(area_level_pool(None, 80, "ru")), {1, 2})

    def test_tagged_levels_beat_the_table(self):
        for region in (None, "gb", "cn", "ru"):
            with self.subTest(region=region):
                levels, measured = building_levels({"building:levels": "7"}, "apartment", 400,
                                                   random.Random(0), Settings(max_levels=12),
                                                   metres_per_tile=2.0, region=region)
                self.assertEqual((levels, measured), (7, True))

    def test_clamped_by_max_levels(self):
        for region in (None, "ru"):
            with self.subTest(region=region):
                s = Settings(max_levels=6)
                tagged = building_levels({"building:levels": "16"}, "apartment", 400,
                                         random.Random(0), s, metres_per_tile=2.0, region=region)
                self.assertEqual(tagged, (6, True))
                for seed in range(40):
                    levels, measured = building_levels({}, "apartment", 4000, random.Random(seed),
                                                       s, metres_per_tile=2.0, region=region)
                    self.assertTrue(1 <= levels <= 6 and not measured)

    def test_tiny_outline_on_ru_map(self):
        tag_sets = [{}, {"building:levels": "9"}, {"building:levels": "x"}]
        for tags, kind, tiles in product(tag_sets, (None, "apartment", "shop"), (0, 1, 3)):
            with self.subTest(tags=tags, kind=kind, tiles=tiles):
                levels, _ = building_levels(tags, kind, tiles, random.Random(1),
                                            Settings(max_levels=6), metres_per_tile=1.0, region="ru")
                self.assertTrue(1 <= levels <= 6)

    def test_us_gb_cn_pools_unchanged(self):
        # Digest of every pool from the code before the ru table existed.
        kinds = sorted(set(AREA_LEVEL_TABLE) | set(DEFAULT_LEVELS) | {"mall", "castle", "zzz"},
                       key=str)
        areas = [10, 60, 100, 120, 150, 300, 301, 600, 800, 900, 2000, 2500, 5000]
        got = {f"{r}|{k}|{a}": area_level_pool(k, a, r)
               for r in (None, "gb", "cn", "us") for k in kinds for a in areas}
        digest = hashlib.sha256(repr(sorted(got.items())).encode()).hexdigest()
        self.assertEqual(digest, "ab6725226143793aeb4e5fa346b48c956e7cca8f62590176a28039a7250d3fc3")


if __name__ == "__main__":
    unittest.main()
