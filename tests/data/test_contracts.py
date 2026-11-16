"""Trusted fixtures exercise boundaries without executing stored research code."""

import json
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any

from src.test_anchoring.data import DataTask, validate_disjoint
from src.test_anchoring.data.domains import EQUALITY_TREE_DOMAIN, decode_witness, encode_witness
from tests.data.test_domains import CASES

RECORD = Path(__file__).resolve().parents[2] / "records/curation/mbpp-4-development.json"


class DataContractTests(unittest.TestCase):
    def setUp(self):
        self.record = json.loads(RECORD.read_text())
        # Boundary tests model an unreviewed record independently of live attestations.
        self.record["reviews"] = []
        self.task = DataTask(self.record)

    def approval(self, human, digest):
        return {
            "human": human,
            "material_sha256": digest,
            "specification": True,
            "witness": True,
            "evidence_url": "https://github.com/florinbrunner/python-test-anchoring/issues/1#fixture-only",
        }

    def test_pending_humans_block_every_generation_condition(self):
        self.assertFalse(self.task.approved)
        for condition in "ABCD":
            with self.assertRaisesRegex(ValueError, "Two human"):
                self.task.generation_bundle(condition)

    def test_only_two_distinct_content_bound_attestations_open_gate(self):
        for human in ["AarnavSawant", "florinbrunner"]:
            self.record["reviews"].append(self.approval(human, self.task.material_sha256))
        approved = DataTask(self.record)
        self.assertTrue(approved.approved)
        self.assertIn("implementation", approved.generation_bundle("B"))
        stale = deepcopy(self.record)
        stale["public"]["specification"] += " Changed."
        with self.assertRaisesRegex(ValueError, "stale"):
            DataTask(stale)
        self.record["reviews"][1] = deepcopy(self.record["reviews"][0])
        with self.assertRaisesRegex(ValueError, "distinct"):
            DataTask(self.record)

    def test_agent_or_partial_attestations_cannot_count_as_humans(self):
        for field, value in [("human", "Codex"), ("witness", False), ("specification", "true")]:
            with self.subTest(field=field):
                record = deepcopy(self.record)
                review = self.approval("AarnavSawant", self.task.material_sha256)
                review[field] = value
                record["reviews"] = [review]
                with self.assertRaises(ValueError):
                    DataTask(record)

    def test_generation_allowlist_and_primary_parity(self):
        bundles = {c: self.task.generation_bundle(c, preparation=True) for c in "ABCD"}
        self.assertEqual(bundles["A"], bundles["C"])
        self.assertEqual(bundles["B"], bundles["D"])
        implementation = bundles["B"].pop("implementation")
        self.assertEqual(bundles["A"], bundles["B"])
        self.assertNotIn("reference", implementation)
        self.assertEqual(set(bundles["A"]), set(self.record["public"]))
        for secret in ["witness", "provenance", "reference", "reviews", "faulty_rule", "exposure"]:
            self.assertNotIn(secret, bundles["A"])
        bundles["A"]["domain"]["description"] = "mutated"
        self.assertNotEqual(bundles["A"], self.task.generation_bundle("A", preparation=True))

    def test_unknown_public_field_and_bad_syntax_refused(self):
        for mutate in [
            lambda r: r["public"].update(reference="leak"),
            lambda r: r["evaluator"].update(reference="def broken(:"),
            lambda r: r["evaluator"]["designated_bug"].update(source="def other(): pass"),
            lambda r: r["evaluator"]["designated_bug"].update(
                source="# correctness cue\n" + r["evaluator"]["designated_bug"]["source"]
            ),
        ]:
            record = deepcopy(self.record)
            mutate(record)
            with self.assertRaises((ValueError, SyntaxError)):
                DataTask(record)

    def test_exact_domain_and_witness(self):
        for args in [([5, 5, 1], 2), ([-1, -1, -2], 1)]:
            self.assertTrue(self.task.in_domain(args))
        for invalid_args in [
            ([], 1),
            ([1], 1),
            ([1, 2], 0),
            ([True, 2], 1),
            ([1, 2], True),
            ((1, 2), 1),
            ([1, 2.0], 1),
        ]:
            self.assertFalse(self.task.in_domain(invalid_args))
        witness = self.record["evaluator"]["witness"]
        # Independent fixed arithmetic: positions 1 and 2 are both 5.
        self.assertEqual(witness["args"], [[5, 5, 1], 2])
        self.assertEqual(witness["expected"], [5, 5])
        self.assertEqual(witness["buggy_expected"], [5, 1])
        self.record["evaluator"]["witness"]["args"][1] = 0
        with self.assertRaisesRegex(ValueError, "outside"):
            DataTask(self.record)

    def test_disjoint_and_duplicate_identity_checks(self):
        validate_disjoint([self.task], [])
        with self.assertRaises(ValueError):
            validate_disjoint([self.task, self.task], [])
        with self.assertRaises(ValueError):
            validate_disjoint([], [self.task])
        evaluation = deepcopy(self.record)
        evaluation["public"]["split"] = "evaluation"
        with self.assertRaises(ValueError):
            validate_disjoint([self.task], [DataTask(evaluation)])

    def test_upstream_inputs_and_reference_preserved_without_execution(self):
        upstream = json.loads(RECORD.with_name("mbpp-4-upstream.json").read_text())
        self.assertEqual(self.record["evaluator"]["reference"], upstream["canonical_solution"])
        self.assertEqual(upstream["task_id"], "Mbpp/4")
        self.assertEqual(len(upstream["base_input"]), 3)
        self.assertEqual(len(upstream["plus_input"]), 106)
        for args in upstream["base_input"] + upstream["plus_input"]:
            self.assertTrue(self.task.in_domain(args))

    def test_inspected_rejected_candidates_cannot_be_held_out(self):
        evaluation = deepcopy(self.record)
        evaluation["public"].update(task_id="Mbpp/2", split="evaluation")
        with self.assertRaisesRegex(ValueError, "exposed"):
            validate_disjoint([self.task], [DataTask(evaluation)])

    def family_record(self, domain, args, expected, buggy):
        record = deepcopy(self.record)
        record["public"]["domain"] = {"id": domain, "description": "Inert boundary fixture only."}
        # Trusted authored syntax fixtures; never executed and never scientific defects.
        inert = 'def heap_queue_largest(*args):\n    raise RuntimeError("inert fixture")\n'
        record["evaluator"]["reference"] = inert
        record["evaluator"]["designated_bug"]["source"] = inert
        record["evaluator"]["witness"] = {
            "args": encode_witness(domain, args, arguments=True),
            "expected": encode_witness(domain, expected),
            "buggy_expected": encode_witness(domain, buggy),
            "independent_reason": "Authored boundary values only, not reference or defect validation.",
        }
        return record

    def test_every_registered_family_keeps_generation_gate_and_allowlist(self):
        for domain, args, expected, buggy in CASES:
            with self.subTest(domain=domain):
                record = self.family_record(domain, args, expected, buggy)
                task = DataTask(record)
                self.assertTrue(task.in_domain(args))
                self.assertEqual(task.evaluator_bundle(), record)
                for condition in "ABCD":
                    with self.assertRaisesRegex(ValueError, "Two human"):
                        task.generation_bundle(condition)
                self.assertEqual(set(task.generation_bundle("A", preparation=True)), set(record["public"]))
                record["evaluator"]["witness"]["buggy_expected"] = deepcopy(
                    record["evaluator"]["witness"]["expected"]
                )
                with self.assertRaisesRegex(ValueError, "distinguish"):
                    DataTask(record)

    def test_new_family_output_types_and_independent_reason_are_required(self):
        for domain, args, expected, buggy in CASES[1:]:
            record = self.family_record(domain, args, expected, buggy)
            record["evaluator"]["witness"]["expected"] = []
            # An empty list is a supported result only for these list families.
            if domain in {"bounded_pair_products_v1", "bounded_pair_differences_v1", "odd_integer_list_v1"}:
                record["evaluator"]["witness"]["expected"] = True
            with self.subTest(domain=domain), self.assertRaises(ValueError):
                DataTask(record)
            record = self.family_record(domain, args, expected, buggy)
            record["evaluator"]["witness"]["independent_reason"] = ""
            with self.assertRaisesRegex(ValueError, "reasoning"):
                DataTask(record)

    def test_typed_numeric_witness_distinction_and_legacy_material_identity(self):
        record = self.family_record("bounded_pair_products_v1", [[1], [1], 1], [1], [1.0])
        DataTask(record)
        record = self.family_record("bounded_pair_differences_v1", [[2], [1]], [1], [1.0])
        DataTask(record)
        historical = json.loads(RECORD.read_text())
        task = DataTask(historical)
        self.assertEqual(task.evaluator_bundle(), historical)
        for review in historical["reviews"]:
            self.assertEqual(task.material_sha256, review["material_sha256"])

    def test_equality_tree_inert_record_roundtrip_and_validation(self):
        malformed: Any
        value: Any
        element = [None, -0.0, [True, "🧪", [1.0]]]
        args = [[element], element]
        record = self.family_record(EQUALITY_TREE_DOMAIN, args, True, False)
        task = DataTask(record)
        self.assertTrue(task.in_domain(args))
        self.assertEqual(task.evaluator_bundle(), record)
        recovered = decode_witness(
            EQUALITY_TREE_DOMAIN, task.evaluator_bundle()["evaluator"]["witness"]["args"], arguments=True
        )
        recovered[1][0] = "changed"
        self.assertIsNone(task.evaluator_bundle()["evaluator"]["witness"]["args"][1][0])
        for malformed in ([[], None, 1], [[True], 1], [[], [[[1_000_001]]]]):
            invalid = deepcopy(record)
            invalid["evaluator"]["witness"]["args"] = malformed
            with self.assertRaisesRegex(ValueError, "Equality-tree"):
                DataTask(invalid)
        for key in ("expected", "buggy_expected"):
            for value in (None, 1, []):
                invalid = deepcopy(record)
                invalid["evaluator"]["witness"][key] = value
                with self.assertRaisesRegex(ValueError, "Equality-tree"):
                    DataTask(invalid)

    def test_legacy_list_subclasses_keep_historical_witness_equality(self):
        class ListSubclass(list):
            pass

        witness = self.record["evaluator"]["witness"]
        witness["buggy_expected"] = ListSubclass(witness["expected"])
        with self.assertRaisesRegex(ValueError, "distinguish"):
            DataTask(self.record)


if __name__ == "__main__":
    unittest.main()
