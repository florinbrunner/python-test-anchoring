"""Inert reference planning tests; never execute or collect stored candidate Python."""

import copy
import json
import unittest
from typing import Any
from unittest.mock import patch

from scripts.curation import prepare_development_references as driver
from src.test_anchoring.execution.implementation_registry import parse_registry
from src.test_anchoring.execution.permitted import SuiteRejected, admit_suite
from tests.curation.historical_inputs import retained_inputs


class DevelopmentReferenceTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(retained_inputs())

    def test_original_order_denominators_and_separate_controls(self):
        plan, artifacts, requests = driver.prepared()
        originals = [
            case for item in plan["schedule"] if item["role"] == "original_inputs" for case in item["cases"]
        ]
        controls = [
            case for item in plan["schedule"] if item["role"] == "separate_controls" for case in item["cases"]
        ]
        self.assertEqual(len(originals), 438)
        self.assertEqual(sum(case["classification"] == "proposed_domain" for case in originals), 434)
        self.assertEqual(sum(case["classification"] == "upstream_only" for case in originals), 4)
        self.assertEqual(len(controls), 27)
        self.assertEqual(len(requests), 49)
        for task in driver.TASKS:
            task_cases = [
                case
                for item in plan["schedule"]
                if item["task_id"] == f"Mbpp/{task}" and item["role"] == "original_inputs"
                for case in item["cases"]
            ]
            base, plus = driver.COUNTS[task]
            self.assertEqual(
                [(c["source"], c["source_index"]) for c in task_cases],
                [("base", i) for i in range(base)] + [("plus", i) for i in range(plus)],
            )
            self.assertEqual([c["position"] for c in task_cases], list(range(base + plus)))
            _, upstream = driver.sources(task)
            self.assertEqual([c["args"] for c in task_cases], upstream["base_input"] + upstream["plus_input"])
            self.assertEqual(
                [c["position"] for c in task_cases if c["classification"] == "upstream_only"],
                list(driver.BOOL_POSITIONS[task]),
            )
        self.assertFalse(plan["research_approval"])
        self.assertFalse(plan["execution_authorized"])
        self.assertFalse(plan["build_authorized"])
        for item, request in zip(plan["schedule"], requests, strict=True):
            self.assertLessEqual(len(item["cases"]), 10)
            self.assertEqual(item["suite_sha256"], driver.common.digest(request.suite))
            self.assertEqual(item["implementation_sha256"], driver.common.digest(request.implementation))
            self.assertEqual(artifacts[item["suite_path"]], request.suite)

    def test_independent_oracles_and_work_refusals(self):
        for n, expected in [(0, 0), (1, 0), (2, 6), (3, 30), (5, 210)]:
            self.assertEqual(driver.oracle(555, [n]), expected)
        self.assertEqual(driver.oracle(555, [True]), 0)
        self.assertIs(type(driver.oracle(555, [True])), int)
        for n, expected in [
            (0, True),
            (-22, True),
            (-12, False),
            (11 * 10**30, True),
            (11 * 10**30 + 1, False),
        ]:
            self.assertIs(driver.oracle(77, [n]), expected)
        for n, expected in [(0, 1), (9, 11), (10, 11), (99, 101), (1221, 1331), (1991, 2002)]:
            self.assertEqual(driver.oracle(100, [n]), expected)
        collection_checks: list[tuple[list[Any], bool]] = [
            ([], True),
            ([1, 1.0], True),
            ([2, 1.5], False),
            (["b", "a"], False),
        ]
        for values, expected in collection_checks:
            saved = values[:]
            self.assertIs(driver.oracle(567, [values]), expected)
            self.assertEqual(values, saved)
        for task, args in [
            (555, [109]),
            (555, [-1]),
            (77, [2**129]),
            (100, [45690]),
            (100, [True]),
            (567, [[True]]),
            (567, [[float("nan")]]),
            (567, [[1, "a"]]),
            (567, [[1] * 15]),
        ]:
            with self.subTest(task=task, args=args), self.assertRaises(ValueError):
                driver.oracle(task, args)

    def test_type_requirement_preserved_and_admitted_only_by_bound_curation_route(self):
        plan, _, requests = driver.prepared()
        pending = 0
        for item, request in zip(plan["schedule"], requests, strict=True):
            task = int(item["task_id"].split("/")[1])
            if task in (555, 100):
                pending += 1
                self.assertEqual(request.suite.count(b"assert type(actual) is int"), len(item["cases"]))
                with self.assertRaisesRegex(SuiteRejected, "unapproved direct call"):
                    admit_suite(request.suite, (driver.PUBLIC[task],))
                self.assertEqual(item["admission"], "restricted-curation-int-v1")
            else:
                self.assertNotIn(b"type(", request.suite)
                self.assertEqual(
                    admit_suite(request.suite, (driver.PUBLIC[task],)).predicted_cases, len(item["cases"])
                )
                self.assertIn(b"assert actual is ", request.suite)
        self.assertEqual(pending, 24)

    def test_nonmutation_assertions_preserve_per_element_identity(self):
        cases = [{"source": "control", "source_index": 0, "args": [[1, 1.0]], "expected": True}]
        raw = driver.suite(567, cases)
        self.assertEqual(raw.count(b"issort_list(value)"), 1)
        for line in [
            b"original = value[:]",
            b"assert len(value) == len(original)",
            b"assert value == original",
            b"assert value[0] is original[0]",
            b"assert value[1] is original[1]",
        ]:
            self.assertIn(line, raw)

    def test_large_palindrome_controls_are_separate_literal_expectations(self):
        controls = dict((args[0], expected) for args, expected in driver.controls(100))
        self.assertEqual(controls[10**99], 10**99 + 1)
        self.assertEqual(controls[10**100 - 1], 10**100 + 1)
        self.assertEqual(controls[10**99 + 1], 10**99 + 10**50 + 10**49 + 1)
        with self.assertRaisesRegex(ValueError, "original palindrome-oracle work bound"):
            driver.oracle(100, [10**99])

    def test_changed_source_and_unrelated_syntax_rejection_fail_closed(self):
        with patch.object(driver, "read", return_value=b"{}"):
            with self.assertRaisesRegex(ValueError, "pinned packet/source identity mismatch"):
                driver.sources(555)
        with patch.object(driver, "admit_request_suite", side_effect=SuiteRejected("unexpected syntax")):
            with self.assertRaisesRegex(SuiteRejected, "unexpected syntax"):
                driver.prepared()

    def test_registry_activation_preserves_existing_entries(self):
        plan, artifacts, _ = driver.prepared()
        before = json.loads(driver.read(f"{driver.RECORDS}/registry-before.json"))
        proposed = artifacts[f"{driver.RECORDS}/proposed-registry.json"]
        after = json.loads(proposed)
        self.assertEqual(after["entries"][: len(before["entries"])], before["entries"])
        self.assertEqual(len(parse_registry(proposed)), len(before["entries"]) + 4)
        self.assertEqual(
            [x["public_functions"] for x in after["entries"][-4:]],
            [[driver.PUBLIC[task]] for task in driver.TASKS],
        )
        self.assertEqual(proposed, driver.read("config/sandbox/implementation-registry.json"))
        self.assertEqual(
            plan["current_registry_sha256"],
            driver.common.digest(driver.read("config/sandbox/implementation-registry.json")),
        )

    def test_partial_or_modified_registry_activation_is_refused(self):
        read = driver.read
        old = read(f"{driver.RECORDS}/registry-before.json")
        current = json.loads(read("config/sandbox/implementation-registry.json"))
        partial = copy.deepcopy(current)
        partial["entries"].pop()
        changed = copy.deepcopy(current)
        changed["entries"][-1]["public_functions"] = ["wrong_interface"]
        for raw in (old, driver.common.encoded(partial), driver.common.encoded(changed)):
            with (
                self.subTest(raw=raw),
                patch.object(
                    driver,
                    "read",
                    side_effect=lambda name, raw=raw: (
                        raw if name == "config/sandbox/implementation-registry.json" else read(name)
                    ),
                ),
            ):
                with self.assertRaisesRegex(ValueError, "exact four-reference proposal"):
                    driver.prepared()
        with patch.object(
            driver,
            "read",
            side_effect=lambda name: b"{}" if name.endswith("registry-before.json") else read(name),
        ):
            with self.assertRaisesRegex(ValueError, "pre-activation registry identity changed"):
                driver.prepared()

    def test_plan_and_artifact_tampering_fail_before_execution(self):
        self.assertEqual(driver.verified_plan(), json.loads(driver.read(f"{driver.RECORDS}/plan.json")))
        plan, artifacts, requests = driver.prepared()
        changed = copy.deepcopy(plan)
        changed["schedule"][0]["cases"].reverse()
        with patch.object(driver, "prepared", return_value=(changed, artifacts, requests)):
            with self.assertRaisesRegex(ValueError, "retained preparation plan differs"):
                driver.verified_plan()
        changed_artifacts = dict(artifacts)
        changed_artifacts[next(iter(artifacts))] += b"changed"
        with patch.object(driver, "prepared", return_value=(plan, changed_artifacts, requests)):
            with self.assertRaisesRegex(ValueError, "retained source/suite/registry proposal differs"):
                driver.verified_plan()
        with patch("sys.argv", ["prepare_development_references", "--execute"]):
            with self.assertRaisesRegex(ValueError, "no build or execution"):
                driver.main()


if __name__ == "__main__":
    unittest.main()
