"""Dacha plots on allotment land (overhaul step 9)."""
import os
import tempfile
import unittest
from unittest import mock

import numpy as np
from PIL import Image
from shapely.geometry import Polygon, box

from generator import pz_colors as C
from knoxbuild import areas, dachas
from knoxbuild.yards import paint_paths


def _run(shapes, region="ru", mods=False):
    structures, lights = [], []
    with tempfile.TemporaryDirectory() as out:
        os.mkdir(os.path.join(out, "buildings"))
        ground = np.full((60, 80, 3), C.DIRT_ROWS_H, dtype=np.uint8)
        veg = np.full((60, 80, 3), C.VEG_NOTHING, dtype=np.uint8)
        Image.fromarray(ground, "RGB").save(os.path.join(out, "m.bmp"))
        Image.fromarray(veg, "RGB").save(os.path.join(out, "m_veg.bmp"))
        with mock.patch("knoxbuild.layout._project_russia_ready", return_value=mods):
            _n, fenced = paint_paths(out, "m", [], np.zeros((60, 80), dtype=bool),
                                     lights=lights, structures=structures,
                                     region=region, dachas=shapes)
        painted = np.asarray(Image.open(os.path.join(out, "m.bmp")))[:, :, :3].copy()
        planted = np.asarray(Image.open(os.path.join(out, "m_veg.bmp")))[:, :, :3].copy()
    return fenced, structures, lights, painted, planted


class Dachas(unittest.TestCase):
    def test_plots_fit_inside_the_shape_with_a_lane_between_rows(self):
        shape = box(5, 5, 5 + 2 * dachas.PLOT_W + 2, 5 + 2 * (dachas.PLOT_H + 1) + 2)
        boxes = dachas.plot_boxes(shape, lambda x, y: True)
        self.assertEqual(len(boxes), 4)
        ys = sorted({y for _x, y in boxes})
        self.assertEqual(ys[1] - ys[0], dachas.PLOT_H + dachas.LANE)
        self.assertEqual(dachas.plot_boxes(Polygon([(0, 0), (8, 0), (8, 8)]), lambda x, y: True), [])
        self.assertEqual(dachas.plot_boxes(shape, lambda x, y: False), [])

    def test_a_plot_has_fence_gate_hut_beds_and_line(self):
        fenced, structures, _l, painted, planted = _run([box(5, 5, 20, 18)])
        self.assertEqual(len(fenced), 1)
        ring, style, gates = fenced[0]
        self.assertEqual(style, "short_wooden")
        self.assertEqual(len(gates), 1)
        self.assertEqual(len(structures), 1)
        self.assertEqual(structures[0][2:4], (3, 3))
        self.assertTrue((planted == C.BED_SOIL).all(axis=2).any())
        self.assertTrue((planted == C.LINE_XM).all(axis=2).any())
        self.assertTrue((painted == C.DIRT).all(axis=2).any())

    def test_hut_is_a_closed_box_with_one_door(self):
        _f, structures, *_ = _run([box(5, 5, 20, 18)])
        tiles = structures[0][4]
        doors = [t for t in tiles if t[4].endswith("_035")]
        self.assertEqual(len(doors), 1)
        walls = {(x, y) for x, y, *_ in tiles}
        self.assertTrue({(0, 0), (3, 3), (1, 3), (3, 1)} <= walls)

    def test_no_shapes_changes_nothing(self):
        for region in ("gb", "ru", None):
            plain = _run(None, region=region)
            empty = _run([], region=region)
            self.assertEqual(plain[:3], empty[:3])
            self.assertTrue((plain[3] == empty[3]).all() and (plain[4] == empty[4]).all())
            self.assertEqual(plain[2], [])

    def test_mod_off_keeps_the_game_timber_walls(self):
        _f, structures, lights, *_ = _run([box(5, 5, 20, 18)], mods=False)
        self.assertTrue(all(t[4].startswith("walls_exterior_wooden") for t in structures[0][4]))
        self.assertEqual(lights, [])


class Areas(unittest.TestCase):
    def test_only_allotments_and_gardens_count(self):
        idx = areas.AreaIndex([(box(0, 0, 9, 9), {"landuse": "allotments"}),
                               (box(0, 0, 9, 9), {"leisure": "garden"}),
                               (box(0, 0, 9, 9), {"landuse": "farmland"}),
                               (box(0, 0, 9, 9), {"landuse": "residential"})])
        self.assertEqual(len(idx.dacha_shapes()), 2)


if __name__ == "__main__":
    unittest.main()
