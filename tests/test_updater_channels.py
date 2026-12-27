import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import knoxpaths
import updater


def _rel(tag: str, *, prerelease: bool = False, draft: bool = False) -> dict:
    return {
        "tag_name": tag,
        "prerelease": prerelease,
        "draft": draft,
        "assets": [{"name": f"KnoxMap-{tag}-windows.zip"}],
    }


class UpdaterChannels(unittest.TestCase):
    def test_unstable_version_detection(self):
        self.assertFalse(updater._is_unstable_version("1.8.7.9"))
        self.assertFalse(updater._is_unstable_version("v1.8.7.9"))
        self.assertTrue(updater._is_unstable_version("1.8.7.9.1"))
        self.assertTrue(updater._is_unstable_version("v1.8.7.9.1"))

    def test_stable_channel_rejects_prereleases(self):
        self.assertTrue(updater._is_knoxmap(_rel("v1.8.7.9"), want_prerelease=False))
        self.assertFalse(updater._is_knoxmap(_rel("v1.8.7.9.1", prerelease=True), want_prerelease=False))
        self.assertFalse(updater._is_knoxmap(_rel("v1.8.8.0", prerelease=True), want_prerelease=False))
        self.assertFalse(updater._is_knoxmap(_rel("v1.8.8.0", draft=True), want_prerelease=False))

    def test_prerelease_channel_has_stable_releases_too(self):
        self.assertTrue(updater._is_knoxmap(_rel("v1.8.7.9"), want_prerelease=True))
        self.assertTrue(updater._is_knoxmap(_rel("v1.8.7.9.1", prerelease=True), want_prerelease=True))
        self.assertTrue(updater._is_knoxmap(_rel("v1.8.8.0", prerelease=True), want_prerelease=True))
        self.assertFalse(updater._is_knoxmap(_rel("v1.8.7.9.1", prerelease=True, draft=True), want_prerelease=True))


class SwitchingChannels(unittest.TestCase):
    """Stable to unstable and back, as the version menu does it."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = Path(tmp.name) / "config.json"
        self.staged = Path(tmp.name) / "staged.json"
        self.github = [_rel("v1.8.7.8"), _rel("v1.8.7.9"), _rel("v1.8.7.9.2", prerelease=True),
                       _rel("v1.8.7.9.1", prerelease=True)]
        self.version = "1.8.7.9"
        answer = mock.Mock()
        answer.json.side_effect = lambda: self.github

        def stage(release, chosen):
            self.staged.write_text(json.dumps({"version": release["tag_name"][1:], "chosen": chosen}))
            updater._set(state="ready", latest=release["tag_name"][1:])

        for patch in (mock.patch.object(knoxpaths, "CONFIG_PATH", self.config),
                      mock.patch.object(updater, "STAGED", self.staged),
                      mock.patch.object(updater, "current_version", lambda: self.version),
                      mock.patch.object(updater, "managed", lambda: True),
                      mock.patch.object(updater, "_platform_tag", lambda: "windows"),
                      mock.patch.object(updater, "_stage", stage),
                      mock.patch.dict(updater._releases_cache, {"at": 0.0, "releases": None}),
                      mock.patch.dict(updater._state),
                      mock.patch("requests.get", return_value=answer)):
            patch.start()
            self.addCleanup(patch.stop)

    def switch(self, to):
        """What the button does; the version waiting for a restart, or None."""
        version = updater.switch_channel(to)
        if version:
            updater.choose(version, to)
        return json.loads(self.staged.read_text())["version"] if self.staged.exists() else None

    def test_to_unstable_and_back_again(self):
        self.assertEqual(updater.channel(), "stable")
        self.assertEqual(self.switch("prerelease"), "1.8.7.9.2")
        self.version = "1.8.7.9.2"
        self.staged.unlink()
        self.assertEqual(updater.channel(), "prerelease")
        self.assertEqual(self.switch("stable"), "1.8.7.9")
        self.version = "1.8.7.9"
        self.assertEqual(updater.channel(), "stable")
        self.assertTrue(updater.enabled(), "the newest of its kind, so updates stay on")

    def test_changing_your_mind_before_the_restart(self):
        self.switch("prerelease")
        self.assertIsNone(self.switch("stable"))
        self.assertEqual(updater.channel(), "stable")

    def test_an_unstable_copy_is_offered_a_newer_stable_and_stays_unstable(self):
        self.version = "1.8.7.9.2"
        self.github.append(_rel("v1.8.8"))
        self.assertEqual(updater._newest_release()["tag_name"], "v1.8.8")
        updater.check()
        self.version = "1.8.8"
        self.assertEqual(updater.channel(), "prerelease")
        self.github.append(_rel("v1.8.8.0.1", prerelease=True))
        self.assertEqual(updater._newest_release()["tag_name"], "v1.8.8.0.1")

    def test_unstable_never_steps_back(self):
        self.version = "1.8.8"
        self.github = [_rel("v1.8.7.9.2", prerelease=True), _rel("v1.8.8")]
        self.assertIsNone(self.switch("prerelease"))
        self.assertEqual(updater.channel(), "prerelease")

    def test_a_download_that_fails_changes_nothing(self):
        with mock.patch.object(updater, "_stage", side_effect=RuntimeError("offline")):
            self.assertIsNone(self.switch("prerelease"))
        self.assertEqual(updater.channel(), "stable")

    def test_the_menu_is_told_the_newest_stable(self):
        self.version = "1.8.7.9.2"
        self.github = [r for r in self.github if r["tag_name"] != "v1.8.7.8"] + [_rel("v1.8.7.6.1")]
        out = updater.releases()
        self.assertEqual((out["channel"], out["stable"]), ("prerelease", "1.8.7.9"))
        self.assertEqual([r["version"] for r in out["releases"]],
                         ["1.8.7.9.2", "1.8.7.9.1", "1.8.7.9", "1.8.7.6.1"])
        self.assertEqual([r["prerelease"] for r in out["releases"]], [True, True, False, False])


if __name__ == "__main__":
    unittest.main()
