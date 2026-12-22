"""knoxdata/elevation_3dep.py: a box across a degree line reads both tiles."""
import os
import tempfile
import unittest

import numpy as np

try:
    import rasterio
    from rasterio.transform import from_origin
except ImportError:
    rasterio = None


@unittest.skipUnless(rasterio, "rasterio is not installed")
class Mosaic(unittest.TestCase):
    def _tile(self, folder, west, value):
        path = os.path.join(folder, f"{west}.tif")
        with rasterio.open(path, "w", driver="GTiff", width=100, height=100, count=1,
                           dtype="float32", crs="EPSG:4269",
                           transform=from_origin(west, 39.0, 0.01, 0.01)) as dst:
            dst.write(np.full((1, 100, 100), value, dtype="float32"))
        return path

    def test_both_halves_of_a_box_across_a_tile_edge_have_heights(self):
        from knoxdata.elevation_3dep import _mosaic, _tiles
        bbox = (38.4, -85.2, 38.6, -84.8)                # straddles longitude -85
        self.assertEqual(len(_tiles(bbox)), 2)
        with tempfile.TemporaryDirectory() as tmp:
            paths = [self._tile(tmp, -86.0, 10.0), self._tile(tmp, -85.0, 20.0)]
            got = _mosaic(paths, bbox, 40, 20)
        self.assertFalse(np.isnan(got).any())
        self.assertAlmostEqual(float(got[:, :15].mean()), 10.0)
        self.assertAlmostEqual(float(got[:, 25:].mean()), 20.0)


if __name__ == "__main__":
    unittest.main()
