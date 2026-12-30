"""Tests for the loot rework: firearms policy, caches, multipliers, and quotas."""
import os
import tempfile
import unittest

from knoxbuild import gun_counter, guns, loot
from knoxbuild.settings import Settings
from tools import make_map_mod


def _row(fname, kind, w=12, h=10, x=0, y=0, name=""):
    return {
        "file": fname,
        "kind": kind,
        "building": "yes",
        "name": name,
        "tile_x": x,
        "tile_y": y,
        "width": w,
        "height": h,
    }


class FirearmsPolicyTests(unittest.TestCase):
    def test_auto_keeps_us_only_supercenter_counter(self):
        s = Settings(firearms_policy="auto", gun_counter="ammunition")
        self.assertEqual(gun_counter.wanted(s, "US", 12000), "ammunition")
        self.assertIsNone(gun_counter.wanted(s, "IT", 12000))

    def test_vanilla_and_armed_allow_worldwide_counters(self):
        for policy in ("vanilla", "armed"):
            s = Settings(firearms_policy=policy, gun_counter="long_guns")
            self.assertEqual(gun_counter.wanted(s, "IT", 12000), "long_guns")
            self.assertEqual(gun_counter.wanted(s, "GB", 12000), "long_guns")

    def test_scarce_disables_gun_counters_everywhere(self):
        s = Settings(firearms_policy="scarce", gun_counter="everything")
        self.assertIsNone(gun_counter.wanted(s, "US", 12000))
        self.assertIsNone(gun_counter.wanted(s, "IT", 12000))


class GuaranteedCachesTests(unittest.TestCase):
    def test_multiple_caches_pick_distinct_buildings_and_emit_lua(self):
        rows = [
            _row("b_police.tbx", "police", 16, 16, 10, 10, "Police HQ"),
            _row("b_clinic.tbx", "medical", 18, 14, 40, 10, "Town Clinic"),
            _row("b_garage.tbx", "industrial", 20, 16, 70, 10, "Auto Shop"),
            _row("b_shed.tbx", "shed", 10, 8, 90, 10, "Yard Shed"),
            _row("b_school.tbx", "school", 24, 18, 120, 10, "High School"),
            _row("b_house.tbx", "house", 12, 10, 200, 200, "Edge House"),
        ]
        s = Settings(
            guaranteed_rifle=1,
            cache_medical=1,
            cache_generator=1,
            cache_tools=1,
            cache_survival=1,
        )
        picks = guns.choose_caches(rows, set(), set(), s)
        self.assertEqual(len(picks), 5)
        self.assertEqual(len({p["file"] for p in picks}), 5)

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = os.path.join(tmp, "proj")
            mod_root = os.path.join(tmp, "mod")
            os.makedirs(out_dir)
            os.makedirs(mod_root)
            written = guns.write_caches(out_dir, "TestTown", picks, (10, 20), 300)
            self.assertIsNotNone(written)
            self.assertEqual(len(written["caches"]), 5)
            # Round-trip through make_map_mod.write_gun_cache
            res = make_map_mod.write_gun_cache(out_dir, mod_root, "TestTown")
            self.assertIsNotNone(res)
            lua_path = os.path.join(
                mod_root, "common", "media", "lua", "server", "KnoxMap",
                "KnoxMapGunCache_TestTown.lua",
            )
            with open(lua_path, encoding="utf-8") as fh:
                lua = fh.read()
            self.assertEqual(lua.count("table.insert(KnoxMapGunCache.boxes"), 5)
            self.assertIn("TestTown_medical", lua)
            self.assertIn("Base.Generator", lua)
            self.assertIn("Base.Sledgehammer", lua)


class LootMultipliersTests(unittest.TestCase):
    def test_default_settings_emit_no_lua(self):
        s = Settings()
        mults = loot.effective_multipliers(s, country="US")
        self.assertTrue(all(v == 1.0 for v in mults.values()))
        self.assertIsNone(loot.render_loot_lua("TestTown", mults))

    def test_policy_and_sliders_combine_and_clamp(self):
        s = Settings(firearms_policy="armed", loot_weapons=2.0, loot_food=0.5)
        mults = loot.effective_multipliers(s, country="IT")
        self.assertEqual(mults["weapons"], 3.0)
        self.assertEqual(mults["food"], 0.5)

        s_real = Settings(firearms_policy="realistic", loot_weapons=1.0)
        self.assertEqual(loot.effective_multipliers(s_real, country="IT")["weapons"], 0.5)
        self.assertEqual(loot.effective_multipliers(s_real, country="US")["weapons"], 1.0)

        lua = loot.render_loot_lua("MyMap", mults)
        self.assertIsNotNone(lua)
        self.assertIn("food = 0.500", lua)
        self.assertIn("weapons = 3.000", lua)
        self.assertIn("OnPostDistributionMerge", lua)


class BuildingQuotasTests(unittest.TestCase):
    def test_promotes_generic_shops_for_missing_quotas(self):
        rows = [
            _row("shop_big.tbx", "shop", 20, 20),
            _row("shop_mid.tbx", "shop", 15, 12),
            _row("shop_sm.tbx", "commercial", 10, 10),
            _row("house1.tbx", "house", 14, 14),
        ]
        s = Settings(min_pharmacy=1, min_hardware=1, min_clinic=1)
        promoted = loot.apply_quotas(rows, s)
        self.assertEqual(promoted["pharmacy"], ["shop_big.tbx"])
        self.assertEqual(promoted["hardware"], ["shop_mid.tbx"])
        self.assertEqual(promoted["clinic"], ["shop_sm.tbx"])
        self.assertEqual(rows[2]["kind"], "medical")

    def test_settings_round_trip_clamps_new_fields(self):
        s = Settings.from_dict({
            "firearms_policy": "SCARCE",
            "loot_food": 9.0,
            "loot_weapons": -1.0,
            "min_pharmacy": 99,
            "cache_medical": 1,
        })
        self.assertEqual(s.firearms_policy, "scarce")
        self.assertEqual(s.loot_food, 3.0)
        self.assertEqual(s.loot_weapons, 0.0)
        self.assertEqual(s.min_pharmacy, 5)
        self.assertEqual(s.cache_medical, 1)


class ItemBalancingAndAuditTests(unittest.TestCase):
    def test_trim_filler_and_item_tuning_lua(self):
        s = Settings(trim_filler=1)
        tuning = loot.effective_item_tuning(s)
        self.assertTrue(tuning["trim_filler"])
        self.assertEqual(tuning["paint"], 0.25)
        self.assertEqual(tuning["vehicle_parts"], 1.75)
        self.assertEqual(tuning["generators"], 1.75)

        lua = loot.render_loot_lua("City", loot.effective_multipliers(s), item_tuning=tuning)
        self.assertIsNotNone(lua)
        self.assertIn("PAINT_MULT = 0.250", lua)
        self.assertIn("VEHICLE_MULT = 1.750", lua)
        self.assertIn("GENERATOR_MULT = 1.750", lua)
        self.assertIn("Base.CarBattery1", lua)
        self.assertIn("Base.Generator", lua)
        self.assertIn("Base%.Paint", lua)

    def test_specialize_rows_assigns_vanilla_pz_rooms(self):
        rows = [
            _row("a.tbx", "shop", name="Officina Rossi"),
            _row("b.tbx", "shop", name="Farmacia Centrale"),
            _row("c.tbx", "shop", name="Ferramenta Bianchi"),
            _row("d.tbx", "shop", name="Panificio Verde"),
            _row("e.tbx", "shop", name="Plain Shop"),
        ]
        counts = loot.specialize_rows(rows)
        self.assertEqual(rows[0]["loot_role"], "mechanic")
        self.assertEqual(rows[1]["loot_role"], "pharmacystorage")
        self.assertEqual(rows[2]["loot_role"], "toolstore")
        self.assertEqual(rows[3]["loot_role"], "bakery")
        self.assertNotIn("loot_role", rows[4])
        self.assertEqual(counts["mechanic"], 1)

    def test_mechanic_and_gas_quotas_plus_audit_warnings(self):
        rows = [
            _row("ind1.tbx", "industrial", 20, 20),
            _row("shop1.tbx", "shop", 16, 12),
        ]
        # Before quotas: audit flags all missing essentials
        pre = loot.audit_loot(rows)
        self.assertEqual(pre["counts"]["mechanic"], 0)
        self.assertEqual(pre["counts"]["gas_station"], 0)
        self.assertTrue(any("car batteries" in w for w in pre["warnings"]))

        s = Settings(min_mechanic=1, min_gas_station=1)
        promoted = loot.apply_quotas(rows, s)
        self.assertEqual(promoted["mechanic"], ["ind1.tbx"])
        self.assertEqual(promoted["gas_station"], ["shop1.tbx"])
        post = loot.audit_loot(rows)
        self.assertEqual(post["counts"]["mechanic"], 1)
        self.assertEqual(post["counts"]["gas_station"], 1)
        self.assertFalse(any("car batteries" in w for w in post["warnings"]))


class DrawnLootZonesTests(unittest.TestCase):
    def test_zones_expose_loot_overrides_and_emit_lua(self):
        from generator.rendering.projection import Projector
        from knoxbuild import zones

        ids = {entry["id"] for entry in zones.overridable()}
        for key in ("loot_density", "trim_filler", "loot_paint", "loot_vehicle_parts", "loot_generators"):
            self.assertIn(key, ids)

        proj = Projector.build(40.0, -85.0, 40.005, -84.995, 1.0, 0.0)
        raw = [{
            "name": "High Loot Core",
            "ring": [(-84.999, 40.001), (-84.996, 40.001), (-84.996, 40.004), (-84.999, 40.004)],
            "settings": {"loot_density": 2.5, "loot_paint": 0.1, "loot_vehicle_parts": 2.0},
        }, {
            "name": "Plain District",
            "ring": [(-84.999, 40.001), (-84.996, 40.001), (-84.996, 40.004)],
            "settings": {"max_levels": 4},
        }]
        cleaned = zones.clean(raw)
        rules = loot.build_zone_loot_rules(cleaned, proj, (10, 20), 300)
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0]["name"], "High Loot Core")
        self.assertEqual(rules[0]["density"], 2.5)
        self.assertEqual(rules[0]["paint"], 0.1)
        self.assertEqual(rules[0]["vehicle_parts"], 2.0)

        lua = loot.render_zone_loot_lua("TestMap", rules)
        self.assertIsNotNone(lua)
        self.assertIn("inPoly", lua)
        self.assertIn("OnFillContainer", lua)
        self.assertIn("density = 2.500", lua)
        self.assertIn("paint = 0.100", lua)
        self.assertIn("vehicleParts = 2.000", lua)


if __name__ == "__main__":
    unittest.main()
