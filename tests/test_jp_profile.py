"""Tests for the Japan (region="jp") profile: detection, styles, levels, interiors, and exteriors."""
import unittest
from dataclasses import replace

from knoxbuild import catalog as C, layout, regional, tbx, yards
from knoxbuild.profile import BuildingProfile


class DetectJapan(unittest.TestCase):
    def test_country_code_and_override_map_to_jp(self):
        self.assertEqual(regional.COUNTRY_REGIONS.get("JP"), "jp")
        self.assertEqual(regional.resolve_override("JP"), "jp")
        self.assertEqual(regional.resolve_override("jp"), "jp")
        self.assertEqual(regional.detect_region({"features": []}, None, country="JP"), "jp")

    def test_kana_names_detect_jp(self):
        geo = {"features": [{"properties": {"name": n}} for n in (
            "東京都庁", "きたく図書館", "セブンイレブン", "ローソン", "ラーメン屋", "郵便局"
        )]}
        self.assertEqual(regional.detect_region(geo), "jp")


class JapanStylesAndLevels(unittest.TestCase):
    def test_jp_house_styles_have_no_shutters_and_flatten_tall_buildings(self):
        low = regional.jp_house_styles(levels=2)
        tall = regional.jp_house_styles(levels=3)
        self.assertTrue(low)
        self.assertTrue(all("shutters" not in s for s in low))
        self.assertTrue(all(s["roof"]["peaked"] is False for s in tall))
        names = {s["name"] for s in low}
        self.assertFalse(any("clapboard" in n or "trailer" in n or "logs" in n for n in names))

    def test_jp_area_level_pool_gives_compact_houses_and_midrise_apartments(self):
        self.assertEqual(regional.area_level_pool(None, 70.0, "jp"), (1, 2, 2))
        self.assertEqual(regional.area_level_pool("apartment", 800.0, "jp"), (3, 4, 5, 5))


class JapanInteriorsAndExteriors(unittest.TestCase):
    def test_jp_houses_place_washers_more_often_and_cap_narrow_bedroom_dressers(self):
        us_washers = jp_washers = 0
        for s in range(25):
            base = BuildingProfile.infer({"building": "house"}, None, 0.4, 64.0, 2, 700 + s)
            b_us = layout.build_building(8, 8, 2, seed=700 + s, profile=base)
            if any(role == "washer" for st in b_us.storeys for role, *_ in st.furniture):
                us_washers += 1
            jp = replace(base, region="jp", garage_share=regional.JP_GARAGE_SHARE,
                         narrow_stairs=True)
            b_jp = layout.build_building(8, 8, 2, seed=700 + s, profile=jp)
            if any(role == "washer" for st in b_jp.storeys for role, *_ in st.furniture):
                jp_washers += 1
            for st in b_jp.storeys:
                for idx, room in enumerate(st.rooms, 1):
                    if room.kind in ("bedroom", "kidsbedroom") and room.area <= 18:
                        dressers = sum(
                            1 for role, x, y, _ in st.furniture
                            if role in ("dresser", "dresser_alt") and st.grid[y][x] == idx
                        )
                        self.assertLessEqual(dressers, 1)
        self.assertGreater(jp_washers, us_washers)

    def test_jp_small_shop_prefers_traditional_shopfront(self):
        p_jp = replace(BuildingProfile.infer({"shop": "convenience"}, "shop", 0.5, 80.0, 2, 88),
                       region="jp")
        b_jp = layout.build_building(10, 8, 2, kind="shop", seed=88, profile=p_jp)
        xml = tbx.render_tbx(b_jp, name="jp_konbini")
        for ext, _inte, _door in C.ERIKA_STOREFRONTS:
            for tile in ext.get("tiles", {}).values():
                if tile:
                    self.assertNotIn(tile, xml)

    def test_jp_yard_plan_uses_jp_fences(self):
        styles = {yards.yard_plan(x * 13, x * 17, "jp")[0] for x in range(30)}
        self.assertTrue(styles <= set(yards.JP_YARD_FENCE_STYLES))


if __name__ == "__main__":
    unittest.main()
