import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import audit_layouts as A  # noqa: E402


def audit_spec(n):
    """The n-th building of `audit_layouts.py`'s fixed run, rebuilt on its own."""
    rng = random.Random(4242)
    for i in range(n + 1):
        kind = A.KINDS[i % len(A.KINDS)]
        w, h = rng.randint(9, 40), rng.randint(9, 40)
        roll = rng.random()
        mask = None
        if roll < 0.3:
            mask = A.irregular_mask(w, h, rng)
        elif roll < 0.65:
            fp = A.rotated_mask(rng)
            if fp is not None:
                w, h, mask = fp.width, fp.height, fp.mask_list()
        levels = rng.choice((1, 2, 3, 4, 5, 6, 8, 12))
    return i, kind, w, h, mask, levels


class HallSwitch(unittest.TestCase):
    def test_a_hall_that_is_all_stair_end_still_has_a_light_switch(self):
        # Audit building 133: an upper hall 3 tiles wide with the flight at one end.
        _label, found, _stats, _win = A._audit_one(audit_spec(133))
        self.assertNotIn("room with no light switch", found)


if __name__ == "__main__":
    unittest.main()
