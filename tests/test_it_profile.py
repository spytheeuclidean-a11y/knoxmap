"""Tests for the Italy (region="it") profile: detection, house styles, storeys and exteriors."""
import json
import random
import re
import unittest
from dataclasses import replace
from unittest import mock

from knoxbuild import catalog as C, layout, regional, tbx, yards
from knoxbuild.build import pick_style
from knoxbuild.profile import BuildingProfile
from knoxbuild.settings import Settings

ITALIAN = ["Municipio", "Chiesa di San Michele", "Bar Centrale", "Farmacia Comunale",
           "Scuola Primaria", "Trattoria da Mario", "Tabaccheria"]


def geo(names):
    return {"features": [{"properties": {"name": n}} for n in names]}


def box(lon, lat):
    return {"west": lon - 0.01, "east": lon + 0.01, "south": lat - 0.01, "north": lat + 0.01}


# Places the no-country fallback boxes must and must not take for Italy.
INSIDE = {"Milan": (9.19, 45.46), "Turin": (7.68, 45.07), "Venice": (12.33, 45.44),
          "Bologna": (11.34, 44.49), "Florence": (11.25, 43.77), "Rome": (12.50, 41.90),
          "Naples": (14.25, 40.85), "Bari": (16.87, 41.12), "Palermo": (13.36, 38.12),
          "Cagliari": (9.11, 39.22), "Trieste": (13.77, 45.65), "Bolzano": (11.35, 46.50),
          "Udine": (13.23, 46.06)}
OUTSIDE = {"Lugano": (8.95, 46.00), "Nice": (7.27, 43.70), "Menton": (7.50, 43.78),
           "Monaco": (7.42, 43.73), "Ajaccio": (8.74, 41.92), "Bastia": (9.45, 42.70),
           "Ljubljana": (14.51, 46.05), "Koper": (13.73, 45.55), "Innsbruck": (11.39, 47.27),
           "Split": (16.44, 43.51), "Valletta": (14.51, 35.90), "Zurich": (8.54, 47.37),
           "Savudrija": (13.49, 45.49)}


class DetectItaly(unittest.TestCase):
    def test_country_code_and_override_map_to_it(self):
        for iso in ("IT", "SM", "VA"):
            self.assertEqual(regional.detect_region(geo(ITALIAN), box(12.5, 41.9), iso), "it")
        self.assertEqual(regional.resolve_override("IT"), "it")
        self.assertEqual(regional.resolve_override("it"), "it")
        self.assertEqual(regional.profile("it").code, "it")

    def test_unnamed_italian_map_on_record_is_it(self):
        self.assertEqual(regional.detect_region({"features": []}, None, country="IT"), "it")

    def test_neighbouring_countries_are_not_italian(self):
        # Even with the map's box inside Italy, the country on record decides.
        for iso in ("FR", "CH", "AT", "SI", "HR", "MT"):
            self.assertIsNone(regional.detect_region(geo(ITALIAN), box(12.5, 41.9), iso), iso)
            self.assertIsNone(regional.detect_region({"features": []}, box(9.19, 45.46), iso), iso)

    def test_without_a_country_the_boxes_take_italy_only(self):
        for name, (lon, lat) in INSIDE.items():
            self.assertEqual(regional.detect_region(geo(ITALIAN), box(lon, lat)), "it", name)
        for name, (lon, lat) in OUTSIDE.items():
            self.assertIsNone(regional.detect_region(geo(ITALIAN), box(lon, lat)), name)


class ItalianStyles(unittest.TestCase):
    def test_pool_is_render_brick_and_stone_under_clay_roofs_with_shutters(self):
        pool = regional.it_house_styles()
        self.assertTrue(pool)
        clay = {"roofs_02_000", "roofs_03_000", "roofs_04_000"}
        for s in pool:
            self.assertTrue(s["name"].startswith("it_"))
            self.assertIn(s["roof"]["slopes"]["tiles"]["SlopeS1"], clay)
            self.assertNotEqual(s["roof"].get("peaked"), False)
            self.assertEqual(len(s["shutters"]["tiles"]), 4)
            for word in ("clapboard", "siding", "timber", "logs", "trailer"):
                self.assertNotIn(word, s["name"])

    def test_every_tile_is_a_vanilla_sheet(self):
        # The vanilla sheets the catalog's own house styles draw from, plus the
        # commercial render sheet the pool borrows: nothing from a mod pack.
        sheets = {re.sub(r"_\d+$", "", t)
                  for s in C.HOUSE_STYLES for part in ("exterior", "roof", "shutters")
                  for t in _tiles(s.get(part))}
        # The cream render, and the orange brick's 30-degree gable caps.
        sheets.update({"walls_commercial_03", "walls_exterior_roofs_30_10"})
        for s in regional.it_house_styles():
            for part in ("exterior", "roof", "shutters"):
                for t in _tiles(s.get(part)):
                    self.assertIn(re.sub(r"_\d+$", "", t), sheets, (s["name"], t))

    def test_new_walls_are_whole_sets_with_window_cutouts(self):
        by_wall = {s["exterior"]["tiles"]["West"]: s["exterior"] for s in regional.it_house_styles()}
        for base, sheet, first in (("walls_commercial_03_016", "walls_commercial_03", 16),
                                   ("walls_exterior_house_02_084", "walls_exterior_house_02", 84)):
            tiles = by_wall[base]["tiles"]
            self.assertEqual(tiles["NorthDoor"], f"{sheet}_{first + 11:03d}")
            self.assertEqual(tiles["WestWindow19"], tiles["WestWindow"])

    def test_orange_brick_has_its_own_window_cuts_and_gables(self):
        cotto = [s for s in regional.it_house_styles() if s["name"].startswith("it_cotto")]
        self.assertTrue(cotto)
        for s in cotto:
            tiles, caps = s["exterior"]["tiles"], s["roof"]["caps"]["tiles"]
            # The brick's arched window (fixtures_windows_wood_018) is cut-out 10.
            self.assertEqual(tiles["WestWindow10"], "walls_exterior_house_09_082")
            self.assertEqual(tiles["NorthWindow16"], "walls_exterior_house_09_095")
            self.assertEqual(tiles["WestWindow17"], tiles["WestWindow"])
            self.assertEqual(caps["CapRiseE1"], "walls_exterior_roofs_01_192")
            self.assertEqual(caps["CapSlope30RiseE1"], "walls_exterior_roofs_30_10_000")

    def test_melos_plaster_joins_the_pool_only_with_the_mod(self):
        with mock.patch("knoxbuild.layout._melos_ready", return_value=False):
            plain = regional.it_house_styles()
        with mock.patch("knoxbuild.layout._melos_ready", return_value=True):
            modded = regional.it_house_styles()
        self.assertEqual(len(plain), len(regional.IT_BASES))
        extra = [s for s in modded if s not in plain]
        names = {s["name"] for s in extra}
        colours = {f"it_melos_tiles_walls_plaster_01_{first:03d}_{i}"
                   for i, first in enumerate(regional.IT_MELOS_PLASTER_SETS)}
        self.assertEqual(names, {f"it_melos_tiles_walls_plaster_0{i}" for i in range(1, 6)} | colours)
        ochre = next(s for s in extra if s["name"] == "it_melos_tiles_walls_plaster_01_032_1")
        self.assertEqual(ochre["exterior"]["tiles"]["WestWindow"], "melos_tiles_walls_plaster_01_040")
        self.assertEqual(ochre["exterior"]["tiles"]["NorthDoor"], "melos_tiles_walls_plaster_01_043")
        for s in extra:
            self.assertTrue(s["exterior"]["tiles"]["West"].startswith("melos_tiles_walls_plaster_"))
            self.assertEqual(s["roof"]["caps"]["tiles"]["CapGapE3"], s["exterior"]["tiles"]["West"])

    def test_gable_gap_pieces_match_the_new_wall(self):
        for s in regional.it_house_styles():
            caps = s["roof"]["caps"]["tiles"]
            self.assertEqual(caps["CapGapE3"], s["exterior"]["tiles"]["West"])

    def test_pick_style_uses_the_it_pool_for_ordinary_houses(self):
        names = {pick_style(None, x * 37, y * 41, random.Random(x + y), Settings(),
                            density=0.4, region="it")["name"]
                 for x in range(10) for y in range(10)}
        self.assertTrue(names)
        self.assertTrue(all(n.startswith("it_") for n in names))

    def test_italian_house_renders_a_tbx(self):
        pool = regional.it_house_styles()
        stone = next(s for s in pool if "pietra" in s["name"])
        plaster = next(s for s in pool if "intonaco" in s["name"])
        building = layout.build_building(8, 8, 2, seed=5)
        self.assertIn("walls_commercial_03_016", tbx.render_tbx(building, name="it_casa", style=plaster))
        self.assertIn("roofs_04_", tbx.render_tbx(building, name="it_casa", style=plaster))
        self.assertIn("roofs_03_", tbx.render_tbx(building, name="it_pietra", style=stone))

    def test_italian_garages_and_sheds_use_italian_walls_and_clay_roofs(self):
        it_walls = {s["exterior"]["tiles"]["West"] for s in regional.it_house_styles()}
        for kind in ("garage", "shed"):
            picked = {pick_style(kind, x * 19, y * 23, random.Random(x + y), Settings(),
                                 region="it")["exterior"]["tiles"]["West"]
                      for x in range(8) for y in range(8)}
            self.assertTrue(picked)
            self.assertTrue(picked <= it_walls, f"{kind}: {picked - it_walls}")


def _tiles(entry):
    if not entry:
        return ()
    out = []
    for value in entry.values():
        if isinstance(value, dict):
            out += [t for t in (value.get("tiles") or {}).values() if isinstance(t, str)]
    return out + [t for t in (entry.get("tiles") or {}).values() if isinstance(t, str)]


class OtherRegionsUnchanged(unittest.TestCase):
    """The Italian profile must leave every other map exactly as it was."""

    def test_other_detection_is_unchanged(self):
        london, paris, dublin = box(-0.1, 51.5), box(2.35, 48.85), box(-6.26, 53.35)
        self.assertEqual(regional.detect_region(geo(["Town Hall"] * 7), london), "gb")
        self.assertEqual(regional.detect_region(geo(ITALIAN), box(12.5, 41.9), "GB"), "gb")
        self.assertEqual(regional.detect_region(geo(ITALIAN), box(37.6, 55.75), "RU"), "ru")
        self.assertIsNone(regional.detect_region(geo(ITALIAN), paris, "FR"))
        self.assertIsNone(regional.detect_region(geo(ITALIAN), dublin))
        self.assertIsNone(regional.detect_region(geo(ITALIAN), box(-84.5, 38.0)))

    def test_other_regions_never_get_italian_styles(self):
        gb_names = {s["name"] for s in regional.gb_house_styles()}
        for region in (None, "gb", "ru", "cn", "jp"):
            for x in range(8):
                for y in range(8):
                    name = pick_style(None, x * 37, y * 41, random.Random(x * 7 + y), Settings(),
                                      density=0.4, region=region, levels=2)["name"]
                    self.assertFalse(name.startswith("it_"), (region, name))
                    if region == "gb":
                        self.assertIn(name, gb_names)

    def test_other_storey_pools_are_unchanged(self):
        for region in (None, "gb", "ru"):
            for kind in (None, "apartment"):
                for area in (50.0, 200.0, 900.0, 3000.0):
                    want = None
                    for limit, pool in (regional._AREA_OVERRIDES.get(region, {}).get(kind)
                                        or regional.AREA_LEVEL_TABLE[kind]):
                        if limit is None or area <= limit:
                            want = pool
                            break
                    self.assertEqual(regional.area_level_pool(kind, area, region), want)
        self.assertNotIn("it", (None, "gb", "ru"))

    def test_composing_the_pool_leaves_the_catalog_alone(self):
        regional._IT_STYLES.clear()
        before = json.dumps([s for s in C.HOUSE_STYLES if s["name"] in ("stucco", "brick", "render")],
                            sort_keys=True)
        regional.it_house_styles()
        after = json.dumps([s for s in C.HOUSE_STYLES if s["name"] in ("stucco", "brick", "render")],
                           sort_keys=True)
        self.assertEqual(before, after)


class ItalianBlocksAndInteriors(unittest.TestCase):
    def test_blocks_of_flats_are_palazzi_from_the_it_pool(self):
        pool_walls = {s["exterior"]["tiles"]["West"] for s in regional.it_house_styles()}
        for x in range(6):
            for y in range(6):
                s = pick_style("apartment", x * 37, y * 41, random.Random(x + y), Settings(),
                               density=0.6, region="it", levels=5)
                self.assertTrue(s["name"].startswith("it_"), s["name"])
                self.assertIn(s["exterior"]["tiles"]["West"], pool_walls)
                # The apartment's own shop fronts and storey windows stay.
                self.assertEqual(s["shop_front"], C.SPECIAL_STYLES["apartment"]["shop_front"])
                self.assertEqual(s["windows_by_levels"],
                                 C.SPECIAL_STYLES["apartment"]["windows_by_levels"])
        shop = pick_style("shop", 3, 4, random.Random(1), Settings(), region="it")
        self.assertFalse(shop["name"].startswith("it_"))


class ItalianStoreysAndExteriors(unittest.TestCase):
    def test_small_houses_are_mostly_two_storeys_and_blocks_midrise(self):
        self.assertEqual(regional.area_level_pool(None, 80.0, "it"), (1, 2, 2, 2))
        self.assertEqual(regional.area_level_pool("apartment", 900.0, "it"), (4, 5, 5, 6))
        self.assertEqual(regional.area_level_pool("shop", 80.0, "it"),
                         regional.area_level_pool("shop", 80.0, None))

    def test_small_shop_keeps_the_games_own_front(self):
        p = replace(BuildingProfile.infer({"shop": "bakery"}, "shop", 0.5, 80.0, 2, 88), region="it")
        b = layout.build_building(10, 8, 2, kind="shop", seed=88, profile=p)
        xml = tbx.render_tbx(b, name="it_panificio")
        for ext, _inte, _door in C.ERIKA_STOREFRONTS:
            for tile in ext.get("tiles", {}).values():
                if tile:
                    self.assertNotIn(tile, xml)

    def test_italian_yards_use_masonry_and_iron_instead_of_wood_fences(self):
        styles = {yards.yard_plan(i * 13, i * 17, "it")[0] for i in range(40)}
        self.assertTrue(styles <= set(yards.IT_YARD_FENCE_STYLES))
        self.assertNotIn("tall_wooden", styles)
        self.assertNotIn("white_picket", styles)
        self.assertEqual(yards.PORCH_REGIONS["it"]["share"], 0.0)

    def test_italian_roads_use_white_centre_lines(self):
        from generator.osm import OSMFeature
        from generator.rendering.widths import _road_markings
        feat = OSMFeature(1, "way", {"highway": "secondary", "lanes": "2"}, [])
        self.assertEqual(_road_markings(feat, "road_medium", country="IT"), [("white", 0.0)])
        self.assertEqual(_road_markings(feat, "road_medium", country="US"), [("yellow", 0.0)])

    def test_an_italian_square_is_laid_with_setts(self):
        import os
        import tempfile

        import numpy as np
        from PIL import Image

        from generator import pz_colors as PZC
        for region, want in (("it", PZC.SETTS), (None, PZC.PAVING)):
            with tempfile.TemporaryDirectory() as out:
                os.makedirs(os.path.join(out, "buildings"))
                Image.new("RGB", (20, 20), PZC.PAVING).save(os.path.join(out, "m.bmp"))
                yards.paint_paths(out, "m", [], np.zeros((20, 20), dtype=bool), region=region)
                with Image.open(os.path.join(out, "m.bmp")) as im:
                    self.assertEqual({c for _n, c in im.getcolors()}, {want}, region)

    def test_italian_alleys_place_bistro_sets_and_planters(self):
        import numpy as np
        from generator import pz_colors as PZC
        w, h = 24, 24
        ground = np.full((h, w, 3), PZC.PAVING_STONE, dtype=np.uint8)
        occupied = bytearray(w * h)
        for y in range(4, 12):
            for x in range(4, 14):
                occupied[y * w + x] = 1
        rows = [{"kind": "restaurant", "tile_x": 4, "tile_y": 4, "width": 10, "height": 8, "file": "r.tbx"}]
        door_lists = {"r.tbx": [(2, 8, 0, 1)]}
        lights = []
        placed = yards._dress_italian_alleys(rows, door_lists, ground, occupied, w, h, lights)
        self.assertGreater(placed, 0)
        tiles = {t[4] for t in lights}
        self.assertIn(yards.DECK_TABLE, tiles)
        self.assertTrue(tiles & set(yards.IT_PLANTS))
        for x, y, *_ in lights:
            self.assertFalse(occupied[y * w + x])
            self.assertGreater(abs(x - 6) + abs(y - 12), 1)

        # Both chairs of every set look at their table, along either wall.
        step = {"N": (0, -1), "S": (0, 1), "W": (-1, 0), "E": (1, 0)}
        tables = {(x, y) for x, y, *_, tile in lights if tile == yards.DECK_TABLE}
        chairs = [(x, y, face) for x, y, *_, tile in lights
                  for face, name in yards.DECK_CHAIRS.items() if name == tile]
        self.assertEqual(len(chairs), 2 * len(tables))
        for x, y, face in chairs:
            self.assertIn((x + step[face][0], y + step[face][1]), tables, (x, y, face))

    def test_cafe_sets_and_planters_stay_off_streets_and_drives(self):
        import numpy as np
        from generator import pz_colors as PZC
        w, h = 24, 24
        occupied = bytearray(w * h)
        for y in range(4, 12):
            for x in range(4, 14):
                occupied[y * w + x] = 1
        rows = [{"kind": "restaurant", "tile_x": 4, "tile_y": 4, "width": 10, "height": 8, "file": "r.tbx"}]
        for name in ("MEDIUM_ASPHALT", "DARK_ASPHALT", "DARKEST_ASPHALT", "LIGHT_ASPHALT",
                     "DARK_POTHOLE", "LIGHT_POTHOLE"):
            ground = np.full((h, w, 3), getattr(PZC, name), dtype=np.uint8)
            lights = []
            self.assertEqual(yards._dress_italian_alleys(rows, {}, ground, occupied, w, h, lights), 0, name)
            self.assertEqual(lights, [], name)
            # The street starts two squares off the wall: what is put out stays on the pavement.
            ground[:14, :16] = PZC.PALE_CONCRETE
            self.assertGreater(yards._dress_italian_alleys(rows, {}, ground, occupied, w, h, lights), 0, name)
            for x, y, *_ in lights:
                self.assertEqual(tuple(ground[y, x]), PZC.PALE_CONCRETE, (name, x, y))

    def test_cafe_sets_and_street_props_never_share_a_square(self):
        import os
        import tempfile

        import numpy as np
        from PIL import Image

        from generator import pz_colors as PZC
        size, sets, bins = 48, 0, 0
        grid = "\n".join(",".join(["1"] * 12) for _ in range(12))
        for at in range(12, 24):
            with tempfile.TemporaryDirectory() as out:
                os.makedirs(os.path.join(out, "buildings"))
                ground = np.full((size, size, 3), PZC.PAVING_STONE, dtype=np.uint8)
                veg = np.full((size, size, 3), PZC.VEG_NOTHING, dtype=np.uint8)
                veg[at + 13, ::3] = PZC.BIN            # street bins the terrain put there
                Image.fromarray(ground).save(os.path.join(out, "m.bmp"))
                Image.fromarray(veg).save(os.path.join(out, "m_veg.bmp"))
                with open(os.path.join(out, "buildings", "bar.tbx"), "w", encoding="utf-8") as f:
                    f.write(f"<building><floor><rooms>\n{grid}\n</rooms>"
                            '<object type="door" x="12" y="6" dir="W"/></floor></building>')
                occupied = np.zeros((size, size), dtype=bool)
                occupied[at:at + 12, at:at + 12] = True
                rows = [{"kind": "restaurant", "file": "bar.tbx", "tile_x": at, "tile_y": at,
                         "width": 12, "height": 12}]
                lights = []
                yards.paint_paths(out, "m", rows, occupied, lights=lights, region="it")
                after = np.asarray(Image.open(os.path.join(out, "m_veg.bmp")))
            furniture = [t for t in lights if t[3] == "Furniture"]
            sets += sum(t[4] == yards.DECK_TABLE for t in furniture)
            bins += int((after == PZC.BIN).all(axis=2).sum())
            for x, y, *_ in furniture:
                self.assertEqual(tuple(after[y, x]), PZC.VEG_NOTHING, (at, x, y))
        self.assertGreater(sets, 0)
        self.assertGreater(bins, 0)


if __name__ == "__main__":
    unittest.main()
