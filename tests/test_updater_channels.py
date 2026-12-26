import unittest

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

    def test_prerelease_channel_accepts_only_prereleases(self):
        self.assertFalse(updater._is_knoxmap(_rel("v1.8.7.9"), want_prerelease=True))
        self.assertFalse(updater._is_knoxmap(_rel("v1.8.7.9.1", prerelease=False), want_prerelease=True))
        self.assertTrue(updater._is_knoxmap(_rel("v1.8.7.9.1", prerelease=True), want_prerelease=True))
        self.assertTrue(updater._is_knoxmap(_rel("v1.8.8.0", prerelease=True), want_prerelease=True))
        self.assertFalse(updater._is_knoxmap(_rel("v1.8.7.9.1", prerelease=True, draft=True), want_prerelease=True))


if __name__ == "__main__":
    unittest.main()
