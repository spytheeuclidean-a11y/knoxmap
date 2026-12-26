"""Work shared out between processes comes out as it did in one, and as quickly
as the processes allow."""
import json
import os
import pickle
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import knoxdata
import knoxstop
from generator import chunked
from knoxbuild import build as B
from knoxbuild import footprint
from knoxbuild.settings import Settings
from tests.slow import slow
from tools.regression_maps import LAT_PER_M, LON_PER_M, SOUTH, WEST, scenario_features

ROOT = Path(__file__).resolve().parent.parent


def _render(folder, workers, should_stop=None):
    with mock.patch.dict(os.environ, {"KNOXMAP_RENDER_WORKERS": str(workers)}), \
            mock.patch.object(chunked, "PARALLEL_FROM_CELLS", 1):
        chunked.render_chunked(
            scenario_features("village"), SOUTH, WEST,
            SOUTH + 550 * LAT_PER_M, WEST + 550 * LON_PER_M, 1.0, folder, "map",
            chunk_cells=1, should_stop=should_stop)


@slow
class ChunksInProcesses(unittest.TestCase):
    def test_every_file_is_the_one_drawn_one_chunk_at_a_time(self):
        with tempfile.TemporaryDirectory() as alone, tempfile.TemporaryDirectory() as shared:
            _render(alone, 1)
            with self.assertNoLogs("generator.chunked", "WARNING"):    # it did not fall back
                _render(shared, 2)
            files = sorted(p.name for p in Path(alone).iterdir())
            self.assertEqual(files, sorted(p.name for p in Path(shared).iterdir()))
            for name in files:
                self.assertEqual((Path(alone) / name).read_bytes(),
                                 (Path(shared) / name).read_bytes(), name)

    def test_what_cannot_be_sent_to_a_process_is_drawn_here(self):
        chunks = chunked._drawn_chunks([{"n": 1, "f": lambda: 0}, {"n": 2}], 2, 2, None)
        with mock.patch.object(chunked, "_draw_chunk", side_effect=lambda job, _stop: job["n"]), \
                self.assertLogs("generator.chunked", "WARNING"):
            self.assertEqual([chunk for _job, chunk in chunks], [1, 2])

    def test_a_stop_is_seen_while_chunks_are_drawn(self):
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(knoxstop.Stopped):
            asked = []
            _render(folder, 2, should_stop=lambda: asked.append(1) or len(asked) > 5)


class SharingBuildingsOut(unittest.TestCase):
    def test_every_job_once_and_the_heaviest_batch_first(self):
        jobs = [(10, 10, 1)] * 40 + [(90, 60, 6)] * 3 + [(8, 8, 2)] * 5
        batches = B._batches(jobs)
        self.assertEqual(sorted(i for s, e in batches for i in range(s, e)), list(range(len(jobs))))
        self.assertEqual(sorted(batches[:3]), [(40, 41), (41, 42), (42, 43)])
        self.assertTrue(all(e - s <= B.MAKE_BATCH for s, e in batches))

    def test_thinned_jobs_are_weighed_by_the_job_they_carry(self):
        self.assertEqual(B._batches([((90, 60, 6), 12), ((5, 5, 1), 3)]), [(0, 1), (1, 2)])
        self.assertEqual(B._batches([]), [])


class SameAnswers(unittest.TestCase):
    def test_the_landcover_reader_can_be_sent_to_a_process(self):
        source = knoxdata.sources()["worldcover"]
        with mock.patch.object(type(source), "available", return_value=True), \
                mock.patch.object(type(source), "cached", return_value=True):
            reader = knoxdata.landcover_for(Settings(), (1.0, 2.0, 3.0, 4.0))
        self.assertEqual(pickle.loads(pickle.dumps(reader)), reader)

    def test_an_outline_goes_round_the_tiles(self):
        mask = np.ones((5, 6), dtype=bool)
        mask[:2, :3] = False
        fp = footprint.Footprint(10, 20, mask, 0.0, 5, 6, (0, 0), 0.0, (0, 0))
        self.assertEqual(set(footprint.footprint_outline(fp)),
                         {(13, 20), (16, 20), (16, 25), (10, 25), (10, 22), (13, 22)})

    def test_streets_are_filled_in_the_same_order_every_run(self):
        """The kinds of road are a set of names, and those come out of a set in a
        different order in every process: two runs of one map had different houses."""
        code = ("import json\n"
                "from generator.rendering import infill\n"
                "roads = infill.ADDRESS_AVOIDS_ROADS | infill.PATH_AVOID_CATS\n"
                "seen = []\n"
                "class Buckets(dict):\n"
                "    def get(self, key, default=None):\n"
                "        seen.append(key)\n"
                "        return default\n"
                "from types import SimpleNamespace as N\n"
                "from generator.osm import OSMFeature\n"
                "proj = N(meters_per_tile=1.0, width=300, height=300, to_px=lambda a, b: (b, a))\n"
                "home = OSMFeature(1, 'way', {'building': 'house'}, [(0, 0), (0, 9), (9, 9), (9, 0), (0, 0)])\n"
                "infill._world(Buckets(), [], [home], proj)\n"
                "print(json.dumps(seen))\n")
        orders = {subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True,
                                 env={**os.environ, "PYTHONHASHSEED": seed},
                                 capture_output=True, text=True).stdout for seed in "123"}
        self.assertEqual(len(orders), 1)
        self.assertGreater(len(json.loads(orders.pop())), 10)


if __name__ == "__main__":
    unittest.main()
