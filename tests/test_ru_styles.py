"""Russian materials and roofs: the pool, and that no other region moved."""
import random
import unittest
from unittest import mock

from knoxbuild import catalog as C
from knoxbuild import regional
from knoxbuild.build import pick_style
from knoxbuild.settings import Settings

AMERICAN_WOOD = ("clapboard", "siding", "logs", "trailer")
READY = "knoxbuild.layout._project_russia_ready"

# pick_style names recorded from the code before the ru branch was added:
# 50 positions, rng seed 3, density 0.3, no mod tiles asked for.
SAMPLE_US_HOUSE = (
    'panel', 'brick', 'brick', 'brick', 'stucco', 'render', 'brick', 'brick', 'panel',
    'render', 'stucco', 'brick', 'brick', 'stucco', 'brick', 'brick', 'render', 'brick',
    'panel', 'render', 'render', 'panel', 'brick', 'brick', 'brick', 'brick', 'brick',
    'brick', 'painted', 'panel', 'brick', 'panel', 'stucco', 'brick', 'painted', 'brick',
    'render', 'panel', 'brick', 'panel', 'brick', 'brick', 'panel', 'brick', 'brick',
    'stucco', 'brick', 'brick', 'panel', 'painted',
)

SAMPLE_GB_HOUSE = (
    'gb_stucco', 'gb_brick', 'gb_brick', 'gb_painted', 'gb_brick', 'gb_brick', 'gb_brick',
    'gb_brick', 'gb_painted', 'gb_brick', 'gb_stucco', 'gb_brick', 'gb_brick', 'gb_brick',
    'gb_brick', 'gb_brick', 'gb_painted', 'gb_brick', 'gb_brick', 'gb_stucco',
    'gb_stucco', 'gb_brick', 'gb_brick', 'gb_brick', 'gb_brick', 'gb_brick', 'gb_stucco',
    'gb_painted', 'gb_brick', 'gb_render', 'gb_brick', 'gb_brick', 'gb_brick', 'gb_brick',
    'gb_stucco', 'gb_brick', 'gb_brick', 'gb_painted', 'gb_stucco', 'gb_painted',
    'gb_brick', 'gb_brick', 'gb_brick', 'gb_brick', 'gb_brick', 'gb_render', 'gb_brick',
    'gb_brick', 'gb_painted', 'gb_brick',
)

SAMPLE_US_APARTMENT = (
    'apartment~stucco', 'apartment~painted', 'apartment~brick', 'apartment~brick',
    'apartment~render', 'apartment~painted', 'apartment~brick', 'apartment~stucco',
    'apartment', 'apartment~painted', 'apartment~painted', 'apartment~painted',
    'apartment~render', 'apartment', 'apartment~painted', 'apartment~painted',
    'apartment~brick', 'apartment~brick', 'apartment~painted', 'apartment~painted',
    'apartment~render', 'apartment~stucco', 'apartment', 'apartment', 'apartment~painted',
    'apartment~stucco', 'apartment', 'apartment~stucco', 'apartment~render',
    'apartment~painted', 'apartment~painted', 'apartment~render', 'apartment~render',
    'apartment', 'apartment~painted', 'apartment~render', 'apartment', 'apartment~render',
    'apartment~brick', 'apartment~painted', 'apartment~painted', 'apartment~brick',
    'apartment~render', 'apartment~brick', 'apartment~brick', 'apartment~stucco',
    'apartment~stucco', 'apartment~stucco', 'apartment~painted', 'apartment~render',
)

SAMPLE_GB_APARTMENT = (
    'apartment~stucco', 'apartment~painted', 'apartment~brick', 'apartment~brick',
    'apartment~render', 'apartment~painted', 'apartment~brick', 'apartment~stucco',
    'apartment', 'apartment~painted', 'apartment~painted', 'apartment~painted',
    'apartment~render', 'apartment', 'apartment~painted', 'apartment~painted',
    'apartment~brick', 'apartment~brick', 'apartment~painted', 'apartment~painted',
    'apartment~render', 'apartment~stucco', 'apartment', 'apartment', 'apartment~painted',
    'apartment~stucco', 'apartment', 'apartment~stucco', 'apartment~render',
    'apartment~painted', 'apartment~painted', 'apartment~render', 'apartment~render',
    'apartment', 'apartment~painted', 'apartment~render', 'apartment', 'apartment~render',
    'apartment~brick', 'apartment~painted', 'apartment~painted', 'apartment~brick',
    'apartment~render', 'apartment~brick', 'apartment~brick', 'apartment~stucco',
    'apartment~stucco', 'apartment~stucco', 'apartment~painted', 'apartment~render',
)



def _names(kind, region, count=50):
    rng = random.Random(3)
    s = Settings()
    with mock.patch("knoxbuild.layout._melos_ready", return_value=False), \
            mock.patch("knoxbuild.layout._erika_ready", return_value=False):
        return tuple(pick_style(kind, 7 + (i % 10) * 13, 11 + (i // 10) * 17, rng, s,
                                density=0.3, region=region)["name"]
                     for i in range(count))


class RussianStyles(unittest.TestCase):
    def test_pool_has_no_american_wood(self):
        for kind in ("apartment", None):
            for ready in (False, True):
                with mock.patch(READY, return_value=ready):
                    for style in regional.ru_house_styles(kind):
                        self.assertFalse(any(w in style["name"] for w in AMERICAN_WOOD),
                                         style["name"])

    def test_blocks_are_flat_roofed(self):
        by_name = {s["name"]: s for s in C.HOUSE_STYLES}
        with mock.patch(READY, return_value=False):
            pool = regional.ru_house_styles("apartment")
        self.assertTrue(pool)
        flat = [regional._flat_roofed(by_name[n])["roof"]
                for n in regional.RU_BASES["apartment"]]
        for style in pool:
            self.assertFalse(style["roof"]["peaked"])
            self.assertIn(style["roof"], flat)

    def test_houses_keep_pitched_roofs(self):
        with mock.patch(READY, return_value=True):
            pool = regional.ru_house_styles(None)
        self.assertTrue(pool)
        self.assertTrue(all(s["roof"]["peaked"] for s in pool))

    def test_shutters_only_on_timber(self):
        with mock.patch(READY, return_value=False):
            for s in regional.ru_house_styles(None):
                self.assertEqual("shutters" in s, "timber" in s["name"], s["name"])

    def test_mod_walls_join_the_pool_when_ready(self):
        # The window pieces are swapped for the game's, so compare by the plain wall tile.
        panel = [w["entry"]["tiles"]["West"] for w in C.RUS_EXTERIOR_WALLS["panel"]]
        timber = [w["entry"]["tiles"]["West"] for w in C.RUS_EXTERIOR_WALLS["timber"]]
        for kind, wanted in (("apartment", panel), (None, timber)):
            with mock.patch(READY, return_value=True):
                on = [s["exterior"]["tiles"]["West"] for s in regional.ru_house_styles(kind)]
            with mock.patch(READY, return_value=False):
                off = [s["exterior"]["tiles"]["West"] for s in regional.ru_house_styles(kind)]
            self.assertTrue(any(e in wanted for e in on), kind)
            self.assertFalse(any(e in wanted for e in off), kind)

    def test_pick_style_region_ru(self):
        for kind in (None, "apartment"):
            for ready in (False, True):
                rng = random.Random(5)
                with mock.patch(READY, return_value=ready):
                    for i in range(200):
                        style = pick_style(kind, 5 + (i % 20) * 9, 5 + (i // 20) * 9,
                                           rng, Settings(), density=0.3, region="ru")
                        self.assertTrue(style["name"].startswith("ru_"), style["name"])
                        self.assertFalse(any(w in style["name"] for w in AMERICAN_WOOD))

    def test_ru_apartments_keep_the_apartment_fittings(self):
        with mock.patch(READY, return_value=False):
            style = pick_style("apartment", 40, 40, random.Random(1), Settings(),
                               density=0.3, region="ru")
        self.assertIn("shop_front", style)
        self.assertFalse(style["roof"]["peaked"])

    def test_other_regions_unchanged(self):
        self.assertEqual(_names(None, None), SAMPLE_US_HOUSE)
        self.assertEqual(_names(None, "gb"), SAMPLE_GB_HOUSE)
        self.assertEqual(_names("apartment", None), SAMPLE_US_APARTMENT)
        self.assertEqual(_names("apartment", "gb"), SAMPLE_GB_APARTMENT)


if __name__ == "__main__":
    unittest.main()
