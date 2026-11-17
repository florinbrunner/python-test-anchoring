"""Fixed six-request synthetic receipts; no Docker or stored Python execution."""

import copy
import hashlib
import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.curation import validate_development_small_batch01 as driver


class SmallBatchQualificationTests(unittest.TestCase):
    def setUp(self):
        from scripts.curation.development_materials_batch02 import historical_builder_verification

        self.enterContext(historical_builder_verification())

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
            index = len(calls) - 2
            intent = "probe-intent.json" if probe else f"request-{index:02d}-intent.json"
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
            request = requests[index]
            expected = plan["schedule"][index]["expected_outcome"]
            item["outcome"] = dict(
                status=expected[0],
                collected=expected[1],
                passed=expected[2],
                failed=expected[3],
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
            attempt = root / "material-attempt-01"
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
                return result, calls

    def test_one_probe_six_witnesses_and_expected_bug_failures_without_retry(self):
        result, calls = self.synthetic_run()
        self.assertTrue(result["complete"])
        self.assertEqual(len(calls), 7)
        self.assertEqual(result["confirmed_distinct_cleaned_containers"], 7)
        self.assertEqual((result["retained_requests"], result["started_requests"]), (6, 6))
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
                elif fault in ("services_changed", "source_changed"):
                    self.assertEqual(len(calls), 7)
                    self.assertEqual(result["started_requests"], 6)
                else:
                    self.assertEqual(len(calls), 2)
                    self.assertEqual(result["started_requests"], 1)
                self.assertEqual(
                    result["retained_requests"],
                    0
                    if fault.startswith("probe") or fault == "interruption"
                    else 6
                    if fault in ("services_changed", "source_changed")
                    else 1,
                )

    def test_fixed_plan_default_denies_all_runtime_and_build_effects(self):
        with patch("ast.parse", side_effect=AssertionError("no candidate host parser")):
            plan, requests = driver.verified_plan()
        self.assertEqual(plan["build_authorized"], driver.BUILD_AUTHORIZED)
        self.assertEqual(plan["execution_authorized"], driver.EXECUTION_AUTHORIZED)
        disabled = {**plan, "build_authorized": False, "execution_authorized": False}
        self.assertEqual(len(requests), 6)
        self.assertEqual(
            plan["aggregate_bounds"], dict(containers=7, in_container_seconds=70, max_active_containers=1)
        )
        for index in (0, 2, 4):
            self.assertEqual(requests[index].suite, requests[index + 1].suite)
            self.assertEqual(plan["schedule"][index]["expected_outcome"], ["passed", 1, 1, 0])
            self.assertEqual(plan["schedule"][index + 1]["expected_outcome"], ["failed", 1, 0, 1])
        with (
            patch.object(driver, "verified_plan", return_value=(disabled, requests)),
            patch.object(driver, "verified_runtime") as runtime,
            patch.object(Path, "mkdir") as mkdir,
        ):
            with self.assertRaisesRegex(ValueError, "not authorized"):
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
                    driver.common.digest(ordinary(Path(driver.builder.__file__))),
                    driver.common.digest(driver.common.encoded(disabled)),
                    target=plan["build_target"],
                )
            command.assert_not_called()

    def test_review_metadata_stays_outside_image_and_old_identity_needs_exact_history(self):
        from src.test_anchoring.execution.restricted_image import SOURCE_MAP, verify_inputs

        prior = driver.common.json_value(
            driver.baseline.prior_tooling()["config/sandbox/reusable-image.json"]
        )
        with self.assertRaises(ValueError):
            verify_inputs(prior)
        with driver.baseline.historical_verification():
            self.assertEqual(verify_inputs(prior), prior["image_id"])
        schema = driver.common.json_value(
            driver.baseline.read(f"{driver.baseline.RECORDS}/schema-materials.json")
        )
        for row in schema["materials"]:
            self.assertNotIn(row["source_task_path"], SOURCE_MAP)
            self.assertIn(row["readonly_path"], SOURCE_MAP)
            self.assertEqual(SOURCE_MAP[row["readonly_path"]], row["image_path"])
        read = driver.baseline.read
        path = schema["materials"][0]["source_task_path"]
        record = driver.common.json_value(read(path))
        record["reviews"] = [{"trusted_synthetic_test_only": True}]
        with patch.object(
            driver.baseline,
            "read",
            side_effect=lambda name: driver.common.encoded(record) if name == path else read(name),
        ):
            self.assertEqual(driver.baseline.materials()[1][0]["reviews"], record["reviews"])
            record["public"]["specification"] += " changed material"
            with self.assertRaises(ValueError):
                driver.baseline.materials()

    def test_transitive_acceptance_and_service_input_tampering_is_refused(self):
        from src.test_anchoring.execution import restricted_image

        plan, _ = driver.verified_plan()
        for name in (
            "scripts/curation/validate_mbpp4.py",
            "scripts/curation/supplement_mbpp4.py",
            "config/sandbox/reusable-build-02.json",
        ):
            self.assertIn(name, plan["host_inputs_sha256"])
            changed = dict(plan["host_inputs_sha256"], **{name: "0" * 64})
            with self.subTest(name=name), patch.object(driver, "host_hashes", return_value=changed):
                with self.assertRaisesRegex(ValueError, "execution plan differs"):
                    driver.verified_plan()
            manifest = {key: plan[key] for key in driver.IMAGE_KEYS}
            manifest["image_id"] = "sha256:" + "a" * 64
            with patch.object(restricted_image, "host_hashes", return_value=changed):
                with self.assertRaisesRegex(ValueError, "identity mismatch"):
                    restricted_image.verify_inputs(manifest)

    def test_copy_only_dependency_base_never_installs_downloads_or_overwrites_foreign_tag(self):
        plan, _ = driver.verified_plan()
        self.assertIn("--network=none", plan["build_command"])
        self.assertIn("--pull=false", plan["build_command"])
        self.assertNotIn("--network=default", plan["build_command"])
        recipe = (
            driver.baseline.read("config/sandbox/development-small-batch01.Dockerfile").decode().splitlines()
        )
        self.assertEqual(recipe[0], "FROM " + plan["dependency_base"]["local_tag"])
        self.assertEqual({line.split()[0] for line in recipe}, {"FROM", "COPY"})

        class SyntheticControl(driver.builder.DockerControl):
            def __init__(self, fault=None):
                self.fault = fault
                self.commands: list[list[str]] = []

            def metadata(self, arguments: list[str], *, seconds: float = 10) -> Any:
                if self.fault == "missing_base":
                    raise OSError("synthetic missing dependency image")
                identity = (
                    "wrong foreign image"
                    if self.fault == "foreign_tag" and arguments[-1] == plan["dependency_base"]["local_tag"]
                    else plan["dependency_base"]["image_id"]
                )
                return dict(
                    Id=identity,
                    Architecture="arm64",
                    Config=dict(
                        Labels={"org.gatech.team18.task": "T002"},
                        User="65532:65532",
                        WorkingDir="/tmp",
                        Entrypoint=["/usr/bin/env"],
                    ),
                )

            def command(self, arguments: list[str], *, seconds: float = 10) -> bytes:
                self.commands.append(arguments)
                return (
                    (plan["dependency_base"]["local_tag"] + "\n").encode()
                    if self.fault == "foreign_tag"
                    else b""
                )

        good = SyntheticControl()
        driver.builder.prepare_cached_dependency(good, plan)
        self.assertEqual(
            good.commands[-1],
            ["image", "tag", plan["dependency_base"]["image_id"], plan["dependency_base"]["local_tag"]],
        )
        for fault in ("missing_base", "foreign_tag"):
            control = SyntheticControl(fault)
            with self.subTest(fault=fault), self.assertRaises((OSError, ValueError)):
                driver.builder.prepare_cached_dependency(control, plan)
            self.assertFalse(
                any(command[:2] in (["image", "tag"], ["image", "pull"]) for command in control.commands)
            )

    def test_installed_plain_builder_inspection_requires_unambiguous_local_driver(self):
        driver.builder.require_local_builder(
            b"Name: default\nDriver: docker\n\nNodes:\nName: default\nEndpoint: unix:///synthetic\n"
        )
        for raw in (
            b"Name: default\nDriver: docker-container\n",
            b"Name: remote\nDriver: docker\n",
            b"Name: default\nDriver: docker\nDriver: docker-container\n",
            b"Name: default\nDriver:\n",
            b"unknown flag: --format\n",
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                driver.builder.require_local_builder(raw)
