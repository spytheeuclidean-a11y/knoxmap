"""generator/roadgraph/network.py reads a road's width tag."""
import unittest

from generator.roadgraph.network import _width_tag


class WidthTag(unittest.TestCase):
    def test_a_number_is_read(self):
        self.assertEqual(_width_tag({"width": "7,5 m"}), 7.5)

    def test_nan_inf_and_nothing_are_no_width(self):
        for raw in ("nan", "inf", "-3", "0", "wide"):
            self.assertIsNone(_width_tag({"width": raw}), raw)


if __name__ == "__main__":
    unittest.main()
