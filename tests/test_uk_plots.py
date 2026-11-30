"""The British layout's garden plots and their boundaries (knoxbuild/uk/plots.py)."""
import contextlib
import io
import unittest

import numpy as np

from generator import pz_colors as C
from knoxbuild import fences, yards
from knoxbuild.uk import lidar, placement, plots as P
from tests import uk_town as T


def make(real, heights=None, size=120):
    layout, geo, ground = T.town(real, heights=heights, size=size)
    with contextlib.redirect_stdout(io.StringIO()):
        geo, layout.placed = placement.place(layout, geo, T.carriage(ground))
    return P.Plots(layout, geo, ground, None, T.no_areas()), ground


ROAD = T.street(90, "Mill Lane", 0, 30, 119, 30)


def house(i, x0, y0, x1, y1, **tags):
    return T.way(i, {"building": "house", **tags}, T.ring(x0, y0, x1, y1))


class Cutting(unittest.TestCase):
    def test_every_house_has_a_plot_of_its_own(self):
        plots, _g = make([ROAD] + [house(i + 1, 10 + 20 * i, 44, 20 + 20 * i, 52) for i in range(5)])
        self.assertEqual(int(plots.homes.sum()), 5)
        for k in range(1, 6):
            on = plots.plot == k
            self.assertEqual(len(np.unique(plots.bid[on & (plots.bid > 0)])), 1)
            self.assertEqual(P.label(on)[1], 1)               # in one piece
        self.assertFalse((plots.plot[plots.street] > 0).any())

    def test_neighbours_part_midway(self):
        plots, _g = make([ROAD, house(1, 20, 44, 30, 52), house(2, 40, 44, 50, 52)])
        row = plots.plot[60, 20:50]
        self.assertEqual(int(np.nonzero(np.diff(row))[0][0]) + 21, 35)

    def test_a_terrace_parts_along_its_party_walls(self):
        plots, _g = make([ROAD] + [house(i + 1, 20 + 6 * i, 44, 26 + 6 * i, 54) for i in range(4)])
        row = plots.plot[60, 20:44]
        self.assertEqual([int(i) + 21 for i in np.nonzero(np.diff(row))[0]], [26, 32, 38])

    def test_no_garden_on_a_footpath_a_park_a_car_park_or_the_water(self):
        path = T.way(91, {"highway": "footway"}, [(34, 35.5), (110, 35.5)])
        park = T.way(92, {"leisure": "park"}, T.ring(60, 60, 110, 110))
        layout, geo, ground = T.town([ROAD, path, park, house(1, 20, 44, 30, 52), house(2, 42, 44, 52, 52)])
        ground[100:110, 5:20] = C.WATER
        ground[60:80, 5:25] = C.DARK_ASPHALT
        with contextlib.redirect_stdout(io.StringIO()):
            geo, layout.placed = placement.place(layout, geo, T.carriage(ground))
        plots = P.Plots(layout, geo, ground, None, T.no_areas())
        self.assertFalse((plots.plot[40:100, 35:36] > 0).any())
        for box in (np.s_[62:108, 62:108], np.s_[101:109, 6:19], np.s_[63:77, 8:22]):
            self.assertFalse((plots.plot[box] > 0).any())

    def test_a_shed_has_no_plot_of_its_own(self):
        plots, _g = make([ROAD, house(1, 20, 44, 30, 52), T.way(2, {"building": "shed"}, T.ring(22, 60, 27, 65))])
        self.assertEqual(int(plots.homes.sum()), 1)

    def test_out_of_town_a_plot_reaches_only_so_far(self):
        plots, _g = make([house(1, 100, 100, 110, 110)], size=240)
        ys, xs = np.nonzero(plots.plot == 1)
        self.assertEqual((xs.min(), xs.max(), ys.min(), ys.max()), (70, 139, 70, 139))


class Boundaries(unittest.TestCase):
    pair = [ROAD, house(1, 20, 50, 30, 58), house(2, 40, 50, 50, 58)]

    def test_between_two_plots_and_along_the_street_but_not_through_a_house(self):
        plots, _g = make(self.pair)
        edges = plots.edges()
        self.assertTrue(any(front for *_e, front in edges))
        self.assertTrue(any(o and not front for *_e, o, front in edges))
        for x, y, side, _k, _o, _front in edges:
            a = (y, x - 1) if side == "W" else (y - 1, x)
            self.assertFalse(plots.bid[a] or plots.bid[y, x])

    def test_low_in_front_and_tall_behind(self):
        plots, _g = make(self.pair)
        for _x, _y, _side, _k, front, style in plots.boundaries():
            self.assertIn(style, yards.GB_FRONT_STYLES if front else
                          yards.GB_YARD_FENCE_STYLES + yards.GB_FRONT_STYLES)
            if style != P.HEDGE:
                self.assertIn(style, fences.STYLES)

    def test_a_run_of_fronts_is_all_one_kind(self):
        plots, _g = make([ROAD] + [house(i + 1, 10 + 20 * i, 50, 20 + 20 * i, 58) for i in range(5)])
        self.assertEqual(len({style for *_e, front, style in plots.boundaries() if front}), 1)

    def test_a_hedge_the_lidar_sees_is_a_hedge(self):
        above = np.zeros((120, 120))
        above[40:118, 35] = 1.8                               # along the line between the two
        above[:, 80:] = 1.8                                   # ...and a wood, which is none
        plots, ground = make(self.pair, heights=lidar.Heights((0, 0, 120, 120), above))
        plots.layout.bng_point = lambda x, y: (x, 120 - y)    # (the grid's north is up)
        self.assertTrue(plots._hedge_at(35, 80, "W", 1))
        self.assertFalse(plots._hedge_at(25, 80, "W", 1))
        self.assertFalse(plots._hedge_at(90, 80, "W", 1))
        plots._hedge_at = lambda x, *_a: x % 2 == 0           # half of every side
        back = {style for *_e, front, style in plots.boundaries() if not front}
        self.assertEqual(back, {P.HEDGE})
        veg = np.zeros(ground.shape, np.uint8)
        _fences, hedged = P.lay(plots, ground, veg)
        self.assertGreater(hedged, 20)
        self.assertTrue((np.all(veg == C.BUSHES, axis=2)).any())

    def test_open_where_the_path_and_the_drive_cross(self):
        plots, ground = make(self.pair)
        k = int(plots.plot[34, 25])
        plots.boundaries = lambda: [(x, 34, "N", k, True, "short_wooden") for x in range(20, 30)]
        ground[34:50, 24:26] = C.PAVING_STONE
        runs, _hedged = P.lay(plots, ground, None)
        self.assertEqual(runs, [([(20, 34), (24, 34)], "short_wooden"), ([(26, 34), (30, 34)], "short_wooden")])

    def test_a_shop_keeps_its_forecourt_open(self):
        plots, _g = make([ROAD, T.way(1, {"building": "retail", "shop": "bakery"}, T.ring(20, 50, 30, 58)),
                          house(2, 60, 50, 70, 58)])
        shop = next(k for k in range(1, len(plots.owner)) if plots.shop[k])
        self.assertFalse(any(front and k == shop for _x, _y, _s, k, _o, front in plots.edges()))

    def test_the_same_every_time(self):
        first, second = (make(self.pair)[0].boundaries() for _ in range(2))
        self.assertEqual(first, second)

    def test_osm_fences_on_plot_land_give_way_and_others_stay(self):
        plots, _g = make(self.pair)
        garden, beyond = [(22, 70), (28, 70)], [(2, 10), (110, 10)]
        self.assertEqual(P.mapped_lines(plots, [(garden, {"barrier": "fence"}), (beyond, {"barrier": "fence"})]),
                         [(beyond, {"barrier": "fence"})])


class Build(unittest.TestCase):
    def test_the_stock_yards_are_unchanged_unless_asked(self):
        import inspect
        self.assertIs(inspect.signature(yards.paint_paths).parameters["gardens"].default, True)


if __name__ == "__main__":
    unittest.main()
