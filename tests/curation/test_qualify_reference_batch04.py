"""One-control synthetic launcher receipts; no Docker or stored Python execution."""

import copy
import hashlib
import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.curation import qualify_reference_batch04 as driver
from src.test_anchoring.execution.contract import ExecutionEvidence


class QualificationTests(unittest.TestCase):
    def setUp(self):
        from scripts.curation.development_small_batch01 import historical_verification

        self.enterContext(historical_verification())

    def test_runtime_passed_status_matches_both_planned_outcomes(self):
        plan, requests = driver.verified_plan()
        request = requests[0]
        evidence = ExecutionEvidence(
            status="passed",
            collected=1,
            passed=1,
            failed=0,
            skipped=0,
            trusted_outer_completion=True,
            suite_sha256=hashlib.sha256(request.suite).hexdigest(),
            implementation_sha256=hashlib.sha256(request.implementation).hexdigest(),
            runtime_provenance={"evidence_type": "host-authored synthetic runtime-contract evidence"},
        )
        item = dict(
            container_id="synthetic-runtime-contract",
            boundary_verified=True,
            cleanup_confirmed=True,
            outcome=evidence.to_dict(),
        )
        for expected in (plan["qualification"]["expected_outcome"], plan["schedule"][0]["expected_outcome"]):
            self.assertTrue(driver.common.matched(item, request, expected, set()))
            self.assertFalse(driver.common.matched(item, request, ["pass", 1, 1, 0], set()))

    def test_observed_build_binds_manifest_log_and_frozen_inputs_as_inert_bytes(self):
        files = driver.verified_build()
        self.assertEqual(len(files), 4)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name, raw in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            self.assertEqual(driver.verified_build(root), files)
            for name, raw in files.items():
                with self.subTest(name=name):
                    path = root / name
                    path.write_bytes(raw + b" ")
                    with self.assertRaises(ValueError):
                        driver.verified_build(root)
                    path.write_bytes(raw)
                    path.unlink()
                    path.symlink_to(driver.ROOT / name)
                    with self.assertRaises(ValueError):
                        driver.verified_build(root)
                    path.unlink()
                    path.write_bytes(raw)

    def test_fixed_schedule_and_disabled_phases_stop_before_side_effects(self):
        with patch("ast.parse", side_effect=AssertionError("no research AST")):
            plan, requests = driver.verified_plan()
        self.assertEqual(len(requests), 1)
        self.assertEqual(plan["build_authorized"], driver.BUILD_AUTHORIZED)
        self.assertEqual(plan["execution_authorized"], driver.EXECUTION_AUTHORIZED)
        self.assertFalse(plan["full_validation_authorized"])
        self.assertEqual(
            (
                plan["qualification"]["global_request_index"],
                plan["qualification"]["request_index"],
                plan["qualification"]["input"],
            ),
            (69, 45, [33]),
        )
        self.assertEqual(
            (plan["qualification"]["recursive_calls"], plan["qualification"]["depth_bound"]), (11405773, 34)
        )
        self.assertEqual(len(plan["future_validation_schedule"]), 143)
        self.assertEqual(
            plan["future_validation_denominators"],
            dict(
                original_input_count=903,
                proposed_domain_input_count=896,
                upstream_only_input_count=7,
                separate_control_count=69,
                request_count=143,
            ),
        )
        disabled = {**plan, "build_authorized": False, "execution_authorized": False}
        with (
            patch.object(driver, "verified_plan", return_value=(disabled, requests)),
            patch.object(driver, "verified_runtime") as runtime,
            patch.object(Path, "mkdir") as mkdir,
        ):
            with self.assertRaisesRegex(ValueError, "execution is not authorized"):
                driver.execute()
            runtime.assert_not_called()
            mkdir.assert_not_called()
        ordinary = driver.builder.ordinary_bytes
        with (
            patch.object(
                driver.builder,
                "ordinary_bytes",
                side_effect=lambda path: (
                    driver.common.encoded(disabled) if path.name == "execution-plan.json" else ordinary(path)
                ),
            ),
            patch.object(driver.builder, "capture") as command,
        ):
            with self.assertRaisesRegex(ValueError, "build is not authorized"):
                driver.builder.build(
                    plan["build_operator_sha256"],
                    driver.common.digest(driver.common.encoded(disabled)),
                    target=plan["build_target"],
                )
            command.assert_not_called()

    def test_changed_source_plan_registry_and_image_refused(self):
        read = driver.baseline.read
        for path in (
            driver.DRIVER,
            driver.BUILDER,
            "scripts/curation/reference_batch04_admission.py",
            "config/sandbox/seccomp.json",
            "config/sandbox/implementation-registry.json",
        ):
            with (
                self.subTest(path=path),
                patch.object(
                    driver.baseline,
                    "read",
                    side_effect=lambda name, path=path: read(name) + b" " if path == name else read(name),
                ),
            ):
                with self.assertRaisesRegex(ValueError, "differs"):
                    driver.verified_plan()
        plan, requests = driver.inputs()
        changed = copy.deepcopy(plan)
        changed["future_validation_schedule"].reverse()
        with (
            patch.object(driver, "inputs", return_value=(changed, requests)),
            self.assertRaisesRegex(ValueError, "execution plan differs"),
        ):
            driver.verified_plan()
        plan["execution_authorized"] = True
        image = {key: plan[key] for key in driver.IMAGE_KEYS}
        image["base_image"] = "wrong"
        with (
            patch.object(driver, "verified_plan", return_value=(plan, requests)),
            patch.object(driver.baseline, "read", return_value=driver.common.encoded(image)),
            patch.object(driver, "verified_runtime") as runtime,
        ):
            with self.assertRaisesRegex(ValueError, "image differs"):
                driver.execute()
            runtime.assert_not_called()

    def synthetic_run(self, fault=None):
        plan, requests = driver.inputs()
        plan["execution_authorized"] = True
        image = {key: plan[key] for key in driver.IMAGE_KEYS}
        image["image_id"] = "synthetic image only"
        image_raw = driver.common.encoded(image)
        plan["image_manifest_sha256"] = driver.common.digest(image_raw)
        calls: list[dict[str, Any]] = []

        @contextmanager
        def runtime(_manifest):
            yield None, "synthetic", {}, Path("unused"), {"evidence_type": "synthetic fixture"}

        def run_one(*_args, **kwargs):
            probe = not calls
            calls.append(kwargs)
            intent = "probe-intent.json" if probe else "request-45-intent.json"
            self.assertTrue((attempt / intent).is_file())
            if fault == ("probe_interruption" if probe else "interruption"):
                raise OSError("synthetic interruption after intent")
            item: dict[str, Any] = dict(
                container_id=f"synthetic-{len(calls)}",
                boundary_verified=True,
                cleanup_confirmed=True,
                raw_output="synthetic fixture only",
            )
            if probe:
                if fault == "probe":
                    item["boundary_verified"] = False
                elif fault == "probe_truthy":
                    item["boundary_verified"] = 1
                elif fault == "probe_cleanup":
                    item["cleanup_confirmed"] = 1
                elif fault == "probe_identity":
                    item["container_id"] = []
                return item
            self.assertTrue((attempt / "probe.json").is_file())
            request = requests[0]
            item["outcome"] = dict(
                status="passed",
                collected=1,
                passed=1,
                failed=0,
                suite_sha256=hashlib.sha256(request.suite).hexdigest(),
                implementation_sha256=hashlib.sha256(request.implementation).hexdigest(),
            )
            if fault == "outcome":
                item["outcome"]["status"] = "infrastructure_error"
            elif fault == "hash":
                item["outcome"]["suite_sha256"] = "wrong"
            elif fault == "cleanup":
                item["cleanup_confirmed"] = False
            elif fault == "boundary":
                item["boundary_verified"] = False
            elif fault == "duplicate":
                item["container_id"] = "synthetic-1"
            elif fault == "empty_identity":
                item["container_id"] = ""
            return item

        before = [dict(name="synthetic-service", running=True, health="healthy")]
        after = copy.deepcopy(before)
        if fault == "services_changed":
            after[0]["running"] = False
        final_plan = copy.deepcopy(plan)
        if fault == "source_changed":
            final_plan["driver_sha256"] = "wrong"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            attempt = root / "qualification-attempt-01"
            with (
                patch.object(driver, "ROOT", root),
                patch.object(driver, "PRIVATE_RECORDS", root),
                patch.object(
                    driver,
                    "verified_plan",
                    side_effect=[(plan, requests), (final_plan, requests), (plan, requests)],
                ),
                patch.object(driver.baseline, "read", return_value=image_raw),
                patch.object(driver, "verify_inputs"),
                patch.object(driver, "verified_runtime", runtime),
                patch.object(driver, "service_snapshot", side_effect=[before, after]),
                patch.object(driver, "_run_one", run_one),
            ):
                result = driver.execute()
                self.assertEqual(result, json.loads((attempt / "summary.json").read_text()))
                saved = {p.name: p.read_bytes() for p in attempt.iterdir()}
                with self.assertRaises(FileExistsError):
                    driver.execute()
                self.assertEqual(saved, {p.name: p.read_bytes() for p in attempt.iterdir()})
                self.assertEqual(
                    result["full_validation_denominators"], plan["future_validation_denominators"]
                )
                self.assertEqual(result["planned_original_inputs"], 0)
                self.assertEqual(result["planned_separate_controls"], 1)
                return result, calls

    def test_exactly_one_probe_one_control_and_no_retry(self):
        result, calls = self.synthetic_run()
        self.assertTrue(result["complete"])
        self.assertEqual(len(calls), 2)
        self.assertEqual(result["confirmed_distinct_cleaned_containers"], 2)
        self.assertEqual((result["retained_requests"], result["started_requests"]), (1, 1))
        self.assertEqual((result["unstarted_requests"], result["unretained_requests"]), (0, 0))
        self.assertTrue(result["shared_services_unchanged"])
        self.assertTrue(result["prepared_evidence_unchanged"])

    def test_failures_preserve_partial_receipts_counts_and_stop(self):
        for fault in (
            "probe",
            "probe_interruption",
            "probe_truthy",
            "probe_cleanup",
            "probe_identity",
            "outcome",
            "hash",
            "cleanup",
            "boundary",
            "duplicate",
            "empty_identity",
            "interruption",
            "services_changed",
            "source_changed",
        ):
            with self.subTest(fault=fault):
                result, calls = self.synthetic_run(fault)
                self.assertFalse(result["complete"])
                if fault.startswith("probe"):
                    self.assertEqual(len(calls), 1)
                    self.assertEqual(result["started_requests"], 0)
                else:
                    self.assertEqual(len(calls), 2)
                    self.assertEqual(result["started_requests"], 1)
                self.assertEqual(
                    result["retained_requests"],
                    0 if fault.startswith("probe") or fault == "interruption" else 1,
                )
