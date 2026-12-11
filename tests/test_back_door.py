"""knoxbuild/layout/openings.py: the back door keeps away from the front door."""
import unittest

from knoxbuild import layout
from knoxbuild.layout.openings import _back_door


class BackDoor(unittest.TestCase):
    def test_distance_is_from_the_front_door_not_the_last_door(self):
        # A kitchen and a bedroom, no wall at the back long enough for a door,
        # the front door at the kitchen's south-west and an interior door last.
        grid = [[1] * 10 + [2] * 4 for _ in range(2)]
        plan = layout.Plan(14, 2, rooms=[layout.Room(0, 0, 9, 1, kind="kitchen"),
                                         layout.Room(10, 0, 13, 1, kind="bedroom")], grid=grid)
        plan.doors = [(1, 2, "N"), (10, 0, "W")]
        _back_door(plan, "W")
        x, y, _d = plan.doors[-1]
        self.assertGreater(abs(x - 1) + abs(y - 2), 6, plan.doors)


if __name__ == "__main__":
    unittest.main()
