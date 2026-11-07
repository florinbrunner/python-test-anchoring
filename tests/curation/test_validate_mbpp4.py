"""Inert planning and synthetic receipt tests; never execute candidate Python."""

import copy
import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.curation import validate_mbpp4 as driver
from src.test_anchoring.execution.permitted import admit_suite
from src.test_anchoring.execution.preparation import ExecutionRequest, prepare


class CurationValidationTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(driver.read(f"{driver.RECORDS}/plan.json"))
        self.requests = [
            ExecutionRequest(
                driver.read(f"config/sandbox/curation-mbpp4-suite-{min(index, 11):02d}.py.txt"),
                driver.read(f"config/sandbox/curation-mbpp4-{'bug' if index == 12 else 'reference'}.py.txt"),
            )
            for index in range(13)
        ]

    def test_every_retained_position_oracle_and_literal_matches_schedule(self):
        cases = [case for item in self.plan["schedule"][:11] for case in item["cases"]]
        self.assertEqual(
            [(case["source"], case["source_index"]) for case in cases],
            [("base", index) for index in range(3)] + [("plus", index) for index in range(106)],
        )
        self.assertEqual([len(item["cases"]) for item in self.plan["schedule"]], [10] * 10 + [9, 1, 1])
        for item, request in zip(self.plan["schedule"], self.requests, strict=True):
            for case in item["cases"]:
                self.assertEqual(case["expected"], driver.oracle(case["args"]))
            self.assertEqual(request.suite, driver.suite(item["cases"]))
            self.assertEqual(item["suite_sha256"], driver.digest(request.suite))
            self.assertEqual(item["implementation_sha256"], driver.digest(request.implementation))
            # Parsing reviewed authored assertion literals is inert; no imports or collection.
            self.assertEqual(admit_suite(request.suite, driver.PUBLIC).predicted_cases, len(item["cases"]))
        self.assertEqual(self.requests[11].suite, self.requests[12].suite)
        self.assertIn(b"assert actual == [5, 5]", self.requests[12].suite)
        self.assertNotIn(b"assert actual == [5, 1]", self.requests[12].suite)

    def test_oracle_preserves_duplicates_order_input_and_rejects_outside_domain(self):
        args = [[-1, 5, 5, 2], 3]
        self.assertEqual(driver.oracle(args), [5, 5, 2])
        self.assertEqual(args, [[-1, 5, 5, 2], 3])
        for invalid in ([[True, 2], 1], [[1, 2], True], [[1, 2], 0], [[1, 2], 2], [[1.0, 2], 1]):
            with self.assertRaises(ValueError):
                driver.oracle(invalid)

    def test_candidate_mismatch_fails_without_runtime(self):
        with (
            patch.object(driver.subprocess, "check_output", return_value=b"{}"),
            patch.object(driver, "verified_runtime") as runtime,
        ):
            with self.assertRaisesRegex(ValueError, "identity mismatch"):
                driver.candidate()
            runtime.assert_not_called()

    def test_plan_pins_current_driver_and_rejects_changed_schedule(self):
        self.assertEqual(
            self.plan["driver_sha256"], driver.digest(driver.read("scripts/curation/validate_mbpp4.py"))
        )
        changed = copy.deepcopy(self.plan)
        changed["schedule"][0]["cases"].reverse()
        with patch.object(driver, "inputs", return_value=(changed, self.requests)):
            with self.assertRaisesRegex(ValueError, "fixed reviewed plan differs"):
                driver.verified_plan()

    def test_pending_image_fails_before_attempt_or_docker(self):
        manifest = {
            key: self.plan[key]
            for key in ("base_image", "inputs_sha256", "host_inputs_sha256", "profile_sha256")
        }
        manifest["image_id"] = None
        with (
            patch.object(driver, "verified_plan", return_value=(self.plan, self.requests)),
            patch.object(driver, "read", return_value=driver.encoded(manifest)),
            patch.object(driver, "verified_runtime") as runtime,
        ):
            with self.assertRaisesRegex(ValueError, "image/source identity mismatch"):
                driver.execute()
            runtime.assert_not_called()

    def synthetic_run(self, *, failure=None, teardown=False, probe_bad=False):
        calls: list[dict[str, Any]] = []
        plan = self.plan
        requests = self.requests
        manifest = {
            key: plan[key] for key in ("base_image", "inputs_sha256", "host_inputs_sha256", "profile_sha256")
        }
        manifest["image_id"] = "sha256:" + "0" * 64

        @contextmanager
        def runtime(_manifest):
            yield None, manifest["image_id"], {}, Path("unused"), {"evidence_type": "synthetic fixture"}
            if teardown:
                raise ValueError("synthetic teardown failure")

        def run_one(*_args, **kwargs):
            index = len(calls) - 1
            # Previous raw receipt must be on disk before the next request starts.
            if index >= 1:
                self.assertTrue((attempt / f"request-{index - 1:02d}.json").is_file())
            item: dict[str, Any] = {
                "container_id": f"fixture-{len(calls)}",
                "boundary_verified": not (probe_bad and index == -1),
                "cleanup_confirmed": True,
                "raw_output": "synthetic, no candidate executed",
            }
            calls.append(kwargs)
            if index == -1:
                self.assertFalse(kwargs["boundary_verified"])
                return item
            self.assertTrue(kwargs["boundary_verified"])
            prepared = prepare(requests[index])
            item["outcome"] = dict(
                zip(
                    ("status", "collected", "passed", "failed"),
                    plan["schedule"][index]["expected_outcome"],
                    strict=True,
                )
            )
            item["outcome"].update(
                suite_sha256=prepared.suite_sha256, implementation_sha256=prepared.implementation_sha256
            )
            if index == failure:
                item["outcome"]["status"] = "infrastructure_error"
            return item

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / driver.RECORDS).mkdir(parents=True)
            attempt = root / driver.RECORDS / "attempt-01"
            with (
                patch.object(driver, "ROOT", root),
                patch.object(driver, "verified_plan", return_value=(plan, requests)),
                patch.object(driver, "read", return_value=driver.encoded(manifest)),
                # This historical-manifest fixture tests retention/sequencing only.
                # Actual current-image verification has its own boundary tests.
                patch.object(driver, "verify_inputs"),
                patch.object(driver, "verified_runtime", runtime),
                patch.object(driver, "_run_one", run_one),
            ):
                result = driver.execute()
                self.assertEqual(result, json.loads((attempt / "summary.json").read_text()))
                retained = sorted(attempt.glob("request-*.json"))
                self.assertEqual(len(retained), result["retained_requests"])
                before = {p.name: p.read_bytes() for p in attempt.iterdir()}
                with self.assertRaises(FileExistsError):
                    driver.execute()
                self.assertEqual(before, {p.name: p.read_bytes() for p in attempt.iterdir()})
                return result, calls

    def test_serial_complete_fixture_retains_all_and_refuses_retry(self):
        result, calls = self.synthetic_run()
        self.assertTrue(result["complete"])
        self.assertEqual((result["retained_requests"], len(calls)), (13, 14))
        self.assertFalse(result["research_approval"])

    def test_first_unresolved_receipt_is_preserved_and_stops(self):
        result, calls = self.synthetic_run(failure=3)
        self.assertFalse(result["complete"])
        self.assertEqual((result["retained_requests"], len(calls)), (4, 5))

    def test_failed_probe_and_teardown_cannot_be_complete(self):
        result, calls = self.synthetic_run(probe_bad=True)
        self.assertEqual((result["complete"], result["retained_requests"], len(calls)), (False, 0, 1))
        result, _ = self.synthetic_run(teardown=True)
        self.assertFalse(result["complete"])
        self.assertEqual(result["retained_requests"], 13)

    def test_outcome_identity_cleanup_and_duplicate_container_are_required(self):
        request = self.requests[0]
        prepared = prepare(request)
        expected = self.plan["schedule"][0]["expected_outcome"]
        item: dict[str, Any] = {
            "container_id": "synthetic",
            "boundary_verified": True,
            "cleanup_confirmed": True,
            "outcome": dict(zip(("status", "collected", "passed", "failed"), expected, strict=True)),
        }
        item["outcome"].update(
            suite_sha256=prepared.suite_sha256, implementation_sha256=prepared.implementation_sha256
        )
        self.assertTrue(driver.matched(item, request, expected, set()))
        self.assertFalse(driver.matched(item, request, expected, {"synthetic"}))
        item["cleanup_confirmed"] = False
        self.assertFalse(driver.matched(item, request, expected, set()))
        item["cleanup_confirmed"] = True
        item["outcome"]["implementation_sha256"] = "wrong"
        self.assertFalse(driver.matched(item, request, expected, set()))
