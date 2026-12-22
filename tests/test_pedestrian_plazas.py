"""Tests for distinguishing pedestrian streets, area:highway roads, minimap, and plaza planters."""
import unittest

import numpy as np
from PIL import Image, ImageDraw

from generator import pz_colors as C
from generator.osm import OSMFeature, classify
from generator.rendering.landcover import LANDSCAPE_FILL
from generator.rendering.projection import Projector
from generator.rendering.vegetation import _paint_plaza_planters
from generator.rendering.widths import ROAD_WIDTHS_M
from knoxbuild.worldmap import _on_paper


class PedestrianAndPlazaRendering(unittest.TestCase):
    def test_pedestrian_streets_are_concrete_and_narrower_than_plazas(self):
        self.assertEqual(LANDSCAPE_FILL["pedestrian"], C.PALE_CONCRETE)
        self.assertEqual(LANDSCAPE_FILL["plaza"], C.PAVING)
        self.assertEqual(ROAD_WIDTHS_M["pedestrian"], 6.0)

    def test_area_highway_carriageways_do_not_become_sandstone_plazas(self):
        self.assertEqual(
            classify({"highway": "residential", "area:highway": "residential"}, area=True),
            "road_minor",
        )
        self.assertEqual(
            classify({"highway": "service", "area:highway": "service"}, area=True),
            "road_service",
        )
        self.assertEqual(
            classify({"highway": "pedestrian", "area:highway": "pedestrian"}, area=True),
            "plaza",
        )

    def test_pedestrian_ways_stay_off_car_road_minimap(self):
        self.assertFalse(_on_paper("pedestrian", {"highway": "pedestrian"}))
        self.assertFalse(_on_paper("paved_path", {"highway": "footway"}))
        self.assertTrue(_on_paper("road_minor", {"highway": "residential"}))

    def test_large_plaza_gets_grass_and_greenery_planters(self):
        proj = Projector.build(55.07, -3.61, 55.071, -3.608, 1.0)
        landscape = Image.new("RGB", (proj.width, proj.height), C.MEDIUM_GRASS)
        veg = Image.new("RGB", (proj.width, proj.height), C.VEG_NOTHING)
        # Draw a large plaza covering most of the tile grid.
        ring_ll = [
            (55.0701, -3.6098),
            (55.0709, -3.6098),
            (55.0709, -3.6082),
            (55.0701, -3.6082),
            (55.0701, -3.6098),
        ]
        feat = OSMFeature(1, "way", {"highway": "pedestrian", "area": "yes"}, ring_ll)
        ld = ImageDraw.Draw(landscape)
        pts = [proj.to_px(la, lo) for la, lo in ring_ll]
        ld.polygon(pts, fill=C.PAVING)

        planted = _paint_plaza_planters(veg, landscape, [feat], proj, np.zeros((proj.height, proj.width), dtype=bool))
        self.assertGreater(planted, 0)
        land_arr = np.asarray(landscape)
        veg_arr = np.asarray(veg)
        self.assertTrue(np.all(land_arr == C.MEDIUM_GRASS, axis=2).any())
        self.assertTrue(np.any(veg_arr != 0))

    def test_planters_on_a_portrait_map_read_the_right_pixels(self):
        # Taller than wide: the planter check once read land_px[y, x], which
        # ran off the right edge past the map's width and killed the render.
        south, west, north, east = 55.07, -3.61, 55.0735, -3.6085
        proj = Projector.build(south, west, north, east, 1.0)
        self.assertGreater(proj.height, proj.width)
        landscape = Image.new("RGB", (proj.width, proj.height), C.PAVING)
        veg = Image.new("RGB", (proj.width, proj.height), C.VEG_NOTHING)
        ring_ll = [(south, west), (north, west), (north, east), (south, east), (south, west)]
        feat = OSMFeature(1, "way", {"highway": "pedestrian", "area": "yes"}, ring_ll)
        planted = _paint_plaza_planters(veg, landscape, [feat], proj, None)
        self.assertGreater(planted, 0)


if __name__ == "__main__":
    unittest.main()
