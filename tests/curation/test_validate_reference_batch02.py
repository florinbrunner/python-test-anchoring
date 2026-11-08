"""Inert subset, admission, retention and retry-boundary checks; no stored Python runs."""

import copy
import hashlib
import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.curation import validate_reference_batch02 as driver
from src.test_anchoring.execution.restricted_image import source_snapshot, verify_inputs
from tests.curation.historical_inputs import (
    BATCH03_HISTORY,
    batch03_prior_inputs,
    batch03_snapshot,
    retained_batch03_inputs,
)


class Batch02ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(retained_batch03_inputs())

    def test_historical_source_overlay_preserves_strict_current_refusal(self):
        manifest = json.loads(batch03_prior_inputs()["config/sandbox/reusable-image.json"])
        snapshot = batch03_snapshot()
        self.assertEqual(
            {name: hashlib.sha256(raw).hexdigest() for name, raw in snapshot.items()},
            manifest["inputs_sha256"],
        )
        with self.assertRaisesRegex(ValueError, "image/source identity mismatch"):
            verify_inputs(manifest)
        with (
            patch.object(driver, "source_snapshot", side_effect=source_snapshot),
            self.assertRaisesRegex(ValueError, "execution plan differs"),
        ):
            driver.verified_plan()
        read = driver.baseline.read
        with (
            patch.object(
                driver.baseline,
                "read",
                side_effect=lambda name: read(name) + b" " if name == BATCH03_HISTORY else read(name),
            ),
            self.assertRaisesRegex(ValueError, "historical batch03 archive differs"),
        ):
            batch03_snapshot()

    def test_retained_attempt_and_promoted_image_preserve_executed_intent(self):
        records = driver.ROOT / driver.RECORDS
        result = json.loads((records / "result.json").read_bytes())
        reviewed = (records / "execution-plan.json").read_bytes()
        executed = (records / "attempt-01/plan.json").read_bytes()
        self.assertEqual(driver.common.digest(reviewed), result["reviewed_plan_sha256"])
        self.assertEqual(driver.common.digest(executed), result["executed_plan_sha256"])
        self.assertNotEqual(reviewed, executed)
        self.assertEqual(json.loads(reviewed), json.loads(executed))
        self.assertEqual(
            (records / "executed-driver.py.txt").read_bytes(), (driver.ROOT / driver.DRIVER).read_bytes()
        )
        self.assertEqual(
            driver.common.digest((records / "executed-driver.py.txt").read_bytes()),
            result["executed_driver_sha256"],
        )
        image = json.loads((records / "image.json").read_bytes())
        runtime = json.loads((records / "attempt-01/runtime.json").read_bytes())
        promoted = json.loads(batch03_prior_inputs()["config/sandbox/reusable-image.json"])
        for key in (*driver.IMAGE_KEYS, "image_id"):
            self.assertEqual(promoted[key], image[key])
            if key != "base_image":
                self.assertEqual(runtime[key], image[key])
        ids: set[str] = set()
        passed = 0
        plan = json.loads(executed)
        for index in [None, *range(13, 49)]:
            stem = "probe" if index is None else f"request-{index:02}"
            receipt = json.loads((records / f"attempt-01/{stem}.json").read_bytes())
            self.assertTrue(receipt["boundary_verified"])
            self.assertTrue(receipt["cleanup_confirmed"])
            self.assertNotIn(receipt["container_id"], ids)
            ids.add(receipt["container_id"])
            self.assertEqual(
                hashlib.sha256(receipt["raw_output"].encode("latin-1")).hexdigest(), receipt["output_sha256"]
            )
            if index is not None:
                row = plan["schedule"][index - 13]
                outcome = receipt["outcome"]
                self.assertEqual(outcome["status"], "passed")
                self.assertEqual(
                    (outcome["collected"], outcome["passed"], outcome["failed"]),
                    (row["case_count"], row["case_count"], 0),
                )
                for key in ("suite_sha256", "implementation_sha256"):
                    self.assertEqual("sha256:" + outcome[key], row[key])
                passed += outcome["passed"]
        self.assertEqual((len(ids), passed), (37, 339))
        self.assertEqual(result["passed_cases"], passed)
        self.assertFalse(result["master_complete"])
        self.assertEqual(
            (records / "attempt-01/services-before.jsonl").read_bytes(),
            (records / "attempt-01/services-after.jsonl").read_bytes(),
        )

    def test_immutable_master_subset_and_registry_are_bound(self):
        master, _ = driver.baseline.verified_master()
        with patch(
            "scripts.curation.prepare_reference_batch02.prepared",
            side_effect=AssertionError("historical generator must not run"),
        ):
            plan, selected = driver.verified_plan()
        self.assertEqual(len(selected), 36)
        self.assertEqual([row["request_index"] for row in plan["schedule"]], list(range(13, 49)))
        self.assertEqual({row["task_id"] for row in plan["schedule"]}, {"Mbpp/57", "Mbpp/226", "Mbpp/308"})
        self.assertEqual(
            sum(row["case_count"] for row in plan["schedule"] if row["role"] == "original_inputs"), 316
        )
        self.assertEqual(
            sum(row["case_count"] for row in plan["schedule"] if row["role"] == "separate_controls"), 23
        )
        self.assertEqual(plan["master_accounting"]["deferred_master_indices"], list(range(13)))
        self.assertFalse(plan["master_accounting"]["master_complete"])
        self.assertEqual(
            (master["request_count"], master["original_input_count"], master["separate_control_count"]),
            (49, 432, 27),
        )
        for request, row, original in zip(selected, plan["schedule"], master["schedule"][13:], strict=True):
            for key in ("request_index", "task_id", "suite_sha256", "implementation_sha256", "admission"):
                self.assertEqual(row[key], original[key])
            self.assertEqual(driver.common.digest(request.suite), original["suite_sha256"])
            self.assertEqual(driver.common.digest(request.implementation), original["implementation_sha256"])
        registry = json.loads(driver.baseline.read("config/sandbox/implementation-registry.json"))
        ids = {row["implementation_sha256"] for row in registry["entries"]}
        self.assertNotIn(master["schedule"][0]["implementation_sha256"].removeprefix("sha256:"), ids)

    def test_plan_source_registry_and_split_tampering_fail_closed(self):
        read = driver.baseline.read
        for name, message in [
            (f"{driver.baseline.RECORDS}/plan.json", "master plan differs"),
            (f"{driver.baseline.preparation.FIXTURES}/mbpp-57-reference.py.txt", "preparation bytes differ"),
            (f"{driver.RECORDS}/split.json", "split differs"),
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
        disabled = copy.deepcopy(plan)
        disabled["build_authorized"] = False
        disabled["execution_authorized"] = False
        with (
            patch.object(driver, "verified_plan", return_value=(disabled, selected)),
            patch.object(driver, "verified_runtime") as runtime,
            patch.object(Path, "mkdir") as mkdir,
        ):
            with self.assertRaisesRegex(ValueError, "execution is not authorized"):
                driver.execute()
            runtime.assert_not_called()
            mkdir.assert_not_called()
        disabled["build_operator_sha256"] = driver.common.digest(
            driver.builder.ordinary_bytes(driver.ROOT / driver.BUILDER)
        )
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
                    target="reference-batch02-subset",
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
                self.assertTrue((attempt / f"request-{index + 12:02d}.json").is_file())
            if index >= 0:
                intent = json.loads((attempt / f"request-{index + 13:02d}-intent.json").read_text())
                self.assertEqual(intent["request_index"], index + 13)
                self.assertEqual(intent["suite_sha256"], plan["schedule"][index]["suite_sha256"])
            calls.append(kwargs)
            item: dict[str, Any] = {
                "container_id": f"synthetic-{len(calls)}",
                "boundary_verified": True,
                "cleanup_confirmed": True,
                "raw_output": "synthetic assertion report; no source executed",
            }
            if index == -1:
                if fault == "probe":
                    item["boundary_verified"] = False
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
                    self.assertTrue((attempt / "request-14-intent.json").is_file())
                    self.assertFalse((attempt / "request-14.json").exists())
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
                    [316, 316, 0, 23],
                )
                return result, calls

    def test_one_probe_and_36_requests_keep_full_denominators(self):
        result, calls = self.synthetic_run()
        self.assertTrue(result["complete"])
        self.assertEqual((len(calls), result["retained_requests"], result["started_requests"]), (37, 36, 36))
        self.assertEqual((result["unstarted_requests"], result["unretained_requests"]), (0, 0))
        self.assertTrue(result["shared_services_unchanged"])
        self.assertTrue(result["prepared_evidence_unchanged"])
        self.assertFalse(result["research_approval"])

    def test_stop_on_first_uncertain_receipt_without_automatic_retry(self):
        for fault, retained, started in (
            ("probe", 0, 0),
            ("outcome", 2, 2),
            ("hash", 2, 2),
            ("cleanup", 2, 2),
            ("boundary", 2, 2),
            ("duplicate", 2, 2),
            ("interruption", 1, 2),
        ):
            with self.subTest(fault=fault):
                result, calls = self.synthetic_run(fault)
                self.assertFalse(result["complete"])
                self.assertEqual(
                    (result["retained_requests"], result["started_requests"]), (retained, started)
                )
                self.assertEqual(len(calls), started + 1)
                self.assertEqual(
                    (result["unstarted_requests"], result["unretained_requests"]),
                    (36 - started, 36 - retained),
                )

    def test_postflight_or_source_change_cannot_be_reported_complete(self):
        for fault in ("services_changed", "service_inspection", "source_changed"):
            with self.subTest(fault=fault):
                result, _ = self.synthetic_run(fault)
                self.assertFalse(result["complete"])
                self.assertEqual(result["retained_requests"], 36)
