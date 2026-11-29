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
