"""Tests for finding the Project Russia Tiles mod (workshop 3832384016)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import knoxpaths

_MOD = Path("steamapps/workshop/content/108600") / knoxpaths.PROJECT_RUSSIA_WORKSHOP_ID \
    / "mods" / knoxpaths.PROJECT_RUSSIA_MOD_ID / "media"


class ProjectRussiaPathTests(unittest.TestCase):
    def test_ids(self):
        self.assertEqual(knoxpaths.PROJECT_RUSSIA_WORKSHOP_ID, "3832384016")
        self.assertEqual(knoxpaths.PROJECT_RUSSIA_MOD_ID, "projectrussia_tiles_b42")

    def test_media_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / _MOD
            (media / "texturepacks").mkdir(parents=True)
            (media / "texturepacks" / "PRtiles.pack").write_bytes(b"x")
            with mock.patch.object(knoxpaths, "_steam_libraries", return_value=[Path(tmp)]):
                self.assertEqual(knoxpaths.project_russia_media(), media)

    def test_media_missing_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(knoxpaths, "_steam_libraries", return_value=[Path(tmp)]):
                self.assertIsNone(knoxpaths.project_russia_media())

    def test_ready_needs_the_extracted_sheet(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "lib" / _MOD
            (media / "texturepacks").mkdir(parents=True)
            (media / "texturepacks" / "PRtiles.pack").write_bytes(b"x")
            tools = Path(tmp) / "tools"
            with mock.patch.object(knoxpaths, "_steam_libraries", return_value=[Path(tmp) / "lib"]), \
                    mock.patch.object(knoxpaths, "mapping_tools_dir", return_value=tools):
                self.assertFalse(knoxpaths.project_russia_ready())
                sheet = tools / "Tiles" / "2x" / "edit_ddd_RUS_Walls_house.png"
                sheet.parent.mkdir(parents=True)
                sheet.write_bytes(b"x")
                self.assertTrue(knoxpaths.project_russia_ready())


if __name__ == "__main__":
    unittest.main()
