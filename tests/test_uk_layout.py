"""The British layout's setting, its LiDAR heights and its numpy stand-ins."""
import tempfile
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
from PIL import Image
from shapely.geometry import box

from generator.rendering.projection import Projector
from knoxbuild import uk
from knoxbuild.settings import LIMITS, PRESETS, Settings
from knoxbuild.uk import grid, lidar
from tests import uk_town as T


class Setting(unittest.TestCase):
    def test_off_by_default_everywhere(self):
        self.assertEqual(Settings().uk_layout, 0)
        self.assertEqual(LIMITS["uk_layout"], (0, 1))
        self.assertTrue(all(p.uk_layout == 0 for p in PRESETS.values()))

    def test_does_nothing_off_or_outside_great_britain(self):
        geo = {"features": []}
        for settings, region in ((Settings(), "gb"), (Settings(uk_layout=1), None), (Settings(uk_layout=1), "cn")):
            with mock.patch.object(uk, "MapData", side_effect=AssertionError("read the map")), \
                    mock.patch.object(lidar, "heights", side_effect=AssertionError("asked for the LiDAR")):
                layout, same = uk.start("", "m", {}, geo, None, settings, region)
            self.assertIsNone(layout)
            self.assertIs(same, geo)

    def test_steps_aside_where_it_cannot_work(self):
        geo = {"features": []}
        for info, settings, part in (({"meters_per_tile": 2}, {}, False), ({"meters_per_tile": 1}, {"true_map": 0}, False),
                                     ({"meters_per_tile": 1}, {}, True)):
            with mock.patch("builtins.print"):
                layout, same = uk.start("", "m", info, geo, None, Settings(uk_layout=1, **settings), "gb",
                                        part_of_map=part)
            self.assertIsNone(layout)
            self.assertIs(same, geo)

    def test_the_storeys_of_a_building_osm_gives_none(self):
        above = np.zeros((120, 120))
        above[20:30, 20:40] = 7.5
        above[60:70, 20:40] = 7.5
        heights = lidar.Heights((0, 0, 120, 120), above)
        layout, geo, _ground = T.town([
            T.way(1, {"building": "yes"}, T.ring(20, 90, 40, 100)),            # (the grid's north is up)
            T.way(2, {"building": "yes", "building:levels": "3"}, T.ring(20, 50, 40, 60)),
            T.way(3, {"building": "yes"}, T.ring(80, 10, 90, 20))], heights=heights)
        out, n = uk.storeys(layout, geo)
        self.assertEqual([f["properties"].get("building:levels") for f in out["features"]], ["2", "3", None])
        self.assertEqual(n, 1)
        self.assertNotIn("building:levels", geo["features"][0]["properties"])


class Lidar(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        patch = mock.patch.object(lidar, "cache_dir", lambda: Path(self.folder.name))
        patch.start()
        self.addCleanup(patch.stop)
        self.proj = Projector.build(51.596, -1.126, 51.598, -1.123, 1.0)     # a town in Oxfordshire

    def fake(self, high):
        def download(url, path, **_kw):
            self.asked.append(url)
            Image.fromarray(np.full((1000, 1000), high if "surface" in url else 50.0, "float32")).save(path, "TIFF")
        self.asked = []
        return mock.patch("knoxdata.cache.download", download)

    def test_only_the_maps_own_ground_and_once(self):
        with self.fake(57.5):
            h = lidar.heights(self.proj)
            first = len(self.asked)
            self.assertIn(first, (2, 4, 8))
            lidar.heights(self.proj)
        self.assertEqual(len(self.asked), first)
        self.assertTrue(np.allclose(h.above, 7.5))
        e, n = h.box[0] + 50, h.box[1] + 50
        self.assertEqual(h.storeys(box(e, n, e + 10, n + 10)), 2)

    def test_no_network(self):
        with mock.patch("knoxdata.cache.download", side_effect=urllib.error.URLError("no network")) as asked:
            self.assertIsNone(lidar.heights(self.proj))
        self.assertEqual(asked.call_count, 1)              # no use asking for the rest
        self.assertEqual(list(Path(self.folder.name).iterdir()), [])

    def test_no_survey_is_remembered(self):
        refused = urllib.error.HTTPError("u", 404, "none", None, None)
        self.addCleanup(refused.close)
        with mock.patch("knoxdata.cache.download", side_effect=refused):
            self.assertIsNone(lidar.heights(self.proj))
        with mock.patch("knoxdata.cache.download") as asked:
            self.assertIsNone(lidar.heights(self.proj))
        asked.assert_not_called()

    def test_a_damaged_file_is_thrown_away(self):
        def download(url, path, **_kw):
            Path(path).write_text("<ServiceException/>")
        with mock.patch("knoxdata.cache.download", download):
            self.assertIsNone(lidar.heights(self.proj))
        self.assertEqual(list(Path(self.folder.name).glob("*.tif")), [])

    def test_never_asks_outside_england(self):
        with mock.patch("knoxdata.cache.download") as asked:
            for at in ((37.0, -86.0), (48.85, 2.35), (57.15, -2.1)):
                self.assertIsNone(lidar.heights(Projector.build(*at, at[0] + 0.002, at[1] + 0.002, 1.0)))
        asked.assert_not_called()

    def test_nor_for_a_map_the_size_of_a_county(self):
        far = SimpleNamespace(width=20000, height=20000, to_latlon=lambda x, y: (51.5 + y / 111000, -1.1 + x / 69000))
        with mock.patch("knoxdata.cache.download") as asked:
            self.assertIsNone(lidar.heights(far))
        asked.assert_not_called()


class Grid(unittest.TestCase):
    def setUp(self):
        self.mask = np.random.default_rng(3).random((60, 70)) < 0.4

    def flood(self, mask, corners):
        seen, n = np.zeros(mask.shape, int), 0
        steps = [(0, 1), (0, -1), (1, 0), (-1, 0)] + ([(1, 1), (1, -1), (-1, 1), (-1, -1)] if corners else [])
        for y, x in zip(*np.nonzero(mask)):
            if seen[y, x]:
                continue
            n += 1
            todo = [(y, x)]
            while todo:
                a, b = todo.pop()
                if 0 <= a < mask.shape[0] and 0 <= b < mask.shape[1] and mask[a, b] and not seen[a, b]:
                    seen[a, b] = n
                    todo += [(a + dy, b + dx) for dy, dx in steps]
        return seen, n

    def test_label(self):
        for corners in (False, True):
            got, n = grid.label(self.mask, corners)
            want, m = self.flood(self.mask, corners)
            self.assertEqual(n, m)
            self.assertEqual(len(set(zip(got.ravel().tolist(), want.ravel().tolist()))), n + 1)

    def test_nearest(self):
        mask = np.random.default_rng(4).random((40, 50)) < 0.01
        dist, iy, ix = grid.nearest(mask, 12)
        ys, xs = np.nonzero(mask)
        yy, xx = np.mgrid[0:40, 0:50]
        true = np.sqrt(((yy[..., None] - ys) ** 2 + (xx[..., None] - xs) ** 2).min(axis=2))
        near = true <= 12
        self.assertTrue(np.allclose(dist[near], true[near]))
        self.assertTrue(np.isinf(dist[~near]).all())
        self.assertTrue(mask[iy[near], ix[near]].all())

    def test_holes_and_thin_parts(self):
        m = np.zeros((12, 12), bool)
        m[2:9, 2:9] = True
        m[4:6, 4:6] = False
        self.assertEqual(int(grid.holes(m).sum()), 4)
        m[4:6, 4:6] = True
        m[5, 9:12] = True                      # a spur
        thick = grid.opened(m, 2)
        self.assertFalse(thick[5, 10])
        self.assertTrue(thick[5, 5])

    def test_box_mean(self):
        a = np.ones((9, 9))
        self.assertAlmostEqual(grid.box_mean(a, 2)[4, 4], 1.0)
        self.assertAlmostEqual(grid.box_mean(a, 2)[0, 0], 9 / 25)


if __name__ == "__main__":
    unittest.main()
