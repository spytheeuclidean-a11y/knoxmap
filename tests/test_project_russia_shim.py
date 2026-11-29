"""The link-only copy that makes Build 42 list Project Russia Tiles.

Nothing here touches the real Zomboid or Steam folders: both are patched to
temp dirs, and the link function is patched except in the one smoke test.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import knoxmap_setup
import knoxpaths
from tools import make_map_mod

MOD_ID = knoxpaths.PROJECT_RUSSIA_MOD_ID


class _Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.lib = root / "lib"
        self.zomboid = root / "Zomboid"
        self.local = self.zomboid / "mods" / MOD_ID
        self.mod = (self.lib / "steamapps" / "workshop" / "content" / "108600"
                    / knoxpaths.PROJECT_RUSSIA_WORKSHOP_ID / "mods" / MOD_ID)
        self.media = self.mod / "media"
        (self.media / "texturepacks").mkdir(parents=True)
        (self.media / "texturepacks" / "PRtiles.pack").write_bytes(b"x")
        for name in ("mod.info", "icon.png", "poster.png"):
            (self.mod / name).write_bytes(name.encode())
        for p in (mock.patch.object(knoxpaths, "_steam_libraries", return_value=[self.lib]),
                  mock.patch.object(knoxpaths, "zomboid_user_dir", return_value=self.zomboid)):
            p.start()
            self.addCleanup(p.stop)

    def run_ensure(self, link_effect=None):
        said: list[str] = []
        with mock.patch.object(knoxmap_setup, "_make_dir_link", side_effect=link_effect) as link, \
                mock.patch.object(knoxmap_setup, "say", side_effect=said.append):
            knoxmap_setup.ensure_project_russia_shim()
        return link, said


class ShimNeededTests(_Base):
    def test_mod_dir_is_the_parent_of_media(self):
        self.assertEqual(knoxpaths.project_russia_mod_dir(), self.mod)

    def test_needed_when_bare_and_no_local_folder(self):
        self.assertTrue(knoxpaths.project_russia_shim_needed())

    def test_not_needed_with_a_42_folder(self):
        (self.mod / "42").mkdir()
        self.assertFalse(knoxpaths.project_russia_shim_needed())

    def test_not_needed_with_a_common_folder(self):
        (self.mod / "common").mkdir()
        self.assertFalse(knoxpaths.project_russia_shim_needed())

    def test_not_needed_when_the_local_folder_exists(self):
        self.local.mkdir(parents=True)
        self.assertFalse(knoxpaths.project_russia_shim_needed())

    def test_not_needed_when_the_mod_is_not_installed(self):
        with mock.patch.object(knoxpaths, "_steam_libraries", return_value=[self.lib / "none"]):
            self.assertIsNone(knoxpaths.project_russia_mod_dir())
            self.assertFalse(knoxpaths.project_russia_shim_needed())


class EnsureShimTests(_Base):
    def test_builds_the_shim(self):
        link, said = self.run_ensure()
        for name in ("mod.info", "icon.png", "poster.png"):
            self.assertEqual((self.local / name).read_bytes(), name.encode())
            self.assertEqual((self.local / "42" / name).read_bytes(), name.encode())
        self.assertTrue((self.local / "common").is_dir())
        self.assertEqual({c.args for c in link.call_args_list},
                         {(self.local / "common" / "media", self.media),
                          (self.local / "media", self.media)})
        self.assertEqual(len(said), 1)
        self.assertIn(str(self.local), said[0])

    def test_never_copies_media(self):
        (self.media / "big.bin").write_bytes(b"x" * 10)
        self.run_ensure()
        names = {p.name for p in self.local.rglob("*")}
        self.assertNotIn("big.bin", names)
        self.assertNotIn("PRtiles.pack", names)

    def test_leaves_an_existing_local_folder_alone(self):
        self.local.mkdir(parents=True)
        (self.local / "mod.info").write_text("mine")
        (self.local / "extra.txt").write_text("keep")
        before = {p: p.stat().st_mtime_ns for p in self.local.rglob("*")}
        link, said = self.run_ensure()
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.local.rglob("*")})
        self.assertEqual((self.local / "mod.info").read_text(), "mine")
        link.assert_not_called()
        self.assertEqual(len(said), 1)
        self.assertIn("left alone", said[0])

    def test_silent_when_the_workshop_layout_is_fine(self):
        (self.mod / "42").mkdir()
        self.local.mkdir(parents=True)
        link, said = self.run_ensure()
        link.assert_not_called()
        self.assertEqual(said, [])

    def test_a_link_failure_is_reported_not_raised(self):
        link, said = self.run_ensure(link_effect=OSError("no rights"))
        self.assertEqual(len(said), 1)
        self.assertIn("could not link", said[0])
        self.assertIn("no rights", said[0])
        self.assertIn("README", said[0])
        # nothing half-built is left to block a later run
        self.assertFalse(self.local.exists())
        self.assertTrue(knoxpaths.project_russia_shim_needed())

    def test_second_run_is_a_no_op(self):
        self.run_ensure()
        link, said = self.run_ensure()
        link.assert_not_called()
        self.assertEqual(len(said), 1)          # the "left alone" line, nothing built

    def test_does_nothing_when_the_mod_is_not_installed(self):
        with mock.patch.object(knoxpaths, "_steam_libraries", return_value=[self.lib / "none"]):
            link, said = self.run_ensure()
        link.assert_not_called()
        self.assertEqual(said, [])
        self.assertFalse(self.local.exists())


class RealLinkTests(unittest.TestCase):
    def test_link_reads_through_and_removal_keeps_the_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target dir"
            target.mkdir()
            (target / "f.txt").write_text("hello")
            link = Path(tmp) / "a link"
            try:
                knoxmap_setup._make_dir_link(link, target)
            except PermissionError as e:
                self.skipTest(f"cannot create links here: {e}")
            try:
                self.assertEqual((link / "f.txt").read_text(), "hello")
            finally:
                if os.path.islink(link):
                    os.unlink(link)
                else:
                    os.rmdir(link)          # a junction: removes the link only
            self.assertFalse(link.exists())
            self.assertEqual((target / "f.txt").read_text(), "hello")


class ReadmeLinesTests(unittest.TestCase):
    MARK = "run KnoxMap Setup again"

    def server_setup(self, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            make_map_mod.write_server_setup(tmp, "mymap", "My Map", "My Map", **kw)
            return (Path(tmp) / "SERVER SETUP.txt").read_text(encoding="utf-8")

    def how_to_play(self, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            make_map_mod.write_how_to_play(tmp, "My Map", 4, False, **kw)
            return (Path(tmp) / "HOW TO PLAY.txt").read_text(encoding="utf-8")

    def test_server_setup_lines_only_with_russia(self):
        on = self.server_setup(needs_russia=True)
        self.assertIn(self.MARK, on)
        self.assertIn("42/", on)
        self.assertIn("own mods folder", on)
        self.assertNotIn(self.MARK, self.server_setup())
        self.assertNotIn(self.MARK, self.server_setup(needs_melos=True, needs_erika=True))

    def test_how_to_play_lines_only_with_russia(self):
        self.assertIn(self.MARK, self.how_to_play(needs_russia=True))
        self.assertNotIn(self.MARK, self.how_to_play())
