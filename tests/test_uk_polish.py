"""Tests for British (region="gb") interior, exterior, shopfront, and chimney polish."""
import random
import unittest
from dataclasses import replace

from knoxbuild import catalog as C, layout, regional, tbx, yards
from knoxbuild.profile import BuildingProfile


class UKResidentialInteriors(unittest.TestCase):
    def test_gb_houses_place_washers_in_kitchens_more_often(self):
        us_washers = gb_washers = 0
        for s in range(25):
            base = BuildingProfile.infer({"building": "house"}, None, 0.3, 72.0, 2, 300 + s)
            b_us = layout.build_building(8, 9, 2, seed=300 + s, profile=base)
            if any(role == "washer" for st in b_us.storeys for role, *_ in st.furniture):
                us_washers += 1
            gb = replace(base, region="gb", garage_share=regional.GB_GARAGE_SHARE,
                         narrow_stairs=True)
            b_gb = layout.build_building(8, 9, 2, seed=300 + s, profile=gb)
            if any(role == "washer" for st in b_gb.storeys for role, *_ in st.furniture):
                gb_washers += 1
        self.assertGreater(gb_washers, us_washers)

    def test_gb_narrow_terraced_bedrooms_cap_dressers(self):
        for s in range(15):
            base = BuildingProfile.infer({"building": "house"}, None, 0.35, 45.0, 2, 500 + s)
            gb = replace(base, region="gb", garage_share=regional.GB_GARAGE_SHARE,
                         narrow_stairs=True)
            b = layout.build_building(5, 9, 2, seed=500 + s, profile=gb)
            for st in b.storeys:
                for idx, room in enumerate(st.rooms, 1):
                    if room.kind in ("bedroom", "kidsbedroom") and room.area <= 18:
                        dressers = sum(
                            1 for role, x, y, _ in st.furniture
                            if role in ("dresser", "dresser_alt") and st.grid[y][x] == idx
                        )
                        self.assertLessEqual(dressers, 1)


class UKChimneys(unittest.TestCase):
    def test_narrow_terrace_gets_chimney_and_wide_row_gets_two(self):
        narrow = [[1] * 4 for _ in range(7)]  # 28 tiles: below US 30-tile floor
        self.assertEqual(tbx._chimneys(narrow, 4, 7, "terrace", british=False), [])
        gb_narrow = tbx._chimneys(narrow, 4, 7, "terrace", british=True)
        self.assertEqual(len(gb_narrow), 1)
        self.assertEqual(gb_narrow[0][0], "roof_chimney")

        wide = [[1] * 10 for _ in range(10)]  # 100 tiles: 1 in US, 2 in GB
        self.assertEqual(len(tbx._chimneys(wide, 10, 10, "row", british=False)), 1)
        self.assertEqual(len(tbx._chimneys(wide, 10, 10, "row", british=True)), 2)


class UKExteriors(unittest.TestCase):
    def test_exterior_house_props_skip_ac_when_disallowed(self):
        w, h = 24, 24
        occupied = bytearray(w * h)
        bx0, by0, bw, bh = 8, 8, 8, 8
        for y in range(by0, by0 + bh):
            for x in range(bx0, bx0 + bw):
                occupied[y * w + x] = 1
        doors = [(4, 8, 4, 7), (8, 4, 7, 4)]
        ac_tiles = set(yards.WALL_AC_UNIT.values())
        for seed in range(20):
            lights: list = []
            yards._add_exterior_house_props(
                bx0, by0, bw, bh, doors, set(), occupied, w, h,
                random.Random(seed), lights, allow_ac=False,
            )
            placed_tiles = {tile for *_pos, tile in lights}
            self.assertFalse(placed_tiles & ac_tiles)

    def test_gb_small_shop_skips_erika_strip_mall_front(self):
        p_gb = replace(BuildingProfile.infer({"shop": "bakery"}, "shop", 0.4, 80.0, 2, 77),
                       region="gb")
        b_gb = layout.build_building(10, 8, 2, kind="shop", seed=77, profile=p_gb)
        xml = tbx.render_tbx(b_gb, name="gb_highstreet_shop")
        for ext, _inte, _door in C.ERIKA_STOREFRONTS:
            for tile in ext.get("tiles", {}).values():
                if tile:
                    self.assertNotIn(tile, xml)


if __name__ == "__main__":
    unittest.main()
