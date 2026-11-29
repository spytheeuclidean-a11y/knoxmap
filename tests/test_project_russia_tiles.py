"""Tests for finding the Project Russia Tiles mod (workshop 3832384016)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import gzip
import json

import knoxpaths
from knoxbuild import catalog as C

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


class ProjectRussiaCatalogTests(unittest.TestCase):
    def test_catalog_has_walls_doors_and_roofs(self):
        self.assertGreaterEqual(len(C.RUS_EXTERIOR_WALLS["panel"]), 10)
        self.assertGreaterEqual(len(C.RUS_EXTERIOR_WALLS["brick"]), 10)
        self.assertTrue(C.RUS_EXTERIOR_WALLS["plaster"])
        self.assertTrue(C.RUS_EXTERIOR_WALLS["timber"])
        self.assertGreaterEqual(len(C.RUS_DOORS), 5)
        self.assertGreaterEqual(len(C.RUS_ROOFS), 4)
        self.assertTrue(C.RUS_INTERIOR_WALLS)

    def test_every_wall_has_the_tiles_a_building_asks_for(self):
        walls = [w for group in C.RUS_EXTERIOR_WALLS.values() for w in group] + C.RUS_INTERIOR_WALLS
        for item in walls:
            tiles = item["entry"]["tiles"]
            for key in ("West", "North", "NorthWest", "SouthEast", "WestWindow",
                        "NorthWindow", "WestDoor", "NorthDoor", "WestWindow19", "NorthWindow19"):
                self.assertIn(key, tiles, item["name"])
        for door in C.RUS_DOORS:
            self.assertEqual(set(door["entry"]["tiles"]), {"West", "North", "WestOpen", "NorthOpen"})

    def test_sheet_list_covers_every_sprite_and_the_ready_sentinel(self):
        self.assertIn("edit_ddd_RUS_Walls_house", C.PROJECT_RUSSIA_SHEETS)
        sheets = set(C.PROJECT_RUSSIA_SHEETS)
        used: list[str] = []
        for group in C.RUS_EXTERIOR_WALLS.values():
            for item in group:
                used += item["entry"]["tiles"].values()
        for item in C.RUS_INTERIOR_WALLS + C.RUS_DOORS:
            used += item["entry"]["tiles"].values()
        for item in C.RUS_ROOFS:
            for part in item["entry"].values():
                used += part["tiles"].values()
        for faces in C.RUS_FURNITURE.values():
            for tiles in faces.values():
                used += tiles.values()
        for sprite in used:
            self.assertIn(sprite.rsplit("_", 1)[0], sheets, sprite)

    def test_every_furniture_role_has_a_layer(self):
        self.assertTrue(C.RUS_FURNITURE)
        for role in C.RUS_FURNITURE:
            self.assertIn(role, C.FURNITURE)
            self.assertIn(role, C.FURNITURE_LAYERS)

    def test_builder_skips_without_the_mod(self):
        media = knoxpaths.project_russia_media()
        if media is None:
            self.skipTest("Project Russia Tiles is not installed here")
        from tools import make_project_russia_catalog as tool
        committed = Path(tool.OUT)
        with gzip.open(committed, "rt", encoding="utf-8") as f:
            self.assertEqual(tool.build_catalog(media), json.load(f))


if __name__ == "__main__":
    unittest.main()
