import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class ReproductionCliTests(unittest.TestCase):
    def test_documented_commands_replay_without_modifying_evidence(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "fixture"
            made = subprocess.run(
                [sys.executable, "-m", "scripts.reproduce.fixture", "--directory", str(root)],
                capture_output=True,
                text=True,
                check=True,
            )
            identities = json.loads(made.stdout)
            args = [
                "--root",
                str(root),
                "--plan",
                "plan.json",
                "--snapshot",
                "snapshot.json",
                "--reviewed-plan-sha256",
                identities["plan_sha256"],
                "--reviewed-snapshot-sha256",
                identities["snapshot_sha256"],
            ]
            before = {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
            results = []
            for module in ("scripts.scoring", "scripts.reproduce", "scripts.reproduce"):
                results.append(
                    json.loads(
                        subprocess.run(
                            [sys.executable, "-m", module, *args], capture_output=True, text=True, check=True
                        ).stdout
                    )
                )
            self.assertEqual(results[0]["scored_cells"], 6)
            self.assertEqual(results[1], results[2])
            self.assertEqual(results[1]["estimate"]["evidence_kind"], "fixture")
            self.assertEqual(results[1]["estimate"]["denominator_per_condition"], 3)
            for module in ("scripts.scoring", "scripts.reproduce"):
                scoped = subprocess.run(
                    [sys.executable, "-m", module, *args, "--primary-ab-only"], capture_output=True, text=True
                )
                self.assertEqual(scoped.returncode, 2)
                self.assertEqual(scoped.stdout, "")
                self.assertIn("requires a version-3 held-out primary plan", scoped.stderr)
            self.assertEqual(
                before, {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
            )
            args[-1] = "0" * 64
            rejected = subprocess.run(
                [sys.executable, "-m", "scripts.reproduce", *args], capture_output=True, text=True
            )
            self.assertEqual(rejected.returncode, 2)
            self.assertEqual(rejected.stdout, "")


if __name__ == "__main__":
    unittest.main()
