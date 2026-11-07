"""Input/type boundary checks; no retained implementation is executed."""

import json
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any

from src.test_anchoring.data import DataTask
from src.test_anchoring.data.domains import accepts_input, accepts_output

ROOT = Path(__file__).resolve().parents[2]
FAMILIES = {
    "555": "natural_cubes_difference_v1",
    "77": "integer_divisible_by_11_v1",
    "100": "next_palindrome_v1",
    "567": "sorted_comparable_list_v1",
}


class DomainTests(unittest.TestCase):
    def test_scalar_domains_distinguish_zero_sign_bool_and_digit_limit(self):
        invalid: list[Any] = [None, {}, [], [0, 1], [True], [False], [1.0], ["1"]]
        for family in FAMILIES.values():
            for bad in invalid:
                with self.subTest(family=family, bad=bad):
                    self.assertFalse(accepts_input(family, bad))
        self.assertTrue(accepts_input(FAMILIES["555"], [0]))
        self.assertTrue(accepts_input(FAMILIES["555"], [10**1000]))
        self.assertFalse(accepts_input(FAMILIES["555"], [-1]))
        self.assertTrue(accepts_input(FAMILIES["77"], [-(10**1000)]))
        self.assertTrue(accepts_input(FAMILIES["77"], [0]))
        self.assertTrue(accepts_input(FAMILIES["100"], [10**100 - 1]))
        self.assertFalse(accepts_input(FAMILIES["100"], [10**100]))
        self.assertFalse(accepts_input(FAMILIES["100"], [-1]))
        self.assertFalse(accepts_input(FAMILIES["100"], [10**10000]))

    def test_comparable_list_domain_does_not_require_the_input_to_be_sorted(self):
        family = FAMILIES["567"]
        for values in [[], [1], [2, 1], [1, 1], [1, 1.5, -2], ["z", "a"], ["", "é"], [10**1000, 0.0]]:
            with self.subTest(values=values):
                self.assertTrue(accepts_input(family, [values]))
        for values in [
            [True],
            [1, "1"],
            [None],
            [float("nan")],
            [float("inf")],
            [-float("inf")],
            (1, 2),
            {1, 2},
            [[1]],
        ]:
            with self.subTest(values=values):
                self.assertFalse(accepts_input(family, [values]))

    def test_outputs_require_exact_declared_type_and_unknown_families_refuse(self):
        for family in [FAMILIES["555"], FAMILIES["100"]]:
            self.assertTrue(accepts_output(family, 0))
            for value in [False, True, 0.0, [], "0", None]:
                self.assertFalse(accepts_output(family, value))
        for family in [FAMILIES["77"], FAMILIES["567"]]:
            self.assertTrue(accepts_output(family, False))
            self.assertTrue(accepts_output(family, True))
            for value in [0, 1, "True", [], None]:
                self.assertFalse(accepts_output(family, value))
        self.assertTrue(accepts_output("integer_list_top_n_v1", [1, -1]))
        self.assertFalse(accepts_output("integer_list_top_n_v1", [True]))
        for function, value in [(accepts_input, [1]), (accepts_output, 1)]:
            with self.assertRaisesRegex(ValueError, "Unsupported"):
                function("unregistered", value)

    def test_actual_original_input_partition_matches_disclosed_packet_without_execution(self):
        for number, family in FAMILIES.items():
            with self.subTest(number=number):
                root = ROOT / "records/curation/development-v1/candidates"
                source = json.loads((root / f"mbpp-{number}-upstream.json").read_text())
                packet = json.loads((root / f"mbpp-{number}-reference-review.json").read_text())
                cases = source["base_input"] + source["plus_input"]
                outside = [i for i, args in enumerate(cases) if not accepts_input(family, args)]
                self.assertEqual(
                    outside, [r["position"] for r in packet["upstream_inputs"]["outside_curated_domain"]]
                )
                self.assertEqual(len(cases) - len(outside), packet["upstream_inputs"]["curated_in_domain"])
                self.assertFalse(packet["approval"])
                self.assertEqual(packet["human_reference_reviews"], [])
                self.assertEqual(packet["execution_evidence"], [])

    def test_scalar_witness_schema_does_not_open_the_human_gate(self):
        template = json.loads((ROOT / "records/curation/mbpp-4-development.json").read_text())
        # Deliberately inert schema fixture, not a candidate reference or defect.
        for family, args, expected, other in [
            (FAMILIES["555"], [0], 0, 1),
            (FAMILIES["77"], [0], True, False),
            (FAMILIES["100"], [0], 1, 2),
            (FAMILIES["567"], [[]], True, False),
        ]:
            with self.subTest(family=family):
                record = deepcopy(template)
                record["reviews"] = []
                record["public"].update(
                    entry_point="inert_schema_fixture", signature="inert_schema_fixture(value)"
                )
                record["public"]["domain"] = {"id": family, "description": "Synthetic schema fixture only"}
                inert = 'def inert_schema_fixture(value):\n    raise RuntimeError("must never execute")\n'
                record["evaluator"]["reference"] = inert
                record["evaluator"]["designated_bug"]["source"] = inert
                record["evaluator"]["witness"].update(args=args, expected=expected, buggy_expected=other)
                task = DataTask(record)
                self.assertFalse(task.approved)
                self.assertTrue(task.in_domain(args))
                with self.assertRaisesRegex(ValueError, "Two human"):
                    task.generation_bundle("A")
                record["evaluator"]["witness"]["expected"] = 1 if type(expected) is bool else True
                with self.assertRaisesRegex(ValueError, "result type"):
                    DataTask(record)
