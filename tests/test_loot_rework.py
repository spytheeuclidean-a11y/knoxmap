from __future__ import annotations

import unittest

from knoxbuild import gun_counter, guns, loot
from knoxbuild.settings import Settings


class LootReworkTests(unittest.TestCase):
    def test_firearms_policy_supercenter_gate(self):
        s_auto = Settings(firearms_policy="auto")
        self.assertIsNotNone(gun_counter.wanted(s_auto, "US", 12000))
        self.assertIsNone(gun_counter.wanted(s_auto, "IT", 12000))

        s_real = Settings(firearms_policy="realistic")
        self.assertIsNotNone(gun_counter.wanted(s_real, "US", 12000))
        self.assertIsNone(gun_counter.wanted(s_real, "DE", 12000))

        s_vanilla = Settings(firearms_policy="vanilla")
        self.assertIsNotNone(gun_counter.wanted(s_vanilla, "JP", 12000))

        s_scarce = Settings(firearms_policy="scarce")
        self.assertIsNone(gun_counter.wanted(s_scarce, "US", 12000))

        s_armed = Settings(firearms_policy="armed")
        self.assertIsNotNone(gun_counter.wanted(s_armed, "IT", 12000))

    def test_guaranteed_rifle_cache_selection(self):
        rows = [
            {"file": "house.tbx", "kind": "house", "width": 10, "height": 10, "tile_x": 0, "tile_y": 0, "rooms": 4},
            {"file": "police.tbx", "kind": "police", "width": 12, "height": 12, "tile_x": 20, "tile_y": 20, "rooms": 5},
        ]
        s = Settings(guaranteed_rifle=1)
        chosen = guns.choose_caches(rows, [], [], s)
        self.assertEqual(len(chosen), 1)
        self.assertEqual(chosen[0]["_cache_key"], "rifle")
        self.assertEqual(chosen[0]["file"], "police.tbx")

    def test_effective_multipliers_follows_firearms_policy(self):
        self.assertEqual(loot.effective_multipliers(Settings(firearms_policy="auto"), "IT")["weapons"], 1.0)
        self.assertEqual(loot.effective_multipliers(Settings(firearms_policy="realistic"), "IT")["weapons"], 0.5)
        self.assertEqual(loot.effective_multipliers(Settings(firearms_policy="realistic"), "US")["weapons"], 1.0)
        self.assertEqual(loot.effective_multipliers(Settings(firearms_policy="scarce"), "US")["weapons"], 0.25)
        self.assertEqual(loot.effective_multipliers(Settings(firearms_policy="armed"), "IT")["weapons"], 2.0)

    def test_specialize_rows_assigns_osm_loot_roles(self):
        rows = [
            {"file": "a.tbx", "kind": "shop", "name": "Officina Rossi"},
            {"file": "b.tbx", "kind": "shop", "name": "Farmacia Centrale"},
            {"file": "c.tbx", "kind": "shop", "name": "Ferramenta Bianchi"},
            {"file": "d.tbx", "kind": "shop", "name": "Panificio Roma"},
            {"file": "e.tbx", "kind": "house", "name": ""},
        ]
        counts = loot.specialize_rows(rows)
        self.assertEqual(rows[0]["loot_role"], "mechanic")
        self.assertEqual(rows[1]["loot_role"], "pharmacystorage")
        self.assertEqual(rows[2]["loot_role"], "toolstore")
        self.assertEqual(rows[3]["loot_role"], "bakery")
        self.assertNotIn("loot_role", rows[4])
        self.assertEqual(counts["mechanic"], 1)

    def test_audit_loot_flags_missing_roles(self):
        rows = [{"file": "h.tbx", "kind": "house", "name": ""}]
        report = loot.audit_loot(rows)
        self.assertGreaterEqual(len(report["warnings"]), 4)


if __name__ == "__main__":
    unittest.main()
