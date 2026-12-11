"""Russian street furniture (knoxbuild/ru_street.py) and the gate that keeps
its OSM features out of every other country's build."""
import hashlib
import os
import tempfile
import unittest

import numpy as np
from PIL import Image

from generator import osm, renderer
from generator import pz_colors as C
from knoxbuild import ru_street


def make_map(size=60):
    d = tempfile.mkdtemp()
    img = np.zeros((size, size, 3), dtype=np.uint8)
    img[:] = C.MEDIUM_GRASS
    img[28:33, :] = C.MEDIUM_ASPHALT          # a road along x
    Image.fromarray(img).save(os.path.join(d, "m.bmp"), format="BMP")
    os.makedirs(os.path.join(d, "buildings"))
    return d, np.zeros((size, size), dtype=bool)


def tiles_of(d):
    out = []
    for f in os.listdir(os.path.join(d, "buildings")):
        with open(os.path.join(d, "buildings", f), encoding="utf-8") as fh:
            out.append(fh.read())
    return "\n".join(out)


class Place(unittest.TestCase):
    def run_one(self, feats, mod):
        d, occ = make_map()
        _, counts = ru_street.place_ru_street(d, "m", os.path.join(d, "buildings"), occ,
                                              feats, 1.0, mod)
        return d, counts

    def test_bus_stop_with_the_mod_is_a_shelter(self):
        d, counts = self.run_one([("node", {"highway": "bus_stop"}, [(20.0, 26.0)])], True)
        self.assertEqual(counts["bus_stops"], 1)
        self.assertIn("RUS_Road_Stop_01", tiles_of(d))

    def test_the_bus_stop_sign_is_for_a_road_along_x(self):
        d, _counts = self.run_one([("node", {"highway": "bus_stop"}, [(20.0, 26.0)])], True)
        self.assertIn("RUS_Road_Stop_01_020", tiles_of(d))       # BUS_SIGN["x"]
        self.assertNotIn("RUS_Road_Stop_01_021", tiles_of(d))

    def test_bus_stop_without_the_mod_is_a_vanilla_bench(self):
        d, counts = self.run_one([("node", {"highway": "bus_stop"}, [(20.0, 26.0)])], False)
        self.assertEqual(counts["bus_stops"], 1)
        text = tiles_of(d)
        self.assertIn("furniture_seating_outdoor_01", text)
        self.assertNotIn("RUS_", text)

    def test_mod_only_things_are_skipped_without_the_mod(self):
        feats = [("node", {"highway": "traffic_signals"}, [(20.0, 26.0)]),
                 ("node", {"man_made": "chimney"}, [(10.0, 10.0)]),
                 ("node", {"shop": "kiosk"}, [(40.0, 10.0)])]
        d, counts = self.run_one(feats, False)
        self.assertFalse(any(counts.values()))
        self.assertEqual(os.listdir(os.path.join(d, "buildings")), [])

    def test_the_rest_with_the_mod(self):
        feats = [("node", {"highway": "traffic_signals"}, [(20.0, 26.0)]),
                 ("node", {"railway": "level_crossing"}, [(40.0, 30.0)]),
                 ("way", {"power": "minor_line"}, [(2.0, 5.0), (55.0, 5.0)]),
                 ("way", {"power": "substation"}, [(10.0, 45.0), (12.0, 45.0)]),
                 ("node", {"man_made": "chimney"}, [(10.0, 10.0)]),
                 ("node", {"shop": "kiosk"}, [(40.0, 12.0)])]
        d, counts = self.run_one(feats, True)
        self.assertEqual((counts["lights"], counts["crossings"], counts["transformers"],
                          counts["chimneys"], counts["kiosks"]), (1, 1, 1, 1, 1))
        self.assertGreaterEqual(counts["poles"], 1)
        text = tiles_of(d)
        for sheet in ("RUS_russian_SVETOFOR", "Dbarrier", "RUS_Street_LEP_01",
                      "RUS_Street_03", "RUS_Kiosk01"):
            self.assertIn(sheet, text)

    def test_nothing_goes_on_a_building_or_the_road(self):
        d, occ = make_map()
        occ[:] = True
        _, counts = ru_street.place_ru_street(d, "m", os.path.join(d, "buildings"), occ,
                                              [("node", {"highway": "bus_stop"}, [(20.0, 26.0)])],
                                              1.0, True)
        self.assertFalse(any(counts.values()))


class Gate(unittest.TestCase):
    def test_the_predicate(self):
        self.assertTrue(osm.is_ru_street_only({"highway": "bus_stop"}, "node"))
        self.assertFalse(osm.is_ru_street_only({"highway": "bus_stop"}, "way"))
        self.assertTrue(osm.is_ru_street_only({"power": "minor_line"}, "way"))
        self.assertTrue(osm.is_ru_street_only({"power": "substation"}, "node"))
        self.assertFalse(osm.is_ru_street_only({"power": "substation", "building": "yes"}, "way"))
        self.assertFalse(osm.is_ru_street_only({"highway": "residential"}, "way"))

    def test_the_new_filters_are_asked_for(self):
        q = osm._build_query(1.0, 2.0, 3.0, 4.0)
        for needle in ("bus_stop", "level_crossing", "minor_line", "substation", "chimney"):
            self.assertIn(needle, q)

    def render_digest(self, country, extra):
        road = osm.OSMFeature(1, "way", {"highway": "residential"},
                              [(0.0010, 0.0001), (0.0010, 0.0030)])
        house = osm.OSMFeature(2, "way", {"building": "yes"},
                               [(0.0013, 0.0010), (0.0013, 0.0012), (0.0015, 0.0012),
                                (0.0015, 0.0010), (0.0013, 0.0010)])
        feats = [road, house] + extra
        out = tempfile.mkdtemp()
        renderer.render(feats, 0.0, 0.0, 0.0030, 0.0040, 1.0, out, "m", country=country)
        h = hashlib.sha256()
        for f in sorted(os.listdir(out)):
            if f.endswith((".bmp", ".geojson")):
                h.update(f.encode())
                with open(os.path.join(out, f), "rb") as fh:
                    h.update(fh.read())
        return h.hexdigest()

    def test_other_countries_build_the_same_with_the_new_features(self):
        extra = [osm.OSMFeature(3, "node", {"highway": "bus_stop"}, [(0.0011, 0.0015)]),
                 osm.OSMFeature(4, "way", {"power": "minor_line"},
                                [(0.0002, 0.0001), (0.0002, 0.0030)])]
        for country in ("GB", None, "US"):
            self.assertEqual(self.render_digest(country, []),
                             self.render_digest(country, extra), country)


if __name__ == "__main__":
    unittest.main()
