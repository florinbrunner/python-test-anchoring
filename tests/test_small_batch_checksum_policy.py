"""The one finite three-record checksum binding refuses altered or misplaced evidence."""

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.quality import MBPP_ASSET_SHA256, SMALL_BATCH_MATERIALS, verified_dataset_finding

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = "records/curation/development-small-batch-01"
NAMES = [f"{DIRECTORY}/mbpp-{task}-development.json" for task in (555, 77, 100)]
IMAGE_NAMES = [f"{DIRECTORY}/image-materials/" + Path(name).name for name in NAMES]


class SmallBatchChecksumPolicyTests(unittest.TestCase):
    def test_exact_official_field_and_complete_three_record_binding(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in [SMALL_BATCH_MATERIALS, *NAMES, *IMAGE_NAMES]:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((ROOT / name).read_bytes())
            for name in [*NAMES, *IMAGE_NAMES]:
                raw = (root / name).read_bytes()
                line = next(
                    i for i, text in enumerate(raw.decode().splitlines(), 1) if '"asset_sha256"' in text
                )
                finding = dict(
                    type="Hex High Entropy String",
                    hashed_secret=hashlib.sha1(MBPP_ASSET_SHA256.encode()).hexdigest(),
                    line_number=line,
                )
                with patch("ast.parse", side_effect=AssertionError("source stays inert")):
                    self.assertTrue(verified_dataset_finding(name, finding, root))
                for changes in (
                    {"line_number": line + 1},
                    {"line_number": True},
                    {"type": "AWS Access Key"},
                    {"hashed_secret": hashlib.sha1(b"different").hexdigest()},
                ):
                    self.assertFalse(verified_dataset_finding(name, dict(finding, **changes), root))
                self.assertFalse(
                    verified_dataset_finding("elsewhere/mbpp-555-development.json", finding, root)
                )
                for modified_name in [SMALL_BATCH_MATERIALS, *NAMES, *IMAGE_NAMES]:
                    target = root / modified_name
                    original = target.read_bytes()
                    for changed in (
                        original + b" ",
                        original.replace(b'"version": 1', b'"version": 2', 1),
                        b'{"version":1,"version":1}\n',
                        b"x" * 131073,
                    ):
                        with self.subTest(target=modified_name):
                            target.write_bytes(changed)
                            if modified_name in NAMES and changed == original + b" ":
                                self.assertTrue(verified_dataset_finding(name, finding, root))
                            else:
                                self.assertFalse(verified_dataset_finding(name, finding, root))
                    target.write_bytes(original)
                    saved = root / "saved.json"
                    saved.write_bytes(original)
                    target.unlink()
                    target.symlink_to(saved)
                    self.assertFalse(verified_dataset_finding(name, finding, root))
                    target.unlink()
                    target.write_bytes(original)
            parent = root / DIRECTORY
            moved = root / "moved"
            parent.rename(moved)
            parent.symlink_to(moved, target_is_directory=True)
            self.assertFalse(verified_dataset_finding(NAMES[0], finding, root))
