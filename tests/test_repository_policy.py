import hashlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.quality import main as quality_main
from scripts.quality import quality_paths, sandbox_fixture_digests
from scripts.repository_policy import check_branch, owner_for


class QualityInventoryTests(unittest.TestCase):
    def test_new_source_is_checked_before_staging_without_ignored_or_deleted_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / ".gitignore").write_text("ignored/\n")
            for name in ("tracked.py", "deleted.py"):
                (root / name).write_text("value = 1\n")
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            (root / "deleted.py").unlink()
            new = ["new.py", "new.md", "new.yaml", "new.yml", "-option.py", "line\nbreak.py"]
            for name in new:
                (root / name).write_text("value = 1\n")
            (root / "ignored").mkdir()
            (root / "ignored" / "cache.py").write_text("ignored\n")
            self.assertEqual(quality_paths(root), sorted([".gitignore", "tracked.py", *new]))
            subprocess.run(["git", "add", "new.py"], cwd=root, check=True)
            self.assertEqual(quality_paths(root), sorted([".gitignore", "tracked.py", *new]))

    def test_new_symlink_cannot_make_checks_read_or_format_an_external_file(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / "repo"
            root.mkdir()
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            outside = base / "outside.py"
            outside.write_text("value = 1\n")
            (root / "link.py").symlink_to(outside)
            with self.assertRaisesRegex(ValueError, "in-checkout regular file"):
                quality_paths(root)

    def test_only_direct_fixture_bytes_exempt_exact_hex_findings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            fixture_files = {
                "config/sandbox/retained.py.txt": b"exact inert input\r\n",
                "config/sandbox/nested/retained.py.txt": b"nested input\n",
                "config/sandbox/arbitrary.txt": b"other input\n",
            }
            for name, raw in fixture_files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            manifest_digest = hashlib.sha256(b"unverified manifest value").hexdigest()
            (root / "config/sandbox/manifest.json").write_text(json.dumps({"sha256": manifest_digest}))
            (root / "records").mkdir()
            (root / "records/source-hashes.json").write_text("{}")
            (root / "config/models.json").write_text('{"approved_models": {}}')
            paths = quality_paths(root)
            direct = hashlib.sha256(fixture_files["config/sandbox/retained.py.txt"]).hexdigest()
            self.assertEqual(sandbox_fixture_digests(paths, root), {direct})
            rejected = [
                hashlib.sha256(raw).hexdigest()
                for name, raw in fixture_files.items()
                if name != "config/sandbox/retained.py.txt"
            ] + [manifest_digest, hashlib.sha256(b"unknown secret candidate").hexdigest()]
            cases = [("Hex High Entropy String", direct, False)]
            cases += [("Hex High Entropy String", value, True) for value in rejected]
            cases.append(("Other Secret Type", direct, True))
            for detector, value, must_fail in cases:
                finding = {
                    "type": detector,
                    "hashed_secret": hashlib.sha1(value.encode()).hexdigest(),
                    "line_number": 1,
                }
                result = json.dumps({"results": {"config/sandbox/retained.py.txt": [finding]}}).encode()
                with (
                    self.subTest(detector=detector, must_fail=must_fail),
                    patch("scripts.quality.ROOT", root),
                    patch("scripts.quality.quality_paths", return_value=paths),
                    patch("scripts.quality.run"),
                    patch("scripts.quality.subprocess.check_output", return_value=result) as scan,
                    patch("sys.argv", ["quality.py", "check"]),
                    patch("sys.stderr", new_callable=io.StringIO),
                ):
                    if must_fail:
                        with self.assertRaises(SystemExit) as failure:
                            quality_main()
                        self.assertEqual(failure.exception.code, 1)
                    else:
                        quality_main()
                    self.assertTrue(all(f"./{name}" in scan.call_args.args[0] for name in paths))


class OwnershipTests(unittest.TestCase):
    def test_uncovered_file_and_last_rule(self):
        rules = {
            "path_rules": [
                {"pattern": "src/**", "owner": "alice"},
                {"pattern": "src/data/**", "owner": "bob"},
            ]
        }
        self.assertIsNone(owner_for("unknown/file", rules))
        self.assertEqual(owner_for("src/data/tasks.py", rules), "bob")

    def test_worker_branch_binds_owner_task_epoch_and_session(self):
        pr: dict[str, Any] = {
            "user": {"login": "alice"},
            "head": {"ref": "work/alice/T001-e2-a1234567"},
            "title": "fix: preserve task ownership",
        }
        check_branch(pr, "T001", "a1234567-0000-0000-0000-000000000000", 2)
        for task, session, epoch in [
            ("T002", "a1234567", 2),
            ("T001", "b1234567", 2),
            ("T001", "a1234567", 3),
        ]:
            with self.assertRaises(AssertionError):
                check_branch(pr, task, session, epoch)
        pr["user"]["login"] = "bob"
        with self.assertRaises(AssertionError):
            check_branch(pr, "T001", "a1234567", 2)

    def test_admin_branch_and_squash_title(self):
        pr: dict[str, Any] = {
            "user": {"login": "alice"},
            "head": {"ref": "admin/alice/34-quality"},
            "title": "chore: maintain repository quality",
            "body": "Decision: #34\n",
        }
        check_branch(pr, "ADMIN", "a1234567")
        pr["body"] = "Decision: #35\n"
        with self.assertRaises(AssertionError):
            check_branch(pr, "ADMIN", "a1234567")
        pr["body"] = "Decision: #34\n"
        pr["title"] = "wip"
        with self.assertRaises(AssertionError):
            check_branch(pr, "ADMIN", "a1234567")
