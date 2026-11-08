"""Inert schema, AST and independent arithmetic checks; stored Python stays data."""

import ast
import copy
import hashlib
import itertools
import json
import os
import subprocess
import sys
import unittest
from typing import Any
from unittest.mock import patch

from scripts.curation import prepare_reference_batch02 as driver
from src.test_anchoring.execution.implementation_registry import parse_registry
from src.test_anchoring.execution.restricted_image import verify_inputs
from tests.curation.historical_inputs import batch02_snapshot, retained_inputs


class ReferenceBatch02Tests(unittest.TestCase):
    def setUp(self):
        self.enterContext(retained_inputs())

    def test_exact_original_order_mapping_and_separate_denominators(self):
        plan, artifacts, requests = driver.prepared()
        self.assertEqual(
            (
                plan["original_input_count"],
                plan["proposed_domain_input_count"],
                plan["upstream_only_input_count"],
            ),
            (432, 430, 2),
        )
        self.assertEqual((len(requests), plan["separate_control_count"]), (49, 27))
        originals: list[dict[str, Any]] = []
        controls: list[dict[str, Any]] = []
        for task in driver.TASKS:
            _, upstream = driver.sources(task)
            task_cases = [
                c
                for item in plan["schedule"]
                if item["task_id"] == f"Mbpp/{task}" and item["role"] == "original_inputs"
                for c in item["cases"]
            ]
            original = upstream["base_input"] + upstream["plus_input"]
            self.assertEqual(json.dumps([c["original_args"] for c in task_cases]), json.dumps(original))
            self.assertEqual([c["position"] for c in task_cases], list(range(len(original))))
            base, plus = driver.COUNTS[task]
            self.assertEqual(
                [(c["source"], c["source_index"]) for c in task_cases],
                [("base", i) for i in range(base)] + [("plus", i) for i in range(plus)],
            )
            self.assertEqual(
                [c["position"] for c in task_cases if c["classification"] == "upstream_only"],
                [58, 90] if task == 429 else [],
            )
        for item, request in zip(plan["schedule"], requests, strict=True):
            self.assertTrue(1 <= len(item["cases"]) <= 10)
            (originals if item["role"] == "original_inputs" else controls).extend(item["cases"])
            self.assertEqual(artifacts[item["suite_path"]], request.suite)
            self.assertEqual(item["suite_sha256"], driver.common.digest(request.suite))
            self.assertEqual(item["implementation_sha256"], driver.common.digest(request.implementation))
            task = int(item["task_id"].split("/")[1])
            functions = [node for node in ast.parse(request.suite).body if isinstance(node, ast.FunctionDef)]
            self.assertEqual(len(functions), len(item["cases"]))
            for case, function in zip(item["cases"], functions, strict=True):
                calls = [
                    node
                    for node in ast.walk(function)
                    if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == driver.PUBLIC[task]
                ]
                self.assertEqual(len(calls), 1)
                self.assertFalse(
                    any(
                        isinstance(node, (ast.For, ast.While, ast.ListComp, ast.GeneratorExp))
                        for node in ast.walk(function)
                    )
                )
                for argument in case["runtime_arguments"]:
                    value = ast.literal_eval(argument["literal"])
                    self.assertEqual(type(value).__name__, argument["type"])
                    raw = case["original_args"][argument["raw_argument_index"]]
                    self.assertEqual(
                        json.dumps(list(value) if type(value) is tuple else value), json.dumps(raw)
                    )
                    self.assertEqual(type(value) is tuple, task == 429)
                expected = ast.literal_eval(case["expected_literal"])
                self.assertEqual(type(expected).__name__, case["return_type"])
                if type(expected) in (tuple, list):
                    self.assertEqual([type(x).__name__ for x in expected], case["element_types"])
        self.assertEqual((len(originals), len(controls)), (432, 27))
        self.assertTrue(all(case["position"] is None for case in controls))
        excluded = [c for c in originals if c["classification"] == "upstream_only"]
        self.assertEqual([c["element_types"] for c in excluded], [["bool"], ["bool"]])
        self.assertEqual([c["expected_literal"] for c in excluded], ["(False,)", "(False,)"])

    def test_independent_bounded_math_and_stable_numeric_types(self):
        for x, y in itertools.product(range(-8, 9), repeat=2):
            self.assertEqual(driver.oracle(429, [[x], [y]]), (x & y,))
        for x, y in itertools.product((False, True), repeat=2):
            expected = driver.oracle(429, [[x], [y]])
            self.assertIs(type(expected[0]), bool)
            self.assertIs(expected[0], x and y)
        for digits in itertools.product(range(3), repeat=3):
            expected_number = max(int("".join(map(str, order))) for order in itertools.permutations(digits))
            self.assertEqual(driver.oracle(57, [list(digits)]), expected_number)
        self.assertEqual(driver.oracle(57, [[9] * 100]), 10**100 - 1)
        for text, result in [("", ""), ("ab", "a"), ("abc", "ac"), ("é🙂x", "éx"), ("a\u0301b", "ab")]:
            self.assertEqual(driver.oracle(226, [text]), result)
        factors: list[list[int | float]] = [[True, False], [1, 1.0], [-0.0, 0], [-2.0, 1.5], []]
        for first, second in itertools.product(factors, repeat=2):
            products = sorted([x * y for x in first for y in second], reverse=True)
            for count in range(len(products) + 1):
                expected = products[:count]
                actual = driver.oracle(308, [first, second, count])
                self.assertEqual(actual, expected)
                self.assertEqual([type(x) for x in actual], [type(x) for x in expected])
        self.assertEqual(driver.oracle(308, [[True], [True], True]), [1])
        self.assertIs(type(driver.oracle(308, [[True], [True], True])[0]), int)
        self.assertEqual(
            [type(x).__name__ for x in driver.oracle(308, [[1, 1.0], [1.0, 1], 4])],
            ["float", "int", "float", "float"],
        )

    def test_refuses_invalid_data_and_finite_work_overruns(self):
        for task, args in [
            (429, [[1], []]),
            (429, [[[1]], [[1]]]),
            (429, [[1 << 129], [1]]),
            (429, [[1] * 101, [1] * 101]),
            (57, [[]]),
            (57, [[True]]),
            (57, [[10]]),
            (57, [[1] * 101]),
            (226, [b"abc"]),
            (226, ["a" * 10001]),
            (308, [[1], [1], 2]),
            (308, [[1], [1], 1.0]),
            (308, [[float("nan")], [1], 1]),
            (308, [[float("inf")], [1], 1]),
            (308, [[1000001], [1], 1]),
            (308, [[1] * 101, [1], 1]),
        ]:
            with self.subTest(task=task, args=args), self.assertRaises(ValueError):
                driver.oracle(task, args)
        with (
            patch.object(driver, "read", return_value=b"{}"),
            self.assertRaisesRegex(ValueError, "pinned source"),
        ):
            driver.sources(429)

    def test_mutation_assertions_and_literal_mapping_are_explicit(self):
        examples: list[tuple[int, list[Any]]] = [
            (429, [[1], [2]]),
            (57, [[2, 1, 2]]),
            (308, [[True, 1.0], [2], True]),
        ]
        for task, args in examples:
            case = driver.case_record(task, args, "control", 0, None)
            raw = driver.suite(task, [case]).decode()
            if task == 429:
                self.assertIn("argument_0 = (1,)", raw)
                self.assertIn("argument_1 = (2,)", raw)
            if task == 57:
                self.assertIn("sorted(argument_0) == sorted(original_0)", raw)
                self.assertNotIn("assert argument_0 == original_0", raw)
                self.assertIn("assert type(digit_0) is int", raw)
            else:
                self.assertIn("assert argument_0[0] is original_0[0]", raw)
                self.assertIn("assert argument_0 == original_0", raw)
                self.assertIn("assert len(argument_0) == len(original_0)", raw)

    def test_pending_source_identity_and_historical_refusal(self):
        plan, artifacts, _ = driver.prepared()
        pending = json.loads(artifacts[f"{driver.RECORDS}/pending-build-inputs.json"])
        self.assertIsNone(pending["image_id"])
        for record in (plan, pending):
            self.assertFalse(record["build_authorized"])
            self.assertFalse(record["execution_authorized"])
        self.assertIn("PENDING", plan["mbpp429_human_review"])
        self.assertFalse(plan["research_approval"])
        self.assertEqual(
            pending["current_source_inputs_sha256"],
            {name: driver.common.digest(raw) for name, raw in batch02_snapshot().items()},
        )
        differences = [
            name
            for name, identity in pending["current_source_inputs_sha256"].items()
            if pending["prospective_source_inputs_sha256"][name] != identity
        ]
        self.assertEqual(differences, ["config/sandbox/implementation-registry.json"])
        current = json.loads(driver.read("config/sandbox/implementation-registry.json"))
        proposed_raw = artifacts[f"{driver.RECORDS}/proposed-registry.json"]
        proposed = json.loads(proposed_raw)
        self.assertEqual(proposed["entries"][:-4], current["entries"])
        self.assertEqual(len(parse_registry(proposed_raw)), len(current["entries"]) + 4)
        with self.assertRaisesRegex(ValueError, "image/source identity mismatch"):
            verify_inputs(json.loads(driver.read("config/sandbox/reusable-image.json")))
        archive = json.loads(driver.read(f"{driver.RECORDS}/historical-sources.json"))
        historical = json.loads(driver.read("config/sandbox/reusable-image.json"))["inputs_sha256"]
        for name, source in archive["sources"].items():
            self.assertEqual(hashlib.sha256(source.encode()).hexdigest(), historical[name])
            self.assertNotEqual(source.encode(), batch02_snapshot()[name])

    def test_retained_identity_is_deterministic_and_tampering_refused(self):
        self.assertEqual(driver.verified_plan()["request_count"], 49)
        code = "from scripts.curation.reference_batch02_baseline import verified_master,common; print(common.digest(common.encoded(verified_master()[0])))"
        identities = [
            subprocess.check_output(
                [sys.executable, "-c", code], cwd=driver.ROOT, env=dict(os.environ, PYTHONHASHSEED=seed)
            )
            for seed in ("1", "2")
        ]
        self.assertEqual(identities[0], identities[1])
        plan, artifacts, requests = driver.prepared()
        changed = copy.deepcopy(plan)
        changed["schedule"][0]["cases"].reverse()
        with (
            patch.object(driver, "prepared", return_value=(changed, artifacts, requests)),
            self.assertRaisesRegex(ValueError, "plan differs"),
        ):
            driver.verified_plan()
        for name in (next(iter(artifacts)), f"{driver.RECORDS}/pending-build-inputs.json"):
            changed_artifacts = dict(artifacts)
            changed_artifacts[name] += b" "
            with (
                patch.object(driver, "prepared", return_value=(plan, changed_artifacts, requests)),
                self.assertRaisesRegex(ValueError, "artifact differs"),
            ):
                driver.verified_plan()
        with (
            patch("sys.argv", ["prepare_reference_batch02", "--execute"]),
            self.assertRaisesRegex(ValueError, "preparation only"),
        ):
            driver.main()


if __name__ == "__main__":
    unittest.main()
