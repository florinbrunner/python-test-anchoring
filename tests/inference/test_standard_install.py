"""Offline standard-pip rehearsal with a trusted, inert fixture wheel; no research code."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FREEZE = ROOT / "scripts/slurm/freeze_environment.py"


class StandardInstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.old = self.root / "historical-partial-wheel"
        self.old.write_bytes(b"retain unchanged\x00")
        self.marker = self.root / "startup-ran"
        self.wheel = self.root / "team18_inert-1.0-py3-none-any.whl"
        with zipfile.ZipFile(self.wheel, "w") as archive:
            archive.writestr("team18_inert/__init__.py", "raise AssertionError('must not import')\n")
            archive.writestr(
                "team18_inert-1.0.dist-info/METADATA",
                "Metadata-Version: 2.1\nName: team18-inert\nVersion: 1.0\n",
            )
            archive.writestr(
                "team18_inert-1.0.dist-info/WHEEL",
                "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
            )
            archive.writestr("team18_inert-1.0.dist-info/RECORD", "")
            archive.writestr(
                "team18_fixture.pth", f"import pathlib; pathlib.Path({str(self.marker)!r}).touch()\n"
            )
        self.target = self.root / "inference"
        subprocess.run(
            [sys.executable, "-I", "-m", "venv", "--without-pip", str(self.target)],
            check=True,
            capture_output=True,
        )
        self.lock = self.root / "inference.txt"
        self.environment = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(self.root),
            "PIP_CONFIG_FILE": os.devnull,
            "PYTHONNOUSERSITE": "1",
        }

    def install(self, wheel_hash):
        self.lock.write_text(f"team18-inert==1.0 \\\n    --hash=sha256:{wheel_hash}\n")
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-m",
                "pip",
                "--isolated",
                "--disable-pip-version-check",
                "--python",
                str(self.target / "bin/python"),
                "install",
                "--no-index",
                "--find-links",
                str(self.root),
                "--require-hashes",
                "--only-binary=:all:",
                "--no-deps",
                "--no-cache-dir",
                "--no-compile",
                "--report",
                str(self.root / "pip-report.json"),
                "-r",
                str(self.lock),
            ],
            env=self.environment,
            capture_output=True,
            text=True,
        )
        (self.root / "install.stdout").write_text(result.stdout)
        (self.root / "install.stderr").write_text(result.stderr)
        return result

    def freeze(self):
        return subprocess.run(
            [
                str(self.target / "bin/python"),
                "-I",
                "-S",
                str(FREEZE),
                "--prefix",
                str(self.target),
                "--lock",
                str(self.lock),
                "--output",
                str(self.root / "environment.json"),
            ],
            env=self.environment,
            capture_output=True,
            text=True,
        )

    def test_real_pip_installs_exact_hash_and_metadata_freeze_without_startup(self):
        result = self.install(hashlib.sha256(self.wheel.read_bytes()).hexdigest())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        result = self.freeze()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        inventory = json.loads((self.root / "environment.json").read_text())
        self.assertEqual(inventory["packages"], {"team18-inert": "1.0"})
        self.assertEqual(inventory["prefix"], str(self.target))
        self.assertEqual(inventory["lock_sha256"], hashlib.sha256(self.lock.read_bytes()).hexdigest())
        self.assertEqual(
            json.loads((self.root / "pip-report.json").read_text())["install"][0]["metadata"]["version"],
            "1.0",
        )
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.old.read_bytes(), b"retain unchanged\x00")
        # A second freeze cannot silently overwrite retained evidence.
        self.assertNotEqual(self.freeze().returncode, 0)

    def test_wrong_hash_is_retained_failure_and_not_an_environment(self):
        result = self.install("0" * 64)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DO NOT MATCH THE HASHES", (self.root / "install.stderr").read_text())
        self.assertNotEqual(self.freeze().returncode, 0)
        self.assertFalse((self.root / "environment.json").exists())
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.old.read_bytes(), b"retain unchanged\x00")


if __name__ == "__main__":
    unittest.main()
