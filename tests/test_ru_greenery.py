import unittest

from PIL import Image

from generator import pz_colors as C
from generator.osm import OSMFeature
from generator.rendering import vegetation as V
from tests.test_chunked_vegetation import DummyProjector


def planted(country):
    land = Image.new("RGB", (400, 400), C.MEDIUM_GRASS)
    veg = Image.new("RGB", (400, 400), C.VEG_NOTHING)
    block = OSMFeature(1, "way", {"building": "apartments"},
                       [(150, 150), (150, 250), (250, 250), (250, 150), (150, 150)])
    return V._paint_gardens(veg, land, [block], DummyProjector(), 1.0, country=country)


class RussianGreenery(unittest.TestCase):
    def test_a_russian_courtyard_has_far_more_trees(self):
        self.assertGreater(planted("RU"), 2 * planted(None))
        self.assertGreater(planted("KZ"), 2 * planted("GB"))

    def test_other_countries_are_planted_as_before(self):
        self.assertEqual(planted(None), planted("GB"))
        self.assertEqual(planted("UA"), planted(None))

    def test_the_big_tree_mix_is_russian_only_for_russian_countries(self):
        self.assertIn(C.TREE_HUGE, [c for c, *_ in V.RU_GARDEN_BIG_TREES])
        self.assertNotIn(C.TREE_HUGE, [c for c, *_ in V.GARDEN_BIG_TREES])


if __name__ == "__main__":
    unittest.main()
