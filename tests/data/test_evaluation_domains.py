"""Trusted predicates and inert records only; candidate Python is never parsed."""

import json
import math
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any
from unittest.mock import patch

from src.test_anchoring.data import contracts, evaluation_contracts, evaluation_domains
from src.test_anchoring.data import domains as legacy_domains
from src.test_anchoring.data.domains import LEGACY_DOMAIN, TUPLE_DOMAIN
from src.test_anchoring.data.evaluation_domains import (
    accepts_input,
    accepts_output,
    decode_witness,
    encode_witness,
)
from src.test_anchoring.execution.permitted import validate_public_functions


class EvaluationDomainTests(unittest.TestCase):
    def test_decimal_guards_do_not_become_semantic_domain_caps(self):
        huge = 10**5000
        self.assertTrue(accepts_input("evaluation_decimal_natural_boolean_v1", [huge]))
        self.assertTrue(accepts_input("evaluation_positive_integer_tuple_to_integer_v1", [(huge,)]))
        self.assertFalse(accepts_input("evaluation_decimal_natural_boolean_v1", [True]))
        self.assertFalse(accepts_input("evaluation_positive_integer_tuple_to_integer_v1", [(0,)]))

    def test_exception_witness_is_private_exact_and_fails_closed(self):
        root = Path(__file__).resolve().parents[2]
        fixture = json.loads((root / "records/curation/mbpp-4-development.json").read_text())
        fixture["reviews"] = []
        fixture["evaluator"]["reference"] = "trusted inert fixture reference"
        fixture["evaluator"]["designated_bug"]["source"] = "trusted inert fixture defect"
        witness = fixture["evaluator"]["witness"]
        witness.pop("buggy_expected")
        witness["buggy_exception"] = "IndexError"
        legacy = deepcopy(fixture)
        fixture["public"]["task_id"] = "inert-exception-fixture"
        fixture["evaluator"]["exposed_task_ids"] = [fixture["public"]["task_id"]]
        fixture["public"]["split"] = "evaluation"
        fixture["public"]["domain"]["id"] = "evaluation_integer_to_integer_v1"
        witness["args"] = [1]
        witness["expected"] = 7
        with (
            patch.object(contracts, "source"),
            patch.object(evaluation_contracts, "source"),
            patch("ast.parse", side_effect=AssertionError("No candidate AST parsing")),
            patch("builtins.compile", side_effect=AssertionError("No candidate compilation")),
        ):
            with self.assertRaises(ValueError):
                contracts.DataTask(legacy)
            legacy["public"]["split"] = "evaluation"
            with self.assertRaises(ValueError):
                contracts.DataTask(legacy)
            development = deepcopy(fixture)
            development["public"]["split"] = "development"
            with self.assertRaises(ValueError):
                evaluation_contracts.EvaluationDataTask(development)
            for name in evaluation_contracts.BUGGY_WITNESS_EXCEPTIONS:
                witness["buggy_exception"] = name
                task = evaluation_contracts.EvaluationDataTask(fixture)
                self.assertFalse(task.approved)
                self.assertNotIn("witness", task.generation_bundle("A", preparation=True))
                with self.assertRaisesRegex(ValueError, "Two human"):
                    task.generation_bundle("B")
            invalid_exceptions: list[Any] = [
                "Exception",
                "SystemExit",
                "MemoryError",
                "TimeoutError",
                "x.IndexError",
                {},
                None,
            ]
            for invalid in invalid_exceptions:
                malformed = deepcopy(fixture)
                malformed["evaluator"]["witness"]["buggy_exception"] = invalid
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    evaluation_contracts.EvaluationDataTask(malformed)
            for change in (
                {"buggy_expected": [5, 1]},
                {"expected": "wrong reference result type"},
                {"args": [[1], 2]},
            ):
                malformed = deepcopy(fixture)
                malformed["evaluator"]["witness"].update(change)
                with self.subTest(change=change), self.assertRaises(ValueError):
                    evaluation_contracts.EvaluationDataTask(malformed)

    def test_actual_materials_pass_data_only_contract_checks(self):
        root = Path(__file__).resolve().parents[2]
        base = root / "records/curation/evaluation-v1"
        decisions = json.loads((base / "decisions.json").read_text())
        retained = [row for row in decisions if row["disposition"] == "retain"]
        observed_sources = []

        def inert_source(value, entry_point, displayed=False):
            self.assertIs(type(value), str)
            self.assertTrue(value.strip())
            observed_sources.append((entry_point, displayed))

        def declarations(text):
            return [line.strip() for line in text.splitlines() if line.lstrip().startswith("def ")]

        with (
            patch.object(evaluation_contracts, "source", side_effect=inert_source),
            patch("ast.parse", side_effect=AssertionError("No candidate AST parsing")),
            patch("builtins.compile", side_effect=AssertionError("No candidate compilation")),
        ):
            for row in retained:
                with self.subTest(task=row["task_id"]):
                    raw = json.loads((root / row["material_path"]).read_text())
                    task = evaluation_contracts.EvaluationDataTask(raw)
                    validate_public_functions((raw["public"]["entry_point"],))
                    self.assertFalse(task.approved)
                    self.assertEqual(task.evaluator_bundle()["reviews"], [])
                    source_path = base / "sources" / f"mbpp-{row['task_id'].split('/')[1]}-upstream.json"
                    original = json.loads(source_path.read_text())["canonical_solution"]
                    self.assertEqual(raw["evaluator"]["reference"], original)
                    self.assertEqual(
                        declarations(original), declarations(raw["evaluator"]["designated_bug"]["source"])
                    )
                    with self.assertRaisesRegex(ValueError, "Two human"):
                        task.generation_bundle("B")
                    self.assertNotIn("reference", task.generation_bundle("A", preparation=True))
        self.assertEqual(len(observed_sources), len(retained) * 2)

    def test_boolean_integer_and_relational_boundaries(self):
        sorting = "evaluation_numeric_key_tuple_records_to_records_v1"
        minimum = "evaluation_numeric_key_records_to_json_v1"
        self.assertTrue(accepts_input(sorting, [[]]))
        self.assertTrue(accepts_output(sorting, []))
        self.assertFalse(accepts_input(minimum, [[]]))
        self.assertTrue(accepts_input(sorting, [[("topic", 1)]]))
        self.assertTrue(accepts_input(minimum, [[("topic", 1)]]))
        self.assertTrue(accepts_input("evaluation_integer_pair_v1", [-3, 0]))
        self.assertFalse(accepts_input("evaluation_integer_pair_v1", [True, 0]))
        self.assertFalse(accepts_input("evaluation_integer_division_v1", [1, 0]))
        self.assertTrue(accepts_input("evaluation_json_list_position_v1", [[1, 2], 2]))
        self.assertFalse(accepts_input("evaluation_json_list_position_v1", [[1, 2], 0]))
        self.assertFalse(accepts_input("evaluation_json_list_position_v1", [[1, 2], True]))
        self.assertTrue(accepts_input("evaluation_json_list_split_position_v1", [[], 0]))
        self.assertFalse(accepts_input("evaluation_json_list_split_position_v1", [[], 1]))
        majority = "evaluation_sorted_numeric_list_length_value_v1"
        self.assertTrue(accepts_input(majority, [[1, 2], 2, 1.0]))
        self.assertFalse(accepts_input(majority, [[1, 2], 3, 1]))
        self.assertFalse(accepts_input(majority, [[2, 1], 2, 1]))
        self.assertFalse(accepts_input("evaluation_biparity_numeric_list_v1", [[1, 3]]))
        self.assertTrue(accepts_input("evaluation_biparity_numeric_list_v1", [[2.0, -3]]))
        self.assertFalse(accepts_input("evaluation_biparity_numeric_list_v1", [[2, 1.5]]))

    def test_numeric_refusals_and_output_types(self):
        domain = "evaluation_numeric_list_to_number_v1"
        self.assertTrue(accepts_input(domain, [[-1, 2.0]]))
        for value in (math.inf, -math.inf, math.nan, True, "2"):
            with self.subTest(value=value):
                self.assertFalse(accepts_input(domain, [[value]]))
        self.assertTrue(accepts_output("evaluation_integer_division_v1", 2))
        self.assertTrue(accepts_output("evaluation_integer_division_v1", 2.5))
        self.assertFalse(accepts_output("evaluation_integer_division_v1", True))
        for value in (math.inf, -math.inf, math.nan):
            self.assertFalse(accepts_output("evaluation_integer_division_v1", value))
            self.assertFalse(accepts_output("evaluation_integer_to_float_v1", value))
        self.assertFalse(accepts_output("evaluation_natural_integer_v1", 2.0))
        self.assertTrue(accepts_output("evaluation_string_to_optional_character_v1", None))
        self.assertFalse(accepts_output("evaluation_string_to_optional_character_v1", "two"))

    def test_tuple_dictionary_and_signed_zero_roundtrip(self):
        domain = "evaluation_numeric_tuple_pair_to_tuple_v1"
        tagged = [{"tuple": [1, -0.0]}, {"tuple": [2]}]
        decoded = decode_witness(tagged, arguments=True)
        self.assertEqual([type(v) for v in decoded], [tuple, tuple])
        self.assertEqual(math.copysign(1, decoded[0][1]), -1)
        self.assertTrue(accepts_input(domain, decoded))
        self.assertFalse(accepts_input(domain, [[1], [2]]))
        self.assertEqual(encode_witness(decoded, arguments=True), tagged)
        mapping_domain = "evaluation_adjacent_tuple_to_dictionary_v1"
        mapping = {1: [2, {"tuple": "literal field"}], "1": None}
        encoded = encode_witness(mapping)
        self.assertEqual(set(encoded), {"dict"})
        restored = decode_witness(encoded)
        self.assertEqual(restored, mapping)
        self.assertEqual([type(k) for k in restored], [int, str])
        self.assertTrue(accepts_output(mapping_domain, restored))
        counts_domain = "evaluation_primitive_sublists_to_tuple_counts_v1"
        tuple_keys = {(1, 2): 3, ("a",): 1}
        self.assertTrue(accepts_output(counts_domain, tuple_keys))
        self.assertEqual(decode_witness(encode_witness(tuple_keys)), tuple_keys)
        set_domain = "evaluation_tuple_list_pair_to_tuple_set_v1"
        actual_set = {(1, 2), (3.0, 4)}
        self.assertTrue(accepts_output(set_domain, actual_set))
        roundtrip_set = decode_witness(encode_witness(actual_set))
        self.assertIs(type(roundtrip_set), set)
        self.assertTrue(all(type(v) is tuple for v in roundtrip_set))
        self.assertEqual(roundtrip_set, actual_set)

    def test_transport_refusals_and_cycles(self):
        domain = "evaluation_json_list_to_tuple_v1"
        bad = [
            {"tuple": "not a list"},
            {"dict": [[1]]},
            {"dict": [[[1], 2]]},
            {"dict": [[1, "a"], [True, "b"]]},
            {"set": [1, True]},
            {"set": [{"dict": []}]},
            math.nan,
            2**4097,
            [0] * 4096,
        ]
        for value in bad:
            with self.subTest(value_type=type(value)), self.assertRaises(ValueError):
                decode_witness(value)
        cycle: list[Any] = []
        cycle.append(cycle)
        with self.assertRaises(ValueError):
            encode_witness(cycle)
        with self.assertRaises(ValueError):
            decode_witness(cycle)
        self.assertFalse(accepts_input(domain, [cycle]))
        with self.assertRaises(ValueError):
            encode_witness([1, 2, 3, 4], arguments=True)
        with self.assertRaises(ValueError):
            decode_witness((), arguments=True)

    def test_semantic_domains_do_not_inherit_transport_limits(self):
        domain = "evaluation_json_list_to_tuple_v1"
        wide = [0] * 5000
        self.assertTrue(accepts_input(domain, [wide]))
        with self.assertRaises(ValueError):
            encode_witness(wide)
        deep: Any = 1
        for _ in range(40):
            deep = [deep]
        self.assertTrue(accepts_input(domain, [deep]))
        with self.assertRaises(ValueError):
            encode_witness(deep)
        shared = [1]
        self.assertTrue(accepts_input(domain, [[shared, shared]]))
        self.assertTrue(accepts_input("evaluation_nonempty_string_to_integer_v1", ["a" * 10001]))
        self.assertTrue(accepts_input("evaluation_positive_integer_to_integer_v1", [2_000_001]))
        self.assertTrue(accepts_input("evaluation_natural_to_dictionary_list_v1", [10_001]))

    def test_historical_routes_and_unknown_ids(self):
        self.assertEqual(legacy_domains.decode_witness(TUPLE_DOMAIN, {"tuple": [1, 2]}), (1, 2))
        self.assertTrue(legacy_domains.accepts_input(LEGACY_DOMAIN, [[1, 2], 1]))
        self.assertFalse(legacy_domains.accepts_input(LEGACY_DOMAIN, [[1, 2], True]))
        self.assertFalse(accepts_output("evaluation_json_list_to_tuple_v1", [1, 2]))
        with self.assertRaises(ValueError):
            accepts_input("evaluation_unknown_v1", [1])
        with self.assertRaises(ValueError):
            evaluation_domains.accepts_output("evaluation_unknown_v1", 1)
