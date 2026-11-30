"""Project Russia's walls in the Russian pool: weighted, only the checked ones."""
import unittest
from unittest import mock

from knoxbuild import catalog as C
from knoxbuild import regional

READY = "knoxbuild.layout._project_russia_ready"
CASES = (("apartment", 4), ("apartment", 8), ("apartment", 14), ("apartment", None), (None, None))


def _pool(kind, levels, ready):
    with mock.patch(READY, return_value=ready):
        return regional.ru_house_styles(kind, levels)


class ModWalls(unittest.TestCase):
    def test_every_weighted_wall_is_in_the_catalog_group_for_its_kind(self):
        for key, names in regional.RU_MOD_WEIGHTS.items():
            kind = "house" if key == "house" else "apartment"
            have = {w["name"] for g in regional.RU_MOD_WALLS[kind]
                    for w in C.RUS_EXTERIOR_WALLS.get(g, ())}
            self.assertFalse(set(names) - have, key)
            self.assertEqual(len(names), len(set(names)), key)

    def test_mod_share_is_a_majority_but_not_nearly_all(self):
        mod = {w["entry"]["tiles"]["West"] for g in C.RUS_EXTERIOR_WALLS.values() for w in g}
        for kind, levels in CASES:
            pool = _pool(kind, levels, True)
            share = sum(s["exterior"]["tiles"]["West"] in mod for s in pool) / len(pool)
            self.assertTrue(0.5 <= share <= 0.75, (kind, levels, share))

    def test_dark_and_half_open_sets_stay_out(self):
        out = {"RUS_Walls_house_08_096", "RUS_Walls_house_09_040",
               "podjezd_walls_outside_1_020", "podjezd_walls_outside_2_020"}
        bad = {w["entry"]["tiles"]["West"] for g in C.RUS_EXTERIOR_WALLS.values() for w in g
               if w["name"] in out}
        for kind, levels in CASES:
            self.assertFalse(bad & {s["exterior"]["tiles"]["West"] for s in _pool(kind, levels, True)})

    def test_off_pool_has_no_mod_walls(self):
        mod = {w["entry"]["tiles"]["West"] for g in C.RUS_EXTERIOR_WALLS.values() for w in g}
        for kind, levels in CASES:
            for s in _pool(kind, levels, False):
                self.assertNotIn(s["exterior"]["tiles"]["West"], mod)


if __name__ == "__main__":
    unittest.main()
