"""Bridges over water: the river shows beside the deck, and rails follow it.

A bridge that is not square to the tiles used to keep its ordinary road
painting, so its verges and pavements were laid as a street-wide band across
the river and it read as a road. Its rails were also placed across the ends,
where the deck meets the bank.
"""
import json
import os
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import LineString, box

from generator import pz_colors as C
from generator import renderer
from generator import structures
from generator.osm import OSMFeature
from generator.rendering.projection import Projector

SOUTH, WEST, NORTH, EAST = 40.0, -85.0, 40.0018, -84.9978


def _proj():
    return Projector.build(SOUTH, WEST, NORTH, EAST, 1.0, 0.0)


def _ring(proj, points):
    return [proj.to_latlon(x, y) for x, y in points] + [proj.to_latlon(*points[0])]


def _render(features):
    with tempfile.TemporaryDirectory() as out:
        res = renderer.render(features, SOUTH, WEST, NORTH, EAST,
                              meters_per_tile=1.0, output_dir=out, map_name="wb")
        land = np.asarray(Image.open(res.landscape_path).convert("RGB"))
        with open(os.path.join(out, "wb_structures.json"), encoding="utf-8") as f:
            made = json.load(f)
    return land, made


def _rails(made):
    return [(x, y, z, tile) for x, y, z, layer, tile in made["tiles"]
            if layer == "Furniture" and z == 0
            and tile in (structures.RAIL_W, structures.RAIL_N, structures.RAIL_NW)]


def _river(proj, x0, x1):
    h = proj.height
    return OSMFeature(1, "way", {"natural": "water"},
                      _ring(proj, [(x0, 0), (x1, 0), (x1, h), (x0, h)]))


class SquaredBridge(unittest.TestCase):
    def setUp(self):
        self.proj = _proj()
        w, h = self.proj.width, self.proj.height
        river = _river(self.proj, w * 0.46, w * 0.54)
        # The bridge way is only the span between the banks, as OSM maps it.
        bridge = OSMFeature(2, "way", {"highway": "residential", "bridge": "yes"},
                            [self.proj.to_latlon(w * 0.40, h * 0.5),
                             self.proj.to_latlon(w * 0.60, h * 0.5)])
        self.land, self.made = _render([river, bridge])

    def test_the_river_shows_on_both_sides_of_the_deck(self):
        w, h = self.proj.width, self.proj.height
        mid = int(w * 0.5)
        self.assertNotEqual(tuple(self.land[int(h * 0.5), mid]), C.WATER)
        self.assertEqual(tuple(self.land[int(h * 0.5) - 6, mid]), C.WATER)
        self.assertEqual(tuple(self.land[int(h * 0.5) + 6, mid]), C.WATER)

    def test_rails_run_along_the_sides_and_not_across_the_ends(self):
        h = self.proj.height
        rails = _rails(self.made)
        self.assertTrue(rails)
        # Along x the sides are north and south edges: rail tiles carry "N".
        self.assertTrue(all(tile == structures.RAIL_N for _x, _y, _z, tile in rails))
        self.assertTrue(any(y < h * 0.5 for _x, y, _z, _t in rails))
        self.assertTrue(any(y > h * 0.5 for _x, y, _z, _t in rails))


class BridgeOverRoadAndRiver(unittest.TestCase):
    def test_it_is_railed_over_the_water(self):
        proj = _proj()
        w, h = proj.width, proj.height
        river = _river(proj, w * 0.46, w * 0.54)
        bridge = OSMFeature(2, "way", {"highway": "residential", "bridge": "yes"},
                            [proj.to_latlon(w * 0.30, h * 0.5), proj.to_latlon(w * 0.70, h * 0.5)])
        # A street passes under the bridge on the bank, away from its ends.
        street = OSMFeature(3, "way", {"highway": "residential"},
                            [proj.to_latlon(w * 0.36, h * 0.3), proj.to_latlon(w * 0.36, h * 0.7)])
        _land, made = _render([river, bridge, street])
        self.assertTrue(any(w * 0.46 <= x <= w * 0.54 for x, _y, _z, _t in _rails(made)))


class DiagonalBridge(unittest.TestCase):
    def setUp(self):
        self.proj = _proj()
        w, h = self.proj.width, self.proj.height
        river = _river(self.proj, w * 0.46, w * 0.54)
        # A 45-degree crossing: too far off square to be laid square.
        bridge = OSMFeature(2, "way", {"highway": "residential", "bridge": "yes"},
                            [self.proj.to_latlon(w * 0.40, h * 0.40),
                             self.proj.to_latlon(w * 0.60, h * 0.60)])
        self.land, self.made = _render([river, bridge])

    def test_the_river_survives_beside_the_diagonal_deck(self):
        w, h = self.proj.width, self.proj.height
        mid = (int(w * 0.5), int(h * 0.5))
        self.assertNotEqual(tuple(self.land[mid[1], mid[0]]), C.WATER)
        # Five tiles off the centre line is clear of the deck (three tiles
        # each way) and, before the fix, inside the verges and pavement band.
        self.assertEqual(tuple(self.land[mid[1] + 5, mid[0] - 5]), C.WATER)

    def test_rails_do_not_run_across_the_ends(self):
        rails = _rails(self.made)
        self.assertTrue(rails)
        for item in rails:
            self.assertIn(item[3], (structures.RAIL_N, structures.RAIL_W))


class RailCaps(unittest.TestCase):
    def test_no_rail_tile_falls_in_the_end_caps(self):
        img = Image.new("RGB", (60, 40), C.WATER)
        ImageDraw.Draw(img).rectangle([10, 10, 30, 15], fill=C.MEDIUM_ASPHALT)
        plan = structures.Plan()
        line = LineString([(10.5, 12.5), (30.5, 12.5)])
        plan.water_rails = [(box(10, 10, 31, 16), line, 6)]
        structures.rail_water(plan, img, C.WATER)
        made = plan.rows()
        self.assertTrue(made)
        # Along x, only the north and south sides are railed; every tile the
        # end caps would have produced is skipped.
        self.assertTrue(all(tile == structures.RAIL_N for _x, _y, _z, _l, tile in made))
        self.assertFalse(any(x <= 11 or x >= 30 for x, _y, _z, _l, _t in made))


class PierRails(unittest.TestCase):
    """A pier is railed by the same pass, and so must be handed the same three.

    plan_piers appended the shape on its own where every other producer
    appends (shape, line, width), so rail_water - which unpacks all three -
    threw `cannot unpack non-iterable Polygon object` and took the whole
    render down with it on any map that had a pier on it.
    """

    def _plan(self):
        from generator.rendering.widths import _way_width_m

        proj = _proj()
        w, h = proj.width, proj.height
        pier = OSMFeature(3, "way", {"man_made": "pier"},
                          [proj.to_latlon(w * 0.5, h * 0.3),
                           proj.to_latlon(w * 0.5, h * 0.7)])
        plan = structures.Plan()
        structures.plan_piers({"pier": [pier]}, proj, 1.0, _way_width_m, plan)
        return plan

    @staticmethod
    def _deck(img):
        # The renderer paints the deck before railing it; rails go round it.
        w, h = img.size
        ImageDraw.Draw(img).line([(w * 0.5, h * 0.3), (w * 0.5, h * 0.7)],
                                 fill=C.PALE_CONCRETE, width=3)
        return img

    def test_a_pier_is_planned_as_shape_line_and_width(self):
        plan = self._plan()
        self.assertTrue(plan.water_rails)
        for entry in plan.water_rails:
            shape, line, width, *_ = entry      # the unpacking that crashed
            self.assertTrue(hasattr(shape, "bounds"))
            self.assertGreater(line.length, 0)
            self.assertGreater(width, 0)

    def test_railing_a_pier_does_not_throw(self):
        plan = self._plan()
        img = self._deck(Image.new("RGB", (_proj().width, _proj().height), C.WATER))
        structures.rail_water(plan, img, C.WATER)   # used to raise TypeError
        self.assertTrue(plan.rows(), "a pier over water got no railing at all")

    def test_the_landward_end_is_open_and_the_seaward_end_railed(self):
        # The bank is the top half: the pier runs from it out into the water.
        plan = self._plan()
        proj = _proj()
        img = Image.new("RGB", (proj.width, proj.height), C.WATER)
        img.paste(C.MEDIUM_GRASS, (0, 0, proj.width, proj.height // 2))
        self._deck(img)
        structures.rail_water(plan, img, C.WATER)
        ys = [y for _x, y, _z, layer, _t in plan.rows() if layer == "Furniture"]
        self.assertTrue(ys)
        self.assertGreaterEqual(min(ys), proj.height // 2)        # nothing on the bank
        self.assertGreaterEqual(max(ys), int(proj.height * 0.7))  # the far end is railed


if __name__ == "__main__":
    unittest.main()
