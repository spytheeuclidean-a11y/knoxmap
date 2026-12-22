"""Saving one setting must not wipe the others when the file is damaged."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import knoxpaths


class DamagedConfig(unittest.TestCase):
    def test_a_damaged_file_is_moved_aside_not_written_over(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "knoxmap_config.json"
            path.write_text('{"pz_install": "C:/Games/PZ", ', encoding="utf-8")
            with mock.patch.object(knoxpaths, "CONFIG_PATH", path):
                knoxpaths.update_config({"language": "english"})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")),
                             {"language": "english"})
            aside = path.with_name(path.name + ".damaged")
            self.assertIn("C:/Games/PZ", aside.read_text(encoding="utf-8"))

    def test_a_good_file_keeps_its_other_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "knoxmap_config.json"
            path.write_text('{"pz_install": "C:/Games/PZ"}', encoding="utf-8")
            with mock.patch.object(knoxpaths, "CONFIG_PATH", path):
                knoxpaths.save_config({"language": "english"})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")),
                             {"pz_install": "C:/Games/PZ", "language": "english"})


if __name__ == "__main__":
    unittest.main()
