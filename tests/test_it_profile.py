"""Tests for the Italy (region="it") profile: detection, house styles, storeys and exteriors."""
import random
import re
import unittest
from dataclasses import replace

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
           "Split": (16.44, 43.51), "Valletta": (14.51, 35.90), "Zurich": (8.54, 47.37)}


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
        sheets.add("walls_commercial_03")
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
            self.assertEqual(tiles["WestWindow7"], tiles["WestWindow"])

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
        style = regional.it_house_styles()[0]
        building = layout.build_building(8, 8, 2, seed=5)
        xml = tbx.render_tbx(building, name="it_casa", style=style)
        self.assertIn("walls_commercial_03_016", xml)
        self.assertIn("roofs_04_", xml)


def _tiles(entry):
    if not entry:
        return ()
    out = []
    for value in entry.values():
        if isinstance(value, dict):
            out += [t for t in (value.get("tiles") or {}).values() if isinstance(t, str)]
    return out + [t for t in (entry.get("tiles") or {}).values() if isinstance(t, str)]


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

    def test_yard_plan_is_the_default_for_italy(self):
        self.assertEqual([yards.yard_plan(i * 13, i * 17, "it") for i in range(20)],
                         [yards.yard_plan(i * 13, i * 17, None) for i in range(20)])


if __name__ == "__main__":
    unittest.main()
