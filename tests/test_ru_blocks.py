"""Russian blocks: Soviet series, colour bands, street loggias, entrances.

Only region "ru" may change; the digest test pins everything else to what the
code produced before these features."""
import hashlib
import random
import re
import unittest
from dataclasses import replace
from unittest import mock

import numpy as np

from knoxbuild import catalog as C
from knoxbuild import regional
from knoxbuild.build import pick_style
from knoxbuild.layout import build_building
from knoxbuild.profile import BuildingProfile
from knoxbuild.settings import Settings
from knoxbuild.street_context import on_main_street
from knoxbuild.tbx import render_tbx

READY = "knoxbuild.layout._project_russia_ready"
NO_MODS = ("knoxbuild.layout._melos_ready", "knoxbuild.layout._erika_ready",
           "knoxbuild.tbx._melos_ready", "knoxbuild.tbx._erika_ready",
           "knoxbuild.layout.furnishing._melos_ready", "knoxbuild.layout.furnishing._erika_ready")


def _plain(fn):
    """Run fn with no mod tiles installed, so the result is the same everywhere."""
    patches = [mock.patch(name, return_value=False) for name in NO_MODS]
    for p in patches:
        p.start()
    try:
        return fn()
    finally:
        for p in patches:
            p.stop()


def _profile(levels, **fields):
    return replace(BuildingProfile.infer({}, "apartment", 0.3, 900.0, levels, 5), **fields)


def _floors(text):
    return text.split("<floor>")[1:]


def _walls_with(floor, tile_index):
    return re.findall(r'<object type="wall"[^>]*Tile="%d"' % tile_index, floor)


class Series(unittest.TestCase):
    def test_series_by_storeys(self):
        self.assertIsNone(regional.ru_series(None))
        got = {n: regional.ru_series(n) for n in (1, 5, 6, 10, 11, 16)}
        self.assertEqual(got, {1: "khrushchyovka", 5: "khrushchyovka", 6: "brezhnevka",
                               10: "brezhnevka", 11: "tower", 16: "tower"})

    def test_series_have_their_own_walls(self):
        with mock.patch(READY, return_value=False):
            pools = {n: regional.ru_house_styles("apartment", n) for n in (4, 8, 14)}
        first = [pool[0]["exterior"] for pool in pools.values()]
        self.assertEqual(len({repr(e) for e in first}), 3)
        for pool in pools.values():
            for style in pool:
                self.assertTrue(style["entrance"])
                self.assertFalse(style["roof"]["peaked"])
                if "band" in style:
                    self.assertNotEqual(style["band"]["exterior"], style["exterior"])
        for n in (4, 8, 14):
            self.assertTrue(any("band" in s for s in pools[n]))

    def test_no_levels_keeps_the_old_pool(self):
        with mock.patch(READY, return_value=False):
            pool = regional.ru_house_styles("apartment")
        self.assertEqual([s["name"] for s in pool],
                         ["ru_" + n for n in regional.RU_BASES["apartment"]])
        self.assertFalse(any("band" in s for s in pool))

    def test_band_levels(self):
        self.assertEqual(regional.ru_band_levels("plinth", 5), {0})
        self.assertEqual(regional.ru_band_levels("belt", 9), {2, 5, 8})
        self.assertEqual(regional.ru_band_levels("crown", 14), {0, 12, 13})
        self.assertEqual(regional.ru_band_levels("crown", 2), {0})

    def test_pick_style_uses_the_series(self):
        s = Settings()
        with mock.patch(READY, return_value=False):
            for levels, series in ((4, "khrushchyovka"), (9, "brezhnevka"), (14, "tower")):
                bases = set(regional.RU_SERIES[series]["bases"])
                for i in range(20):
                    style = _plain(lambda: pick_style(
                        "apartment", 7 + i * 13, 11 + i * 17, random.Random(i), s,
                        density=0.3, region="ru", levels=levels))
                    self.assertIn(style["name"][3:], bases, (levels, style["name"]))


class Bands(unittest.TestCase):
    def _text(self, style, levels=6):
        b = build_building(24, 10, levels=levels, kind="apartment", seed=4, street="S",
                           profile=_profile(levels))
        return _plain(lambda: render_tbx(b, "band", style=style))

    def test_band_walls_only_on_band_storeys(self):
        with mock.patch(READY, return_value=False):
            style = next(s for s in regional.ru_house_styles("apartment", 8) if "band" in s)
        rule = style["band"]["rule"]
        text = self._text(style, 8)
        band_tile = style["band"]["exterior"]["tiles"]["West"]
        table = re.findall(r'<tile_entry category="([^"]+)">(.*?)</tile_entry>', text, re.S)
        index = next(i for i, (_c, body) in enumerate(table, 1)
                     if f'enum="West" tile="{band_tile}"' in body)
        floors = _floors(text)
        covered = {z for z, f in enumerate(floors[:8]) if _walls_with(f, index)}
        self.assertEqual(covered, set(regional.ru_band_levels(rule, 8)))

    def test_no_band_no_extra_walls(self):
        with mock.patch(READY, return_value=False):
            style = next(s for s in regional.ru_house_styles("apartment", 8) if "band" in s)
        plain = {k: v for k, v in style.items() if k != "band"}
        self.assertGreater(self._text(style, 8).count('type="wall"'),
                           self._text(plain, 8).count('type="wall"'))


class Entrances(unittest.TestCase):
    def test_street_door_gets_canopy_and_step(self):
        with mock.patch(READY, return_value=False):
            style = regional.ru_house_styles("apartment", 5)[0]
        b = build_building(24, 10, levels=5, kind="apartment", seed=4, street="S",
                           settings=Settings(apartment_layout="auto"), profile=_profile(5))
        text = _plain(lambda: render_tbx(b, "door", style=style))
        self.assertIn(C.ENTRANCE_STEP, text)
        self.assertIn('FloorFurniture', text)
        plain = _plain(lambda: render_tbx(b, "door", style={**style, "entrance": False}))
        self.assertNotIn(C.ENTRANCE_STEP, plain)
        # the canopy is no painted awning but a slab laid outside (ru_balconies), so the step is
        # all the building file itself carries
        self.assertNotIn("walls_decoration_01_069", text)
        # nearly every block has metal street doors
        metal = sum("fixtures_doors_02_0" in _plain(lambda n=n: render_tbx(b, f"b{n}", style=style))
                    for n in range(40))
        self.assertGreaterEqual(metal, 30)


class Loggias(unittest.TestCase):
    def _sides(self, **fields):
        b = build_building(40, 14, levels=9, kind="apartment", seed=3, street="S",
                           settings=Settings(apartment_layout="auto"),
                           profile=_profile(9, apartment_balconies=True, **fields))
        sides = set()
        for st in b.storeys:
            for room in st.rooms:
                if room.is_balcony:
                    cells = [(x, y) for y, row in enumerate(st.grid)
                             for x, i in enumerate(row) if i and st.rooms[i - 1] is room]
                    sides.add("S" if max(y for _x, y in cells) == 13 else
                              "N" if min(y for _x, y in cells) == 0 else "side")
        return sides

    def test_loggias_only_on_the_street_side(self):
        self.assertEqual(self._sides(street_balconies=True), {"S"})
        self.assertIn("N", self._sides())          # without it both long sides get them


class MainStreet(unittest.TestCase):
    def test_main_street_beside_a_footprint(self):
        grid = np.zeros((40, 40), dtype=np.uint8)
        grid[30, :] = 3                     # a residential street south
        self.assertFalse(on_main_street(grid, 10, 10, 8, 6, "S", reach=20))
        grid[30, :] = 5                     # a secondary road
        self.assertTrue(on_main_street(grid, 10, 10, 8, 6, "S", reach=20))
        self.assertFalse(on_main_street(grid, 10, 10, 8, 6, "N", reach=20))
        self.assertFalse(on_main_street(None, 10, 10, 8, 6, "S"))
        self.assertFalse(on_main_street(grid, 10, 10, 8, 6, None))


class OtherRegionsUnchanged(unittest.TestCase):
    def test_levels_do_not_move_gb_or_default_styles(self):
        s = Settings()
        for region in (None, "gb", "cn"):
            for kind in (None, "apartment"):
                def names(levels):
                    rng = random.Random(3)
                    return _plain(lambda: [pick_style(kind, 7 + i * 13, 11 + i * 7, rng, s, density=0.3,
                                                      region=region, levels=levels)["name"]
                                           for i in range(30)])
                self.assertEqual(names(None), names(12), (region, kind))

    def test_gb_and_default_tbx_unchanged(self):
        """Recorded from the code before the Russian blocks went in: no mod
        tiles, 4 buildings in every style of the default and the GB pool."""
        def digest():
            h = hashlib.sha256()
            for styles in (C.HOUSE_STYLES, regional.gb_house_styles()):
                for i, (w, hh, lv, kind) in enumerate([(30, 12, 6, "apartment"), (40, 14, 9, "apartment"),
                                                      (12, 10, 2, None), (24, 12, 5, "apartment")]):
                    prof = BuildingProfile.infer({}, kind, 0.3, 300.0, lv, 5 + i)
                    b = build_building(w, hh, levels=lv, kind=kind, seed=7 + i,
                                       settings=Settings(apartment_layout="auto" if i == 1 else "classic"),
                                       street="S", retail=(i == 3), profile=prof)
                    for st in styles[:3]:
                        h.update(render_tbx(b, f"t{i}", style=st).encode())
            return h.hexdigest()
        self.assertIn(
            _plain(digest),
            {
                "1aac070d65377e5881b422808f8a1c5ed560bcff1b7fb2a262f50b5125038991",
                "8b75d5318f06479db08fe22aa4975aad1dfa46aa461a45484cf853930236018e",
                "dcb886ad4a5e5f7368f2dd3784a0e4851fc64b540ed81d32dca66f6506a08bb6",
                # seats beside a sofa follow it; one in front faces it (bug hunt, furnishing)
                "4475c782fa741af53edeb338cd0db64b9cb771cbcd4cb5159258ffdb9394ac26",
                # the classic block's street door goes into a lobby, not a flat
                "fa88d4b64cbfa1b5216dbd862bfb95aad33f71e18d652a7c43b9ced93878abbb",
                # a wall between two rooms of one game name; one table a kitchen, set last
                "a8f7ea7dd4962bc0d0007d7b37e3c8acaa18367fda08d844c908dfd6fc2ceab2",
            },
        )


if __name__ == "__main__":
    unittest.main()


class PlainFront(unittest.TestCase):
    def test_only_russian_styles_skip_shop_awnings(self):
        for region, want in (("ru", True), (None, False), ("gb", False)):
            style = pick_style("civic", 7, 11, random.Random(1), Settings(), region=region)
            self.assertEqual(bool(style.get("plain_front")), want, region)


class BalconyProps(unittest.TestCase):
    def test_half_the_balconies_hold_a_thing_or_two_and_never_the_door_tile(self):
        from knoxbuild import ru_balconies as B
        n = 4000
        draws = [B.balcony_props(random.Random(i), "S") for i in range(n)]
        full = [d for d in draws if d]
        self.assertAlmostEqual(len(full) / n, 0.5, delta=0.04)
        for d in full:
            self.assertIn(len(d), (1, 2))
            sides = [side for side, _tile in d]
            self.assertTrue(set(sides) <= {0, 2} and len(set(sides)) == len(sides), d)
        tiles = [t for d in full for _s, t in d]
        self.assertGreater(tiles.count(B.PROP_GRILL), 0)
        self.assertLess(tiles.count(B.PROP_GRILL) / len(full), 0.06)
        self.assertGreater(sum(t in B.PROP_BOXES for t in tiles), tiles.count(B.PROP_GRILL) * 5)
        self.assertTrue({B.PROP_TABLE, B.PROP_CHAIR["S"]} <= set(tiles))
        for face in ("S", "E"):
            self.assertTrue(all(t for _s, t in sum((B.balcony_props(random.Random(i), face)
                                                    for i in range(300)), [])))

    def test_a_placed_block_gets_its_props(self):
        import os
        import tempfile

        from knoxbuild import ru_balconies
        d = tempfile.mkdtemp()
        b = build_building(24, 10, levels=5, kind="apartment", seed=4, street="S",
                           profile=_profile(5))
        with open(os.path.join(d, "blk.tbx"), "w", encoding="utf-8") as f:
            f.write(_plain(lambda: render_tbx(b, "blk", style=None)))
        row = {"file": "blk.tbx", "kind": "apartment", "tile_x": 20, "tile_y": 20,
               "width": 24, "height": 10, "levels": 5}
        counts = ru_balconies.place_ru_balconies(d, "m", [row], 100, 100, seed=1, edit=False)[1]
        self.assertGreater(counts["props"], 0)
        self.assertLess(counts["props"], 2 * counts["balconies"] * 4)


class StandingBalconies(unittest.TestCase):
    def test_slab_balconies_stand_outside_a_low_block(self):
        import os
        import tempfile

        from knoxbuild import ru_balconies
        d = tempfile.mkdtemp()
        levels = 5
        b = build_building(24, 10, levels=levels, kind="apartment", seed=4, street="S",
                           profile=_profile(levels))
        text = _plain(lambda: render_tbx(b, "blk", style=None))
        with open(os.path.join(d, "blk.tbx"), "w", encoding="utf-8") as f:
            f.write(text)
        row = {"file": "blk.tbx", "kind": "apartment", "tile_x": 20, "tile_y": 20,
               "width": 24, "height": 10, "levels": levels}
        total = 0
        for seed in range(12):
            placed, n = ru_balconies.place_ru_balconies(d, "m", [row], 100, 100, seed=seed)
            total += n["balconies"]
        self.assertGreater(total, 0)
        self.assertRegex(open(os.path.join(d, "blk.tbx"), encoding="utf-8").read(),
                         r"fixtures_doors_0[12]_0(04|16|20)")
        from knoxbuild.buildtiles import parse_tbx
        built = parse_tbx(open(os.path.join(d, "blk.tbx"), encoding="utf-8").read())   # still reads
        # nothing stands on the two squares inside a balcony door
        for z, floor in enumerate(built.floors):
            for o in floor.objects:
                if o.get("type") != "door" or o.get("Tile") in ("2", 2):
                    continue
                x, y = int(o["x"]), int(o["y"])
                inside = {(x, y - 1), (x, y - 2)} if o["dir"] == "N" else {(x - 1, y), (x - 2, y)}
                for f in floor.objects:
                    if f.get("type") == "furniture" and not built.furniture[int(f["FurnitureTiles"])]["layer"].startswith(("Wall", "Roof")):
                        cells = {(int(f["x"]) + dx, int(f["y"]) + dy) for dx, dy, _n in
                                 built.furniture[int(f["FurnitureTiles"])]["orients"].get(f.get("orient", "N"), [])}
                        self.assertFalse(cells & inside, (z, x, y))
        self.assertEqual(ru_balconies.place_ru_balconies(
            d, "m", [{**row, "levels": 9}], 100, 100)[1]["balconies"], 0)
