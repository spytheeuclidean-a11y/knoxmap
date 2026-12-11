"""A Linux or macOS release is a .tar.gz: staging it must open it as one."""
import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import updater


def _tarball() -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        data = b"print('hi')\n"
        info = tarfile.TarInfo("KnoxMap/knoxmap.py")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class _Download:
    def __init__(self, body: bytes):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def raise_for_status(self):
        pass

    def iter_content(self, _size):
        yield self.body


class StagingATarball(unittest.TestCase):
    def test_a_tar_gz_release_is_staged(self):
        body = _tarball()
        name = "KnoxMap-v9.9.9-linux.tar.gz"
        release = {"tag_name": "v9.9.9", "body": "",
                   "assets": [{"name": name, "browser_download_url": "https://example.invalid/x",
                               "digest": "sha256:" + hashlib.sha256(body).hexdigest()}]}
        with tempfile.TemporaryDirectory() as tmp:
            where = Path(tmp)
            with mock.patch.object(updater, "UPDATE_DIR", where), \
                    mock.patch.object(updater, "STAGED", where / "staged.json"), \
                    mock.patch.object(updater, "_asset", return_value=release["assets"][0]), \
                    mock.patch.object(updater, "_set"), \
                    mock.patch("requests.get", return_value=_Download(body)):
                updater._stage(release, chosen=True)
            staged = json.loads((where / "staged.json").read_text(encoding="utf-8"))
            self.assertTrue(staged["zip"].endswith(name))
            self.assertTrue((where / name).is_file())


class RollingBack(unittest.TestCase):
    def test_an_old_file_whose_backup_failed_is_not_deleted(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "kept.py").write_text("new", encoding="utf-8")
            (base / "added.py").write_text("new", encoding="utf-8")
            with mock.patch.object(updater, "BASE_DIR", base), \
                    mock.patch.object(updater, "ASIDE_DIR", base / "aside"):
                updater._roll_back([("kept.py", None, True), ("added.py", None, False)])
            self.assertTrue((base / "kept.py").exists())
            self.assertFalse((base / "added.py").exists())


if __name__ == "__main__":
    unittest.main()
