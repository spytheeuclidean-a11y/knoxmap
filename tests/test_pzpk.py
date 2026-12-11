"""tools/pzpk.py reads a pack whose tile count starts with a digit byte."""
import io
import os
import struct
import tempfile
import unittest

from PIL import Image

from tools.pzpk import read_pack


class TileCount(unittest.TestCase):
    def test_a_count_of_51_is_not_read_as_part_of_the_name(self):
        # 51 is 0x33, the byte "3": the reader used to take it as the atlas number.
        png = io.BytesIO()
        Image.new("RGBA", (4, 4)).save(png, "PNG")
        tiles = b"".join(struct.pack("<I", 2) + b"t%d" % (i % 10) + struct.pack("<8I", 0, 0, 1, 1, 0, 0, 1, 1)
                         for i in range(51))
        data = (b"PZPK" + struct.pack("<II", 1, 1) + struct.pack("<I", 2) + b"A0"
                + struct.pack("<II", 51, 1) + tiles + png.getvalue())
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.pack")
            with open(path, "wb") as f:
                f.write(data)
            got, images = read_pack(path)
        self.assertEqual(len(got), 51)
        self.assertEqual(len(images), 1)


if __name__ == "__main__":
    unittest.main()
