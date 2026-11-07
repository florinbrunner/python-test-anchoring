"""Trusted fixtures exercise boundaries without executing stored research code."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from src.test_anchoring.data import DataTask, validate_disjoint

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


if __name__ == "__main__":
    unittest.main()
