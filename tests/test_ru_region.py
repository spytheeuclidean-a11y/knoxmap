import unittest

from knoxbuild.regional import detect_region, profile

CYR = {"features": [{"properties": {"name": f"Улица {i}"}} for i in range(40)]}
HAN = {"features": [{"properties": {"name": f"中路{i}"}} for i in range(40)]}
EMPTY = {"features": []}


def _bbox(lon, lat):
    return {"west": lon - .01, "east": lon + .01, "south": lat - .01, "north": lat + .01}


class RuRegion(unittest.TestCase):
    def test_russia_belarus_kazakhstan_are_ru(self):
        for c in ("RU", "BY", "KZ"):
            with self.subTest(c=c):
                self.assertEqual(detect_region(EMPTY, None, c), "ru")
                self.assertEqual(detect_region(CYR, None, c), "ru")

    def test_other_cyrillic_countries_are_not(self):
        for c in ("UA", "BG", "RS", None):
            with self.subTest(c=c):
                self.assertIsNone(detect_region(CYR, None, c))

    def test_no_country_and_no_names_is_default_even_in_russia(self):
        self.assertIsNone(detect_region(EMPTY, _bbox(58.98, 53.41), None))

    def test_russian_country_beats_the_chinese_box(self):
        self.assertEqual(detect_region(EMPTY, _bbox(83.7, 53.3), "RU"), "ru")

    def test_chinese_names_still_win(self):
        self.assertEqual(detect_region(HAN, None, "RU"), "cn")

    def test_profile_ru(self):
        self.assertEqual(profile("ru").code, "ru")


if __name__ == "__main__":
    unittest.main()


class KzTables(unittest.TestCase):
    """Kazakhstan is region "ru" with its own storey tables (table_key "kz")."""

    def test_table_key(self):
        from knoxbuild.regional import table_key
        self.assertEqual(table_key("ru", "KZ"), "kz")
        self.assertEqual(table_key("ru", "kz"), "kz")
        self.assertEqual(table_key("ru", "RU"), "ru")
        self.assertEqual(table_key("ru", None), "ru")
        self.assertIsNone(table_key(None, "KZ"))
        self.assertEqual(table_key("gb", "GB"), "gb")

    def test_region_stays_ru(self):
        self.assertEqual(detect_region(EMPTY, None, "KZ"), "ru")
        self.assertEqual(profile("kz").code, "kz")

    def test_long_slabs_are_not_nine_storey(self):
        from knoxbuild.regional import area_level_pool
        kz = area_level_pool("apartment", 1300, "kz")
        ru = area_level_pool("apartment", 1300, "ru")
        self.assertLess(sum(x >= 9 for x in kz) / len(kz), .2)
        self.assertGreaterEqual(sum(x >= 9 for x in ru) / len(ru), .5)

    def test_small_footprint_flats_are_taller_than_russia(self):
        from knoxbuild.regional import area_level_pool
        mean = lambda p: sum(p) / len(p)
        self.assertGreater(mean(area_level_pool("apartment", 300, "kz")),
                           mean(area_level_pool("apartment", 300, "ru")))

    def test_houses_are_mostly_one_or_two_storeys(self):
        from knoxbuild.regional import area_level_pool
        for m2 in (60, 200, 600):
            with self.subTest(m2=m2):
                self.assertLessEqual(max(area_level_pool(None, m2, "kz")), 3)
        self.assertEqual(max(area_level_pool(None, 60, "kz")), 2)
