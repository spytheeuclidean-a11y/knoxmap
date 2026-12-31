import random
import unittest
from collections import deque

from knoxbuild import buildtiles, layout, tbx
from knoxbuild.layout.furnishing import _blocks, _cells_for, _door_tiles, _furnish


class PublicStalls(unittest.TestCase):
    def test_manchester_walmart_bathroom_has_enclosed_toilets(self):
        # The reported bathroom is 6 x 5, with its entrance in the south wall.
        room = layout.Room(0, 0, 5, 4, kind="bathroom")
        hall = layout.Room(0, 5, 5, 5, kind="hall")
        plan = layout.Plan(6, 6, rooms=[room, hall],
                           grid=[[1] * 6 for _ in range(5)] + [[2] * 6],
                           kind="mall", doors=[(4, 5, "N")])
        _furnish(plan, random.Random(1))
        self.assertGreaterEqual(len(plan.stalls), 2)
        compiled = buildtiles.parse_tbx(tbx.render_tbx(plan, "mall restroom"))
        tiles = buildtiles.level_tiles(compiled, 0)
        for x, y, facing in plan.stalls:
            front = (x, y + 1) if facing == "N" else (x + 1, y)
            door_sprite = "fixtures_bathroom_01_49" if facing == "N" else "fixtures_bathroom_01_48"
            self.assertIn(door_sprite, tiles[front])

    def test_generated_mall_bathrooms_receive_stalls(self):
        for seed in range(3):
            plan = layout.build_building(79, 85, kind="mall", commercial=True,
                                         seed=seed).storeys[0]
            bathrooms = {i for i, room in enumerate(plan.rooms, 1) if room.kind == "bathroom"}
            self.assertTrue(bathrooms, seed)
            self.assertEqual(bathrooms, {plan.grid[y][x] for x, y, _ in plan.stalls}, seed)

    def test_school_bathrooms_have_reachable_stalls(self):
        for seed in range(12):
            plan = layout.build_building(40, 32, kind="school", commercial=True,
                                         seed=seed).storeys[0]
            self.assertTrue(plan.stalls, seed)
            for x, y, facing in plan.stalls:
                room = plan.grid[y][x]
                self.assertIn(("toilet", x, y, facing), plan.furniture)
                dx, dy = (0, 1) if facing == "N" else (1, 0)
                front = (x + dx, y + dy)
                blocked = {cell for role, fx, fy, orient in plan.furniture if _blocks(role)
                           for cell in _cells_for(role, fx, fy, orient)}
                self.assertNotIn(front, blocked)
                entrances = {cell for cell in _door_tiles(plan)
                             if 0 <= cell[0] < plan.width and 0 <= cell[1] < plan.height
                             and plan.grid[cell[1]][cell[0]] == room and cell not in blocked}
                reached = set(entrances)
                queue = deque(entrances)
                while queue:
                    px, py = queue.popleft()
                    for nx, ny in ((px-1, py), (px+1, py), (px, py-1), (px, py+1)):
                        if (0 <= nx < plan.width and 0 <= ny < plan.height
                                and plan.grid[ny][nx] == room and (nx, ny) not in blocked
                                and (nx, ny) not in reached):
                            reached.add((nx, ny))
                            queue.append((nx, ny))
                self.assertIn(front, reached, (seed, x, y, facing))

    def test_stall_walls_and_doors_compile_without_replacing_room_boundaries(self):
        for seed in range(6):
            building = layout.build_building(40, 32, kind="school", commercial=True,
                                             seed=seed)
            plan = building.storeys[0]
            parsed = buildtiles.parse_tbx(tbx.render_tbx(building, "school"))
            tiles = buildtiles.level_tiles(parsed, 0)
            for x, y, facing in plan.stalls:
                dx, dy = (0, 1) if facing == "N" else (1, 0)
                door = tiles[(x + dx, y + dy)]
                self.assertIn("fixtures_bathroom_01_49" if facing == "N"
                              else "fixtures_bathroom_01_48", door)
                self.assertIn("fixtures_bathroom_01_42" if facing == "N"
                              else "fixtures_bathroom_01_43", door)
            for obj in parsed.floors[0].objects:
                if obj.get("type") != "wall":
                    continue
                x, y = int(obj["x"]), int(obj["y"])
                ox, oy = (x - 1, y) if obj["dir"] == "N" else (x, y - 1)
                self.assertTrue(0 <= ox < plan.width and 0 <= oy < plan.height)
                # Inside one room, or between two the game gives one name: the
                # wall it would leave out there is written down (tbx.render_tbx).
                here, there = (plan.rooms[plan.grid[b][a] - 1].kind for a, b in ((x, y), (ox, oy)))
                self.assertEqual(layout.ROOM_NAME.get(here, here), layout.ROOM_NAME.get(there, there))

    def test_homes_keep_regular_bathrooms(self):
        room = layout.Room(0, 0, 7, 5, kind="bathroom")
        plan = layout.Plan(8, 6, rooms=[room], grid=[[1] * 8 for _ in range(6)],
                           kind="house", doors=[(4, 6, "N")])
        _furnish(plan, random.Random(1))
        self.assertFalse(plan.stalls)

    def test_large_public_bathroom_has_multiple_toilets_in_stalls(self):
        room = layout.Room(0, 0, 7, 5, kind="bathroom")
        plan = layout.Plan(8, 6, rooms=[room], grid=[[1] * 8 for _ in range(6)],
                           kind="school", doors=[(4, 6, "N")])
        _furnish(plan, random.Random(1))
        self.assertGreaterEqual(len(plan.stalls), 2)
        self.assertEqual({(x, y) for role, x, y, orient in plan.furniture if role == "toilet"},
                         {(x, y) for x, y, facing in plan.stalls})
        self.assertTrue(any(role == "sink_public" for role, *_ in plan.furniture))


if __name__ == "__main__":
    unittest.main()
