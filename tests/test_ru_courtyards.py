"""Russian micro-districts: no concrete apron round blocks of flats
(docs/REGIONAL_PROFILES.md, Russia step 3)."""
import unittest

from generator.rendering import roads
from knoxbuild import regional
from tests.test_dense_blocks import building
from tests.test_gb_front import run, paved_fraction

INSIDE = (101, 101, 159, 159)


def slabs(kind):
    # 56 x 12 m slabs: over GB_HOUSE_MAX_M2, so only the Russian rule can unpave them.
    return [building(102, y, 56, 12, kind) for y in (102, 116, 130, 144)]


class RussianCourtyards(unittest.TestCase):
    def test_blocks_of_flats_get_no_apron_in_russia(self):
        for kind in ("apartments", "residential", "yes"):
            with self.subTest(kind=kind):
                self.assertEqual(paved_fraction(run(slabs(kind), "RU"), INSIDE), 0.0)
        self.assertGreater(paved_fraction(run(slabs("apartments"), None), INSIDE), 0.2)

    def test_belarus_and_kazakhstan_too(self):
        for country in ("BY", "KZ"):
            self.assertEqual(paved_fraction(run(slabs("apartments"), country), INSIDE), 0.0)

    def test_works_still_get_one(self):
        for kind in ("industrial", "commercial", "retail", "warehouse"):
            with self.subTest(kind=kind):
                self.assertGreater(paved_fraction(run(slabs(kind), "RU"), INSIDE), 0.2)

    def test_other_countries_are_untouched(self):
        # Same inputs, GB and no country: flats keep the apron, as before.
        self.assertGreater(paved_fraction(run(slabs("apartments"), "GB"), INSIDE), 0.2)
        self.assertEqual(run(slabs("apartments"), "GB").tobytes(),
                         run(slabs("apartments"), None).tobytes())

    def test_country_codes_match_regional(self):
        self.assertEqual(roads.RU_COUNTRIES,
                         {c for c, r in regional.COUNTRY_REGIONS.items() if r == "ru"})


if __name__ == "__main__":
    unittest.main()
