"""Parity tests for Rust knoxlots check-lots and hash-files vs Python."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from knoxbuild import repair
from tools import compile_cells, compile_map, validate_tbx


VALID_TBX = """<?xml version="1.0" encoding="UTF-8"?>
<building version="4" width="4" height="4" ExteriorWall="1" ExteriorWallTrim="0" Door="0" DoorFrame="0" Window="0" Curtains="0" Shutters="0" Stairs="0" RoofCap="0" RoofSlope="0" RoofTop="0" GrimeWall="0">
 <tile_entry category="exterior_walls">
  <tile enum="West" tile="walls_exterior_house_01_000"/>
 </tile_entry>
 <room Name="room1" InternalName="livingroom" Color="200 100 50" InteriorWall="0" InteriorWallTrim="0" Floor="0" GrimeFloor="0" GrimeWall="0" Ceiling="0"/>
 <floor>
  <object type="wall" length="2" InteriorTile="0" ExteriorTrim="0" InteriorTrim="0" x="0" y="0" dir="W" Tile="1"/>
  <rooms>
   1,1,1,1,
   1,1,1,1,
   1,1,1,1,
   1,1,1,1
  </rooms>
 </floor>
 <floor>
  <rooms>
   0,0,0,0,
   0,0,0,0,
   0,0,0,0,
   0,0,0,0
  </rooms>
 </floor>
</building>
"""


class NativeRepairAndHashTests(unittest.TestCase):
    def setUp(self):
        self.exe = compile_map.knoxlots_exe()
        if self.exe is None:
            self.skipTest("knoxlots binary not built")
        self._dir = tempfile.TemporaryDirectory()
        self.base = Path(self._dir.name)
        (self.base / "buildings").mkdir()

    def tearDown(self):
        self._dir.cleanup()

    def test_check_lots_matches_python_validate_tbx(self):
        cases = {
            "buildings/valid.tbx": VALID_TBX,
            "buildings/bad_ver.tbx": VALID_TBX.replace('version="4"', 'version="9"'),
            "buildings/bad_size.tbx": VALID_TBX.replace('width="4"', 'width="0"'),
            "buildings/bad_rooms.tbx": VALID_TBX.replace("1,1,1,1,\n   1,1,1,1,\n   1,1,1,1,\n   1,1,1,1", "1,1,1"),
            "buildings/bad_wall.tbx": VALID_TBX.replace('length="2"', 'length="10"'),
            "buildings/hole.tbx": VALID_TBX.replace(
                '<object type="wall"',
                '<object type="hole" x="1" y="1" width="1" height="1"/><object type="wall"',
            ),
            "buildings/b_bsmt.tbx": VALID_TBX.replace(
                '<object type="wall"',
                '<object type="stairs" x="0" y="0" dir="N" Tile="0"/><object type="wall"',
            ),
            "buildings/malformed.tbx": "<building",
        }
        for rel, content in cases.items():
            (self.base / rel).write_text(content, encoding="utf-8")

        refs = list(cases.keys())
        paths = [str(self.base / r) for r in refs]
        for knoxlots_mode in (True, False):
            rust_res = repair._check_batch_native(self.exe, paths, knoxlots_mode)
            py_res = [validate_tbx.check(p, knoxlots_mode, flaws=False) for p in paths]
            for ref, r_errs, p_errs in zip(refs, rust_res, py_res):
                self.assertEqual(
                    bool(r_errs),
                    bool(p_errs),
                    f"validity mismatch for {ref} (knoxlots={knoxlots_mode}): rust={r_errs} py={p_errs}",
                )

    def test_hash_files_matches_python_digest(self):
        paths = []
        for i in range(40):
            p = self.base / "buildings" / f"f_{i}.tbx"
            p.write_text(f"<building i='{i}'/>" * (i + 1), encoding="utf-8")
            paths.append(p)
        missing = self.base / "buildings" / "missing.tbx"
        paths.append(missing)

        native = compile_cells._hash_files_native(self.exe, paths)
        self.assertIsNotNone(native)
        expected = [compile_cells.digest(p) for p in paths]
        self.assertEqual(native, expected)

    def test_repair_pzw_matches_python_byte_for_byte(self):
        (self.base / "buildings" / "ok.tbx").write_text(VALID_TBX, encoding="utf-8")
        (self.base / "buildings" / "bad.tbx").write_text(
            VALID_TBX.replace('width="4"', 'width="0"'), encoding="utf-8"
        )
        pzw_text = "\r\n".join([
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<world version="1.0" width="2" height="2">',
            ' <cell x="9" y="0" map="">',
            '  <lot x="5" y="5" level="0" width="3" height="3" map="buildings/ok.tbx"/>',
            ' </cell>',
            ' <cell x="0" y="0" map="">',
            '  <lot x="310" y="20" level="0" width="3" height="3" map="buildings/ok.tbx"/>',
            '  <lot x="20" y="20" level="0" width="3" height="3" map="buildings/missing.tbx"/>',
            '  <lot x="30" y="20" level="0" width="3" height="3" map="buildings/bad.tbx"/>',
            '  <object name="" group="TownZone" type="TownZone" x="10" y="950" level="0" width="5" height="5"/>',
            '  <object name="" group="TownZone" type="TownZone" x="10" y="10" level="0" width="0" height="5"/>',
            ' </cell>',
            '</world>',
            '',
        ])
        py_pzw = self.base / "py.pzw"
        rs_pzw = self.base / "rs.pzw"
        py_pzw.write_bytes(pzw_text.encode("utf-8"))
        rs_pzw.write_bytes(pzw_text.encode("utf-8"))

        old_env = os.environ.get("KNOXMAP_PZW_REPAIR")
        try:
            os.environ["KNOXMAP_PZW_REPAIR"] = "python"
            py_rep = repair.repair_project(py_pzw, knoxlots=True)
            os.environ.pop("KNOXMAP_PZW_REPAIR", None)
            rs_rep = repair.repair_project(rs_pzw, knoxlots=True)
        finally:
            if old_env is not None:
                os.environ["KNOXMAP_PZW_REPAIR"] = old_env

        self.assertEqual(rs_rep["changed"], py_rep["changed"])
        self.assertEqual(rs_rep["moved"], py_rep["moved"])
        self.assertEqual(len(rs_rep["dropped"]), len(py_rep["dropped"]))
        self.assertEqual(rs_pzw.read_bytes(), py_pzw.read_bytes())
        self.assertEqual(
            (self.base / "rs.pzw.bak").read_bytes(),
            (self.base / "py.pzw.bak").read_bytes(),
        )
        # Re-running on repaired project is a no-op
        self.assertFalse(repair.repair_project(rs_pzw, knoxlots=True)["changed"])


if __name__ == "__main__":
    unittest.main()
