"""Scientific material is displayed faithfully, never executed by the review app."""

import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.human_review.packets import ASSIGNMENTS, Catalog, digest, encoded

ROOT = Path(__file__).resolve().parents[2]


class PacketTests(unittest.TestCase):
    catalog: Catalog

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog(ROOT)

    def test_preserves_every_original_input_and_separates_controls(self):
        for number, packet in self.catalog.packets.items():
            with self.subTest(number=number):
                upstream = json.loads(self.catalog.materials[number, "upstream"])
                expected = upstream["base_input"] + upstream["plus_input"]
                original = [case for case in packet["cases"] if case["source"] != "control"]
                self.assertEqual([json.loads(case["args_display"]) for case in original], expected)
                self.assertEqual(
                    [case["id"] for case in original], [f"O{i:03d}" for i in range(len(expected))]
                )
                for case in packet["cases"]:
                    if case["source"] == "control":
                        self.assertEqual(case["classification"], "separate_control")
                        self.assertTrue(case["id"].startswith("C"))

    def test_large_integer_and_boolean_types_remain_exact_text(self):
        packet = self.catalog.packets["100"]
        large = [case for case in packet["cases"] if json.loads(case["args_display"])[0] > 2**53]
        self.assertTrue(large)
        prepared = json.loads(self.catalog.materials["100", "prepared"])
        raw_cases = {
            (f"C{case['source_index']}" if case["source"] == "control" else f"O{case['position']:03d}"): case
            for entry in prepared["schedule"]
            for case in entry["cases"]
        }
        for case in large:
            self.assertIsInstance(case["expected_display"], str)
            self.assertEqual(json.loads(case["expected_display"]), raw_cases[case["id"]]["expected"])
        oracle = self.catalog.packets["429"]
        for case_id in ("O058", "O090"):
            case = next(c for c in oracle["cases"] if c["id"] == case_id)
            self.assertEqual(case["classification"], "upstream_only")
            self.assertIn("bool", case["element_types_display"])
            self.assertEqual(case["return_type"], "tuple")
        self.assertFalse(oracle["evidence"]["available"])
        self.assertNotIn(("429", "evidence"), self.catalog.materials)

    def test_material_hashes_and_balanced_pairing_are_explicit(self):
        counts = {person: 0 for person in ("florinbrunner", "AarnavSawant", "clinder2")}
        for number, packet in self.catalog.packets.items():
            if packet["kind"] == "reference":
                self.assertEqual(len(set(ASSIGNMENTS[number])), 2)
                for person in ASSIGNMENTS[number]:
                    counts[person] += 1
            for item in packet["materials"]:
                raw = self.catalog.materials[number, item["id"]]
                self.assertEqual(digest(raw), item["sha256"])
                self.assertEqual(len(raw), item["size"])
            content = {k: v for k, v in packet.items() if k not in {"packet_hash", "source_commit"}}
            self.assertEqual(packet["packet_hash"], digest(encoded(content)))
        self.assertEqual(set(counts.values()), {6})
        self.assertEqual(self.catalog.packets["554"]["assignment_basis"], "proposed")
        self.assertEqual(self.catalog.packets["11"]["assignment_basis"], "proposed")

    def test_plan_source_mismatch_refused(self):
        catalog = copy.copy(self.catalog)
        catalog._cache = dict(self.catalog._cache)
        path = "records/curation/development-reference-batch-02/sources/mbpp-429-reference-review.json"
        catalog._cache[path] += b" "
        with self.assertRaisesRegex(ValueError, "does not bind source"):
            catalog._packet("429")

    def test_only_committed_snapshot_is_read_and_shallow_history_is_sufficient(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name, raw in self.catalog._cache.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            for args in (
                ["init", "--quiet"],
                ["add", "."],
                [
                    "-c",
                    "user.name=Review Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    "commit",
                    "--quiet",
                    "-m",
                    "pinned data",
                ],
            ):
                subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, timeout=10)
            first = Catalog(root)
            path = root / "records/curation/development-reference-batch-02/sources/mbpp-429-upstream.json"
            path.write_text("uncommitted content must not become a scientific review packet")
            with patch("builtins.eval", side_effect=AssertionError("No candidate evaluation")):
                second = Catalog(root)
            self.assertEqual(first.packets["429"], second.packets["429"])
            self.assertNotEqual(first.source_commit, self.catalog.source_commit)
            self.assertEqual(first.packets["429"]["packet_hash"], self.catalog.packets["429"]["packet_hash"])


if __name__ == "__main__":
    unittest.main()
