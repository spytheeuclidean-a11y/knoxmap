"""A pier is built from its man_made=pier tag alone.

Two real piers came out with no railing at all. Naples Pier is mapped inside a
construction site that runs out over the water, and the site's lawn hid the
sea from the rail pass. Huntington Beach Pier is tagged highway=footway (and is
an outline, area=yes), so it was drawn as a footpath and never seen as a pier.
"""
import json
import os
import tempfile
import unittest

from PIL import Image

from generator import osm, renderer, structures
from generator import pz_colors as C
from generator.osm import OSMFeature
from generator.rendering.projection import Projector

SOUTH, WEST, NORTH, EAST = 40.0, -85.0, 40.0018, -84.9978


def _proj():
    return Projector.build(SOUTH, WEST, NORTH, EAST, 1.0, 0.0)


def _ring(proj, points):
    return [proj.to_latlon(x, y) for x, y in points] + [proj.to_latlon(*points[0])]


def _sea(proj):
    """Sea over the bottom half of the map; the top half is the shore.

    A coastline, as real sea is mapped: it is painted first, under the land
    use, which is how a site mapped out over it covered it.
    """
    w, h = proj.width, proj.height
    # Land on the left of the way, water on the right: west to east, land north.
    return OSMFeature(1, "way", {"natural": "coastline"},
                      [proj.to_latlon(-20, h // 2), proj.to_latlon(w + 20, h // 2)])


def _line_pier(proj, tags):
    w, h = proj.width, proj.height
    return OSMFeature(2, "way", {"man_made": "pier", **tags},
                      [proj.to_latlon(w // 2, h * 0.3), proj.to_latlon(w // 2, h * 0.8)])


def _render(features, ground=False):
    with tempfile.TemporaryDirectory() as out:
        res = renderer.render(features, SOUTH, WEST, NORTH, EAST,
                              meters_per_tile=1.0, output_dir=out, map_name="pd")
        if ground:
            return Image.open(res.landscape_path).convert("RGB").copy()
        with open(os.path.join(out, "pd_structures.json"), encoding="utf-8") as f:
            return json.load(f)["tiles"]


def _rails(tiles, kind):
    names = set(kind.values())
    return [(x, y) for x, y, z, layer, t in tiles
            if layer == "Furniture" and z == 0 and t in names]


def _planks(tiles):
    return [(x, y) for x, y, z, layer, t in tiles
            if layer == "Floor" and z == 0 and t == structures.PIER_FLOOR_WOOD]


class Classified(unittest.TestCase):
    def test_a_pier_tagged_as_a_footway_is_a_pier(self):
        self.assertEqual(osm.classify({"highway": "footway", "man_made": "pier"}), "pier")

    def test_a_pier_outline_is_a_pier(self):
        tags = {"highway": "footway", "man_made": "pier", "area": "yes",
                "bridge": "yes", "layer": "1"}
        self.assertEqual(osm.classify(tags, area=True), "pier")


class Railed(unittest.TestCase):
    def setUp(self):
        self.proj = _proj()
        self.w, self.h = self.proj.width, self.proj.height

    def _check_railed(self, rails):
        mid, shore = self.w // 2, self.h // 2
        out = [(x, y) for x, y in rails if y > shore + 2]
        self.assertTrue(any(x < mid for x, _ in out), "no rail on the west side")
        self.assertTrue(any(x > mid for x, _ in out), "no rail on the east side")
        self.assertTrue(any(y >= int(self.h * 0.8) - 1 for _, y in out),
                        "the seaward end is open")
        self.assertFalse([p for p in rails if p[1] < shore - 1], "a rail on the shore")

    def test_land_use_over_the_water_does_not_hide_the_sea(self):
        # Naples: a construction site runs out over the water around the pier,
        # with the pier's buildings on it.
        mid, h = self.w // 2, self.h
        site = OSMFeature(3, "way", {"landuse": "construction"},
                          _ring(self.proj, [(mid - 15, h * 0.35), (mid + 15, h * 0.35),
                                            (mid + 15, h * 0.85), (mid - 15, h * 0.85)]))
        hut = OSMFeature(4, "way", {"building": "yes"},
                         _ring(self.proj, [(mid - 2, h * 0.7), (mid + 2, h * 0.7),
                                           (mid + 2, h * 0.7 + 4), (mid - 2, h * 0.7 + 4)]))
        tiles = _render([_sea(self.proj), site, hut, _line_pier(self.proj, {})])
        self._check_railed(_rails(tiles, structures.PIER_RAIL_WOOD))

    def test_an_outline_pier_tagged_as_a_footway_is_railed(self):
        # Huntington Beach: highway=footway, area=yes, bridge=yes, concrete.
        mid, h = self.w // 2, self.h
        pier = OSMFeature(5, "way", {"man_made": "pier", "highway": "footway", "area": "yes",
                                     "bridge": "yes", "layer": "1", "surface": "concrete"},
                          _ring(self.proj, [(mid - 3, h * 0.3), (mid + 3, h * 0.3),
                                            (mid + 3, h * 0.8), (mid - 3, h * 0.8)]))
        tiles = _render([_sea(self.proj), pier])
        self._check_railed(_rails(tiles, structures.PIER_RAIL_METAL))
        self.assertFalse(_planks(tiles), "a concrete pier got plank floor")

    def test_connected_finger_pier_stays_joined_after_snapping(self):
        # Marina del Gargano: a spine pier angled slightly off-grid and a
        # finger pier branching off it in the water. Rotating both ways
        # independently used to leave a water gap at the T-junction.
        mid, h = self.w // 2, self.h
        spine = OSMFeature(6, "way", {"man_made": "pier"},
                           [self.proj.to_latlon(mid, h * 0.3),
                            self.proj.to_latlon(mid + 10, h * 0.85)])
        # Midpoint of spine is (mid + 5, h * 0.575) — strictly in the water
        finger = OSMFeature(7, "way", {"man_made": "pier"},
                            [self.proj.to_latlon(mid + 5, h * 0.575),
                             self.proj.to_latlon(mid + 30, h * 0.55)])
        plan = structures.Plan()
        structures.plan_piers(
            {"coastline": [_sea(self.proj)], "pier": [finger, spine]},
            self.proj, 1.0, lambda _f, _k: 3.0, plan,
        )
        self.assertEqual(len(plan.piers), 2)
        self.assertTrue(plan.piers[0].intersects(plan.piers[1]),
                        "branching finger pier detached from spine pier")

    def test_a_finger_joins_where_it_is_mapped_whichever_way_the_spine_is_drawn(self):
        mid, y0, y1 = self.w // 2, self.h * 0.3, self.h * 0.9
        spine = [self.proj.to_latlon(mid, y0), self.proj.to_latlon(mid + 25, y1)]
        joint = (mid + 20, y0 + 0.8 * (y1 - y0))              # 80% of the way out
        for points in (spine, spine[::-1]):
            finger = OSMFeature(7, "way", {"man_made": "pier"},
                                [self.proj.to_latlon(*joint),
                                 self.proj.to_latlon(joint[0] + 30, joint[1] - 4)])
            # A second finger off the end of the first, longer than it.
            tip = OSMFeature(8, "way", {"man_made": "pier"},
                             [self.proj.to_latlon(joint[0] + 64, joint[1] + 2),
                              self.proj.to_latlon(joint[0] + 30, joint[1] - 4)])
            plan = structures.Plan()
            structures.plan_piers(
                {"coastline": [_sea(self.proj)],
                 "pier": [tip, finger, OSMFeature(6, "way", {"man_made": "pier"}, points)]},
                self.proj, 1.0, lambda _f, _k: 3.0, plan)
            x, y = self.proj.to_px(*finger.geometry[0])
            self.assertAlmostEqual(x, mid, delta=1)
            self.assertAlmostEqual(y, joint[1], delta=4)
            end = self.proj.to_px(*finger.geometry[1])
            self.assertAlmostEqual(end[1], y, delta=1)         # still runs out sideways
            join = self.proj.to_px(*tip.geometry[0])
            self.assertLess(abs(join[0] - end[0]) + abs(join[1] - end[1]), 1.5)


class HutOnThePier(unittest.TestCase):
    def test_a_hut_wider_than_the_deck_stands_on_it_and_is_not_railed_through(self):
        # Naples: 8 m huts at the far end of a narrower pier.
        proj = _proj()
        w, h = proj.width, proj.height
        mid, y0 = w // 2, int(h * 0.7)
        hut = OSMFeature(7, "way", {"building": "yes"},
                         _ring(proj, [(mid - 4, y0), (mid + 4, y0), (mid + 4, y0 + 8), (mid - 4, y0 + 8)]))
        feats = [_sea(proj), hut, _line_pier(proj, {})]
        tiles = _render(feats)
        land = _render(feats, ground=True)
        inside = {(x, y) for x in range(mid - 3, mid + 3) for y in range(y0 + 1, y0 + 7)}
        self.assertFalse([p for p in inside if land.getpixel(p) == C.WATER], "the hut is in the water")
        self.assertFalse(set(_rails(tiles, structures.PIER_RAIL_WOOD)) & inside, "a rail through the hut")
        self.assertTrue(inside <= set(_planks(tiles)), "the hut does not stand on the deck")


class Straight(unittest.TestCase):
    """A pier a few degrees off square is laid as one straight run on the
    grid, from where it leaves the bank, instead of stepping like a road."""

    def setUp(self):
        self.proj = _proj()
        w, h = self.proj.width, self.proj.height
        self.bank = (w // 2, int(h * 0.3))
        self.pier = OSMFeature(8, "way", {"man_made": "pier"},
                               [self.proj.to_latlon(*self.bank),
                                self.proj.to_latlon(w // 2 + 12, int(h * 0.8))])

    def test_an_angled_pier_comes_out_straight(self):
        planks = _planks(_render([_sea(self.proj), self.pier]))
        out = [x for x, y in planks if y > self.proj.height // 2]
        self.assertTrue(out)
        self.assertLessEqual(max(out) - min(out), 5, "the deck steps sideways")
        self.assertLessEqual(abs(min(out) - self.bank[0]), 3, "the deck left the bank")

    def test_a_hut_on_it_moves_with_it_and_is_not_pushed_off(self):
        w, h = self.proj.width, self.proj.height
        hx, hy = w // 2 + 10, int(h * 0.72)      # on the pier as mapped
        hut = OSMFeature(9, "way", {"building": "yes"},
                         _ring(self.proj, [(hx - 3, hy), (hx + 3, hy), (hx + 3, hy + 6), (hx - 3, hy + 6)]))
        with tempfile.TemporaryDirectory() as out:
            renderer.render([_sea(self.proj), self.pier, hut], SOUTH, WEST, NORTH, EAST,
                            meters_per_tile=1.0, output_dir=out, map_name="pd")
            with open(os.path.join(out, "pd_structures.json"), encoding="utf-8") as f:
                planks = set(_planks(json.load(f)["tiles"]))
            with open(os.path.join(out, "pd_buildings.geojson"), encoding="utf-8") as f:
                built = [g for g in json.load(f)["features"]]
            from knoxbuild.areas import AreaIndex
            from knoxbuild.street_context import _road_weight
            weight = _road_weight(out, "pd", self.proj, None, AreaIndex.load(out, "pd", self.proj))
        ring = built[0]["geometry"]["coordinates"][0]
        if isinstance(ring[0][0], list):
            ring = ring[0]
        pts = [self.proj.to_px(lat, lon) for lon, lat in ring]
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        self.assertIn((int(cx), int(cy)), planks, "the hut was left behind in the water")
        self.assertFalse(any(weight[y, x] for x, y in planks),
                         "the deck counts as pavement, so the hut is nudged off it")


class OnlyLandIsCleared(unittest.TestCase):
    def test_a_road_out_over_the_water_beside_a_pier_stays_road(self):
        # Water comes back beside a pier only where land use covered it: a
        # road or bridge deck there is left alone.
        proj = _proj()
        w, h = proj.width, proj.height
        road = OSMFeature(6, "way", {"highway": "residential"},
                          [proj.to_latlon(w // 2 + 10, h * 0.3),
                           proj.to_latlon(w // 2 + 10, h * 0.8)])
        land = _render([_sea(proj), road, _line_pier(proj, {})], ground=True)
        self.assertNotEqual(land.getpixel((w // 2 + 10, int(h * 0.65))), C.WATER)


class Material(unittest.TestCase):
    def test_a_pier_is_wood_unless_its_surface_says_otherwise(self):
        proj = _proj()
        tiles = _render([_sea(proj), _line_pier(proj, {})])
        self.assertTrue(_planks(tiles), "no plank floor on an untagged pier")
        self.assertTrue(_rails(tiles, structures.PIER_RAIL_WOOD))
        self.assertFalse(_rails(tiles, structures.PIER_RAIL_METAL))

    def test_a_concrete_pier_keeps_metal_rails(self):
        proj = _proj()
        tiles = _render([_sea(proj), _line_pier(proj, {"surface": "concrete"})])
        self.assertTrue(_rails(tiles, structures.PIER_RAIL_METAL))
        self.assertFalse(_rails(tiles, structures.PIER_RAIL_WOOD))
        self.assertFalse(_planks(tiles))


if __name__ == "__main__":
    unittest.main()
