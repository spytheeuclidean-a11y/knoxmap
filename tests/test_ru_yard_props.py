"""Benches, mailboxes, gardens and a playground round the Russian blocks of flats."""
import os
import tempfile
import unittest
from unittest import mock

import numpy as np
from PIL import Image

from generator import pz_colors as C
from knoxbuild import ru_courtyards as R

W = H = 60


def _town(tmp):
    ground = np.zeros((H, W, 3), dtype=np.uint8)
    ground[:] = C.MEDIUM_GRASS
    ground[32:38] = C.DARK_ASPHALT              # a road along the south
    ground[31:32] = C.PALE_CONCRETE
    Image.fromarray(ground).save(os.path.join(tmp, "t.bmp"), format="BMP")
    os.makedirs(os.path.join(tmp, "buildings"))
    occupied = np.zeros((H, W), dtype=bool)
    occupied[20:28, 10:40] = True
    row = {"kind": "apartment", "file": "a.tbx", "tile_x": 10, "tile_y": 20,
           "width": 30, "height": 8}
    # a stair door on the south wall at x=25: outside (25, 28 - 20 = 8), inside (25, 7)
    doors = [(15, 8, 15, 7)]
    fronts = {(25, 28), (25, 29)}
    return row, occupied, doors, fronts


def _run(use_mod, seed=1):
    with tempfile.TemporaryDirectory() as tmp:
        row, occupied, doors, fronts = _town(tmp)
        with mock.patch("knoxbuild.yards._outside_doors", return_value=doors):
            placements, fences, counts = R.place_ru_courtyards(
                tmp, "t", os.path.join(tmp, "buildings"), [row], occupied, fronts,
                use_mod, seed=seed)
        tbx = ""
        for p in placements:
            with open(os.path.join(tmp, "buildings", p.tbx_path.split("/")[-1]),
                      encoding="utf-8") as f:
                tbx += f.read()
        return placements, fences, counts, tbx, occupied


class Courtyards(unittest.TestCase):
    def test_bench_by_the_stairs_with_and_without_the_mod(self):
        for use_mod, name in ((True, "furniture_seating_loz"), (False, "furniture_seating_outdoor_01")):
            hits = [c for s in range(8) for c in [_run(use_mod, s)[2]] if c["benches"]]
            self.assertTrue(hits, use_mod)
            self.assertTrue(any(name in _run(use_mod, s)[3] for s in range(8)))

    def test_mod_tiles_only_with_the_mod(self):
        for s in range(8):
            tbx = _run(False, s)[3]
            for mod_sheet in ("furniture_seating_loz", "MV_RUS_", "edit_ddd_RUS"):
                self.assertNotIn(mod_sheet, tbx)

    def test_nothing_stands_in_front_of_the_door_or_in_the_building(self):
        for s in range(8):
            _p, _f, _c, tbx, occupied = _run(True, s)
            self.assertTrue(occupied[20:28, 10:40].all())
            self.assertFalse(occupied[28:30, 25].any())

    def test_gardens_are_fence_runs_off_the_wall(self):
        seen = [f for s in range(12) for f in _run(False, s)[1]]
        self.assertTrue(seen)
        for pts, style, gates in seen:
            self.assertEqual(4, len(pts))
            self.assertEqual("white_picket", style)

    def test_grilles_on_ground_floor_windows_only_with_the_mod(self):
        windows = [(2 + 3 * i, 7, "N") for i in range(8)] + [(0, 3, "W")]
        with mock.patch.object(R, "ground_windows", return_value=windows), \
                mock.patch.object(R, "GRATING_BLOCKS", 1.0):
            on = "".join(_run(True, s)[3] for s in range(8))
            off = "".join(_run(False, s)[3] for s in range(8))
        self.assertIn("RUS_windows_house_gratings_01", on)
        self.assertNotIn("RUS_windows_house_gratings_01", off)

    def test_no_grilles_by_default(self):
        windows = [(2 + 3 * i, 7, "N") for i in range(8)]
        with mock.patch.object(R, "ground_windows", return_value=windows):
            on = "".join(_run(True, s)[3] for s in range(8))
        self.assertNotIn("RUS_windows_house_gratings_01", on)

    def test_only_region_ru_reaches_it(self):
        # GB and default maps stay byte-identical because build() never calls it for them.
        with open(os.path.join(os.path.dirname(__file__), "..", "knoxbuild", "build.py"),
                  encoding="utf-8") as f:
            src = f.read()
        self.assertEqual(1, src.count("place_ru_courtyards("))
        head = src[:src.index("place_ru_courtyards(")]
        self.assertIn('if region == "ru":', head[-500:])

    def test_a_town_with_no_blocks_gets_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            row, occupied, doors, fronts = _town(tmp)
            row["kind"] = "house"
            self.assertEqual(([], [], {k: 0 for k in R.place_ru_courtyards(
                tmp, "t", tmp, [row], occupied, fronts, True)[2]}),
                R.place_ru_courtyards(tmp, "t", tmp, [row], occupied, fronts, True))


if __name__ == "__main__":
    unittest.main()
