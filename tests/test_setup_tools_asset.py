"""latest_tools() picks the Windows PZ Mapping Tools archive, not macOS/Linux."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import knoxmap_setup  # noqa: E402


def _asset(name, digest="sha256:abc"):
    return {
        "name": name,
        "browser_download_url": f"https://example.invalid/{name}",
        "digest": digest,
    }


class PickToolsAsset(unittest.TestCase):
    def test_skips_macos_and_linux_in_43_00b261205_layout(self):
        assets = [
            _asset("PZTools-macOS-20261217.zip", "sha256:mac"),
            _asset("PZ_Mapping_Tools_build20261205.zip", "sha256:win"),
            _asset("PZ_Mapping_Tools_build20261205_linux_2604+.zip", "sha256:lin1"),
            _asset("PZ_Mapping_Tools_build20261214_linux_2204.zip", "sha256:lin2"),
        ]
        picked = knoxmap_setup._pick_tools_asset(assets)
        self.assertIsNotNone(picked)
        self.assertEqual(picked["name"], "PZ_Mapping_Tools_build20261205.zip")

    def test_prefers_explicit_windows_archive_when_multiple_remain(self):
        assets = [
            _asset("PZ_Mapping_Tools_extra.zip"),
            _asset("PZ_Mapping_Tools_windows.zip"),
        ]
        picked = knoxmap_setup._pick_tools_asset(assets)
        self.assertEqual(picked["name"], "PZ_Mapping_Tools_windows.zip")

    def test_returns_none_when_only_non_windows_archives_exist(self):
        assets = [
            _asset("PZTools-macOS-20261217.zip"),
            _asset("PZ_Mapping_Tools_linux_2204.zip"),
        ]
        self.assertIsNone(knoxmap_setup._pick_tools_asset(assets))

    def test_returns_none_when_multiple_ambiguous_archives_exist(self):
        assets = [
            _asset("PZ_Mapping_Tools_a.zip"),
            _asset("PZ_Mapping_Tools_b.zip"),
        ]
        self.assertIsNone(knoxmap_setup._pick_tools_asset(assets))

    def test_latest_tools_returns_windows_asset_and_falls_back_when_none(self):
        resp = mock.Mock()
        resp.json.return_value = {
            "tag_name": "43.00B261205",
            "assets": [
                _asset("PZTools-macOS-20261217.zip", "SHA256:MAC"),
                _asset("PZ_Mapping_Tools_build20261205.zip", "SHA256:WIN"),
            ],
        }
        with mock.patch("requests.get", return_value=resp):
            url, tag, digest = knoxmap_setup.latest_tools()
        self.assertEqual(url, "https://example.invalid/PZ_Mapping_Tools_build20261205.zip")
        self.assertEqual(tag, "43.00B261205")
        self.assertEqual(digest, "sha256:win")

        resp.json.return_value = {
            "tag_name": "43.00B999999",
            "assets": [_asset("PZTools-macOS-99999999.zip")],
        }
        with mock.patch("requests.get", return_value=resp):
            self.assertEqual(
                knoxmap_setup.latest_tools(),
                (knoxmap_setup.TOOLS_URL, knoxmap_setup.TOOLS_RELEASE, ""),
            )

    def test_extract_knoxlots_from_windows_zip(self):
        import io
        import tempfile
        import zipfile
        from pathlib import Path

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("KnoxMap/README.md", b"hi")
            zf.writestr("KnoxMap/knoxlots.exe", b"MZ-fake-knoxlots")
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "knoxlots.exe"
            self.assertTrue(knoxmap_setup._extract_knoxlots_from_windows_zip(buf.getvalue(), dest))
            self.assertEqual(dest.read_bytes(), b"MZ-fake-knoxlots")

    def test_extract_knoxlots_missing_returns_false(self):
        import io
        import tempfile
        import zipfile
        from pathlib import Path

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("KnoxMap/README.md", b"hi")
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "knoxlots.exe"
            self.assertFalse(knoxmap_setup._extract_knoxlots_from_windows_zip(buf.getvalue(), dest))
            self.assertFalse(dest.exists())


if __name__ == "__main__":
    unittest.main()
