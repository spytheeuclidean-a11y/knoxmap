"""The British layout's placing of buildings (knoxbuild/uk/placement.py)."""
import contextlib
import io
import unittest

import numpy as np
from shapely import affinity
from shapely.geometry import Polygon, box

from knoxbuild import footprint
from knoxbuild.uk import lidar, placement as P
from tests import uk_town as T


def place(real, drawn=None, **kw):
    layout, geo, ground = T.town(real, drawn, **kw)
    with contextlib.redirect_stdout(io.StringIO()):
        out, layout.placed = P.place(layout, geo, T.carriage(ground))
    return layout, out["features"], ground


class Blocks(unittest.TestCase):
    def terrace(self, n=4, y=40, slope=0.0, x0=20):
        """n houses wall to wall along a street, each drawn `slope` tiles lower than the last."""
        return [T.way(i + 1, {"building": "house"},
                      T.ring(x0 + 8 * i, y + slope * i, x0 + 8 * (i + 1), y + 10 + slope * i)) for i in range(n)]

    def test_a_terrace_stays_wall_to_wall(self):
        road = T.street(90, "Mill Lane", 0, 30, 119, 30)
        _layout, feats, _g = place([road] + self.terrace())
        boxes = sorted(T.placed_ring(f) for f in feats)
        self.assertEqual(len(boxes), 4)
        for a, b in zip(boxes, boxes[1:]):
            self.assertEqual(a[2], b[0])                     # no gap, no overlap
        self.assertEqual(len({b[1] for b in boxes}), 1)      # one frontage
        self.assertTrue(all(b[2] - b[0] == 8 and b[3] - b[1] == 10 for b in boxes))

    def test_a_turned_terrace_comes_out_square_and_still_joined(self):
        row = [affinity.rotate(box(20 + 8 * i, 40, 28 + 8 * i, 50), 20, origin=(50, 45)) for i in range(4)]
        real = [T.way(i + 1, {"building": "house"}, [(y, x) for x, y in p.exterior.coords]) for i, p in enumerate(row)]
        layout, _feats, _g = place(real)
        owner = layout.placed.ground.owner
        self.assertEqual(int((owner > 0).sum()), 4 * 80)
        ys, xs = np.nonzero(owner)
        self.assertEqual((xs.max() - xs.min() + 1, ys.max() - ys.min() + 1), (32, 10))

    def test_a_row_is_carried_along_its_street_and_pinned_at_its_junctions(self):
        # the street drawn ten tiles lower, and stretched either side of a junction
        real = [T.way(90, {"highway": "residential", "name": "High Street"}, [(30, 5), (30, 60), (30, 115)]),
                T.way(91, {"highway": "residential", "name": "Side Road"}, [(30, 60), (5, 60)])]
        drawn = [T.way(90, {"highway": "residential", "name": "High Street"}, [(40, 5), (40, 62), (40, 115)]),
                 T.way(91, {"highway": "residential", "name": "Side Road"}, [(40, 62), (5, 62)])]
        rows = [T.way(10 * k + i, {"building": "house"}, T.ring(x + 8 * i, 40, x + 8 * (i + 1), 50))
                for k, x in enumerate((8, 34, 70), 1) for i in range(3)]
        _layout, feats, _g = place(real + rows, drawn + rows)
        tops = {T.placed_ring(f)[1] for f in feats}
        self.assertEqual(len(tops), 1)                       # every row on one building line
        self.assertGreaterEqual(tops.pop(), 48)              # ...moved down with its street
        at = {f["properties"]["osm_id"]: T.placed_ring(f) for f in feats}
        for k in (1, 2, 3):
            self.assertEqual(at[10 * k][2], at[10 * k + 1][0])

    def test_kept_off_a_road_drawn_wider_than_it_is(self):
        road = T.street(90, "Mill Lane", 0, 30, 119, 30)
        layout, feats, ground = place([road, T.way(1, {"building": "house"}, T.ring(50, 32, 60, 42))])
        self.assertFalse((T.carriage(ground) & (layout.placed.ground.owner > 0)).any())
        self.assertEqual(len(feats), 1)

    def test_a_service_lane_never_cuts_a_building(self):
        lane = T.way(90, {"highway": "service"}, [(45, 0), (45, 119)])
        layout, _feats, _g = place([lane, T.way(1, {"building": "house"}, T.ring(50, 40, 60, 50))])
        self.assertEqual(int((layout.placed.ground.owner > 0).sum()), 100)

    def test_neighbours_really_apart_stay_a_square_apart(self):
        _layout, feats, _g = place([T.way(1, {"building": "house"}, T.ring(20, 20, 30.4, 30)),
                                    T.way(2, {"building": "house"}, T.ring(31.4, 20, 42, 30))])
        a, b = sorted(T.placed_ring(f) for f in feats)
        self.assertGreaterEqual(b[0] - a[2], 1)

    def test_what_osm_has_no_outline_for_is_left_to_build(self):
        layout, geo, ground = T.town([T.way(1, {"building": "house"}, T.ring(20, 20, 30, 30))])
        drawn = {"type": "Feature", "properties": {"building": "house"},
                 "geometry": {"type": "Polygon", "coordinates": [[[x, y] for y, x in T.ring(60, 60, 70, 70)]]}}
        canopy = {"type": "Feature", "properties": {"building": "roof", "osm_id": 1}, "geometry": drawn["geometry"]}
        geo["features"] += [drawn, canopy]
        with contextlib.redirect_stdout(io.StringIO()):
            out, _placed = P.place(layout, geo, T.carriage(ground))
        self.assertEqual([f for f in out["features"] if "uk:placed" not in f["properties"]], [drawn, canopy])

    def test_build_takes_a_placed_outline_as_it_is(self):
        real = [T.way(1, {"building": "house"}, T.ring(20, 20, 32, 32)[:2] + [(26, 32), (26, 26), (32, 26), (32, 20),
                                                                              (20, 20)])]      # an L
        layout, feats, _g = place(real)
        occupied, lots = (np.zeros((120, 120), bool) for _ in range(2))
        px = feats[0]["geometry"]["coordinates"][0]
        fp, why = footprint.place(px, occupied, min_side=3, lots=lots, alignment="real", settle=False)
        self.assertEqual(why, "ok")
        self.assertEqual(int(fp.mask.sum()), 108)
        self.assertTrue(np.array_equal(occupied, layout.placed.ground.owner > 0))


class Lidar(unittest.TestCase):
    def test_a_block_is_registered_onto_what_stands_there(self):
        above = np.zeros((100, 100))
        above[50:60, 22:42] = 6.0                            # two metres east of the outline
        heights = lidar.Heights((0, 0, 100, 100), above)
        self.assertEqual(P.register(heights, box(20, 40, 40, 50)), (2.0, 0.0))
        self.assertEqual(P.register(None, box(20, 40, 40, 50)), (0.0, 0.0))

    def test_a_sliver_that_is_roof_joins_two_outlines(self):
        a, b = box(20, 40, 30, 50), box(31, 40, 41, 50)
        above = np.zeros((100, 100))
        above[50:60, 20:41] = 6.0
        pairs, slivers = P.neighbours([a, b], lidar.Heights((0, 0, 100, 100), above))
        self.assertEqual(pairs, [(0, 1)])
        self.assertAlmostEqual(slivers[0][2].area, 10, places=1)
        above[:, 30] = 0.0
        self.assertEqual(P.neighbours([a, b], lidar.Heights((0, 0, 100, 100), above)), ([], []))
        self.assertEqual(P.neighbours([a, b], None), ([], []))


class Lots(unittest.TestCase):
    def test_no_lot_takes_in_a_neighbours_squares(self):
        owner = np.zeros((30, 30), int)
        owner[2:8, 2:20] = 1
        owner[8:20, 2:8] = 1                                 # an L round the second
        owner[9:20, 9:20] = 2
        pieces, final = P.cut_into_lots(owner.copy())
        lots = np.zeros((30, 30), int)
        for _i, x, y, mask in pieces:
            lots[y:y + mask.shape[0], x:x + mask.shape[1]] += 1
        self.assertEqual(lots.max(), 1)
        self.assertTrue(np.array_equal(final > 0, owner > 0))

    def test_a_courtyard_is_left_open(self):
        owner = np.zeros((30, 30), int)
        owner[2:26, 2:26] = 1
        owner[10:18, 10:18] = 0
        pieces, final = P.cut_into_lots(owner.copy())
        self.assertFalse(final[10:18, 10:18].any())
        self.assertFalse(any((y <= 12 < y + m.shape[0]) and (x <= 12 < x + m.shape[1]) for _i, x, y, m in pieces))

    def test_rectangles_only(self):
        m = np.zeros((12, 12), bool)
        m[2:10, 2:10] = True
        m[5, 10:12] = True                                   # a spur one square wide
        kept = P.rect_cover(m)
        self.assertFalse(kept[5, 10:].any())
        self.assertEqual(int(kept.sum()), 64)


class Homes(unittest.TestCase):
    row = T.way(1, {"building": "terrace"}, T.ring(20, 40, 52, 50))

    def numbers(self, *xs, **tags):
        return [T.node(100 + i, {"addr:housenumber": str(i), **tags}, x, 45) for i, x in enumerate(xs)]

    def test_a_row_drawn_as_one_is_cut_at_its_addresses(self):
        _layout, feats, _g = place([self.row] + self.numbers(24, 32, 40, 48))
        self.assertEqual(sorted(T.placed_ring(f)[0] for f in feats), [20, 28, 36, 44])
        self.assertTrue(all(f["properties"]["uk:home"] for f in feats))

    def test_not_where_the_addresses_are_flats(self):
        _layout, feats, _g = place([self.row] + self.numbers(36, 36.2, 36.4, 36.6))
        self.assertEqual(len(feats), 1)

    def test_nor_where_there_is_a_shop_in_it(self):
        shop = T.node(200, {"shop": "bakery", "addr:housenumber": "9"}, 24, 45)
        _layout, feats, _g = place([self.row, shop] + self.numbers(32, 40, 48))
        self.assertEqual(len(feats), 1)

    def test_nor_into_homes_too_big_to_be_one(self):
        def cut(w, h, at):
            return [int(m.sum()) for _x, _y, m in P.homes_of(np.ones((h, w), bool), [(x, h / 2) for x in at])]
        most = P.HOME_MAX // 15
        self.assertEqual(cut(30, most, (7, 23)), [P.HOME_MAX] * 2)
        self.assertEqual(cut(30, most + 1, (7, 23)), [])
        # an end of a row with no addresses of its own does not undo the rest
        self.assertEqual(cut(40, 8, (4, 12, 20)), [64, 64, 192])

    def test_nor_without_addresses(self):
        _layout, feats, _g = place([self.row])
        self.assertEqual(len(feats), 1)


class Points(unittest.TestCase):
    def test_a_shop_goes_with_its_building(self):
        turned = affinity.rotate(box(40, 40, 60, 50), 30)
        house = T.way(1, {"building": "yes"}, [(y, x) for x, y in turned.exterior.coords])
        corner = affinity.rotate(Polygon([(40, 40), (41, 40), (41, 41)]), 30, origin=(50, 45)).centroid
        shop = T.node(5, {"shop": "bakery"}, corner.x, corner.y)
        layout, _feats, _g = place([house, shop])
        grid = {(int(corner.x) // 16, int(corner.y) // 16): [(corner.x, corner.y, shop.tags)]}
        moved = [p for group in P.move_points(layout, grid).values() for p in group]
        self.assertEqual(len(moved), 1)
        x, y, tags = moved[0]
        self.assertEqual(layout.placed.ground.owner[int(y), int(x)], 1)
        self.assertEqual(tags, shop.tags)

    def test_a_point_of_no_building_stays(self):
        layout, _feats, _g = place([T.way(1, {"building": "yes"}, T.ring(20, 20, 30, 30))])
        grid = {(5, 5): [(81.0, 82.0, {"shop": "kiosk"})]}
        self.assertEqual(P.move_points(layout, grid), grid)

    def test_there_and_back(self):
        layout, _feats, _g = place([T.way(1, {"building": "yes"}, T.ring(20, 20, 30, 30))])
        x, y = layout.placed.carried(0, 24.0, 23.0)
        back = layout.placed.real(0, x, y)
        self.assertAlmostEqual(back[0], 24.0)
        self.assertAlmostEqual(back[1], 23.0)


if __name__ == "__main__":
    unittest.main()
