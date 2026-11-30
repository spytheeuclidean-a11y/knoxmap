"""Russian private sector: plot fences, wicket gates, roofs, garage tracks (overhaul step 3)."""
import os
import tempfile
import unittest
from unittest import mock

import numpy as np

from generator import pz_colors as C
from knoxbuild import catalog, fences, regional, yards


def _front(region, path_width=1):
    h = w = 16
    ground = np.full((h, w, 3), C.MEDIUM_GRASS, dtype=np.uint8)
    kerb = np.zeros((h, w), dtype=bool)
    kerb[10, :] = True
    ground[9, 5:5 + path_width] = C.PALE_CONCRETE
    return yards._front_boundary(5, 5, 0, 1, 2, 2, 6, 6, lambda x, y: True, ground, kerb, region)


class Wicket(unittest.TestCase):
    def test_a_path_through_a_russian_front_fence_gets_a_wicket(self):
        runs = _front("ru")
        self.assertEqual(len(runs), 1)
        pts, style, gates, _cells = runs[0]
        self.assertEqual(style, "tall_wooden")
        self.assertEqual(gates, [(5, 10)])
        self.assertEqual(pts[0][0], 0)                   # the fence runs across the path
        self.assertGreater(pts[1][0], 5)

    def test_a_wide_gap_stays_open(self):
        runs = _front("ru", path_width=3)
        self.assertEqual(len(runs), 2)
        self.assertTrue(all(not r[2] for r in runs))

    def test_gb_front_has_no_gates(self):
        for r in _front("gb"):
            self.assertEqual(r[2], [])


class PlotFences(unittest.TestCase):
    def _palette(self, russia):
        with tempfile.TemporaryDirectory() as out:
            return fences._palette(out, True, russia)

    def test_other_maps_get_no_russian_styles(self):
        styles, gates, _mod, _custom = self._palette(None)
        self.assertFalse([s for s in styles if s.startswith("ru_")])
        self.assertEqual(set(styles), set(fences.STYLES))

    def test_vanilla_fallback_has_every_plot_style_and_gate(self):
        styles, gates, *_ = self._palette(False)
        for i in range(fences.RU_PLOT_TALL):
            self.assertIn(f"ru_tall_{i}", styles)
            self.assertTrue(all(t.startswith("fencing_01_")
                                for t in styles[f"ru_tall_{i}"].values()))
        for i in range(fences.RU_PLOT_LOW):
            self.assertIn(f"ru_low_{i}", styles)

    def test_mod_rows_give_different_colours(self):
        if not catalog.RUS_FENCES:
            self.skipTest("no Project Russia catalog")
        styles, gates, *_ = self._palette(True)
        west = {styles[f"ru_tall_{i}"]["west1"] for i in range(fences.RU_PLOT_TALL)}
        self.assertEqual(len(west), fences.RU_PLOT_TALL)
        self.assertTrue(all(t.startswith("MV_RUS_village_fence_high_") for t in west))
        low = {styles[f"ru_low_{i}"]["west1"] for i in range(fences.RU_PLOT_LOW)}
        self.assertTrue(all(t.startswith("MV_RUS_village_fence_small_") for t in low))
        self.assertIn("ru_tall_0", gates)

    def test_boards_vary_per_plot_and_only_boards(self):
        picks = {fences.ru_plot_style("tall_wooden", [(10 + 7 * n, 3 * n)]) for n in range(60)}
        self.assertEqual(len(picks), fences.RU_PLOT_TALL)
        self.assertEqual(fences.ru_plot_style("tall_chainlink", [(1, 1)]), "tall_chainlink")
        self.assertEqual(fences.ru_plot_style("tall_wooden", [(4, 9)]),
                         fences.ru_plot_style("tall_wooden", [(4, 9)]))

    def test_custom_profile_accepts_the_mod_fence_sheets(self):
        import json
        tiles = {r: f"MV_RUS_village_fence_high_01_{n:03d}"
                 for r, n in (("west1", 0), ("west2", 1), ("north1", 2), ("north2", 3), ("nw", 4))}
        with tempfile.TemporaryDirectory() as out:
            with open(os.path.join(out, fences.FENCE_TILE_PROFILE), "w") as f:
                json.dump({"mod_id": "x", "styles": {"tall_wooden": tiles}}, f)
            styles, *_ = fences._palette(out, True)
            self.assertEqual(styles["tall_wooden"]["west1"], tiles["west1"])
            tiles["west1"] = "evil/../x_1"
            with open(os.path.join(out, fences.FENCE_TILE_PROFILE), "w") as f:
                json.dump({"mod_id": "x", "styles": {"tall_wooden": tiles}}, f)
            with self.assertRaises(Exception):
                fences._palette(out, True)


class Roofs(unittest.TestCase):
    def setUp(self):
        regional._RU_STYLES.clear()
        self.addCleanup(regional._RU_STYLES.clear)

    def test_private_houses_wear_several_roofs(self):
        with mock.patch("knoxbuild.layout._project_russia_ready", return_value=False):
            pool = regional.ru_house_styles("house")
            roofs = {s["roof"]["slopes"]["tiles"]["SlopeS1"] for s in pool}
            self.assertGreaterEqual(len(roofs), 3)
            self.assertEqual(len({s["name"] for s in pool}), len(pool))

    def test_blocks_keep_their_flat_roofs(self):
        with mock.patch("knoxbuild.layout._project_russia_ready", return_value=False):
            for s in regional.ru_house_styles("apartment", 5):
                self.assertFalse(s["roof"]["peaked"])
                self.assertNotRegex(s["name"], r"_r\d\d$")


class Tracks(unittest.TestCase):
    def test_woodpiles_need_the_mod(self):
        with mock.patch("knoxbuild.layout._project_russia_ready", return_value=False):
            self.assertIsNone(yards._ru_woodpiles())


if __name__ == "__main__":
    unittest.main()
