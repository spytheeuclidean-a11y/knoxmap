from __future__ import annotations

import unittest

from knoxbuild import loot, loot_catalog
from knoxbuild.settings import Settings


class LootCatalogAndOverridesTests(unittest.TestCase):
    def test_parse_procedural_lua_handles_bare_and_prefixed_ids(self):
        sample = """
ProceduralDistributions = {};
ProceduralDistributions.list = {
    GarageTools = {
        rolls = 4,
        items = {
            -- comment
            "CarBattery1", 1.5,
            "Base.Wrench", 3.0,
            "PaintRed", 4,
        },
    },
    MedicalStorageDrugs = {
        rolls = 3,
        items = {
            "Bandage", 6,
            "Antibiotics", 1.5,
        },
    },
}
"""
        tables = loot_catalog.parse_procedural_lua(sample)
        self.assertIn("GarageTools", tables)
        self.assertIn("MedicalStorageDrugs", tables)
        ids = [i["id"] for i in tables["GarageTools"]]
        self.assertIn("Base.CarBattery1", ids)
        self.assertIn("Base.Wrench", ids)
        self.assertIn("Base.PaintRed", ids)

    def test_load_catalog_is_sorted_alphabetically(self):
        data = loot_catalog.load_catalog()
        self.assertTrue(data["categories"])
        names = [i["name"].lower() for i in data["all_items"]]
        self.assertEqual(names, sorted(names))

    def test_parse_loot_overrides_normalizes_and_clamps(self):
        raw = '{"GarageTools": {"Base.Katana": 2.5, "Base.PaintRed": 0, "Bad": -1, "Huge": 99}}'
        parsed = loot.parse_loot_overrides(raw)
        self.assertEqual(parsed, {
            "GarageTools": {
                "Base.Katana": 2.5,
                "Base.PaintRed": 0.0,
                "Huge": 20.0,
            }
        })
        self.assertEqual(loot.parse_loot_overrides("not-json"), {})

    def test_render_loot_lua_emits_subtype_overrides_and_injection(self):
        s = Settings.from_dict({
            "loot_overrides": {"GarageTools": {"Base.Katana": 1.25, "Base.PaintRed": 0.0}},
        })
        overrides = loot.parse_loot_overrides(s.loot_overrides)
        lua = loot.render_loot_lua("TestMap", loot.effective_multipliers(s),
                                   subtype_overrides=overrides)
        self.assertIsNotNone(lua)
        self.assertIn("SUBTYPE_OVERRIDES", lua)
        self.assertIn('["GarageTools"]', lua)
        self.assertIn('["Base.Katana"] = 1.2500', lua)
        self.assertIn('["Base.PaintRed"] = 0.0000', lua)
        self.assertIn("table.insert(items, itemId)", lua)


if __name__ == "__main__":
    unittest.main()
