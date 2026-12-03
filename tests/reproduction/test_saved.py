"""Safety checks for the reader-facing saved-result replay entry point."""

import hashlib
import stat
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

from scripts.reproduce.saved import extract_archive, verified_archive


class SavedReplayTests(unittest.TestCase):
    def test_changed_archive_is_rejected(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "evidence.zip"
            path.write_bytes(b"original evidence")
            expected = hashlib.sha256(path.read_bytes()).hexdigest()
            verified_archive(path, expected)
            path.write_bytes(b"changed evidence")
            with self.assertRaisesRegex(ValueError, "Wrong SHA-256"):
                verified_archive(path, expected)

    def test_traversal_and_symlink_members_are_rejected_before_extraction(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            for index, name in enumerate(["../escaped", "/absolute", "directory\\escaped", "link"]):
                with self.subTest(name=name):
                    archive = root / f"{index}.zip"
                    member = ZipInfo(name)
                    if name == "link":
                        member.external_attr = (stat.S_IFLNK | 0o777) << 16
                    with ZipFile(archive, "w") as bundle:
                        bundle.writestr(member, b"inert evidence")
                    target = root / f"output-{index}"
                    with self.assertRaisesRegex(ValueError, "Unsafe ZIP member"):
                        extract_archive(archive, target)
                    self.assertFalse(target.exists())
            self.assertFalse((root / "escaped").exists())

    def test_extracts_inert_bytes_without_executing_or_overwriting(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / "evidence.zip"
            raw = b"raise RuntimeError('must never execute')\n"
            with ZipFile(archive, "w") as bundle:
                bundle.writestr("suite.py.txt", raw)
            target = root / "extracted"
            extract_archive(archive, target)
            self.assertEqual((target / "suite.py.txt").read_bytes(), raw)
            with self.assertRaises(FileExistsError):
                extract_archive(archive, target)
            self.assertEqual((target / "suite.py.txt").read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
