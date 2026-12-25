import unittest

from knoxbuild import layout, tbx


class RoofLayouts(unittest.TestCase):
    def test_roof_rectangles_cover_an_irregular_footprint_once(self):
        grid = [[1] * 8 + [0] * 4 for _ in range(4)]
        grid.extend([[1] * 12 for _ in range(8)])
        rects = layout.roof_rects(grid)

        for peaked, roof30 in ((False, False), (True, False), (True, True)):
            with self.subTest(peaked=peaked, roof30=roof30):
                covered = [[0] * 12 for _ in range(12)]
                for _kind, _depth, _caps, (x0, y0, width, height) in tbx._roof_pieces(
                        rects, peaked, roof30):
                    for y in range(y0, y0 + height):
                        for x in range(x0, x0 + width):
                            covered[y][x] += 1
                self.assertEqual(covered, grid)

    def test_flat_roof_equipment_varies_by_building_without_overlapping(self):
        grid = [[1] * 10 for _ in range(10)]
        first = tbx._rooftop(grid, 10, 10, "house-a")
        second = tbx._rooftop(grid, 10, 10, "house-b")

        self.assertNotEqual(first, second)
        for placement in (first, second):
            for index, (_role, x, y, _orientation) in enumerate(placement):
                for _other, other_x, other_y, _other_orientation in placement[index + 1:]:
                    self.assertTrue(abs(x - other_x) > 1 or abs(y - other_y) > 1)

    def test_every_roof_piece_is_one_the_world_painter_can_draw(self):
        from knoxbuild.buildroofs import roof_squares

        for w in range(3, 18):
            for h in range(3, 18):
                grid = [[1] * w for _ in range(h)]
                for kind, depth, _caps, (x, y, pw, ph) in tbx._roof_pieces(
                        layout.roof_rects(grid), True, True):
                    if kind == "FlatTop":
                        continue
                    with self.subTest(kind=kind, w=w, h=h):
                        got = roof_squares(
                            lambda n: {}, {},
                            dict(RoofType=kind, Depth=depth, x=x, y=y,
                                 width=pw, height=ph))
                        self.assertTrue(got)
                        if kind.startswith("Peak30"):
                            for ry in range(y, y + ph):
                                for rx in range(x, x + pw):
                                    self.assertIn((rx, ry), got)

    def test_flat_roof_plant_stands_on_the_roof(self):
        # The game hangs an attachedCeiling tile from the ceiling of its level:
        # on the roof floor that is a storey above the roof, which is how the
        # vents and the hatch came to float over the buildings. Only the
        # air-conditioning unit stands on the floor, so it is all a roof gets.
        from knoxbuild import catalog as C

        grid = [[1] * 12 for _ in range(12)]
        roles = {role for role, *_rest in tbx._rooftop(grid, 12, 12, "house-a")}
        self.assertEqual(roles, {"roof_ac"})
        tiles = {tile for orients in C.FURNITURE["roof_ac"].values()
                 for tile in orients.values()}
        self.assertEqual(tiles, {"rooftop_furniture_000", "rooftop_furniture_001"})

    def test_a_pitched_roof_gets_a_chimney(self):
        from knoxbuild import catalog as C

        grid = [[1] * 12 for _ in range(12)]
        placed = tbx._chimneys(grid, 12, 12, "house-a")
        self.assertTrue(1 <= len(placed) <= 2, placed)
        self.assertEqual({role for role, *_rest in placed}, {"roof_chimney"})
        self.assertEqual(C.FURNITURE_LAYERS["roof_chimney"], "Roof")
        for _role, x, y, _orientation in placed:
            self.assertTrue(grid[y][x])
        for index, (_role, x, y, _orientation) in enumerate(placed):
            for _other, other_x, other_y, _other_orientation in placed[index + 1:]:
                self.assertTrue(abs(x - other_x) > 1 or abs(y - other_y) > 1)

    def test_a_shed_is_too_small_for_a_chimney(self):
        grid = [[1] * 4 for _ in range(4)]
        self.assertEqual(tbx._chimneys(grid, 4, 4, "shed"), [])

    def test_a_wide_block_among_many_wings_is_not_given_the_steep_roof(self):
        # An 11-wide block with two narrow wings: three pieces, so the block takes the
        # 45-degree roof (three levels at most), not a 30-degree one six levels high.
        grid = [[1] * 11 for _ in range(12)]
        for y in range(2, 5):
            grid[y] += [1] * 3
        for y in range(8, 11):
            grid[y] += [1] * 3
        grid = [row + [0] * (14 - len(row)) for row in grid]
        kinds = [k for k, _d, _c, box in tbx._roof_pieces(layout.roof_rects(grid), True, True)
                 if box[2] * box[3] >= 100]
        self.assertTrue(kinds and all(not k.startswith("Peak30") for k in kinds), kinds)
        # Alone, the same block keeps it.
        alone = tbx._roof_pieces(layout.roof_rects([[1] * 11 for _ in range(12)]), True, True)
        self.assertTrue(any(k.startswith("Peak30") for k, *_ in alone), alone)

    def test_tiny_pieces_of_a_many_wing_footprint_stay_flat(self):
        # A staircase of 2x2 steps: many small rectangles, none worth a gable of its own.
        grid = [[0] * 12 for _ in range(12)]
        for i in range(6):
            for y in range(2 * i, 2 * i + 2):
                for x in range(2 * i, 12):
                    grid[y][x] = 1
        pieces = tbx._roof_pieces(layout.roof_rects(grid), True, True)
        small = [k for k, _d, _c, (_x, _y, w, h) in pieces if w * h < tbx.MANY_WING_MIN_PITCHED_AREA]
        self.assertTrue(len(pieces) >= tbx.MANY_WING_RECTS and small)
        self.assertEqual(set(small), {"FlatTop"})
        # One small house on its own keeps its gable.
        alone = tbx._roof_pieces(layout.roof_rects([[1] * 3 for _ in range(2)]), True, True)
        self.assertNotEqual(alone[0][0], "FlatTop")

    def test_a_45_degree_chamfer_leaves_no_small_gable_beside_the_big_roofs(self):
        # A 40x30 house with its north-east corner cut on the diagonal: the cut breaks
        # into several rectangles, and the 5x5 one used to take a 30-degree gable
        # of its own between two 45-degree roofs of different orientation.
        grid = [[1 if (y >= 10 or x < 30 + y) else 0 for x in range(40)] for y in range(30)]
        pieces = tbx._roof_pieces(layout.roof_rects(grid), True, True)
        self.assertGreaterEqual(len(pieces), tbx.MANY_WING_RECTS)
        small = [(k, box) for k, _d, _c, box in pieces if box[2] * box[3] < 30]
        self.assertTrue(small, pieces)
        self.assertEqual({k for k, _box in small}, {"FlatTop"}, small)

    # A U of two long legs and a back whose outer side is a stepped curve
    # (Sovicille_0323, half size across the curve).
    U = (["." * 6 + "#" * 24] * 3 + ["." * 3 + "#" * 27] * 9
         + ["." * (3 - i // 3) + "#" * 10 + "." * (17 + i // 3) for i in range(12)]
         + ["#" * 28 + ".."] * 9 + ["." * 3 + "#" * 25 + ".."] * 3)

    @staticmethod
    def plan(rows, **options):
        grid = [[int(c == "#") for c in row] for row in rows]
        plan = tbx.roof_plan(grid, True, **options)
        seen = [[0] * len(row) for row in grid]
        for _kind, _depth, _caps, (x0, y0, w, h) in plan:
            for y in range(y0, y0 + h):
                for x in range(x0, x0 + w):
                    seen[y][x] += 1
        assert seen == grid, "a roof covers every square of the building once, and no other"
        return plan, [p for p in plan if p[0] != "FlatTop"]

    def test_a_u_has_one_ridge_along_each_wing(self):
        _plan, ridges = self.plan(self.U)
        self.assertEqual([kind for kind, *_ in ridges], ["PeakWE", "PeakWE", "PeakNS"])
        self.assertEqual({depth for _kind, depth, *_ in ridges}, {"Three"})

    def test_no_two_ridges_of_a_plan_lie_side_by_side(self):
        saw = ["#" * (24 - 2 * (i // 5)) for i in range(25)]
        saw = [row.ljust(24, ".") for row in saw]
        for rows in (self.U, saw):
            _plan, ridges = self.plan(rows)
            boxes = [box for *_, box in ridges]
            self.assertFalse([(a, b) for i, a in enumerate(boxes) for b in boxes[:i]
                              if tbx._side_by_side(a, b)])

    def test_a_gable_end_above_a_low_step_is_closed(self):
        # The leg starts three squares in, so half the back's south end stands
        # over flat steps that are inside the building all the same.
        rows = self.U[:24] + ["." * 3 + "#" * 25 + ".."] * 3 + ["." * 6 + "#" * 22 + ".."] * 9
        _plan, ridges = self.plan(rows)
        (back,) = [r for r in ridges if r[0] == "PeakNS"]
        x, y, w, h = back[3]
        self.assertEqual(rows[y + h][x:x + w], "#" * w)
        self.assertTrue(back[2]["cappedS"])

    def test_a_deep_irregular_hall_is_flat(self):
        rows = ["#" * 30 + "." * 6] * 6 + ["#" * 36] * 20 + ["." * 4 + "#" * 32] * 5
        self.assertEqual(self.plan(rows)[1], [])

    def test_a_house_of_two_offset_gables_keeps_them(self):
        rows = ["#" * 9 + "." * 5] * 4 + ["#" * 14] * 6
        before = tbx._roof_pieces(layout.roof_rects([[int(c == "#") for c in r] for r in rows]), True)
        plan, ridges = self.plan(rows)
        self.assertTrue(ridges)
        self.assertLessEqual(len(ridges), len(before))

    def test_rectangles_and_flat_roofed_styles_are_left_as_they_were(self):
        for grid in ([[1] * 20 for _ in range(24)], [[1] * 9 for _ in range(7)]):
            self.assertEqual(tbx.roof_plan(grid, True), tbx._roof_pieces(layout.roof_rects(grid), True))
        u = [[int(c == "#") for c in row] for row in self.U]
        self.assertEqual({kind for kind, *_ in tbx.roof_plan(u, False)}, {"FlatTop"})

    def test_a_plan_covers_any_footprint_once(self):
        import random

        rng = random.Random(5)
        for _ in range(150):
            w, h = rng.randint(6, 40), rng.randint(6, 40)
            grid = [["."] * w for _ in range(h)]
            for _part in range(rng.randint(2, 6)):
                x0, y0 = rng.randrange(w - 3), rng.randrange(h - 3)
                for y in range(y0, min(h, y0 + rng.randint(3, 20))):
                    for x in range(x0, min(w, x0 + rng.randint(3, 20))):
                        grid[y][x] = "#"
            self.plan(["".join(row) for row in grid])

    def test_rectangular_pitched_houses_cover_full_width_without_flattop_strip(self):
        for w, h in ((6, 10), (8, 12), (10, 14), (12, 16), (13, 16)):
            with self.subTest(w=w, h=h):
                grid = [[1] * w for _ in range(h)]
                pieces = tbx._roof_pieces(layout.roof_rects(grid), True, True)
                self.assertEqual(len(pieces), 1, pieces)
                kind, _depth, _caps, box = pieces[0]
                self.assertNotEqual(kind, "FlatTop")
                self.assertEqual(box, (0, 0, w, h))

    def test_partially_exposed_wing_edge_stays_capped(self):
        # An L-shape where the main wing's South edge is only partially shared
        # keeps cappedS=True so the exposed gable end does not stay open.
        grid = [[1] * 12 for _ in range(8)]
        for y in range(8, 13):
            grid.append([1] * 5 + [0] * 7)
        rects = layout.roof_rects(grid)
        self.assertEqual(len(rects), 2)
        self.assertTrue(rects[0][4]["cappedS"])

    def test_perpendicular_peak30_wings_emit_inner_valley_tile(self):
        from types import SimpleNamespace

        from knoxbuild.buildroofs import upper_layers

        we = dict(type="roof", RoofType="Peak30WE", Depth="Zero",
                  x=0, y=0, width=10, height=5, SlopeTiles=1, CapTiles=0)
        ns = dict(type="roof", RoofType="Peak30NS", Depth="Zero",
                  x=5, y=5, width=5, height=6, SlopeTiles=1, CapTiles=0)
        slopes = {
            "Slope30N1": "sN1", "Slope30N2": "sN2", "Slope30S1": "sS1", "Slope30S2": "sS2",
            "Slope30W1": "sW1", "Slope30W2": "sW2", "Slope30E1": "sE1", "Slope30E2": "sE2",
            "Peak30NS3": "pNS3", "Peak30WE3": "pWE3",
            "InnerSlope30SE1": "inSE1",
        }
        empty_rooms = [[0] * 10 for _ in range(11)]
        floors = [SimpleNamespace(rooms=[[1] * 10 for _ in range(11)], objects=[]),
                  SimpleNamespace(rooms=empty_rooms, objects=[we, ns])]
        _out, pitched = upper_layers(lambda n: slopes if n == 1 else {}, {}, 10, 11, [{"Ceiling": 0}], floors, 1)
        self.assertEqual(pitched[(4, 4)], ["inSE1"])

    def test_flattop_always_uses_depth_three(self):
        # WorldEd/knoxlots drops any building with a FlatTop Depth="Zero" roof.
        for w, h, gable_only in ((12, 10, True), (10, 12, True), (12, 12, False)):
            grid = [[1] * w for _ in range(h)]
            for kind, depth, _caps, _box in tbx._roof_pieces(
                    layout.roof_rects(grid), True, True, gable_only=gable_only):
                if kind == "FlatTop":
                    self.assertEqual(depth, "Three")

    def test_rectangular_peak30quad_ridge_matches_peak30_orientation(self):
        from knoxbuild.buildroofs import roof_squares

        slopes = {
            "Slope30N1": "N1", "Slope30N2": "N2", "Slope30S1": "S1", "Slope30S2": "S2",
            "Slope30W1": "W1", "Slope30W2": "W2", "Slope30E1": "E1", "Slope30E2": "E2",
            "OuterSlope30NW1": "NW1", "OuterSlope30NE1": "NE1",
            "OuterSlope30SW1": "SW1", "OuterSlope30SE1": "SE1",
            "OuterSlope30NW2": "NW2", "OuterSlope30NE2": "NE2",
            "OuterSlope30SW2": "SW2", "OuterSlope30SE2": "SE2",
            "Peak30NS3": "ridgeNS3", "Peak30WE3": "ridgeWE3",
        }
        we = roof_squares(lambda n: slopes if n == 1 else {}, {},
                          dict(RoofType="Peak30Quad", Depth="Zero", x=0, y=0,
                               width=9, height=5, SlopeTiles=1, CapTiles=0))
        self.assertEqual(we[(4, 2)], ["ridgeNS3"])
        ns = roof_squares(lambda n: slopes if n == 1 else {}, {},
                          dict(RoofType="Peak30Quad", Depth="Zero", x=0, y=0,
                               width=5, height=9, SlopeTiles=1, CapTiles=0))
        self.assertEqual(ns[(2, 4)], ["ridgeWE3"])


if __name__ == "__main__":
    unittest.main()


if __name__ == "__main__":
    unittest.main()