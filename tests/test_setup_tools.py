"""knoxmap_setup.py: the map tools download is checked before it is unpacked."""
import unittest
from unittest import mock

import knoxmap_setup as S


class ToolsDownload(unittest.TestCase):
    def test_a_download_that_does_not_match_githubs_digest_is_refused(self):
        with mock.patch.object(S.knoxpaths, "mapping_tools_dir", return_value=None), \
                mock.patch.object(S, "latest_tools",
                                  return_value=("u", "r", "sha256:" + "0" * 64)), \
                mock.patch.object(S, "download", return_value=b"not the zip"), \
                mock.patch.object(S, "step"), \
                mock.patch.object(S.zipfile, "ZipFile") as unzip:
            with self.assertRaises(SystemExit):
                S.ensure_mapping_tools()
            unzip.assert_not_called()


if __name__ == "__main__":
    unittest.main()
