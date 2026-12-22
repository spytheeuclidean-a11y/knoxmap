"""Tests for finding the Project Russia Tiles mod (workshop 3850712463)."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import gzip
import json
import re

import knoxpaths
from knoxbuild import catalog as C

_MOD = Path("steamapps/workshop/content/108600") / knoxpaths.PROJECT_RUSSIA_WORKSHOP_ID \
    / "mods" / knoxpaths.PROJECT_RUSSIA_MOD_ID / "media"


class ProjectRussiaPathTests(unittest.TestCase):
    def test_ids(self):
        self.assertEqual(knoxpaths.PROJECT_RUSSIA_WORKSHOP_ID, "3850712463")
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

    def test_media_also_finds_common_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            mod = (Path(tmp) / "steamapps/workshop/content/108600"
                   / knoxpaths.PROJECT_RUSSIA_WORKSHOP_ID / "mods" / knoxpaths.PROJECT_RUSSIA_MOD_ID)
            media = mod / "common" / "media"
            (media / "texturepacks").mkdir(parents=True)
            (media / "texturepacks" / "PRtiles.pack").write_bytes(b"x")
            with mock.patch.object(knoxpaths, "_steam_libraries", return_value=[Path(tmp)]):
                self.assertEqual(knoxpaths.project_russia_media(), media)
                self.assertEqual(knoxpaths.project_russia_mod_dir(), mod)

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
                self.assertFalse(knoxpaths.project_russia_ready())    # interior sheet alone
                (sheet.parent / "podjezd_walls_outside_1.png").write_bytes(b"x")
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
        self.assertIn("podjezd_walls_outside_1", C.PROJECT_RUSSIA_SHEETS)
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


SURVEY = Path(__file__).resolve().parent.parent / "docs" / "RUSSIA_TILE_SURVEY.md"
SPRITE = re.compile(r"^(?P<sheet>\w+)_(?P<idx>\d{3})$")


class ProjectRussiaOverhaulTablesTests(unittest.TestCase):
    """The tables added for docs/RUSSIA_OVERHAUL_PLAN.md steps 9 to 13 (the tile survey)."""

    def test_objects_cover_what_the_overhaul_needs(self):
        for role in ("rus_playground_swing", "rus_playground_slide", "rus_playground_sandpit",
                     "rus_bus_stop", "rus_power_line", "rus_chimney", "rus_sign_shop",
                     "rus_sign_street_name", "rus_monument", "rus_grave", "rus_church",
                     "rus_greenhouse_wall", "rus_greenhouse_roof", "rus_polytunnel",
                     "rus_tank", "rus_heating_pipe",
                     "rus_firewood_pile", "rus_crossing_barrier"):
            self.assertTrue(C.RUS_OBJECTS.get(role), role)
        self.assertEqual(len(C.RUS_OBJECTS["rus_monument"]), 3)

    def test_every_object_sprite_is_well_formed_unique_and_on_a_listed_sheet(self):
        sheets = set(C.PROJECT_RUSSIA_SHEETS)
        for role, sprites in C.RUS_OBJECTS.items():
            self.assertEqual(len(sprites), len(set(sprites)), role)
            for sprite in sprites:
                m = SPRITE.match(sprite)
                self.assertTrue(m, (role, sprite))
                self.assertIn(m["sheet"], sheets, (role, sprite))

    def test_fences_have_the_roles_knoxbuild_fences_reads(self):
        from knoxbuild import fences
        self.assertGreaterEqual(len(C.RUS_FENCES), 16)
        sheets = set(C.PROJECT_RUSSIA_SHEETS)
        for name, row in C.RUS_FENCES.items():
            sheet = name.rsplit("_", 1)[0]
            self.assertTrue(fences.TILE_ROLES <= row.keys(), name)
            self.assertFalse(row.keys() - (fences.TILE_ROLES | {"post"}), name)
            self.assertEqual({SPRITE.match(t)["sheet"] for t in row.values()}, {sheet})
            self.assertIn(sheet, sheets)
            base = int(row["west1"][-3:])       # the row layout: W W N N NW, then a post
            self.assertEqual([int(row[k][-3:]) - base for k in ("west2", "north1", "north2", "nw")],
                             [1, 2, 3, 4], name)

    def test_special_walls_are_complete_wall_sets(self):
        self.assertEqual(set(C.RUS_SPECIAL_WALLS), {"kiosk", "hut", "sheet", "church", "white"})
        for group, items in C.RUS_SPECIAL_WALLS.items():
            self.assertTrue(items, group)
            for item in items:
                self.assertEqual(item["entry"]["category"], "exterior_walls")
                for key in ("West", "North", "NorthWest", "SouthEast", "WestWindow",
                            "NorthWindow", "WestDoor", "NorthDoor", "WestWindow19", "NorthWindow19"):
                    self.assertIn(key, item["entry"]["tiles"], item["name"])

    def test_mosaics_split_by_edge(self):
        self.assertTrue(C.RUS_MOSAICS["N"] and C.RUS_MOSAICS["W"])
        self.assertFalse(set(C.RUS_MOSAICS["N"]) & set(C.RUS_MOSAICS["W"]))
        self.assertIn("RUS_Walls_mosaic_01", C.PROJECT_RUSSIA_SHEETS)
        for sprite in C.RUS_MOSAICS["N"] + C.RUS_MOSAICS["W"]:
            self.assertEqual(SPRITE.match(sprite)["sheet"], "RUS_Walls_mosaic_01")

    def test_woodpiles_and_tabletop_have_all_four_sides(self):
        for role in ("rus_woodpile_0", "rus_woodpile_1"):
            self.assertEqual(set(C.FURNITURE[role]), {"N", "S", "E", "W"}, role)
            self.assertEqual(C.FURNITURE_LAYERS[role], "Furniture")
        self.assertEqual(set(C.RUS_TABLETOP), {"rus_tv_rassvet"})
        sheets = set(C.PROJECT_RUSSIA_SHEETS)
        for role, faces in C.RUS_TABLETOP.items():
            self.assertEqual(set(faces), {"N", "S", "E", "W"}, role)
            self.assertNotIn(role, C.FURNITURE)     # a surface piece is not placed on the floor
            for tiles in faces.values():
                self.assertIn(SPRITE.match(tiles["0,0"])["sheet"], sheets)

    def test_survey_names_every_role_and_sheet(self):
        text = SURVEY.read_text(encoding="utf-8")
        roles = (set(C.RUS_OBJECTS) | set(C.RUS_TABLETOP) | set(C.RUS_SPECIAL_WALLS)
                 | {r for r in C.RUS_FURNITURE if r.startswith("rus_woodpile")})
        for role in roles:
            self.assertIn(role, text, role)
        sprites = [s for v in C.RUS_OBJECTS.values() for s in v] + C.RUS_MOSAICS["N"]             + C.RUS_MOSAICS["W"] + [t for row in C.RUS_FENCES.values() for t in row.values()]
        sprites += [t for faces in C.RUS_TABLETOP.values() for f in faces.values() for t in f.values()]
        for items in C.RUS_SPECIAL_WALLS.values():
            for item in items:
                sprites += list(item["entry"]["tiles"].values())
        for sheet in sorted({SPRITE.match(s)["sheet"] for s in sprites}):
            self.assertIn(sheet, text, sheet)

    def test_no_sheet_shares_a_name_with_a_sheet_the_other_catalogs_use(self):
        # uses_project_russia() finds the mod by sheet name in a compiled lot, so a sheet the
        # game also has (appliances_radio_01 is one) would make a vanilla map ask for the mod.
        data = Path(C.__file__).resolve().parent / "data"
        others = "".join(gzip.open(f, "rt", encoding="utf-8").read()
                         for f in sorted(data.glob("*.json.gz")) if "russia" not in f.name)
        for sheet in C.PROJECT_RUSSIA_SHEETS:
            self.assertNotIn(sheet, others, sheet)

    def test_the_new_roles_are_namespaced(self):
        # A GB or default build never asks for a rus_ role, so these cannot reach it.
        for role in list(C.RUS_FURNITURE) + list(C.RUS_TABLETOP) + list(C.RUS_OBJECTS):
            self.assertTrue(role.startswith("rus_"), role)


class ProjectRussiaSetupTests(unittest.TestCase):
    """Setup's extraction, with the mod and the extractor faked out."""

    SHEETS = sorted(C.PROJECT_RUSSIA_SHEETS)
    DECOY = "not_in_the_catalog"

    def setUp(self):
        import knoxmap_setup
        from tools import extract_tiles
        self.setup, self.et = knoxmap_setup, extract_tiles
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.media = root / "media"
        (self.media / "texturepacks").mkdir(parents=True)
        for pack in ("one.pack", "two.pack"):
            (self.media / "texturepacks" / pack).write_bytes(b"x")
        (self.media / "defs.tiles").write_bytes(b"x")
        self.tilesets = root / "tools" / "Tilesets.txt"
        self.tilesets.parent.mkdir(parents=True)
        self.tilesets.write_text("tileset\n{\n    file = other.pack/old\n    size = 8,8\n}\n")
        self.two_x = root / "tools" / "Tiles" / "2x"
        half = len(self.SHEETS) // 2
        self.holds = {"one.pack": self.SHEETS[:half],
                      "two.pack": self.SHEETS[half:] + [self.DECOY]}
        self.said: list[str] = []
        self.extracted: list[tuple[str, set]] = []

    def _pages(self, pack_path):
        names = self.holds[Path(pack_path).name]

        class Reader:
            f = mock.Mock()

            def pages(_self):
                yield "page", [(f"{n}_0", 0, 0, 8, 8, 0, 0, 8, 8) for n in names], lambda: b""
        return Reader()

    def _extract(self, pack_path, catalog, wanted, out_dir, merge=False):
        self.extracted.append((Path(pack_path).name, set(wanted)))
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        for n in wanted:
            (Path(out_dir) / f"{n}.png").write_bytes(b"x")
        return set(wanted)

    def _run(self, media):
        defs = [(n, n + ".png", 2, 3, {}) for n in self.SHEETS + [self.DECOY]]
        with mock.patch.object(knoxpaths, "project_russia_media", return_value=media), \
                mock.patch.object(self.setup, "say", side_effect=self.said.append), \
                mock.patch.object(self.et, "read_tiles_bin", return_value=defs), \
                mock.patch.object(self.et, "PackReader", side_effect=self._pages), \
                mock.patch.object(self.et, "extract_pack", side_effect=self._extract):
            self.setup.add_project_russia_tiles(self.tilesets.parent, self.tilesets, self.two_x)

    def test_setup_skips_quietly_without_the_mod(self):
        self._run(None)
        self.assertEqual(len(self.said), 1)
        self.assertIn("not installed - skipping", self.said[0])
        self.assertFalse(self.two_x.exists())
        self.assertNotIn("Russia", self.tilesets.read_text())

    def test_setup_adds_only_catalog_sheets(self):
        self._run(self.media)
        asked = {n for _pack, wanted in self.extracted for n in wanted}
        self.assertEqual(asked, set(self.SHEETS))
        self.assertEqual({p for p, _ in self.extracted}, {"one.pack", "two.pack"})
        text = self.tilesets.read_text()
        for pack, names in self.holds.items():
            for n in names:
                line = f"file = {pack}/{n}\n    size = 2,3"
                self.assertEqual(text.count(line), 0 if n == self.DECOY else 1, n)
        self.assertTrue((self.two_x / "edit_ddd_RUS_Walls_house.png").exists())
        self.assertFalse((self.two_x / f"{self.DECOY}.png").exists())

    def test_a_2x_pack_is_used_over_a_1x_one_in_either_order(self):
        sheet = self.SHEETS[0]       # one.pack holds it too
        for name in ("aa2x.pack", "zz2x.pack"):
            with self.subTest(name):
                self.extracted.clear()
                (self.media / "texturepacks" / name).write_bytes(b"x")
                self.holds[name] = [sheet]
                shutil.rmtree(self.two_x, ignore_errors=True)
                self.tilesets.write_text("tileset\n{\n    file = other.pack/old\n    size = 8,8\n}\n")
                self._run(self.media)
                self.assertEqual({p for p, wanted in self.extracted if sheet in wanted}, {name})
                text = self.tilesets.read_text()
                self.assertIn(f"file = {name}/{sheet}\n", text)
                self.assertNotIn(f"file = one.pack/{sheet}\n", text)
                (self.media / "texturepacks" / name).unlink()
                del self.holds[name]

    def test_second_run_extracts_and_adds_nothing(self):
        self._run(self.media)
        before = self.tilesets.read_text()
        self.extracted.clear()
        self._run(self.media)
        self.assertEqual(self.extracted, [])
        self.assertEqual(self.tilesets.read_text(), before)

    def test_a_sheet_no_pack_holds_is_counted_and_not_reported_as_set_up(self):
        lost = self.holds["one.pack"].pop()
        self._run(self.media)
        placed = len(self.SHEETS) - 1
        self.assertTrue(any("skipped 1 " in m for m in self.said), self.said)
        self.assertIn(f"set up ({placed} sheets)", self.said[-1])
        self.assertFalse(any(l.endswith(f"/{lost}") for l in self.tilesets.read_text().splitlines()))

    def test_a_corrupt_pack_is_skipped_not_fatal(self):
        real = self._extract

        def boom(pack_path, catalog, wanted, out_dir, merge=False):
            if Path(pack_path).name == "one.pack":
                raise EOFError("truncated pack")
            return real(pack_path, catalog, wanted, out_dir, merge)
        with mock.patch.object(self, "_extract", side_effect=boom):
            self._run(self.media)
        self.assertTrue(any("skipping one.pack" in m for m in self.said), self.said)
        n_two = len(self.holds["two.pack"]) - 1
        self.assertIn(f"set up ({n_two} sheets)", self.said[-1])
        self.assertFalse(any("one.pack/" in l for l in self.tilesets.read_text().splitlines()))


if __name__ == "__main__":
    unittest.main()


class ProjectRussiaBuildDecisionTests(unittest.TestCase):
    def tearDown(self):
        from knoxbuild.layout import furnishing
        furnishing._PROJECT_RUSSIA.clear()
        furnishing._PROJECT_RUSSIA_ALLOWED.clear()

    def test_wanted_truth_table(self):
        from knoxbuild.build import project_russia_wanted
        for setting in ("auto", "on", "off"):
            for region in ("ru", "gb", None):
                for vanilla in (0, 1):
                    want = (not vanilla and (setting == "on" or (setting == "auto" and region == "ru")))
                    self.assertIs(project_russia_wanted(setting, region, vanilla), want,
                                  (setting, region, vanilla))

    def test_not_ready_when_mod_missing(self):
        from knoxbuild.layout import furnishing
        with mock.patch.object(knoxpaths, "project_russia_ready", return_value=False):
            furnishing.use_project_russia_tiles(True)
            self.assertFalse(furnishing._project_russia_ready())

    def test_ready_when_allowed_and_installed_and_asked_once(self):
        from knoxbuild.layout import furnishing
        with mock.patch.object(knoxpaths, "project_russia_ready", return_value=True) as ready:
            furnishing.use_project_russia_tiles(True)
            self.assertTrue(furnishing._project_russia_ready())
            self.assertTrue(furnishing._project_russia_ready())
            self.assertEqual(ready.call_count, 1)

    def test_not_ready_when_not_allowed(self):
        from knoxbuild.layout import furnishing
        with mock.patch.object(knoxpaths, "project_russia_ready", return_value=True):
            furnishing.use_project_russia_tiles(False)
            self.assertFalse(furnishing._project_russia_ready())

    def test_env_override_turns_it_off(self):
        from knoxbuild.layout import furnishing
        with mock.patch.object(knoxpaths, "project_russia_ready", return_value=True), \
                mock.patch.dict("os.environ", {"KNOXMAP_NO_MOD_TILES": "1"}):
            furnishing.use_project_russia_tiles(True)
            self.assertFalse(furnishing._project_russia_ready())

    def test_use_mod_tiles_leaves_it_alone(self):
        from knoxbuild.layout import furnishing
        with mock.patch.object(knoxpaths, "project_russia_ready", return_value=True):
            furnishing.use_project_russia_tiles(True)
            furnishing.use_mod_tiles(False)
            self.assertTrue(furnishing._project_russia_ready())

    def test_fingerprint_follows_it(self):
        from knoxbuild import build
        with mock.patch("knoxbuild.layout._project_russia_ready", return_value=False):
            off = build._code_fingerprint()
        with mock.patch("knoxbuild.layout._project_russia_ready", return_value=True):
            on = build._code_fingerprint()
        self.assertNotEqual(off, on)


class ProjectRussiaRequireTests(unittest.TestCase):
    """mod.info asks for the mod only when a compiled lot used one of its sheets."""

    def _require(self, *lots: bytes) -> list[str]:
        from tools import make_map_mod
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            (project / "lots").mkdir(parents=True)
            (project / "buildings").mkdir()
            for i, body in enumerate(lots):
                (project / "lots" / f"world_{i}_0.lotheader").write_bytes(body)
            mods = Path(tmp) / "mods"
            root, _n, _extras = make_map_mod.package(str(project), "My Map", "mymap",
                                                     mods_dir=str(mods))
            info = (Path(root) / "mod.info").read_text(encoding="utf-8")
        line = [ln for ln in info.splitlines() if ln.startswith("require=")]
        return line[0][len("require="):].split(",") if line else []

    def test_only_when_used(self):
        self.assertNotIn(knoxpaths.PROJECT_RUSSIA_MOD_ID, self._require(b"plain tiles"))
        sheet = C.PROJECT_RUSSIA_SHEETS[-1].encode()
        self.assertEqual(self._require(b"plain", b"x" + sheet + b"_3"), [knoxpaths.PROJECT_RUSSIA_MOD_ID])

    def test_with_melos_each_id_once(self):
        sheet = C.PROJECT_RUSSIA_SHEETS[0].encode()
        got = self._require(b"melos_tiles_walls_01 " + sheet, sheet, b"melos_tiles_x")
        self.assertEqual(sorted(got), sorted([knoxpaths.MELOS_TILES_MOD_ID,
                                              knoxpaths.PROJECT_RUSSIA_MOD_ID]))
