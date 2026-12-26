"""Levels below ground through the .pzw, the cell sources and knoxlots."""
import glob
import os
import re
import shutil
import struct
import tempfile
import unittest

import numpy as np

from knoxbuild.kcell import SIDE, cell_source
from knoxbuild.layout import build_plan
from knoxbuild.settings import Settings
from knoxbuild.tbx import render_tbx
from knoxbuild.world import Placement, render_pzw
from tools.building_stats import read_header
from tools.compile_cells import lot_hashes, lot_names
from tools.compile_map import compile_map, compile_rust, knoxlots_exe
from tools.map_source import project_origin, read_lots

from tests.basement_town import build_town

SOURCE_CELL = 300   # the .pzw's cells; the game's are 256 (SIDE)


def _add_lot(project: str, name: str, tx: int, ty: int, w: int, h: int, level: int) -> None:
    """Put a lot into the project's .pzw by hand, in the source cell of its corner."""
    stem = os.path.basename(os.path.normpath(project))
    pzw = os.path.join(project, f"{stem}.pzw")
    with open(pzw, encoding="utf-8") as f:
        text = f.read()
    cx, cy = tx // SOURCE_CELL, ty // SOURCE_CELL
    line = (f'  <lot x="{tx % SOURCE_CELL}" y="{ty % SOURCE_CELL}" level="{level}"'
            f' width="{w}" height="{h}" map="buildings/{name}"/>\n')
    m = re.search(rf'<cell x="{cx}" y="{cy}"[^>]*>\n', text)
    with open(pzw, "w", encoding="utf-8") as f:
        f.write(text[:m.end()] + line + text[m.end():])


def _levels(project: str) -> dict[str, tuple[int, int]]:
    return {os.path.basename(p): read_header(p)[1:3]
            for p in glob.glob(os.path.join(project, "lots", "*.lotheader"))}


class SignedLevels(unittest.TestCase):
    def test_a_lot_at_level_minus_2_is_read_back(self):
        with tempfile.TemporaryDirectory() as work:
            project = os.path.join(work, "t")
            os.makedirs(project)
            text = render_pzw(1, 1, "t.bmp", [Placement("buildings/a.tbx", 5, 6, 3, 3,
                                                        base_level=-2)], "t", project)
            self.assertIn('level="-2"', text)
            with open(os.path.join(project, "t.pzw"), "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(read_lots(project), [("a", 5, 6, -2, 3, 3)])

    def test_cell_source_below_ground_is_version_2_and_signed(self):
        layer = np.zeros((SIDE, SIDE), np.int64)
        layer[1, 1] = 1
        data = cell_source(0, 0, ["floors_a_01_0"], [[layer], [layer]], min_z=-1,
                           rooms=[("storage", -1, [(1, 1, 2, 2)], [])])
        version, _cx, _cy, min_z, levels = struct.unpack_from("<3IiI", data, 4)
        self.assertEqual((version, min_z, levels), (2, -1, 2))
        self.assertIn(b"storage" + struct.pack("<iI", -1, 1), data)

    def test_cell_source_above_ground_is_unchanged(self):
        layer = np.zeros((SIDE, SIDE), np.int64)
        self.assertEqual(cell_source(0, 0, [], [[layer]], min_z=0)[4:8], struct.pack("<I", 1))


@unittest.skipIf(knoxlots_exe() is None, "knoxlots is not built")
class BasementLotsCompile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = tempfile.mkdtemp(prefix="bsmt-compile-")
        cls.base = build_town(os.path.join(cls.work, "town"), Settings(seed=1, basement_share=0.0),
                              compile_lots=False)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.work, ignore_errors=True)

    def _copy(self, name):
        project = os.path.join(self.work, name)
        shutil.copytree(self.base, project)
        os.rename(os.path.join(project, "town.pzw"), os.path.join(project, f"{name}.pzw"))
        for f in glob.glob(os.path.join(project, "town*")):
            os.rename(f, os.path.join(project, name + os.path.basename(f)[4:]))
        return project

    def test_moving_a_building_rebuilds_both_cells_and_matches_a_full_compile(self):
        from pathlib import Path

        project = self._copy("move")
        ox, oy = project_origin(project)
        boundary = (ox // SIDE + 1) * SIDE - ox
        west = (ox // SIDE, 0)
        east = (west[0] + 1, 0)
        tx, ty = boundary - 20, 20
        name = "moving.tbx"
        plan = build_plan(10, 10, kind="military", ground=False, seed=2)
        (Path(project) / "buildings" / name).write_text(render_tbx(plan, "moving"),
                                                       encoding="utf-8")
        _add_lot(project, name, tx, ty, 10, 10, 0)
        self.assertEqual((oy + ty) // SIDE, west[1])
        pzw = Path(project) / "move.pzw"
        lots = Path(project) / "lots"
        compile_rust(project, workers=1)
        before = lot_hashes(lots)

        layout = pzw.read_text(encoding="utf-8")
        pattern = rf'(<lot x="){tx}(" y="{ty}"[^>]* map="buildings/{re.escape(name)}"/>)'
        moved, count = re.subn(pattern, lambda m: f"{m[1]}{boundary + 4}{m[2]}", layout)
        self.assertEqual(count, 1)
        pzw.write_text(moved, encoding="utf-8")

        phases = []
        compile_rust(project, workers=1, on_phase=lambda text, _: phases.append(text))
        self.assertIn("Writing lot files: 0 of 2 cells", phases)
        partial = lot_hashes(lots)
        changed = {name for name, digest in partial.items() if before.get(name) != digest}
        self.assertEqual(partial.keys(), before.keys())
        self.assertTrue(changed & lot_names({west}))
        self.assertTrue(changed & lot_names({east}))
        self.assertLessEqual(changed, lot_names({west, east}))

        compile_map(project, workers=1, backend="rust", fresh=True)
        self.assertEqual(lot_hashes(lots), partial)

    def test_changed_building_across_cell_edge_matches_full_compile(self):
        from pathlib import Path

        project = self._copy("edited")
        ox, _ = project_origin(project)
        tx = (ox // SIDE + 1) * SIDE - ox - 8
        building = Path(project) / "buildings" / "edited.tbx"
        _add_lot(project, "edited.tbx", tx, 20, 20, 12, 0)
        building.write_text(render_tbx(build_plan(20, 12, kind="military", ground=False, seed=2),
                                       "edited"), encoding="utf-8")
        compile_rust(project, workers=1)
        before = lot_hashes(Path(project) / "lots")

        # Different dimensions and kind change both room tables and tile stacks.
        building.write_text(render_tbx(build_plan(26, 14, kind="house", ground=False, seed=4),
                                       "edited"), encoding="utf-8")
        phases = []
        compile_rust(project, workers=1, on_phase=lambda text, _: phases.append(text))
        partial = lot_hashes(Path(project) / "lots")
        self.assertNotEqual(before, partial)
        self.assertIn("Writing lot files: 0 of 2 cells", phases)
        compile_map(project, workers=1, backend="rust", fresh=True)
        self.assertEqual(partial, lot_hashes(Path(project) / "lots"))

    def test_corrupt_output_forces_full_recompile(self):
        from pathlib import Path

        project = self._copy("corrupt")
        lots = Path(project) / "lots"
        compile_rust(project, workers=1)
        expected = lot_hashes(lots)
        (lots / next(iter(expected))).write_bytes(b"corrupted")
        phases = []
        compile_rust(project, workers=1, on_phase=lambda text, _: phases.append(text))
        self.assertIn(f"Writing lot files: 0 of {len(expected) // 3} cells", phases)
        self.assertEqual(lot_hashes(lots), expected)

    def test_a_basement_lot_compiles_to_level_minus_1(self):
        project = self._copy("one")
        # The first lot can be a fence, with no rooms to put below ground.
        name, tx, ty, _lv, w, h = next(
            lot for lot in read_lots(project) if re.fullmatch(r"town_\d+", lot[0]))
        shutil.copy(os.path.join(project, "buildings", f"{name}.tbx"),
                    os.path.join(project, "buildings", f"{name}_bsmt.tbx"))
        _add_lot(project, f"{name}_bsmt.tbx", tx, ty, w, h, -1)
        compile_rust(project)
        ox, oy = project_origin(project)
        cell = f"{(ox + tx) // SIDE}_{(oy + ty) // SIDE}.lotheader"
        levels = _levels(project)
        self.assertEqual(levels[cell][0], -1)
        others = [lv for c, lv in levels.items() if c != cell]
        self.assertTrue(others and all(lo == 0 for lo, _hi in others))
        # Two buildings in the house's own cell: the house, and the basement
        # under it on its own, as the game's maps have them.
        rooms, buildings = read_header(os.path.join(project, "lots", cell))[3:5]
        below = [b for b in buildings if all(rooms[i][1] == -1 for i in b)]
        self.assertEqual(len(below), 1)
        self.assertFalse(any({-1, 0} <= {rooms[i][1] for i in b} for b in buildings))

    def test_an_installation_across_a_cell_edge_gives_both_cells_min_z(self):
        project = self._copy("wide")
        ox, oy = project_origin(project)
        _name, _tx, ty, *_ = read_lots(project)[0]
        tx = (ox // SIDE + 1) * SIDE - ox - 20          # 20 tiles west of a cell edge
        plan = build_plan(40, 10, kind="military", ground=False, seed=2)
        with open(os.path.join(project, "buildings", "wide_bsmt.tbx"), "w",
                  encoding="utf-8") as f:
            f.write(render_tbx(plan, "wide"))
        _add_lot(project, "wide_bsmt.tbx", tx, ty, 40, 10, -2)
        compile_rust(project)
        cy = (oy + ty) // SIDE
        west, east = f"{(ox + tx) // SIDE}_{cy}.lotheader", f"{(ox + tx + 39) // SIDE}_{cy}.lotheader"
        self.assertNotEqual(west, east)
        levels = _levels(project)
        self.assertEqual((levels[west][0], levels[east][0]), (-2, -2))


    def test_a_cell_s_levels_cover_every_room_it_lists(self):
        """A basement's rooms are listed in its building's north-west cell,
        which need not hold any of its squares."""
        project = self._copy("east")
        name, tx, ty, _lv, w, h = read_lots(project)[0]
        ox, oy = project_origin(project)
        bx = ((ox + tx) // SIDE + 1) * SIDE - ox          # the next cell east
        shutil.copy(os.path.join(project, "buildings", f"{name}.tbx"),
                    os.path.join(project, "buildings", f"{name}_bsmt.tbx"))
        _add_lot(project, f"{name}_bsmt.tbx", bx, ty, w, h, -1)
        compile_rust(project)
        for path in glob.glob(os.path.join(project, "lots", "*.lotheader")):
            _names, lo, hi, rooms, _b = read_header(path)
            zs = [r[1] for r in rooms]
            if zs:
                self.assertTrue(lo <= min(zs) and max(zs) <= hi,
                                f"{os.path.basename(path)}: levels {lo}..{hi}, rooms {sorted(set(zs))}")


if __name__ == "__main__":
    unittest.main()
