import unittest
from unittest import mock

from PIL import Image

from generator import pz_colors as C
from generator import renderer
from generator.rendering import furniture


class RoadFurniturePlacement(unittest.TestCase):
    def make_road(self, roadside):
        ground = Image.new("RGB", (40, 40), C.DARK_GRASS)
        pixels = ground.load()
        for y in range(40):
            for x in range(8, 13):
                pixels[x, y] = C.MEDIUM_ASPHALT
            pixels[13, y] = C.PALE_CONCRETE
            pixels[14, y] = roadside
        vegetation = Image.new("RGB", ground.size, C.VEG_NOTHING)
        vegetation.putpixel((12, 20), C.EDGE_LINE_E)
        return vegetation, ground

    def test_signs_and_lamps_skip_asphalt_destination(self):
        for mod_tiles, prop in ((True, "speed"), (False, "lamp")):
            with self.subTest(prop=prop):
                vegetation, ground = self.make_road(C.DARK_ASPHALT)
                with mock.patch.object(furniture, "_mod_tiles_ready", return_value=mod_tiles):
                    renderer._paint_street_furniture(vegetation, ground)
                blocked_color = (C.SPEED_SIGNS[(25, "S")] if prop == "speed"
                                 else C.LAMP_W)
                self.assertNotEqual(vegetation.getpixel((14, 20)), blocked_color)

    def test_lamp_can_use_a_grass_verge(self):
        vegetation, ground = self.make_road(C.DARK_GRASS)
        with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False):
            counts = renderer._paint_street_furniture(vegetation, ground)
        self.assertGreater(counts.get("lamp", 0), 0)


class RoadsideProps(unittest.TestCase):
    """Hydrants, bins, mailboxes, benches, kiosks and collection boxes only
    stand beside a sidewalk where there is a building to serve."""

    def long_road(self, length=180):
        ground = Image.new("RGB", (length, 24), C.DARK_GRASS)
        pixels = ground.load()
        for y in range(24):
            for x in range(4, 12):
                pixels[x, y] = C.MEDIUM_ASPHALT
            pixels[12, y] = C.PALE_CONCRETE
            pixels[13, y] = C.DARK_GRASS
        vegetation = Image.new("RGB", ground.size, C.VEG_NOTHING)
        for y in range(24):
            vegetation.putpixel((11, y), C.EDGE_LINE_E)
        return vegetation, ground

    def buildings_near(self, size, box):
        mask = Image.new("L", size, 0)
        mask.paste(255, box)
        return mask

    def test_utility_poles_line_a_street_once_the_rules_carry_them(self):
        vegetation, ground = self.long_road()
        with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False), \
                mock.patch.object(furniture, "_rule_ready", return_value=True):
            counts = renderer._paint_street_furniture(vegetation, ground)
        self.assertGreater(counts.get("pole", 0), 0)
        colours = {vegetation.getpixel((x, y)) for x in range(ground.width)
                   for y in range(ground.height)}
        self.assertIn(C.UTILITY_POLE, colours)

    def test_without_the_pole_rule_no_poles_are_painted(self):
        # A colour with no rule behind it is dropped with a warning, so an
        # install set up before the poles must not get the colour at all.
        vegetation, ground = self.long_road()
        with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False), \
                mock.patch.object(furniture, "_rule_ready", return_value=False):
            counts = renderer._paint_street_furniture(vegetation, ground)
        self.assertEqual(counts.get("pole", 0), 0)
        colours = {vegetation.getpixel((x, y)) for x in range(ground.width)
                   for y in range(ground.height)}
        self.assertNotIn(C.UTILITY_POLE, colours)

    def test_no_patio_tables_on_the_roadside(self):
        vegetation, ground = self.long_road()
        with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False):
            renderer._paint_street_furniture(
                vegetation, ground, None,
                self.buildings_near(ground.size, (10, 8, 60, 16)))
        colours = {vegetation.getpixel((x, y)) for x in range(ground.width)
                   for y in range(ground.height)}
        for tile in (C.TABLE_X0, C.TABLE_X1, C.TABLE_Y0, C.TABLE_Y1):
            self.assertNotIn(tile, colours, "a bench is still being laid")

    def test_benches_stand_along_the_kerb_once_the_rules_carry_them(self):
        vegetation, ground = self.long_road()
        with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False), \
                mock.patch.object(furniture, "_rule_ready", return_value=True):
            counts = renderer._paint_street_furniture(
                vegetation, ground, None,
                self.buildings_near(ground.size, (10, 0, 60, 24)))
        self.assertGreater(counts.get("bench", 0), 0)
        # The road runs north-south, so the bench lies along y: two squares,
        # the catalogue's orient W pair (0,0 then 0,1).
        heads = [(x, y) for x in range(ground.width) for y in range(ground.height - 1)
                 if vegetation.getpixel((x, y)) == C.BENCH_Y[0]]
        self.assertTrue(heads, "no bench was laid")
        for x, y in heads:
            with self.subTest(at=(x, y)):
                self.assertEqual(vegetation.getpixel((x, y + 1)), C.BENCH_Y[1])

    def test_a_bench_never_stands_on_a_road_at_an_angle(self):
        """An angled road is a staircase of kerbs; a seat laid along one step
        hangs off the pavement, so benches are for straight kerbs only."""
        length, height = 180, 120
        ground = Image.new("RGB", (length, height), C.DARK_GRASS)
        pixels = ground.load()
        for y in range(height):
            shift = y                      # one square across per square down
            for x in range(4 + shift, 12 + shift):
                if x < length:
                    pixels[x, y] = C.MEDIUM_ASPHALT
            if 12 + shift < length:
                pixels[12 + shift, y] = C.PALE_CONCRETE
        vegetation = Image.new("RGB", ground.size, C.VEG_NOTHING)
        with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False), \
                mock.patch.object(furniture, "_rule_ready", return_value=True):
            counts = renderer._paint_street_furniture(
                vegetation, ground, None,
                self.buildings_near(ground.size, (10, 0, 120, 120)))
        self.assertEqual(counts.get("bench", 0), 0,
                         "a bench was laid along an angled road")
        self.assertFalse([1 for x in range(ground.width) for y in range(ground.height)
                          if vegetation.getpixel((x, y)) in {*C.BENCH_Y, *C.BENCH_X}])

    def test_the_kiosk_and_the_collection_box_stand_by_the_sidewalk(self):
        vegetation, ground = self.long_road()
        with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False), \
                mock.patch.object(furniture, "_rule_ready", return_value=True):
            counts = renderer._paint_street_furniture(
                vegetation, ground, None,
                self.buildings_near(ground.size, (10, 0, 60, 24)))
        self.assertGreater(counts.get("kiosk", 0), 0)
        self.assertGreater(counts.get("postbox", 0), 0)
        self.assertIn(C.KIOSK_W, {vegetation.getpixel((x, y))
                                  for x in range(ground.width)
                                  for y in range(ground.height)})

    def test_without_the_rules_none_of_the_new_props_are_painted(self):
        vegetation, ground = self.long_road()
        with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False), \
                mock.patch.object(furniture, "_rule_ready", return_value=False):
            counts = renderer._paint_street_furniture(vegetation, ground)
        for what in ("bench", "kiosk", "postbox"):
            self.assertEqual(counts.get(what, 0), 0)

    def test_a_bench_never_stands_half_on_the_kerb(self):
        vegetation, ground = self.long_road()
        with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False), \
                mock.patch.object(furniture, "_rule_ready", return_value=True):
            renderer._paint_street_furniture(
                vegetation, ground, None,
                self.buildings_near(ground.size, (10, 0, 60, 24)))
        bench = {*C.BENCH_Y, *C.BENCH_X}
        for x in range(ground.width):
            for y in range(ground.height - 1):
                if vegetation.getpixel((x, y)) in bench:
                    with self.subTest(at=(x, y)):
                        self.assertNotEqual(ground.getpixel((x, y)), C.MEDIUM_ASPHALT)
                        self.assertNotEqual(ground.getpixel((x, y + 1)), C.MEDIUM_ASPHALT)

    def test_manhole_covers_lie_on_the_pavement(self):
        vegetation, ground = self.long_road()
        with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False), \
                mock.patch.object(furniture, "_rule_ready", return_value=True), \
                mock.patch.object(furniture, "MANHOLE_SHARE", 0.2):
            renderer._paint_street_furniture(vegetation, ground)
        covers = [(x, y) for x in range(ground.width) for y in range(ground.height)
                  if vegetation.getpixel((x, y)) == C.MANHOLE]
        self.assertTrue(covers, "no manhole cover was laid")
        for x, y in covers:
            with self.subTest(at=(x, y)):
                self.assertEqual(ground.getpixel((x, y)), C.PALE_CONCRETE)

    def test_props_only_stand_where_a_building_is(self):
        vegetation, ground = self.long_road()
        mask = self.buildings_near(ground.size, (10, 8, 60, 16))
        with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False):
            counts = renderer._paint_street_furniture(vegetation, ground, None, mask)
        props = [C.HYDRANT, C.BIN, C.MAILBOX]
        xs = [x for x in range(ground.width) for y in range(ground.height)
              if vegetation.getpixel((x, y)) in props]
        self.assertTrue(counts.get("hydrant", 0) or counts.get("bin", 0) or
                        counts.get("mailbox", 0), "nothing was placed at all")
        self.assertTrue(xs)
        self.assertLessEqual(max(xs) - min(xs), 60 + 2 * furniture.NEAR_BUILDING_TILES,
                             f"props out on open road at {sorted(set(xs))}")

    def test_no_hydrants_when_asked_to_leave_them_out(self):
        for hydrants in (True, False):
            vegetation, ground = self.long_road()
            mask = self.buildings_near(ground.size, (10, 0, 60, 24))
            with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False):
                counts = renderer._paint_street_furniture(vegetation, ground, None, mask,
                                                          hydrants=hydrants)
            found = sum(vegetation.getpixel((x, y)) == C.HYDRANT
                        for x in range(ground.width) for y in range(ground.height))
            self.assertEqual(bool(found), hydrants)
            self.assertEqual(bool(counts.get("hydrant", 0)), hydrants)
            self.assertTrue(counts.get("bin", 0) or counts.get("mailbox", 0))

    def test_no_kerb_mailboxes_in_gb_jp_it(self):
        # The roadside mailbox is American; GB, JP and IT streets get none,
        # but keep their bins. US, RU and region-less maps keep them.
        for country in ("GB", "gb", "jp", "IT", "US", "RU", None):
            with self.subTest(country=country):
                expected = country is None or country.lower() not in ("gb", "jp", "it")
                self.assertEqual(furniture.kerb_mailboxes(country), expected)
                vegetation, ground = self.long_road()
                mask = self.buildings_near(ground.size, (10, 0, 60, 24))
                with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False):
                    counts = renderer._paint_street_furniture(
                        vegetation, ground, None, mask,
                        mailboxes=furniture.kerb_mailboxes(country))
                found = sum(vegetation.getpixel((x, y)) == C.MAILBOX
                            for x in range(ground.width) for y in range(ground.height))
                self.assertEqual(bool(found), expected)
                self.assertEqual(bool(counts.get("mailbox", 0)), expected)
                self.assertTrue(counts.get("bin", 0))

    def test_render_passes_the_region_to_the_mailboxes(self):
        import tempfile

        from generator import osm
        road = osm.OSMFeature(1, "way", {"highway": "residential"},
                              [(0.0010, 0.0001), (0.0010, 0.0030)])
        for country, expected in (("GB", False), ("JP", False), ("IT", False),
                                  ("US", True), (None, True)):
            with self.subTest(country=country), tempfile.TemporaryDirectory() as out, \
                    mock.patch.object(renderer, "_paint_street_furniture") as paint:
                renderer.render([road], 0.0, 0.0, 0.0030, 0.0040, 1.0, out, "m",
                                country=country)
                self.assertIs(paint.call_args.kwargs["mailboxes"], expected)

    def test_props_stand_beside_the_sidewalk_and_not_on_it(self):
        vegetation, ground = self.long_road()
        mask = self.buildings_near(ground.size, (10, 0, 60, 24))
        with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False):
            renderer._paint_street_furniture(vegetation, ground, None, mask)
        props = [C.HYDRANT, C.BIN, C.MAILBOX]
        for x in range(ground.width):
            for y in range(ground.height):
                if vegetation.getpixel((x, y)) not in props:
                    continue
                with self.subTest(at=(x, y)):
                    self.assertNotEqual(ground.getpixel((x, y)), C.PALE_CONCRETE,
                                        "a prop is standing on the sidewalk")
                    neighbours = [ground.getpixel((x + dx, y + dy))
                                  for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                                  if 0 <= x + dx < ground.width and 0 <= y + dy < ground.height]
                    self.assertIn(C.PALE_CONCRETE, neighbours,
                                  "a prop is not beside a sidewalk")

    def test_no_broken_edge_lines_on_diagonal_staircase(self):
        """A diagonal road with 3-tile staircase steps must not get broken
        white edge-line dashes on the steps."""
        w, h = 80, 40
        ground = Image.new("RGB", (w, h), C.DARK_GRASS)
        pixels = ground.load()
        for x in range(w):
            y0 = 10 + x // 3
            for y in range(y0, min(h, y0 + 8)):
                pixels[x, y] = C.MEDIUM_ASPHALT
        vegetation = Image.new("RGB", ground.size, C.VEG_NOTHING)
        with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False):
            counts = renderer._paint_street_furniture(vegetation, ground)
        self.assertEqual(counts.get("edge lines", 0), 0)
        edge_colors = {C.EDGE_LINE_N, C.EDGE_LINE_S, C.EDGE_LINE_W, C.EDGE_LINE_E}
        placed = [(x, y) for x in range(w) for y in range(h)
                  if vegetation.getpixel((x, y)) in edge_colors]
        self.assertEqual(placed, [])

    def test_lamps_signs_and_poles_never_stand_on_wide_sidewalk(self):
        ground = Image.new("RGB", (180, 24), C.DARK_GRASS)
        pixels = ground.load()
        for y in range(24):
            for x in range(4, 12):
                pixels[x, y] = C.MEDIUM_ASPHALT
            # 2-tile sidewalk at x=12, 13; grass begins at x=14.
            pixels[12, y] = C.PALE_CONCRETE
            pixels[13, y] = C.PALE_CONCRETE
        vegetation = Image.new("RGB", ground.size, C.VEG_NOTHING)
        for y in range(24):
            vegetation.putpixel((11, y), C.EDGE_LINE_E)
        with mock.patch.object(furniture, "_mod_tiles_ready", return_value=True), \
                mock.patch.object(furniture, "_rule_ready", return_value=True):
            counts = renderer._paint_street_furniture(vegetation, ground)
        self.assertGreater(counts.get("lamp", 0), 0)
        for x in (12, 13):
            for y in range(24):
                self.assertIn(
                    vegetation.getpixel((x, y)),
                    (C.VEG_NOTHING, C.LITTER, C.MANHOLE),
                    f"fixture placed on sidewalk at {(x, y)}",
                )

    def test_manholes_skip_distant_concrete_aprons(self):
        ground = Image.new("RGB", (80, 80), C.MEDIUM_GRASS)
        pixels = ground.load()
        for y in range(80):
            for x in range(4, 12):
                pixels[x, y] = C.MEDIUM_ASPHALT
            for x in range(12, 14):
                pixels[x, y] = C.PALE_CONCRETE
        for y in range(10, 70):
            for x in range(30, 75):
                pixels[x, y] = C.PALE_CONCRETE
        vegetation = Image.new("RGB", ground.size, C.VEG_NOTHING)
        with mock.patch.object(furniture, "_mod_tiles_ready", return_value=False):
            renderer._paint_street_furniture(vegetation, ground)
        distant_manholes = [
            (x, y) for x in range(20, 80) for y in range(80)
            if vegetation.getpixel((x, y)) == C.MANHOLE
        ]
        self.assertEqual(distant_manholes, [])


if __name__ == "__main__":
    unittest.main()
