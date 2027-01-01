"""Thinning a building's rooms so the map fits the game's save buffer.

The game writes every room and building in the world through one 10 MB
buffer (tools/make_map_mod.py). A map past it keeps nothing: the write throws
and no save stores which buildings are explored, alarmed or lit. Rather than
tell the player to generate a smaller map, the rooms are merged down to what
fits - walls, doors, furniture and the buildings themselves stay as they are.
"""
import csv
import glob
import os
import tempfile
import unittest
from unittest import mock

from knoxbuild import layout, placement, presets
from knoxbuild.build import _rooms_that_fit
from knoxbuild.layout import build_building
from knoxbuild.settings import Settings
from tests.basement_town import build_town
from tools import make_map_mod


def tiled(plan):
    """The squares this storey gave to a room, as {(x, y)}."""
    return {(x, y) for y, row in enumerate(plan.grid)
            for x, v in enumerate(row) if v}


class ThinningOneStorey(unittest.TestCase):
    def house(self):
        return build_building(22, 18, levels=2, seed=5, kind="house").storeys[0]

    def test_it_merges_down_to_the_limit(self):
        plan = self.house()
        was = len(plan.rooms)
        self.assertGreater(was, 8)
        merged = layout.thin_plan(plan, was // 2)
        self.assertGreater(merged, 0)
        self.assertEqual(len(plan.rooms), was - merged)
        self.assertLessEqual(len(plan.rooms), was // 2)

    def test_not_one_square_of_the_plan_is_lost(self):
        plan = self.house()
        before = tiled(plan)
        layout.thin_plan(plan, 6)
        self.assertEqual(tiled(plan), before)

    def test_every_room_left_owns_squares_and_is_numbered_in_order(self):
        plan = self.house()
        layout.thin_plan(plan, 6)
        owned = {v for row in plan.grid for v in row if v}
        self.assertEqual(owned, set(range(1, len(plan.rooms) + 1)))

    def test_the_walls_doors_and_windows_stay_where_they_were(self):
        from knoxbuild import buildtiles, tbx
        from tools import validate_tbx

        building = build_building(28, 18, levels=2, seed=5, kind="house")
        plan = building.storeys[0]
        doors, windows = list(plan.doors), list(plan.windows)
        furniture = list(plan.furniture)
        # Every interior room-boundary edge present before thinning must still
        # produce a wall tile after thinning.
        def room_at(grid, x, y):
            return grid[y][x] if 0 <= x < len(grid[0]) and 0 <= y < len(grid) else 0

        before_edges = set()
        skip = set(plan.open_edge) | set(plan.railing) | set(getattr(plan, "garage_door_tiles", ()))
        for y in range(plan.height):
            for x in range(plan.width):
                r = room_at(plan.grid, x, y)
                if not r:
                    continue
                if x > 0 and room_at(plan.grid, x - 1, y) not in (0, r) and (x, y, "W") not in skip:
                    before_edges.add((x, y, "W"))
                if y > 0 and room_at(plan.grid, x, y - 1) not in (0, r) and (x, y, "N") not in skip:
                    before_edges.add((x, y, "N"))

        merged = layout.thin_building(building, 8)
        self.assertGreater(merged, 0)
        self.assertEqual(plan.doors, doors)
        self.assertEqual(plan.windows, windows)
        self.assertEqual(plan.furniture, furniture)
        self.assertTrue(plan.kept_walls)

        xml = tbx.render_tbx(building, "thinned_mansion")
        with tempfile.NamedTemporaryFile("w", suffix=".tbx", delete=False, encoding="utf-8") as tf:
            tf.write(xml)
            tf_path = tf.name
        try:
            self.assertEqual(validate_tbx.check(tf_path), [])
        finally:
            os.unlink(tf_path)

        tb = buildtiles.parse_tbx(xml)
        layers = buildtiles.level_layers(tb, 0)
        for x, y, d in before_edges:
            ch_want = ("walls", "walls_west" if d == "W" else "walls_north")
            self.assertTrue(
                any(ch in ch_want and tn for ch, tn in layers.get((x, y), [])),
                f"thinned building lost {d} wall at ({x}, {y}): {layers.get((x, y), [])}",
            )
        for x, y, d in doors:
            if (x, y, d) in getattr(plan, "garage_door_tiles", ()):
                continue
            ch_want = ("walls", "walls_west" if d == "W" else "walls_north")
            self.assertTrue(
                any(ch in ch_want and tn for ch, tn in layers.get((x, y), [])),
                f"thinned building has floating door ({x}, {y}, {d}): {layers.get((x, y), [])}",
            )

    def test_a_plan_drawn_by_hand_is_left_alone(self):
        plan = self.house()
        plan.drawn = True
        was = len(plan.rooms)
        self.assertEqual(layout.thin_plan(plan, 3), 0)
        self.assertEqual(len(plan.rooms), was)

    def test_the_stair_core_is_never_merged_away(self):
        plan = self.house()
        layout.thin_plan(plan, layout.THIN_MIN_ROOMS)
        self.assertTrue(any(room.is_core for room in plan.rooms))

    def test_two_flats_are_never_joined(self):
        flats = build_building(30, 26, levels=2, seed=3, kind="apartment").storeys[0]
        unit_by_tile = {(x, y): flats.rooms[v - 1].unit
                        for y, row in enumerate(flats.grid)
                        for x, v in enumerate(row) if v}
        layout.thin_plan(flats, 6)
        dwellings = {}
        for y, row in enumerate(flats.grid):
            for x, v in enumerate(row):
                if v:
                    dwellings.setdefault(v, set()).add(unit_by_tile[(x, y)])
        for units in dwellings.values():
            self.assertEqual(len(units), 1, "one room spans two dwellings")


class ThinningAWholeBuilding(unittest.TestCase):
    def test_no_storey_is_emptied_to_pay_for_the_one_below(self):
        building = build_building(26, 22, levels=3, seed=11, kind="house")
        was = len(building.rooms)
        merged = layout.thin_building(building, was // 3)
        self.assertGreater(merged, 0)
        self.assertLess(len(building.rooms), was)
        for storey in building.storeys:
            self.assertGreaterEqual(len(storey.rooms), layout.THIN_MIN_ROOMS)

    def test_a_building_already_thin_enough_is_untouched(self):
        building = build_building(10, 9, levels=1, seed=2, kind="house")
        was = len(building.rooms)
        self.assertEqual(layout.thin_building(building, was + 5), 0)
        self.assertEqual(len(building.rooms), was)


class WhatTheBufferHolds(unittest.TestCase):
    def test_empty_game_grid_is_reserved_before_rooms(self):
        from tools.make_map_mod import META_BUDGET, META_CELL, META_ROOM
        with mock.patch("knoxbuild.placement.standalone", return_value=True):
            rooms = _rooms_that_fit(0, {"cells_x": 1, "cells_y": 1}, ".")
        self.assertLessEqual(rooms, (META_BUDGET - 501 * 501 * META_CELL) // META_ROOM)

    def test_knox_county_is_given_up_when_the_map_stands_alone(self):
        from tools.make_map_mod import (KNOX_COUNTY_META, META_BUDGET, META_BUILDING,
                                        META_CELL, META_ROOM)
        info = {"cells_x": 10, "cells_y": 10}
        left = (META_BUDGET - META_BUILDING * 1000 - META_CELL * 100
                - make_map_mod.META_EMPTY_GRID_RESERVE)
        with mock.patch("knoxbuild.placement.standalone", return_value=True):
            alone = _rooms_that_fit(1000, info, ".")
        with mock.patch("knoxbuild.placement.standalone", return_value=False):
            shared = _rooms_that_fit(1000, info, ".")
        self.assertEqual(alone, left // META_ROOM)
        self.assertEqual(shared, (left - KNOX_COUNTY_META) // META_ROOM)

    def test_it_is_what_is_left_of_the_buffer_after_cells_and_buildings(self):
        from tools.make_map_mod import (META_BUDGET, META_BUILDING, META_CELL,
                                        META_ROOM)
        with mock.patch("knoxbuild.placement.standalone", return_value=True):
            rooms = _rooms_that_fit(500, {"cells_x": 20, "cells_y": 8}, ".")
        expect = (META_BUDGET - META_BUILDING * 500 - META_CELL * 160
                  - make_map_mod.META_EMPTY_GRID_RESERVE) // META_ROOM
        self.assertEqual(rooms, expect)


class AWholeTownFitsTheBuffer(unittest.TestCase):
    """The pass that runs once every building is laid out: a town that would
    not fit is thinned, and what reaches the game fits (knoxbuild/build.py)."""

    def town(self, folder: str, budget: int | None = None) -> dict:
        settings = Settings(seed=7)
        name = os.path.basename(folder)
        if budget is None:
            build_town(folder, settings, compile_lots=False)
        else:
            with mock.patch.object(make_map_mod, "META_BUDGET", budget):
                build_town(folder, settings, compile_lots=False)
        files = sorted(glob.glob(os.path.join(folder, "buildings", "*.tbx")))
        rooms = {}
        for path in files:
            with open(path, encoding="utf-8", errors="replace") as f:
                rooms[os.path.basename(path)] = presets.measure(f.read())["rooms"]
        with open(os.path.join(folder, f"{name}_placements.csv"), encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        cells = placement.project_size(folder, name)
        return {"rooms": rooms, "files": set(rooms), "rows": len(rows),
                "cells": cells[0] * cells[1],
                "total": sum(rooms.values()),
                "cellars": sum(1 for n in rooms if n.endswith("_bsmt.tbx"))}

    def test_a_town_past_the_buffer_comes_out_thin_and_whole(self):
        with tempfile.TemporaryDirectory() as work:
            plain = self.town(os.path.join(work, "plain", "town"))
            self.assertGreater(plain["total"], 200)

            # A buffer that leaves room for three quarters of the town's rooms, basements
            # included - the same sum the game's map_meta.bin holds.
            allowed = plain["total"] * 3 // 4
            budget = (10 * allowed
                      + 23 * (plain["rows"] + plain["cellars"])
                      + 8 * plain["cells"] + make_map_mod.KNOX_COUNTY_META
                      + make_map_mod.META_EMPTY_GRID_RESERVE)
            thin = self.town(os.path.join(work, "thin", "town"), budget)

            self.assertLess(thin["total"], plain["total"], "nothing was thinned")
            self.assertLessEqual(thin["total"], allowed,
                                 "more rooms than the buffer holds")
            self.assertEqual(thin["files"], plain["files"], "a building was lost")
            self.assertEqual(thin["rows"], plain["rows"], "a placement was lost")
            self.assertEqual(thin["cellars"], plain["cellars"], "a basement was lost")



class ThinningReadsTheMergedSize(unittest.TestCase):
    def test_a_merged_room_counts_its_new_size(self):
        from knoxbuild import layout
        from knoxbuild.layout.dwellings import thin_plan
        # Bedroom + bathroom join first (8 tiles). Then storage (4) must join the
        # living room (6), not the 8-tile pair that still looked 4 tiles big.
        grid = [[1, 1, 2, 2, 3, 3], [1, 1, 2, 2, 3, 3],
                [0, 0, 0, 0, 4, 4], [0, 0, 0, 0, 4, 4], [0, 0, 0, 0, 4, 4]]
        rooms = [layout.Room(0, 0, 1, 1, kind="bedroom"), layout.Room(2, 0, 3, 1, kind="bathroom"),
                 layout.Room(4, 0, 5, 1, kind="storage"), layout.Room(4, 2, 5, 4, kind="livingroom")]
        plan = layout.Plan(6, 5, rooms=rooms, grid=grid)
        thin_plan(plan, 2)
        self.assertEqual(plan.grid[0][4], plan.grid[2][4])
        self.assertNotEqual(plan.grid[0][0], plan.grid[0][4])


if __name__ == "__main__":
    unittest.main()
