"""Pure-data plan, provenance, oracle and refusal checks; no retained Python parsing."""

import copy
import itertools
import json
import math
import os
import subprocess
import sys
import unittest
from typing import Any
from unittest.mock import patch

from scripts.curation import prepare_reference_batch04 as driver


def partition_count(n):
    """Enumerate restricted-growth strings: canonical labelled-set partitions."""
    if n == 0:
        return 1

    def extensions(prefix):
        if len(prefix) == n:
            return 1
        return sum(extensions(prefix + [label]) for label in range(max(prefix) + 2))

    return extensions([0])


class ReferenceBatch04Tests(unittest.TestCase):
    def test_all_originals_preserve_order_types_duplicates_and_partition(self):
        master, artifacts = driver.prepared()
        self.assertEqual(
            [
                master[k]
                for k in (
                    "original_input_count",
                    "proposed_domain_input_count",
                    "upstream_only_input_count",
                    "separate_control_count",
                    "request_count",
                )
            ],
            [903, 896, 7, 69, 143],
        )
        for row in master["plans"]:
            task = int(row["task_id"].split("/")[1])
            packet, upstream = driver.sources(task)
            plan = json.loads(artifacts[row["plan_path"]])
            originals = [
                case
                for request in plan["schedule"]
                if request["role"] == "original_inputs"
                for case in request["cases"]
            ]
            controls = [
                case
                for request in plan["schedule"]
                if request["role"] == "separate_controls"
                for case in request["cases"]
            ]
            expected = upstream["base_input"] + upstream["plus_input"]
            self.assertEqual(
                driver.encoded([case["original_args"] for case in originals]), driver.encoded(expected)
            )
            self.assertEqual([case["position"] for case in originals], list(range(driver.COUNTS[task])))
            self.assertEqual(
                [(case["origin"], case["source_index"]) for case in originals],
                [("base", i) for i in range(3)] + [("plus", i) for i in range(driver.COUNTS[task] - 3)],
            )
            self.assertEqual(
                [case["position"] for case in originals if case["classification"] == "upstream_only"],
                list(driver.OUTSIDE.get(task, ())),
            )
            for case in originals:
                self.assertEqual(case["argument_literals"], [repr(v) for v in case["original_args"]])
            self.assertEqual(
                driver.encoded(
                    [case["original_args"] for case in controls[: len(packet["hand_derived_checks"])]]
                ),
                driver.encoded([c["args"] for c in packet["hand_derived_checks"]]),
            )
            self.assertEqual(artifacts[plan["reference_path"]], upstream["canonical_solution"].encode())
            self.assertEqual(
                [r["request_index"] for r in plan["schedule"]], list(range(row["request_count"]))
            )
            for request in plan["schedule"]:
                raw = artifacts[request["suite_path"]]
                self.assertEqual(request["suite_sha256"], driver.digest(raw))
                self.assertLessEqual(len(raw), 131072)
                self.assertTrue(1 <= len(request["cases"]) <= (1 if task == 389 else 10))
                self.assertEqual(raw.count(b"\ndef test_"), len(request["cases"]))
                self.assertEqual(raw, driver.suite(task, request["cases"]))
            self.assertEqual(plan["human_reference_reviews"], [])
            self.assertEqual(plan["execution_evidence"], [])
            for key in ("research_approval", "execution_authorized", "build_authorized"):
                self.assertIs(plan[key], False)
            self.assertEqual(plan["resources"]["wall_seconds_including_collection"], 10)
            self.assertEqual(plan["resources"]["memory_bytes"], 268435456)
            self.assertEqual(plan["resources"]["automatic_retries"], 0)
            self.assertIn("unmeasured", " ".join(plan["pre_execution_gates"]))
        self.assertEqual(driver.verified_plan(), master)

    def test_bell_partitions_and_doubling_exhaustive_controls(self):
        for n in range(7):
            self.assertEqual(driver.oracle(608, [n]), partition_count(n))
        for m in range(1, 7):
            for n in range(1, 5):
                count = sum(
                    all(values[i] >= 2 * values[i - 1] for i in range(1, n))
                    for values in itertools.product(range(1, m + 1), repeat=n)
                )
                self.assertEqual(driver.oracle(239, [m, n]), count)
        self.assertEqual(driver.oracle(239, [202, 202]), 0)

    def test_lucas_independent_small_fixtures_and_source_cost(self):
        self.assertEqual(
            [driver.oracle(389, [n]) for n in range(11)], [2, 1, 3, 4, 7, 11, 18, 29, 47, 76, 123]
        )
        a = b = 1
        for _ in range(2, 34):
            a, b = b, 1 + a + b
        self.assertEqual(b, 11405773)
        self.assertIn("depth bound n+1=34", driver.STRATEGIES[389])

    def test_subtraction_independent_binary64_types_signs_and_nonmutation(self):
        fixtures = [
            (
                [-0.0, 0.0, -0.0, 0.0],
                [0.0, -0.0, -0.0, 0.0],
                ["-0x0.0p+0", "0x0.0p+0", "0x0.0p+0", "0x0.0p+0"],
            ),
            ([0, -0.0, 1.0, -1.0], [0.0, 0, 1, -1], ["0x0.0p+0", "-0x0.0p+0", "0x0.0p+0", "0x0.0p+0"]),
            (
                [0.1, 1000000, 5.0],
                [0.2, 0.5, 2],
                ["-0x1.999999999999ap-4", "0x1.e847f00000000p+19", "0x1.8000000000000p+1"],
            ),
        ]
        for left, right, expected in fixtures:
            args = [left, right]
            before = repr(args)
            actual = driver.oracle(282, args)
            self.assertEqual([v.hex() for v in actual], expected)
            self.assertTrue(all(type(v) is float for v in actual))
            self.assertEqual(repr(args), before)
            case = driver.case_record(282, args, "control", 0, None)
            raw = driver.suite(282, [case]).decode()
            self.assertIn("assert actual is not argument_0", raw)
            self.assertIn("assert actual is not argument_1", raw)
            for value in expected:
                self.assertIn(value, raw)
        self.assertEqual(driver.oracle(282, [[7, 7, -2], [3, 2, 5]]), [4, 5, -7])
        self.assertTrue(all(type(x) is int for x in driver.oracle(282, [[1], [1]])))
        for integer in (-1000000, -1, 0, 1, 1000000):
            self.assertEqual(float(integer).as_integer_ratio(), (integer, 1))

    def test_literal_translation_counterexamples_heap_parity_and_interval(self):
        for left in range(9):
            for right in range(left, 10):
                self.assertEqual(
                    driver.oracle(797, [left, right]),
                    sum(range(left if left % 2 else left + 1, right + 1, 2)),
                )
        self.assertEqual(driver.oracle(732, ["\u00a0\t\n ,.:🙂"]), "\u00a0\t\n::::🙂")
        for args, expected in [
            ([[], [False, True]], True),
            ([[[1], [True]], [1]], True),
            ([[[1], [0]], [1]], False),
            ([[0.0, -0.0], -0.0], True),
            ([[False, True], False], False),
        ]:
            before = copy.deepcopy(args)
            self.assertIs(driver.oracle(284, args), expected)
            self.assertEqual(repr(before), repr(args))
            self.assertIs(type(driver.oracle(284, args)), bool)
        for values, expected in [
            ([], True),
            ([1, 2], True),
            ([1, 3, 2, 0], False),
            ([1, 2, 3, 4, 0], False),
            ([-3, -3, -1], True),
        ]:
            self.assertIs(driver.oracle(751, [values]), expected)
        self.assertEqual(driver.oracle(807, [[2, -4, -7, 9, -7]]), -7)
        raw = driver.suite(284, [driver.case_record(284, [[[1], [True]], [1]], "control", 0, None)]).decode()
        self.assertIn("assert argument_0[0] is original_list_1", raw)
        self.assertIn("assert type(argument_0[1][0]) is bool", raw)

    def test_type_bounds_boolean_positions_and_tampering_refused(self):
        for task, args in [
            (608, [True]),
            (608, [109]),
            (389, [34]),
            (239, [0, 1]),
            (797, [1, 0]),
            (797, [False, True]),
            (282, [[True], [0]]),
            (282, [[1], []]),
            (282, [[math.inf], [0]]),
            (732, ["x" * 4097]),
            (751, [[False]]),
            (807, [[]]),
            (807, [[2]]),
            (284, [[1], True]),
            (284, [[], {}]),
            (999, [1]),
        ]:
            with self.subTest(task=task), self.assertRaises(ValueError):
                driver.oracle(task, args)
        for task, args in [(608, [False]), (389, [True]), (797, [False, True])]:
            self.assertIs(type(driver.oracle(task, args, outside=True)), int)
            with self.assertRaisesRegex(ValueError, "outside bounded"):
                driver.case_record(task, args, "plus", 0, 0)
        with (
            patch.object(driver, "read", return_value=b"{}"),
            self.assertRaisesRegex(ValueError, "pinned immutable"),
        ):
            driver.sources(608)
        original = driver.read
        for path in (
            f"{driver.RECORDS}/plan.json",
            f"{driver.RECORDS}/plans/mbpp-389.json",
            f"{driver.RECORDS}/inert/mbpp-282-suite-000.py.txt",
        ):
            with (
                patch.object(
                    driver,
                    "read",
                    side_effect=lambda name, root=driver.ROOT, path=path: (
                        original(name, root) + (b" " if name == path else b"")
                    ),
                ),
                self.assertRaisesRegex(ValueError, "deterministic"),
            ):
                driver.verified_plan()
        with self.assertRaisesRegex(ValueError, "duplicate"):
            json.loads('{"a":1,"a":2}', object_pairs_hook=driver.unique_object)

    def test_equality_tree_root_depth_and_occurrence_budget(self):
        value: Any = 0
        for _ in range(8):
            value = [value]
        self.assertIs(driver.oracle(284, [[], value]), True)
        with self.assertRaises(ValueError):
            driver.oracle(284, [[], [value]])
        shared = [0] * 8
        self.assertIs(driver.oracle(284, [[shared] * 100, shared]), True)
        with self.assertRaises(ValueError):
            driver.oracle(284, [[[0] * 9] * 100, [0] * 9])
        cyclic: list[Any] = []
        cyclic.append(cyclic)
        with self.assertRaises(ValueError):
            driver.oracle(284, [[], cyclic])

    def test_deterministic_across_hash_seeds_and_cli_refuses_execution(self):
        code = "from scripts.curation.prepare_reference_batch04 import verified_plan,encoded,digest;print(digest(encoded(verified_plan())))"
        observed = [
            subprocess.check_output(
                [sys.executable, "-c", code], cwd=driver.ROOT, env=dict(os.environ, PYTHONHASHSEED=seed)
            )
            for seed in ("1", "2")
        ]
        self.assertEqual(observed[0], observed[1])
        with (
            patch.object(sys, "argv", ["driver", "--execute"]),
            self.assertRaisesRegex(ValueError, "preparation only"),
        ):
            driver.main()
