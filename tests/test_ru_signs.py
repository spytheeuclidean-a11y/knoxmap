"""Russian shop fascias, plates and direction boards (knoxbuild/ru_signs.py)."""
import os
import tempfile
import unittest

import numpy as np
from PIL import Image

from generator import pz_colors as C
from knoxbuild import catalog, ru_signs


def make_map(size=80):
    d = tempfile.mkdtemp()
    img = np.zeros((size, size, 3), dtype=np.uint8)
    img[:] = C.MEDIUM_GRASS
    img[38:43, :] = C.MEDIUM_ASPHALT      # a road along x
    img[:, 38:43] = C.MEDIUM_ASPHALT      # and one along y: a crossroads
    Image.fromarray(img).save(os.path.join(d, "m.bmp"), format="BMP")
    os.makedirs(os.path.join(d, "buildings"))
    occ = np.zeros((size, size), dtype=bool)
    occ[10:16, 10:20] = True              # a building
    return d, occ


def text(d):
    out = []
    for f in os.listdir(os.path.join(d, "buildings")):
        with open(os.path.join(d, "buildings", f), encoding="utf-8") as fh:
            out.append(fh.read())
    return "\n".join(out)


class Signs(unittest.TestCase):
    def test_every_sprite_in_the_tables_is_in_the_catalog(self):
        for word, faces in ru_signs.WORDS.items():
            for key, (sheet, *idx) in faces.items():
                for i in idx:
                    self.assertIsNotNone(ru_signs._sprite(sheet, i), (word, key, i))
        self.assertIsNotNone(ru_signs._sprite(*ru_signs.PLATE[:2]))
        self.assertIsNotNone(ru_signs._sprite(*ru_signs.BOARD[:2]))

    def test_no_brand_logo_is_used(self):
        used = {i for faces in ru_signs.WORDS.values() for s, *idx in faces.values() if s == "D_signs" for i in idx}
        self.assertFalse(used & {0, 1, 60, 61, 62, 63, 96, 97})

    def test_a_shop_gets_a_fascia_on_its_south_face(self):
        d, occ = make_map()
        _, n = ru_signs.place_ru_signs(d, "m", os.path.join(d, "buildings"), occ,
                                       [("produkty", (14, 12))], True)
        self.assertEqual(n["shop_signs"], 1)
        t = text(d)
        self.assertIn("D_signs_004", t)
        self.assertIn("WallFurniture", t)

    def test_a_fascia_keeps_off_doors_and_windows(self):
        d, occ = make_map()
        south = {(x, 16) for x in range(10, 20)}
        walls = {"S": south, "E": set(), "NO_N": {(x, 16) for x in range(10, 20) if x != 19},
                 "NO_W": set()}
        g = ru_signs._Grid(np.array(Image.open(os.path.join(d, "m.bmp"))), occ)
        self.assertFalse(ru_signs._fascia(g, occ, "produkty", 14, 12, walls))
        walls["NO_N"] = set()
        self.assertTrue(ru_signs._fascia(g, occ, "produkty", 14, 12, walls))

    def test_the_word_with_one_face_still_gets_it(self):
        d, occ = make_map()
        _, n = ru_signs.place_ru_signs(d, "m", os.path.join(d, "buildings"), occ,
                                       [("apteka", (14, 12))], True)
        self.assertEqual(n["shop_signs"], 1)       # the east face
        self.assertIn("D_signs_104", text(d))

    def test_an_east_face_word_reads_from_larger_y(self):
        d, occ = make_map()
        g = ru_signs._Grid(np.array(Image.open(os.path.join(d, "m.bmp"))), occ)
        put = {}
        g.put = lambda x, y, name, layer=None: put.__setitem__(name, (x, y))
        self.assertTrue(ru_signs._fascia(g, occ, "apteka", 21, 12))
        first, second = put["D_signs_104"], put["D_signs_105"]
        self.assertEqual(first[0], second[0])
        self.assertEqual(first[1], second[1] + 1)     # the left sprite sits at the larger y

    def test_plates_and_boards(self):
        d, occ = make_map()
        _, n = ru_signs.place_ru_signs(d, "m", os.path.join(d, "buildings"), occ, [], True)
        self.assertGreaterEqual(n["plates"], 1)
        self.assertGreaterEqual(n["direction_signs"], 1)

    def test_nothing_without_the_mod(self):
        d, occ = make_map()
        pl, n = ru_signs.place_ru_signs(d, "m", os.path.join(d, "buildings"), occ,
                                        [("produkty", (14, 12))], False)
        self.assertEqual((pl, sum(n.values())), ([], 0))

    def test_tags_pick_words(self):
        self.assertEqual(ru_signs.word_for({"shop": "bakery"}), "hleb")
        self.assertEqual(ru_signs.word_for({"amenity": "pharmacy"}), "apteka")
        self.assertIsNone(ru_signs.word_for({"shop": "mobile_phone"}))
        for w in list(ru_signs.SHOP_WORD.values()) + list(ru_signs.AMENITY_WORD.values()):
            self.assertIn(w, ru_signs.WORDS)
        self.assertTrue(catalog.RUS_OBJECTS["rus_sign_shop"])


if __name__ == "__main__":
    unittest.main()
