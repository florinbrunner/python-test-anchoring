import hashlib
import tempfile
import unittest
from pathlib import Path

from scripts.curation.evaluation_materials import document, read, sha


class EvaluationMaterialIOTests(unittest.TestCase):
    def test_hash_and_document_preserve_types_and_reject_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "input.json"
            path.write_bytes(b'{"values": [1, true, 1.5]}')
            self.assertEqual(
                sha(read(root, path.name)), "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
            )
            values = document(root, path.name)["values"]
            self.assertEqual([type(value) for value in values], [int, bool, float])
            path.write_text('{"nested": {"x": 1, "x": 2}}')
            with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
                document(root, path.name)

    def test_traversal_and_symlink_components_are_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "actual").mkdir()
            (root / "actual" / "input.json").write_text("{}")
            (root / "link").symlink_to(root / "actual", target_is_directory=True)
            for path in ("../input.json", str(root / "actual/input.json"), "link/input.json"):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    read(root, path)

    def test_exact_byte_bound_and_oversized_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "bounded.txt"
            path.write_bytes(b"x" * 4_000_000)
            self.assertEqual(len(read(root, path.name)), 4_000_000)
            with path.open("ab") as stream:
                stream.write(b"x")
            with self.assertRaisesRegex(ValueError, "byte bound"):
                read(root, path.name)


class StrictCapturedJsonTests(unittest.TestCase):
    def test_nonfinite_constants_and_non_utf8_payloads_refuse(self):
        from scripts.curation.evaluation_materials import decode

        for raw in (b'{"x": NaN}', b'{"x": Infinity}', b'{"x": -Infinity}'):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "non-finite"):
                decode(raw)
        with self.assertRaises(UnicodeDecodeError):
            decode('{"x": 1}'.encode("utf-16"))
