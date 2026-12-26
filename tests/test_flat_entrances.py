"""The way into a block of flats: the shared corridor or a lobby, never a flat."""
import random
import unittest

from knoxbuild.audit import audit
from knoxbuild.layout import build_building
from knoxbuild.layout.access import door_sides
from knoxbuild.layout.openings import _room_at
from knoxbuild.settings import Settings
from tools.audit_layouts import irregular_mask, rotated_mask


def ways_in(building):
    """The ground-floor room behind each outside door."""
    ground = building.storeys[0]
    pairs = [[_room_at(ground, *tile) for tile in door_sides(door)] for door in ground.doors]
    return [ground.rooms[max(p) - 1] for p in pairs if (not p[0]) != (not p[1])]


def side_walls(width, height, sides, levels=9):
    """Party walls: the next building stands against these sides."""
    edges = {"N": [(x, 0, "N") for x in range(width)], "S": [(x, height, "N") for x in range(width)],
             "W": [(0, y, "W") for y in range(height)], "E": [(width, y, "W") for y in range(height)]}
    return {edge: levels for side in sides for edge in edges[side]}


class FlatEntrances(unittest.TestCase):
    def check(self, building, what):
        rooms = ways_in(building)
        self.assertTrue(rooms, f"no way in: {what}")
        for room in rooms:
            self.assertTrue(room.unit == 0 or room.kind == "lobby", (what, room.kind, room.unit))
        problems = {k: v for k, v in audit(building, "apartment").items() if not k.startswith("stat:")}
        self.assertEqual(problems, {}, what)

    def test_the_street_door_opens_into_the_corridor_or_a_lobby(self):
        for width, height in ((12, 10), (18, 12), (30, 16), (12, 30), (22, 22)):
            for street in "NESW":
                for levels in (1, 3):
                    for hotel in (False, True):
                        self.check(build_building(width, height, levels=levels, kind="apartment", seed=5,
                                                  street=street, hotel=hotel),
                                   (width, height, street, levels, hotel))

    def test_a_long_block_gets_its_lobby_on_the_street_and_keeps_its_flats(self):
        for street, wall in (("N", lambda e: e[2] == "N" and e[1] == 0),
                             ("S", lambda e: e[2] == "N" and e[1] == 16)):
            building = build_building(30, 16, levels=3, kind="apartment", seed=5, street=street)
            self.assertTrue(any(wall(door) for door in building.storeys[0].doors), street)
            self.assertGreaterEqual(len({r.unit for r in building.storeys[0].rooms if r.unit}), 4)

    def test_a_block_with_neighbours_on_both_ends_of_its_corridor(self):
        for street in "NS":
            self.check(build_building(24, 14, levels=3, kind="apartment", seed=5, street=street,
                                      party=side_walls(24, 14, "WE")), street)

    def test_the_lobby_goes_to_the_mapped_entrance(self):
        building = build_building(30, 16, levels=3, kind="apartment", seed=5, street="S",
                                  entrances=[(8.5, 16.0, {"entrance": "main"})])
        self.check(building, "mapped")
        self.assertTrue(any(d == "N" and y == 16 and abs(x + 0.5 - 8.5) <= 1.5
                            for x, y, d in building.storeys[0].doors), building.storeys[0].doors)

    def test_real_footprints_too(self):
        for seed in range(40):
            rng = random.Random(seed)
            if seed % 2:
                mask = rotated_mask(rng)
                if mask is None:
                    continue
                mask = getattr(mask, "mask", mask)
                mask = [[bool(v) for v in row] for row in mask]
            else:
                mask = irregular_mask(rng.randint(14, 32), rng.randint(12, 24), rng)
            building = build_building(len(mask[0]), len(mask), levels=rng.choice((1, 3)), kind="apartment",
                                      seed=seed, street=rng.choice("NESW"), mask=mask,
                                      settings=Settings())
            with self.subTest(seed=seed):
                bad = audit(building, "apartment")["street door into a flat"]
                self.assertEqual(bad, 0)
                self.assertTrue(ways_in(building))


if __name__ == "__main__":
    unittest.main()
