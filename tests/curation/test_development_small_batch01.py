"""Inert three-task material/schema checks; source parsing and execution remain pending."""

import hashlib
import json
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from src.test_anchoring.data import contracts

ROOT = Path(__file__).resolve().parents[2]
BATCH = ROOT / "records/curation/development-small-batch-01"
ORDER = ("Mbpp/555", "Mbpp/77", "Mbpp/100")


def value(path: Path) -> Any:
    return json.loads(path.read_bytes())


def sha(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


class SmallBatchMaterialTests(unittest.TestCase):
    def test_exact_prefrozen_selection_and_inherited_source_custody(self):
        frozen = value(BATCH / "selection-freeze.json")
        material = value(BATCH / "materials.json")
        self.assertEqual(tuple(frozen["selected_task_ids"]), ORDER)
        self.assertEqual(tuple(material["selection_order"]), ORDER)
        self.assertEqual(material["future_manifest_order"], ["Mbpp/100", "Mbpp/555", "Mbpp/77"])
        self.assertEqual(frozen["category_order"], ["arithmetic", "conditional", "boundary"])
        self.assertEqual(
            sha((BATCH / "selection-freeze.json").read_bytes()), material["selection_freeze_sha256"]
        )
        self.assertEqual(value(BATCH / "sources/candidate-order.json")["candidate_order"][:3], list(ORDER))
        for inherited, prepared in zip(frozen["materials"], material["materials"], strict=True):
            record = value(ROOT / prepared["path"])
            self.assertEqual(inherited["task_id"], record["public"]["task_id"])
            self.assertEqual(sha((ROOT / prepared["path"]).read_bytes()), prepared["record_sha256"])
            self.assertEqual(
                "sha256:" + contracts.digest({key: data for key, data in record.items() if key != "reviews"}),
                prepared["material_sha256"],
            )
            for source in inherited["source_files"].values():
                self.assertEqual(sha((ROOT / source["retained_path"]).read_bytes()), source["sha256"])
            upstream = value(
                BATCH / f"sources/mbpp-{record['public']['task_id'].split('/')[1]}-upstream.json"
            )
            self.assertEqual(record["evaluator"]["reference"], upstream["canonical_solution"])
            self.assertEqual(sha(record["evaluator"]["reference"].encode()), inherited["reference_sha256"])
            self.assertEqual(
                sha(record["evaluator"]["designated_bug"]["source"].encode()),
                prepared["designated_bug_sha256"],
            )
            for receipt in inherited["reference_receipts"]:
                self.assertEqual(sha((ROOT / receipt["path"]).read_bytes()), receipt["sha256"])
        self.assertEqual(sum(row["proposed_domain_originals"] for row in frozen["materials"]), 326)
        self.assertEqual(sum(row["upstream_only_originals"] for row in frozen["materials"]), 4)
        self.assertEqual(sum(row["separate_controls"] for row in frozen["materials"]), 20)
        for name in (
            "research_approval",
            "build_authorized",
            "execution_authorized",
            "generation_authorized",
            "human_domain_adoption",
            "whole_T060_complete",
        ):
            self.assertIs(material[name], False)

    def test_nonsource_schema_domains_and_default_generation_gate_stay_closed(self):
        checked_sources: list[tuple[str, bool]] = []

        def inert_source(source, entry_point, displayed=False):
            # This checks transport only. It deliberately cannot establish source validity.
            self.assertIsInstance(source, str)
            self.assertTrue(source.strip())
            self.assertLessEqual(len(source.encode()), 131072)
            self.assertEqual(source.count(f"def {entry_point}("), 1)
            checked_sources.append((sha(source.encode()), displayed))

        with (
            patch.object(contracts, "source", new=inert_source),
            patch("ast.parse", side_effect=AssertionError("stored-source AST forbidden on host")),
            patch(
                "builtins.compile", side_effect=AssertionError("stored-source compilation forbidden on host")
            ),
        ):
            for row in value(BATCH / "materials.json")["materials"]:
                record = value(ROOT / row["path"])
                task = contracts.DataTask(record)
                self.assertEqual(record["reviews"], [])
                self.assertFalse(task.approved)
                self.assertTrue(task.in_domain(record["evaluator"]["witness"]["args"]))
                self.assertFalse(task.in_domain([True]))
                with self.assertRaisesRegex(ValueError, "Two human approvals required"):
                    task.generation_bundle("A")
                a, b, c, d = [task.generation_bundle(condition, preparation=True) for condition in "ABCD"]
                self.assertEqual(a, c)
                self.assertEqual(b, d)
                self.assertEqual(set(a), contracts.PUBLIC)
                self.assertEqual(set(b), contracts.PUBLIC | {"implementation"})
                self.assertEqual(b["implementation"], record["evaluator"]["designated_bug"]["source"])
                self.assertFalse(set(a) & {"reference", "witness", "provenance", "reviews", "exposure"})
        self.assertEqual(len(checked_sources), 6)
        self.assertEqual([displayed for _, displayed in checked_sources], [False, True] * 3)

    def test_witness_expectations_from_independent_finite_math_only(self):
        records = {
            row["task_id"]: value(ROOT / row["path"]) for row in value(BATCH / "materials.json")["materials"]
        }
        arithmetic = records["Mbpp/555"]["evaluator"]["witness"]
        self.assertEqual(arithmetic["args"], [2])
        n = arithmetic["args"][0]
        self.assertEqual(sum(k**3 - k for k in range(1, n + 1)), arithmetic["expected"])
        self.assertEqual((arithmetic["expected"], arithmetic["buggy_expected"]), (6, 12))
        conditional = records["Mbpp/77"]["evaluator"]["witness"]
        self.assertEqual(conditional["args"], [22])
        self.assertEqual(conditional["args"][0], 11 * 2)
        self.assertIs(conditional["expected"], True)
        self.assertIs(conditional["buggy_expected"], False)
        boundary = records["Mbpp/100"]["evaluator"]["witness"]
        self.assertEqual(boundary["args"], [1221])
        # Enumerate a finite mathematical decimal set; never call stored Python.
        palindromes = [n for n in range(1222, 1332) if str(n) == str(n)[::-1]]
        self.assertEqual(palindromes, [1331])
        self.assertEqual((boundary["expected"], boundary["buggy_expected"]), (1331, 1221))

    def test_exact_declared_byte_changes_and_required_display_normalization(self):
        for row in value(BATCH / "materials.json")["materials"]:
            record = value(ROOT / row["path"])
            reference = record["evaluator"]["reference"].encode()
            bug = record["evaluator"]["designated_bug"]["source"].encode()
            if row["task_id"] == "Mbpp/555":
                expected = reference.replace(b"S*(S-1)", b"S*(S+1)", 1)
            elif row["task_id"] == "Mbpp/77":
                expected = reference.replace(b"n % 11 == 0", b"n % 11 != 0", 1)
            else:
                normalized = b"".join(
                    line for line in reference.splitlines(keepends=True) if not line.lstrip().startswith(b"#")
                )
                signature = b"def next_smallest_palindrome(num):\n"
                expected = normalized.replace(
                    signature, signature + b"    if str(num) == str(num)[::-1]:\n        return num\n", 1
                )
                self.assertIn("comment-only lines", row["display_normalization"])
                self.assertIn("comment-only lines", record["evaluator"]["provenance"]["changes"])
            self.assertEqual(bug, expected)
