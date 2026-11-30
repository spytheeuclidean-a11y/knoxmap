"""Russian landmarks (overhaul step 10): church, graves, monuments, mosaics.

Only region "ru" with Project Russia Tiles may change; the other tests pin that."""
import random
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np
from shapely.geometry import Point, box

from generator.structures import STATUES, ramp_tile
from knoxbuild import catalog as C
from knoxbuild import props, regional
from knoxbuild.build import pick_style
from knoxbuild.settings import Settings
from knoxbuild.structures import ru_monument_rows
from knoxbuild.tbx import MOSAIC_WIDE, mosaic_dressing

READY = "knoxbuild.layout._project_russia_ready"


def storey(w, h, windows=(), doors=()):
    return SimpleNamespace(grid=[[1] * w for _ in range(h)], windows=list(windows), doors=list(doors))


class Always(random.Random):
    def random(self):
        return 0.0


class Mosaics(unittest.TestCase):
    def test_blank_face_gets_a_six_tile_mural(self):
        got = mosaic_dressing([storey(10, 8)] * 5, Always())
        self.assertEqual(list(got), [4])                 # the top storey first
        tiles = got[4]
        self.assertEqual(len(tiles), MOSAIC_WIDE)
        self.assertTrue(set(tiles.values()) <= set(C.RUS_MOSAICS["N"]) | set(C.RUS_MOSAICS["W"]))

    def test_windows_and_doors_keep_it_off(self):
        # an 8 x 6 block: every south and east edge carries a window
        edges = [(x, 6, "N") for x in range(8)] + [(8, y, "W") for y in range(6)]
        self.assertEqual(mosaic_dressing([storey(8, 6, windows=edges)] * 5, Always()), {})

    def test_short_blocks_and_share(self):
        self.assertEqual(mosaic_dressing([storey(10, 8)] * 2, Always()), {})
        never = mock.Mock(random=lambda: 0.99)
        self.assertEqual(mosaic_dressing([storey(10, 8)] * 5, never), {})

    def test_west_mural_reads_back_along_the_wall(self):
        got = mosaic_dressing([storey(5, 8)] * 3, Always())     # only the east face is long enough
        (level, tiles), = got.items()
        along = [tiles[k] for k in sorted(tiles, key=lambda p: p[1])]
        self.assertEqual([int(t[-3:]) for t in along], sorted((int(t[-3:]) for t in along), reverse=True))


class Church(unittest.TestCase):
    def test_style_uses_the_cream_walls(self):
        base = C.SPECIAL_STYLES["church"]
        style = regional.ru_church_style(base)
        self.assertEqual(style["exterior"]["tiles"]["West"], "RUS_Church_01_000")
        self.assertEqual(style["roof"], base["roof"])

    def test_only_ru_with_the_mod(self):
        cfg = Settings.from_dict({"preset": "city"})
        rng = random.Random(1)
        with mock.patch(READY, return_value=True):
            self.assertEqual(pick_style("church", 5, 5, rng, cfg, region="ru")["name"], "ru_church")
            for region in ("gb", None):
                self.assertNotEqual(pick_style("church", 5, 5, rng, cfg, region=region)["name"], "ru_church")
        with mock.patch(READY, return_value=False):
            self.assertNotEqual(pick_style("church", 5, 5, rng, cfg, region="ru")["name"], "ru_church")
            self.assertIsNone(regional.ru_church_dome())
        with mock.patch(READY, return_value=True):
            self.assertEqual(regional.ru_church_dome(), "RUS_Church_01_040")

    def test_block_styles_carry_mosaics_only_with_the_mod(self):
        regional._RU_STYLES.clear()
        with mock.patch(READY, return_value=True):
            self.assertTrue(all(s.get("mosaic") for s in regional.ru_house_styles("apartment", 5)))
            self.assertFalse(any(s.get("mosaic") for s in regional.ru_house_styles("house", 2)))
        regional._RU_STYLES.clear()
        with mock.patch(READY, return_value=False):
            self.assertFalse(any(s.get("mosaic") for s in regional.ru_house_styles("apartment", 5)))
        regional._RU_STYLES.clear()


class Monuments(unittest.TestCase):
    ROWS = [[1, 1, 0, "Furniture", STATUES[0]], [4, 4, 0, "Furniture", STATUES[1]],
            [9, 9, 0, "Floor", ramp_tile("N", 10)], [2, 2, 0, "Floor", ramp_tile("N", 20)]]

    def test_swaps_statues_and_stones_only(self):
        got = ru_monument_rows(self.ROWS)
        self.assertTrue(all(r[4].startswith("statues_loz_") for r in got[:3]))
        self.assertEqual(got[2][3:], ["Furniture", "statues_loz_001"])
        self.assertEqual(got[3], self.ROWS[3])           # a block of an obelisk is left

    def test_nothing_without_the_sprites(self):
        with mock.patch.object(C, "RUS_OBJECTS", {}):
            self.assertEqual(ru_monument_rows(self.ROWS), self.ROWS)


class Graves(unittest.TestCase):
    def cemetery(self, rus):
        blocked = np.zeros((40, 40), dtype=bool)
        tiles, plots = [], [] if rus else None

        def put_layer(x, y, layer, tile, block=True):
            if tile:
                tiles.append((x, y, layer, tile))
            return True

        n = props._place_cemetery(box(2, 2, 30, 30), 40, 40, 2, 3, 1000, blocked, put_layer,
                                  random.Random(3), Point, rus=rus, plots=plots)
        return n, tiles, plots

    def test_ru_graves_are_fenced_plots(self):
        n, tiles, plots = self.cemetery(True)
        graves = [t for t in tiles if t[3].startswith("graveyard_loz_")]
        self.assertEqual(len(graves), n)
        self.assertEqual(len(plots), n)
        self.assertFalse(any("cemetary" in t[3] and t[2] == "FloorFurniture" for t in tiles))

    def test_default_graves_unchanged(self):
        n, tiles, plots = self.cemetery(False)
        self.assertIsNone(plots)
        self.assertFalse(any(t[3].startswith("graveyard_loz_") for t in tiles))
        self.assertTrue(any("cemetary" in t[3] for t in tiles))

    def test_place_props_hands_back_the_plot_fences(self):
        import os
        from tempfile import TemporaryDirectory
        from PIL import Image
        from generator import pz_colors as G
        with TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "b"))
            Image.new("RGB", (60, 60), G.MEDIUM_GRASS).save(os.path.join(d, "m.bmp"))
            areas = SimpleNamespace(_items=[(box(2, 2, 50, 50), {"category": "cemetery"})])
            fences = []
            _p, counts = props.place_props(d, "m", os.path.join(d, "b"), np.zeros((60, 60), bool),
                                           areas, 1.0, rus=True, plot_fences=fences)
            self.assertGreater(counts["graves"], 0)
            self.assertEqual(len(fences), counts["graves"])
            pts, style = fences[0]
            self.assertEqual((pts[0], pts[-1], style), (pts[-1], pts[0], "black_metal"))


if __name__ == "__main__":
    unittest.main()
