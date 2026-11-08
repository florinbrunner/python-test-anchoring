"""Synthetic serial retention and refusal checks; no containers or candidate execution."""

import copy
import hashlib
import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.curation import validate_development_references as driver
from src.test_anchoring.execution.restricted_image import verify_inputs
from tests.curation.historical_inputs import retained_inputs


class DevelopmentExecutionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(retained_inputs())

    def test_activation_plan_and_explicitly_disabled_gates(self):
        # The old image/plan must reject today's changed source. Historical proof
        # is checked only under a pinned inert snapshot in this test.
        with self.assertRaisesRegex(ValueError, "execution plan differs"):
            driver.verified_plan()
        with self.assertRaisesRegex(ValueError, "image/source identity mismatch"):
            verify_inputs(json.loads(driver.preparation.read("config/sandbox/reusable-image.json")))
        archive = json.loads(
            driver.preparation.read("records/curation/development-reference-batch-02/historical-sources.json")
        )
        historical = driver.source_snapshot()
        historical.update({name: source.encode() for name, source in archive["sources"].items()})
        with patch.object(driver, "source_snapshot", return_value=historical):
            plan, selected = driver.verified_plan()
        self.assertEqual(len(selected), 49)
        self.assertTrue(plan["build_authorized"])
        self.assertTrue(plan["execution_authorized"])
        self.assertEqual(plan["build_target"], "development-references")
        self.assertEqual(
            plan["inputs_sha256"],
            {name: hashlib.sha256(raw).hexdigest() for name, raw in historical.items()},
        )
        self.assertIn("src/test_anchoring/execution/curation_types.py", plan["inputs_sha256"])
        disabled_execution = copy.deepcopy(plan)
        disabled_execution["execution_authorized"] = False
        with (
            patch.object(driver, "verified_plan", return_value=(disabled_execution, selected)),
            patch.object(driver, "verified_runtime") as runtime,
            patch.object(driver.preparation, "read") as read_image,
            patch.object(Path, "mkdir") as mkdir,
        ):
            with self.assertRaisesRegex(ValueError, "execution is not authorized"):
                driver.execute()
            runtime.assert_not_called()
            read_image.assert_not_called()
            mkdir.assert_not_called()
        disabled = copy.deepcopy(plan)
        disabled["build_authorized"] = False
        disabled["build_operator_sha256"] = driver.builder.digest(
            driver.builder.ordinary_bytes(Path(driver.builder.__file__))
        )
        disabled_raw = driver.common.encoded(disabled)
        read = driver.builder.ordinary_bytes
        with (
            patch.object(
                driver.builder,
                "ordinary_bytes",
                side_effect=lambda path: disabled_raw if path.name == "execution-plan.json" else read(path),
            ),
            patch.object(driver.builder, "capture") as process,
        ):
            with self.assertRaisesRegex(ValueError, "build is not authorized"):
                driver.builder.build(
                    disabled["build_operator_sha256"],
                    driver.common.digest(disabled_raw),
                    target="development-references",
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
            patch.object(driver.preparation, "read", return_value=driver.common.encoded(manifest)),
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
                patch.object(driver.preparation, "read", return_value=driver.common.encoded(manifest)),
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
                    [438, 434, 4, 27],
                )
                return result, calls

    def test_one_probe_and_49_requests_keep_full_denominators(self):
        result, calls = self.synthetic_run()
        self.assertTrue(result["complete"])
        self.assertEqual((len(calls), result["retained_requests"], result["started_requests"]), (50, 49, 49))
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
                    (49 - started, 49 - retained),
                )

    def test_postflight_or_source_change_cannot_be_reported_complete(self):
        for fault in ("services_changed", "service_inspection", "source_changed"):
            with self.subTest(fault=fault):
                result, _ = self.synthetic_run(fault)
                self.assertFalse(result["complete"])
                self.assertEqual(result["retained_requests"], 49)
