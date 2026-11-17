"""Fixed-plan and inert orchestration checks; no Docker or retained Python execution."""

import copy
import hashlib
import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.curation import validate_reference_batch04 as driver


class FullBatchTests(unittest.TestCase):
    def setUp(self):
        from scripts.curation.development_small_batch01 import historical_verification

        self.enterContext(historical_verification())

    def test_frozen_membership_order_bytes_and_no_host_parser(self):
        with patch("ast.parse", side_effect=AssertionError("no candidate host parser")):
            plan, requests = driver.verified_plan()
        self.assertFalse(plan["build_authorized"])
        self.assertEqual(plan["execution_authorized"], driver.EXECUTION_AUTHORIZED)
        self.assertEqual(len(requests), 143)
        self.assertEqual([row["global_request_index"] for row in plan["schedule"]], list(range(143)))
        self.assertEqual(
            [
                plan[key]
                for key in (
                    "original_input_count",
                    "proposed_domain_input_count",
                    "upstream_only_input_count",
                    "separate_control_count",
                )
            ],
            [903, 896, 7, 69],
        )
        self.assertEqual(
            plan["aggregate_bounds"],
            dict(containers=144, in_container_seconds=1440, max_active_containers=1, automatic_retries=0),
        )
        prepared, files = driver.baseline.verified_master()
        expected = []
        for candidate in prepared["plans"]:
            source = driver.common.json_value(files[candidate["plan_path"]])
            for row in source["schedule"]:
                expected.append((source["task_id"], row["request_index"], row["role"], row["suite_sha256"]))
        actual = [
            (row["task_id"], row["request_index"], row["role"], row["suite_sha256"])
            for row in plan["schedule"]
        ]
        self.assertEqual(actual, expected)
        counts = dict(original_inputs=0, separate_controls=0)
        for row, request in zip(plan["schedule"], requests, strict=True):
            counts[row["role"]] += row["case_count"]
            self.assertEqual(request.suite, files[row["suite_path"]])
            self.assertEqual(request.implementation, files[row["reference_path"]])
            self.assertEqual(driver.common.digest(request.suite), row["suite_sha256"])
            self.assertEqual(driver.common.digest(request.implementation), row["implementation_sha256"])
        self.assertEqual(counts, dict(original_inputs=903, separate_controls=69))
        self.assertEqual(
            (plan["schedule"][69]["task_id"], plan["schedule"][69]["request_index"]), ("Mbpp/389", 45)
        )
        self.assertIn("already passed once", plan["exposure"])

    def test_disabled_and_mutated_plan_refused_before_effects(self):
        plan, requests = driver.verified_plan()
        plan["execution_authorized"] = False
        with (
            patch.object(driver, "verified_plan", return_value=(plan, requests)),
            patch.object(driver, "verified_runtime") as runtime,
            patch.object(Path, "mkdir") as mkdir,
        ):
            with self.assertRaisesRegex(ValueError, "not authorized"):
                driver.execute()
            runtime.assert_not_called()
            mkdir.assert_not_called()
        changed = copy.deepcopy(plan)
        changed["schedule"].reverse()
        with patch.object(driver, "inputs", return_value=(changed, requests)):
            with self.assertRaisesRegex(ValueError, "execution plan differs"):
                driver.verified_plan()
        read = driver.baseline.read
        for name in (driver.DRIVER, "config/sandbox/reusable-image.json", "config/sandbox/seccomp.json"):
            with (
                self.subTest(name=name),
                patch.object(
                    driver.baseline,
                    "read",
                    side_effect=lambda path, name=name: read(path) + b" " if path == name else read(path),
                ),
            ):
                with self.assertRaises(ValueError):
                    driver.verified_plan()

    def synthetic_run(self, fault=None):
        plan, requests = driver.inputs()
        plan["execution_authorized"] = True
        image_raw = driver.baseline.read(plan["image_manifest_path"])
        calls: list[dict[str, Any]] = []

        @contextmanager
        def runtime(_manifest):
            yield None, "synthetic", {}, Path("unused"), {"evidence_type": "synthetic fixture"}

        def run_one(*_args, **kwargs):
            index = len(calls) - 1
            calls.append(kwargs)
            stem = "probe" if index == -1 else f"request-{index:03d}"
            self.assertTrue((attempt / f"{stem}-intent.json").is_file())
            if index >= 0:
                self.assertTrue((attempt / f"{stem}-started.json").is_file())
            if fault == "interruption" and index == 2:
                raise OSError("synthetic interruption after retained intent")
            item: dict[str, Any] = dict(
                container_id=f"synthetic-{index}",
                boundary_verified=True,
                cleanup_confirmed=True,
                raw_output="synthetic fixture",
            )
            if index == -1:
                if fault == "probe":
                    item["boundary_verified"] = 1
                return item
            request, row = requests[index], plan["schedule"][index]
            item["outcome"] = dict(
                status="passed",
                collected=row["case_count"],
                passed=row["case_count"],
                failed=0,
                skipped=0,
                trusted_outer_completion=True,
                suite_sha256=hashlib.sha256(request.suite).hexdigest(),
                implementation_sha256=hashlib.sha256(request.implementation).hexdigest(),
            )
            if index == 2:
                if fault == "assertion":
                    item["outcome"].update(status="failed", passed=row["case_count"] - 1, failed=1)
                elif fault in ("infrastructure_error", "timeout", "invalid"):
                    item["outcome"]["status"] = fault
                elif fault == "identity":
                    item["outcome"]["suite_sha256"] = "wrong"
                elif fault == "cleanup":
                    item["cleanup_confirmed"] = False
                elif fault == "boundary":
                    item["boundary_verified"] = False
                elif fault == "duplicate":
                    item["container_id"] = "synthetic-1"
            return item

        services = [dict(name="synthetic-service", running=True, health="healthy")]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            attempt = root / "reference-attempt-01"
            with (
                patch.object(driver, "PRIVATE_RECORDS", root),
                patch.object(driver, "verified_plan", return_value=(plan, requests)),
                patch.object(driver.baseline, "read", return_value=image_raw),
                patch.object(driver, "verify_inputs"),
                patch.object(driver, "verified_runtime", runtime),
                patch.object(driver, "service_snapshot", side_effect=[services, services]),
                patch.object(driver, "_run_one", run_one),
            ):
                result = driver.execute()
                self.assertEqual(result, json.loads((attempt / "summary.json").read_text()))
                retained = {path.name: path.read_bytes() for path in attempt.iterdir()}
                with self.assertRaises(FileExistsError):
                    driver.execute()
                self.assertEqual(retained, {path.name: path.read_bytes() for path in attempt.iterdir()})
                self.assertEqual(
                    len([name for name in retained if name.endswith("-started.json")]),
                    result["started_requests"],
                )
                self.assertEqual(
                    len([name for name in retained if name.endswith("-retained.json")]),
                    result["retained_requests"],
                )
                return result, calls

    def test_all_143_serial_unique_requests_and_assertion_retention(self):
        for fault in (None, "assertion"):
            with self.subTest(fault=fault):
                result, calls = self.synthetic_run(fault)
                self.assertTrue(result["complete"])
                self.assertEqual(result["validation_passed"], fault is None)
                self.assertEqual(result["assertion_mismatch_indices"], [] if fault is None else [2])
                self.assertEqual(len(calls), 144)
                self.assertEqual(result["confirmed_distinct_cleaned_containers"], 144)
                self.assertEqual(
                    (
                        result["retained_requests"],
                        result["started_requests"],
                        result["unstarted_requests"],
                        result["unretained_requests"],
                    ),
                    (143, 143, 0, 0),
                )
                self.assertTrue(all(call["boundary_verified"] for call in calls[1:]))

    def test_faults_stop_without_retry_preserving_partial_custody(self):
        for fault in (
            "probe",
            "interruption",
            "infrastructure_error",
            "timeout",
            "invalid",
            "identity",
            "cleanup",
            "boundary",
            "duplicate",
        ):
            with self.subTest(fault=fault):
                result, calls = self.synthetic_run(fault)
                self.assertFalse(result["complete"])
                self.assertFalse(result["validation_passed"])
                self.assertEqual(len(calls), 1 if fault == "probe" else 4)
                started = 0 if fault == "probe" else 3
                retained = 0 if fault == "probe" else 2 if fault == "interruption" else 3
                self.assertEqual(
                    (result["started_requests"], result["retained_requests"]), (started, retained)
                )
                self.assertEqual(
                    (result["unstarted_requests"], result["unretained_requests"]),
                    (143 - started, 143 - retained),
                )
