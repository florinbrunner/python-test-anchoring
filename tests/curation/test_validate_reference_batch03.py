"""Inert exact batch, disabled phases and synthetic receipts; no stored Python execution."""

import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.curation import validate_reference_batch03 as driver
from src.test_anchoring.execution.framing import frame_request
from src.test_anchoring.execution.restricted_image import verify_inputs
from tests.curation.historical_inputs import retained_batch04_prior_inputs


class Batch03ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(retained_batch04_prior_inputs())

    def test_immutable_master_schedule_and_exact_registry_are_bound(self):
        master, _ = driver.baseline.verified_master()
        with patch(
            "scripts.curation.prepare_reference_batch03.prepared",
            side_effect=AssertionError("historical generator must not run"),
        ):
            plan, selected = driver.verified_plan()
        self.assertEqual(len(selected), 24)
        self.assertEqual([row["request_index"] for row in plan["schedule"]], list(range(24)))
        self.assertEqual({row["task_id"] for row in plan["schedule"]}, {"Mbpp/554", "Mbpp/11"})
        self.assertEqual(
            sum(row["case_count"] for row in plan["schedule"] if row["role"] == "original_inputs"), 213
        )
        self.assertEqual(
            sum(row["case_count"] for row in plan["schedule"] if row["role"] == "separate_controls"), 11
        )
        self.assertEqual(
            (master["request_count"], master["original_input_count"], master["separate_control_count"]),
            (24, 213, 11),
        )
        for request, row, original in zip(selected, plan["schedule"], master["schedule"], strict=True):
            for key in ("request_index", "task_id", "suite_sha256", "implementation_sha256", "admission"):
                self.assertEqual(row[key], original[key])
            self.assertEqual(driver.common.digest(request.suite), original["suite_sha256"])
            self.assertEqual(driver.common.digest(request.implementation), original["implementation_sha256"])
        registry = json.loads(driver.baseline.read("config/sandbox/implementation-registry.json"))
        before = json.loads(driver.baseline.read(driver.baseline.BASE_REGISTRY))
        self.assertEqual(registry["entries"][:-2], before["entries"])
        self.assertEqual(
            [row["public_functions"] for row in registry["entries"][-2:]], [["Split"], ["remove_Occ"]]
        )
        self.assertEqual(
            driver.baseline.read("config/sandbox/implementation-registry.json"),
            driver.baseline.read(f"{driver.baseline.RECORDS}/proposed-registry.json"),
        )
        self.assertEqual(plan["schedule"][11]["role"], "separate_controls")
        self.assertEqual(plan["schedule"][23]["role"], "separate_controls")

    def test_plan_source_and_registry_tampering_fail_closed(self):
        read = driver.baseline.read
        for name, message in [
            (f"{driver.baseline.RECORDS}/plan.json", "master plan differs"),
            (f"{driver.baseline.preparation.FIXTURES}/mbpp-554-reference.py.txt", "preparation bytes differ"),
            ("config/sandbox/implementation-registry.json", "active registry differs"),
        ]:
            with (
                self.subTest(name=name),
                patch.object(
                    driver.baseline,
                    "read",
                    side_effect=lambda path, name=name: read(path) + b" " if path == name else read(path),
                ),
            ):
                with self.assertRaisesRegex(ValueError, message):
                    driver.inputs()

    def test_disabled_phases_stop_before_process_image_or_attempt(self):
        plan, selected = driver.verified_plan()
        self.assertTrue(driver.BUILD_AUTHORIZED)
        self.assertTrue(driver.EXECUTION_AUTHORIZED)
        self.assertTrue(plan["build_authorized"])
        self.assertTrue(plan["execution_authorized"])
        self.assertIsNotNone(plan["image_manifest_sha256"])
        with (
            patch.object(driver, "BUILD_AUTHORIZED", False),
            patch.object(driver, "EXECUTION_AUTHORIZED", False),
        ):
            disabled, selected = driver.inputs()
        self.assertFalse(disabled["build_authorized"])
        self.assertFalse(disabled["execution_authorized"])
        with (
            patch.object(driver, "verified_plan", return_value=(disabled, selected)),
            patch.object(driver, "verified_runtime") as runtime,
            patch.object(Path, "mkdir") as mkdir,
        ):
            with self.assertRaisesRegex(ValueError, "execution is not authorized"):
                driver.execute()
            runtime.assert_not_called()
            mkdir.assert_not_called()
        raw = driver.common.encoded(disabled)
        read = driver.builder.ordinary_bytes
        with (
            patch.object(
                driver.builder,
                "ordinary_bytes",
                side_effect=lambda path: raw if path.name == "execution-plan.json" else read(path),
            ),
            patch.object(driver.builder, "capture") as process,
        ):
            with self.assertRaisesRegex(ValueError, "build is not authorized"):
                driver.builder.build(
                    disabled["build_operator_sha256"],
                    driver.common.digest(raw),
                    target="reference-batch03",
                )
            process.assert_not_called()

    def test_changed_plan_and_image_fail_before_attempt(self):
        plan, selected = driver.inputs()
        changed = copy.deepcopy(plan)
        changed["schedule"].reverse()
        with patch.object(driver, "inputs", return_value=(changed, selected)):
            with self.assertRaisesRegex(ValueError, "execution plan differs"):
                driver.verified_plan()
        plan["execution_authorized"] = True
        manifest = {key: plan[key] for key in driver.IMAGE_KEYS}
        manifest["base_image"] = "different image recipe"
        with (
            patch.object(driver, "verified_plan", return_value=(plan, selected)),
            patch.object(driver.baseline, "read", return_value=driver.common.encoded(manifest)),
            patch.object(driver, "verified_runtime") as runtime,
        ):
            with self.assertRaisesRegex(ValueError, "image differs"):
                driver.execute()
            runtime.assert_not_called()

    def synthetic_run(self, fault=None):
        plan, selected = driver.inputs()
        plan["execution_authorized"] = True
        manifest = {key: plan[key] for key in driver.IMAGE_KEYS}
        manifest["image_id"] = "synthetic"
        plan["image_manifest_sha256"] = driver.common.digest(driver.common.encoded(manifest))
        calls: list[dict[str, Any]] = []

        @contextmanager
        def runtime(_manifest):
            yield None, "synthetic", {}, Path("unused"), {"evidence_type": "synthetic; no runtime"}

        def run_one(*_args, **kwargs):
            index = len(calls) - 1
            if index >= 1:
                self.assertTrue((attempt / f"request-{index - 1:02d}.json").is_file())
            if index >= 0:
                intent = json.loads((attempt / f"request-{index:02d}-intent.json").read_text())
                self.assertEqual(intent["request_index"], index)
                self.assertEqual(intent["suite_sha256"], plan["schedule"][index]["suite_sha256"])
            calls.append(kwargs)
            item: dict[str, Any] = {
                "container_id": f"synthetic-{len(calls)}",
                "boundary_verified": True,
                "cleanup_confirmed": True,
                "raw_output": "synthetic assertion report; no source executed",
            }
            if index == -1:
                self.assertTrue((attempt / "probe-intent.json").is_file())
                if fault == "probe_interruption":
                    raise OSError("synthetic probe interruption")
                if fault == "probe":
                    item["boundary_verified"] = False
                elif fault == "probe_truthy":
                    item["boundary_verified"] = 1
                elif fault == "probe_cleanup":
                    item["cleanup_confirmed"] = 1
                elif fault == "probe_identity":
                    item["container_id"] = []
                return item
            if index == 1 and fault == "interruption":
                raise OSError("synthetic interruption after request started")
            request = selected[index]
            expected = plan["schedule"][index]["expected_outcome"]
            item["outcome"] = dict(zip(("status", "collected", "passed", "failed"), expected, strict=True))
            item["outcome"].update(
                suite_sha256=hashlib.sha256(request.suite).hexdigest(),
                implementation_sha256=hashlib.sha256(request.implementation).hexdigest(),
            )
            if index == 1:
                if fault == "outcome":
                    item["outcome"]["status"] = "infrastructure_error"
                elif fault == "hash":
                    item["outcome"]["suite_sha256"] = "different"
                elif fault == "cleanup":
                    item["cleanup_confirmed"] = False
                elif fault == "boundary":
                    item["boundary_verified"] = False
                elif fault == "duplicate":
                    item["container_id"] = "synthetic-2"
                elif fault == "empty_identity":
                    item["container_id"] = ""
            return item

        before = [{"name": "synthetic-service", "running": True, "health": "healthy"}]
        after = copy.deepcopy(before)
        if fault == "services_changed":
            after[0]["running"] = False
        snapshots: list[Any] = [before, after]
        if fault == "service_inspection":
            snapshots[1] = ValueError("synthetic failed postflight")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / driver.RECORDS).mkdir(parents=True)
            attempt = root / driver.RECORDS / "attempt-01"
            final_plan = copy.deepcopy(plan)
            if fault == "source_changed":
                final_plan["driver_sha256"] = "changed"
            with (
                patch.object(driver, "ROOT", root),
                patch.object(
                    driver,
                    "verified_plan",
                    side_effect=[(plan, selected), (final_plan, selected), (plan, selected)],
                ),
                patch.object(driver.baseline, "read", return_value=driver.common.encoded(manifest)),
                patch.object(driver, "verify_inputs"),
                patch.object(driver, "verified_runtime", runtime),
                patch.object(driver, "service_snapshot", side_effect=snapshots),
                patch.object(driver, "_run_one", run_one),
            ):
                result = driver.execute()
                self.assertEqual(result, json.loads((attempt / "summary.json").read_text()))
                self.assertEqual(
                    len(list(attempt.glob("request-[0-9][0-9].json"))), result["retained_requests"]
                )
                self.assertEqual(len(list(attempt.glob("request-*-intent.json"))), result["started_requests"])
                if fault == "interruption":
                    self.assertTrue((attempt / "request-01-intent.json").is_file())
                    self.assertFalse((attempt / "request-01.json").exists())
                saved = {p.name: p.read_bytes() for p in attempt.iterdir()}
                before_repeat = len(calls)
                with self.assertRaises(FileExistsError):
                    driver.execute()
                self.assertEqual(len(calls), before_repeat)
                self.assertEqual(saved, {p.name: p.read_bytes() for p in attempt.iterdir()})
                self.assertEqual(
                    [
                        result[key]
                        for key in (
                            "planned_original_inputs",
                            "planned_proposed_domain_inputs",
                            "planned_upstream_only_inputs",
                            "planned_separate_controls",
                        )
                    ],
                    [213, 212, 1, 11],
                )
                return result, calls

    def test_one_probe_and_24_requests_keep_full_denominators(self):
        result, calls = self.synthetic_run()
        self.assertTrue(result["complete"])
        self.assertEqual((len(calls), result["retained_requests"], result["started_requests"]), (25, 24, 24))
        self.assertEqual((result["unstarted_requests"], result["unretained_requests"]), (0, 0))
        self.assertTrue(result["shared_services_unchanged"])
        self.assertTrue(result["prepared_evidence_unchanged"])
        self.assertFalse(result["research_approval"])
        self.assertTrue(result["probe_started"])
        self.assertTrue(result["probe_retained"])
        self.assertEqual(result["confirmed_distinct_cleaned_containers"], 25)

    def test_stop_on_first_uncertain_receipt_without_automatic_retry(self):
        for fault, retained, started in (
            ("probe", 0, 0),
            ("probe_interruption", 0, 0),
            ("probe_truthy", 0, 0),
            ("probe_cleanup", 0, 0),
            ("probe_identity", 0, 0),
            ("outcome", 2, 2),
            ("hash", 2, 2),
            ("cleanup", 2, 2),
            ("boundary", 2, 2),
            ("duplicate", 2, 2),
            ("empty_identity", 2, 2),
            ("interruption", 1, 2),
        ):
            with self.subTest(fault=fault):
                result, calls = self.synthetic_run(fault)
                self.assertFalse(result["complete"])
                self.assertEqual(
                    (result["retained_requests"], result["started_requests"]), (retained, started)
                )
                self.assertEqual(len(calls), started + 1)
                if fault in ("outcome", "hash", "boundary"):
                    self.assertEqual(result["confirmed_distinct_cleaned_containers"], 3)
                elif fault in ("cleanup", "duplicate", "empty_identity", "interruption"):
                    self.assertEqual(result["confirmed_distinct_cleaned_containers"], 2)
                self.assertEqual(
                    (result["unstarted_requests"], result["unretained_requests"]),
                    (24 - started, 24 - retained),
                )

    def test_postflight_or_source_change_cannot_be_reported_complete(self):
        for fault in ("services_changed", "service_inspection", "source_changed"):
            with self.subTest(fault=fault):
                result, _ = self.synthetic_run(fault)
                self.assertFalse(result["complete"])
                self.assertEqual(result["retained_requests"], 24)

    def test_plan_bytes_are_deterministic_and_semantic_reordering_is_refused(self):
        plan, _ = driver.verified_plan()
        self.assertEqual(list(plan["host_inputs_sha256"]), sorted(plan["host_inputs_sha256"]))
        self.assertEqual(list(plan["inputs_sha256"]), sorted(plan["inputs_sha256"]))
        code = (
            "from scripts.curation.validate_reference_batch03 import verified_plan,common; "
            "from tests.curation.historical_inputs import retained_batch04_prior_inputs; "
            "\nwith retained_batch04_prior_inputs():\n"
            " print(common.digest(common.encoded(verified_plan()[0])))"
        )
        observed = [
            subprocess.check_output(
                [sys.executable, "-c", code], cwd=driver.ROOT, env=dict(os.environ, PYTHONHASHSEED=seed)
            )
            for seed in ("1", "2", "3")
        ]
        self.assertEqual(len(set(observed)), 1)
        read = driver.baseline.read
        reordered = dict(reversed(list(plan.items())))
        self.assertEqual(reordered, plan)
        for raw in (driver.common.encoded(reordered), driver.common.encoded(plan) + b" "):
            with patch.object(
                driver.baseline,
                "read",
                side_effect=lambda name, raw=raw: (
                    raw if name == f"{driver.RECORDS}/execution-plan.json" else read(name)
                ),
            ):
                with self.assertRaisesRegex(ValueError, "execution plan differs"):
                    driver.verified_plan()

    def test_historical_image_and_changed_source_stay_strictly_rejected(self):
        manifest = json.loads(driver.baseline.read(f"{driver.RECORDS}/reusable-image-before.json"))
        with self.assertRaisesRegex(ValueError, "image/source identity mismatch"):
            verify_inputs(manifest)
        read = driver.baseline.read
        for name in (
            driver.DRIVER,
            driver.BUILDER,
            "scripts/curation/reference_batch03_baseline.py",
            "config/sandbox/seccomp.json",
        ):
            with (
                self.subTest(name=name),
                patch.object(
                    driver.baseline,
                    "read",
                    side_effect=lambda path, name=name: read(path) + b" " if path == name else read(path),
                ),
            ):
                with self.assertRaisesRegex(ValueError, "execution plan differs"):
                    driver.verified_plan()
        hashes = driver.host_hashes()
        hashes[next(iter(hashes))] = "changed"
        with patch.object(driver, "host_hashes", return_value=hashes):
            with self.assertRaisesRegex(ValueError, "execution plan differs"):
                driver.verified_plan()

    def test_baseline_refuses_missing_symlink_and_oversized_inputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch.object(driver.baseline, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "ordinary"):
                    driver.baseline.read("missing")
                (root / "link").symlink_to(driver.ROOT / "config/sandbox/implementation-registry.json")
                with self.assertRaisesRegex(ValueError, "ordinary"):
                    driver.baseline.read("link")
                (root / "large").write_bytes(b"x" * (driver.common.LIMIT + 1))
                with self.assertRaisesRegex(ValueError, "byte bound"):
                    driver.baseline.read("large")

    def test_reviewed_build_receipt_binds_retained_plan_image_and_raw_outputs(self):
        read = driver.baseline.read
        build = driver.common.json_value(read(f"{driver.RECORDS}/build-01.json"))
        built_plan_raw = read(f"{driver.RECORDS}/build-plan.json")
        built_plan = driver.common.json_value(built_plan_raw)
        plan, _ = driver.verified_plan()
        image_raw = read(f"{driver.RECORDS}/image.json")
        image = driver.common.json_value(image_raw)
        self.assertTrue(build["complete"])
        self.assertIsNone(build["failure"])
        self.assertFalse(build["automatic_retry"])
        self.assertFalse(build["manifest_advanced"])
        events = build["events"]
        reservation = events[0]
        self.assertEqual(reservation["kind"], "reservation")
        self.assertEqual(reservation["plan_sha256"], driver.common.digest(built_plan_raw))
        self.assertEqual(reservation["operator_sha256"], plan["build_operator_sha256"])
        self.assertEqual(reservation["build_target"], "reference-batch03")
        self.assertTrue(built_plan["build_authorized"])
        self.assertFalse(built_plan["execution_authorized"])
        self.assertIsNone(built_plan["image_manifest_sha256"])
        self.assertEqual(built_plan["schedule"], plan["schedule"])
        self.assertEqual(image_raw, driver.common.encoded(image))
        self.assertEqual(plan["image_manifest_sha256"], driver.common.digest(image_raw))
        verified = [event for event in events if event["kind"] == "image_verified"]
        self.assertEqual(len(verified), 1)
        self.assertFalse(verified[0]["runtime_verified"])
        self.assertEqual(verified[0]["candidate_manifest"], image)
        self.assertEqual(verified[0]["observed"]["Id"], image["image_id"])
        self.assertEqual(verify_inputs(image), image["image_id"])
        for key in driver.IMAGE_KEYS:
            self.assertEqual(image[key], plan[key])
            self.assertEqual(image[key], built_plan[key])
        commands = [event for event in events if event["kind"] == "command_finished"]
        self.assertEqual(len(commands), 14)
        for event in commands:
            raw = (
                read(event["raw_output_path"])
                if "raw_output_path" in event
                else event["raw_output_latin1"].encode("latin-1")
            )
            self.assertEqual(event["output_sha256"], driver.common.digest(raw))
            self.assertEqual(event["capture"]["returncode"], 0)
            self.assertTrue(event["capture"]["client_reaped"])
            self.assertFalse(event["capture"]["timed_out"])
            self.assertFalse(event["capture"]["overflow"])
            self.assertIsNone(event["capture"]["input_error"])
        self.assertEqual(
            read(f"{driver.RECORDS}/build-01-tid-before.jsonl"),
            read(f"{driver.RECORDS}/build-01-tid-after.jsonl"),
        )
        preservation = [event for event in events if event["kind"] == "preservation"]
        self.assertEqual(len(preservation), 1)
        self.assertTrue(preservation[0]["tid_unchanged"])
        self.assertEqual(preservation[0]["remaining_course_containers"], [])

    def test_actual_attempt_preserves_exact_plan_order_raw_reports_and_full_totals(self):
        read = driver.baseline.read
        records = driver.ROOT / driver.RECORDS
        attempt = records / "attempt-01"
        plan, requests = driver.verified_plan()
        result = driver.common.json_value(read(f"{driver.RECORDS}/result.json"))
        summary = driver.common.json_value(read(f"{driver.RECORDS}/attempt-01/summary.json"))
        runtime = driver.common.json_value(read(f"{driver.RECORDS}/attempt-01/runtime.json"))
        image_raw = read(f"{driver.RECORDS}/image.json")
        image = driver.common.json_value(image_raw)
        promoted = driver.common.json_value(read("config/sandbox/reusable-image.json"))
        reviewed = read(f"{driver.RECORDS}/execution-plan.json")
        executed = read(f"{driver.RECORDS}/attempt-01/plan.json")
        self.assertEqual(reviewed, executed)
        self.assertTrue(result["plans_byte_identical"])
        self.assertEqual(result["reviewed_plan_sha256"], driver.common.digest(reviewed))
        self.assertEqual(result["executed_plan_sha256"], driver.common.digest(executed))
        self.assertEqual(result["executed_driver_sha256"], driver.common.digest(read(driver.DRIVER)))
        self.assertEqual(read(f"{driver.RECORDS}/attempt-01/image.json"), image_raw)
        self.assertEqual(result["image_manifest_sha256"], driver.common.digest(image_raw))
        self.assertEqual(result["image_id"], image["image_id"])
        self.assertEqual(verify_inputs(promoted), promoted["image_id"])
        # The canonical pointer may advance; archived execution remains bound to
        # its original image, while the new pointer must retain that lineage.
        if promoted["image_id"] != image["image_id"]:
            historical = promoted["historical_validation"]
            self.assertEqual(historical["image_id"], image["image_id"])
            self.assertEqual(historical["runtime_receipt"], f"{driver.RECORDS}/attempt-01/runtime.json")
            self.assertEqual(historical["validation_summary"], f"{driver.RECORDS}/attempt-01/summary.json")
            self.assertEqual(historical["build_receipt"], f"{driver.RECORDS}/build-01.json")
        for key in driver.IMAGE_KEYS:
            self.assertEqual(promoted[key], image[key])
            if key != "base_image":
                self.assertEqual(runtime[key], image[key])
        self.assertEqual(runtime["image_id"], image["image_id"])
        self.assertEqual(
            {path.name for path in attempt.iterdir()},
            {"plan.json", "image.json", "runtime.json", "summary.json", "probe.json", "probe-intent.json"}
            | {
                f"services-{phase}{suffix}"
                for phase in ("before", "after")
                for suffix in ("-names.txt", ".jsonl")
            }
            | {f"request-{index:02d}{suffix}.json" for index in range(24) for suffix in ("", "-intent")},
        )
        for suffix in ("-names.txt", ".jsonl"):
            self.assertEqual(
                (attempt / f"services-before{suffix}").read_bytes(),
                (attempt / f"services-after{suffix}").read_bytes(),
            )
        self.assertEqual(
            (attempt / "services-before.jsonl").read_bytes(),
            (records / "build-01-tid-after.jsonl").read_bytes(),
        )
        seen: set[str] = set()
        previous_finish = None
        totals: dict[str, dict[str, int]] = {}
        reports = 0
        for index in [None, *range(24)]:
            stem = "probe" if index is None else f"request-{index:02d}"
            receipt = driver.common.json_value((attempt / f"{stem}.json").read_bytes())
            self.assertTrue(receipt["boundary_verified"])
            self.assertTrue(receipt["configuration_verified"])
            self.assertTrue(receipt["cleanup_confirmed"])
            self.assertFalse(receipt["active_at_stop"])
            self.assertFalse(receipt["removal_response_uncertain"])
            self.assertNotIn(receipt["container_id"], seen)
            seen.add(receipt["container_id"])
            self.assertEqual(receipt["image_id"], image["image_id"])
            raw = receipt["raw_output"].encode("latin-1")
            self.assertEqual(hashlib.sha256(raw).hexdigest(), receipt["output_sha256"])
            self.assertEqual(receipt["capture"]["returncode"], 0)
            self.assertTrue(receipt["capture"]["client_reaped"])
            self.assertTrue(receipt["capture"]["input_complete"])
            self.assertIsNone(receipt["capture"]["input_error"])
            self.assertFalse(receipt["capture"]["timed_out"])
            self.assertFalse(receipt["capture"]["overflow"])
            outer = receipt["outer_state"]
            self.assertEqual(outer["Status"], "exited")
            self.assertEqual(outer["ExitCode"], 0)
            self.assertFalse(outer["Running"])
            self.assertFalse(outer["OOMKilled"])
            started = datetime.fromisoformat(outer["StartedAt"].replace("Z", "+00:00"))
            finished = datetime.fromisoformat(outer["FinishedAt"].replace("Z", "+00:00"))
            self.assertLess(started, finished)
            if previous_finish is not None:
                self.assertLessEqual(previous_finish, started)
            previous_finish = finished
            if index is None:
                self.assertFalse(receipt["execution_enabled"])
                continue
            row = plan["schedule"][index]
            self.assertEqual(row["request_index"], index)
            intent = driver.common.json_value((attempt / f"{stem}-intent.json").read_bytes())
            self.assertEqual(intent["request_index"], index)
            self.assertEqual(receipt["capture"]["input_requested"], len(frame_request(requests[index])))
            self.assertEqual(receipt["capture"]["input_written"], receipt["capture"]["input_requested"])
            input_record, report = [json.loads(line) for line in raw.splitlines()]
            for key in ("suite_sha256", "implementation_sha256"):
                self.assertEqual(intent[key], row[key])
                for record in (input_record, report, receipt["outcome"]):
                    self.assertEqual("sha256:" + record[key], row[key])
            self.assertEqual(report["kind"], "restricted_pytest_curation_types_batch03_v1")
            self.assertEqual(report["grammar_version"], row["admission"])
            self.assertEqual(
                report["registry_sha256"],
                image["inputs_sha256"]["config/sandbox/implementation-registry.json"],
            )
            self.assertEqual(
                hashlib.sha256(report["transcript"].encode()).hexdigest(), report["transcript_sha256"]
            )
            self.assertEqual(report["pytest_exit_code"], 0)
            self.assertTrue(report["collection_completed"])
            self.assertTrue(report["suite_completed"])
            self.assertTrue(report["transcript_complete"])
            self.assertEqual(report["collection_failures"], [])
            self.assertEqual(len(report["collection"]), row["case_count"])
            self.assertEqual(len(report["reports"]), 3 * row["case_count"])
            for collection in report["collection"]:
                phases = [event for event in report["reports"] if event["nodeid"] == collection["nodeid"]]
                self.assertEqual([event["when"] for event in phases], ["setup", "call", "teardown"])
                self.assertTrue(
                    all(event["outcome"] == "passed" and event["wasxfail"] is False for event in phases)
                )
            reports += len(report["reports"])
            outcome = receipt["outcome"]
            self.assertEqual(
                [outcome[key] for key in ("status", "collected", "passed", "failed")], row["expected_outcome"]
            )
            self.assertEqual(outcome["skipped"], 0)
            count = totals.setdefault(row["task_id"], {"original_inputs": 0, "separate_controls": 0})
            count[row["role"]] += outcome["passed"]
        self.assertEqual((len(seen), reports), (25, 672))
        self.assertEqual(
            totals,
            {
                "Mbpp/554": {"original_inputs": 107, "separate_controls": 5},
                "Mbpp/11": {"original_inputs": 106, "separate_controls": 6},
            },
        )
        self.assertEqual(result["case_counts_by_candidate"], totals)
        self.assertEqual(result["passed_cases"], 224)
        self.assertEqual(
            [
                result[key]
                for key in (
                    "passed_original_cases",
                    "passed_proposed_domain_original_cases",
                    "passed_upstream_only_original_cases",
                    "passed_separate_control_cases",
                )
            ],
            [213, 212, 1, 11],
        )
        self.assertEqual(result["request_indices"], list(range(24)))
        self.assertEqual(result["unique_container_count"], len(seen))
        self.assertTrue(summary["complete"])
        self.assertTrue(summary["shared_services_unchanged"])
        self.assertTrue(summary["prepared_evidence_unchanged"])
        self.assertEqual(
            [summary[key] for key in ("planned_requests", "retained_requests", "started_requests")],
            [24, 24, 24],
        )
        self.assertEqual([summary[key] for key in ("unstarted_requests", "unretained_requests")], [0, 0])
        self.assertFalse(result["research_approval"])
        self.assertFalse(result["automatic_retry"])
