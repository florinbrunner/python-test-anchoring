"""Inert original mapping, positional-oracle and source identity regressions."""

import ast
import copy
import hashlib
import itertools
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from scripts.curation import prepare_reference_batch03 as driver
from src.test_anchoring.execution import curation_types
from src.test_anchoring.execution.implementation_registry import parse_registry
from src.test_anchoring.execution.restricted_image import verify_inputs
from tests.curation.historical_inputs import preparation03_snapshot, retained_batch03_inputs


class ReferenceBatch03Tests(unittest.TestCase):
    def setUp(self):
        self.enterContext(retained_batch03_inputs())

    def test_originals_and_existing_controls_preserve_exact_types_order_and_denominators(self):
        plan, artifacts, requests = driver.prepared()
        self.assertEqual(
            [
                plan[k]
                for k in (
                    "original_input_count",
                    "proposed_domain_input_count",
                    "upstream_only_input_count",
                    "separate_control_count",
                    "request_count",
                )
            ],
            [213, 212, 1, 11, 24],
        )
        self.assertEqual(len(requests), 24)
        for task in driver.TASKS:
            packet, upstream = driver.sources(task)
            rows = [row for row in plan["schedule"] if row["task_id"] == f"Mbpp/{task}"]
            originals = [case for row in rows if row["role"] == "original_inputs" for case in row["cases"]]
            controls = [case for row in rows if row["role"] == "separate_controls" for case in row["cases"]]
            self.assertEqual(
                json.dumps([case["original_args"] for case in originals]),
                json.dumps(upstream["base_input"] + upstream["plus_input"]),
            )
            self.assertEqual(
                json.dumps([case["original_args"] for case in controls]),
                json.dumps([case["args"] for case in packet["hand_derived_checks"]]),
            )
            self.assertEqual([case["position"] for case in originals], list(range(sum(driver.COUNTS[task]))))
            self.assertEqual(
                [(case["source"], case["source_index"]) for case in originals],
                [("base", i) for i in range(driver.COUNTS[task][0])]
                + [("plus", i) for i in range(driver.COUNTS[task][1])],
            )
            self.assertEqual(
                [case["position"] for case in originals if case["classification"] == "upstream_only"],
                [32] if task == 554 else [],
            )
            self.assertTrue(
                all(
                    case["position"] is None and case["classification"] == "separate_control"
                    for case in controls
                )
            )
            if task == 554:
                self.assertEqual(originals[32]["source_index"], 29)
                self.assertTrue(all(value is False for value in originals[32]["original_args"][0]))
                self.assertEqual(originals[32]["expected"], [])
                self.assertIn("human domain review pending", controls[-1]["domain_status"])
        for row, request in zip(plan["schedule"], requests, strict=True):
            self.assertTrue(1 <= len(row["cases"]) <= 10)
            self.assertEqual(artifacts[row["suite_path"]], request.suite)
            self.assertEqual(row["suite_sha256"], driver.common.digest(request.suite))
            functions = [node for node in ast.parse(request.suite).body if isinstance(node, ast.FunctionDef)]
            self.assertEqual(len(functions), len(row["cases"]))
            for case, function in zip(row["cases"], functions, strict=True):
                for mapping in case["runtime_arguments"]:
                    value = ast.literal_eval(mapping["literal"])
                    self.assertEqual(type(value).__name__, mapping["type"])
                    self.assertEqual(
                        json.dumps(value), json.dumps(case["original_args"][mapping["raw_argument_index"]])
                    )
                result = ast.literal_eval(case["expected_literal"])
                self.assertEqual(type(result).__name__, case["return_type"])
                if type(result) is list:
                    self.assertEqual([type(x).__name__ for x in result], case["element_types"])
                self.assertFalse(
                    any(
                        isinstance(node, (ast.For, ast.While, ast.ListComp, ast.GeneratorExp))
                        for node in ast.walk(function)
                    )
                )
                text = ast.unparse(function)
                if row["task_id"] == "Mbpp/554":
                    self.assertIn("assert actual is not argument_0", text)
                    self.assertIn("assert argument_0 == original_0", text)
                    self.assertIn("assert len(argument_0) == len(original_0)", text)
                    for index in range(len(case["original_args"][0])):
                        self.assertIn(f"assert argument_0[{index}] is original_0[{index}]", text)

    def test_bounded_independent_oracles_on_data_only(self):
        for values in itertools.product(range(-3, 4), repeat=3):
            actual = driver.oracle(554, [list(values)])
            self.assertEqual(actual, [value for value in values if value % 2 == 1])
            self.assertTrue(all(type(value) is int for value in actual))
        self.assertEqual(driver.oracle(554, [[False, False, False]]), [])
        self.assertEqual(driver.oracle(554, [[]]), [])
        for length in range(1, 6):
            for letters in itertools.product("ab", repeat=length):
                text = "".join(letters)
                for ch in "abx":
                    first = text.find(ch)
                    last = text.rfind(ch)
                    expected = (
                        text
                        if first < 0
                        else text[:first] + text[first + 1 :]
                        if first == last
                        else text[:first] + text[first + 1 : last] + text[last + 1 :]
                    )
                    self.assertEqual(driver.oracle(11, [text, ch]), expected)
        for text, ch, expected in [
            ("🙂a🙂b🙂", "🙂", "a🙂b"),
            ("a\u0301a\u0301", "\u0301", "aa"),
            ("x", "x", ""),
        ]:
            self.assertEqual(driver.oracle(11, [text, ch]), expected)

    def test_invalid_data_bounds_and_source_tampering_refused(self):
        for task, args in [
            (554, [[True]]),
            (554, [[False]]),
            (554, [[False, 0, False]]),
            (554, [[1.0]]),
            (554, [[1 << 129]]),
            (554, [[1] * 101]),
            (554, [(1,)]),
            (11, ["", "a"]),
            (11, ["abc", ""]),
            (11, ["abc", "ab"]),
            (11, ["a" * 10001, "a"]),
            (11, [b"a", "a"]),
            (999, [1]),
        ]:
            with self.subTest(task=task, args=args), self.assertRaises(ValueError):
                driver.oracle(task, args)
        with (
            patch.object(driver, "read", return_value=b"{}"),
            self.assertRaisesRegex(ValueError, "pinned source"),
        ):
            driver.sources(554)
        with self.assertRaisesRegex(ValueError, "Boolean position"):
            driver.case_record(554, [[False, False, False]], "plus", 0, 3)

    def test_preparation_preserves_active_inputs_and_prior_admission_identities(self):
        plan, artifacts, _ = driver.prepared()
        pending = json.loads(artifacts[f"{driver.RECORDS}/pending-build-inputs.json"])
        self.assertIsNone(pending["image_id"])
        for record in (plan, pending):
            self.assertFalse(record["build_authorized"])
            self.assertFalse(record["execution_authorized"])
        self.assertFalse(plan["research_approval"])
        self.assertEqual(plan["human_reference_reviews"], [])
        self.assertIn("PENDING", plan["human_domain_review"])
        self.assertEqual(
            pending["current_source_inputs_sha256"],
            {name: driver.common.digest(raw) for name, raw in preparation03_snapshot().items()},
        )
        self.assertEqual(
            [
                name
                for name, identity in pending["current_source_inputs_sha256"].items()
                if pending["prospective_source_inputs_sha256"][name] != identity
            ],
            ["config/sandbox/implementation-registry.json"],
        )
        current = json.loads(driver.read("config/sandbox/implementation-registry.json"))
        proposal = artifacts[f"{driver.RECORDS}/proposed-registry.json"]
        self.assertEqual(json.loads(proposal)["entries"][:-2], current["entries"])
        self.assertEqual(len(parse_registry(proposal)), len(current["entries"]) + 2)
        with self.assertRaisesRegex(ValueError, "image/source identity mismatch"):
            verify_inputs(json.loads(driver.read("config/sandbox/reusable-image.json")))
        history = json.loads(driver.read(f"{driver.RECORDS}/historical-sources.json"))
        old = history["sources"]["src/test_anchoring/execution/curation_types.py"]
        tree = ast.parse(old)
        assignments = {
            node.target.id: ast.literal_eval(node.value)
            for node in tree.body
            if isinstance(node, ast.AnnAssign)
            and node.value is not None
            and isinstance(node.target, ast.Name)
            and node.target.id in {"AUTHORIZATIONS", "BATCH02_AUTHORIZATIONS"}
        }
        self.assertEqual(assignments["AUTHORIZATIONS"], curation_types.AUTHORIZATIONS)
        self.assertEqual(assignments["BATCH02_AUTHORIZATIONS"], curation_types.BATCH02_AUTHORIZATIONS)
        image = json.loads(driver.read("config/sandbox/reusable-image.json"))
        self.assertEqual(
            hashlib.sha256(old.encode()).hexdigest(),
            image["inputs_sha256"]["src/test_anchoring/execution/curation_types.py"],
        )

    def test_retained_plan_determinism_and_modified_artifact_refusal(self):
        self.assertEqual(driver.verified_plan()["request_count"], 24)
        code = (
            "from scripts.curation.prepare_reference_batch03 import verified_plan,common\n"
            "from tests.curation.historical_inputs import retained_batch03_inputs\n"
            "with retained_batch03_inputs():\n"
            "    print(common.digest(common.encoded(verified_plan())))\n"
        )
        observed = [
            subprocess.check_output(
                [sys.executable, "-c", code], cwd=driver.ROOT, env=dict(os.environ, PYTHONHASHSEED=seed)
            )
            for seed in ("1", "2")
        ]
        self.assertEqual(observed[0], observed[1])
        original = driver.read
        for target in (f"{driver.RECORDS}/plan.json", f"{driver.FIXTURES}/mbpp-554-suite-00.py.txt"):
            with (
                patch.object(
                    driver,
                    "read",
                    side_effect=lambda name, target=target: (
                        original(name) + b" " if name == target else original(name)
                    ),
                ),
                self.assertRaisesRegex(ValueError, "differs"),
            ):
                driver.verified_plan()
        _, upstream = driver.sources(554)
        changed = copy.deepcopy(upstream)
        changed["plus_input"][29] = [[0, 0, 0]]
        with self.assertRaisesRegex(ValueError, "Boolean position"):
            driver.cases(554, changed)


if __name__ == "__main__":
    unittest.main()
