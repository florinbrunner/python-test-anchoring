"""Finite profile, preservation and refusal checks; no candidate parsing or Docker."""

import ast
import builtins
import copy
import hashlib
import io
import json
import runpy
import subprocess
import sys
import tempfile
import unittest
import warnings
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from scripts.curation import build_supplement as builder
from scripts.curation import development_materials_batch02 as batch
from scripts.curation import validate_development_materials_batch02 as driver
from src.test_anchoring.execution import (
    implementation_registry,
    request_backend,
    restricted_image,
    restricted_report,
)
from src.test_anchoring.execution.restricted_launcher import DockerControl


class RemainingDevelopmentTests(unittest.TestCase):
    def test_actual_retained_report_strict_replay_and_selector_restoration(self):
        default = implementation_registry.REGISTRY_PATH
        original = driver.original_attempt()
        item = original["request-00.json"]
        raw = item["raw_output"].encode(item["raw_output_encoding"])
        _, all_requests = batch.schedule()
        with (
            patch.object(ast, "parse", side_effect=AssertionError("no candidate parsing")),
            patch.object(builtins, "compile", side_effect=AssertionError("no candidate compilation")),
            patch.object(builtins, "exec", side_effect=AssertionError("no candidate execution")),
            patch.object(builtins, "eval", side_effect=AssertionError("no candidate evaluation")),
            patch.object(subprocess, "Popen", side_effect=AssertionError("no processes")),
            patch.object(DockerControl, "command", side_effect=AssertionError("no Docker")),
            patch.object(DockerControl, "metadata", side_effect=AssertionError("no Docker")),
            batch.image_profile(),
        ):
            self.assertFalse(restricted_report.receipt_valid(raw.splitlines()[0], all_requests[0]))
            with self.assertRaisesRegex(RuntimeError, "synthetic interruption"):
                with driver.fixed_registry():
                    replay = driver.adoption_replay()
                    self.assertEqual(replay["original_outcome"]["status"], "infrastructure_error")
                    self.assertEqual(replay["adopted_outcome"]["status"], "passed")
                    self.assertFalse(replay["runtime_reexecution"])
                    self.assertTrue(replay["lead_adoption_required"])
                    for request in all_requests:
                        identity = driver.prepare(request).implementation_sha256
                        entry = restricted_report.implementation_entry(identity)
                        self.assertEqual(entry.registry_sha256, driver.IMAGE_REGISTRY_SHA256)
                        self.assertEqual(request_backend.implementation_entry(identity), entry)
                    self.assertEqual(request_backend.load_registry(), implementation_registry.load_registry())
                    with self.assertRaisesRegex(ValueError, "ambient registry"):
                        with driver.fixed_registry():
                            self.fail("nested selector admitted")
                    frames = [json.loads(line) for line in raw.splitlines()]
                    prepared = driver.prepare(all_requests[0])
                    outer = driver.Observation(
                        prepared.suite_sha256,
                        prepared.implementation_sha256,
                        item["outcome"]["runtime_provenance"],
                        boundary_verified=True,
                        fresh_environment=True,
                        cleanup_confirmed=True,
                        outer_observer_healthy=True,
                        trusted_outer_completion=True,
                        exit_code=0,
                    )
                    mutations = [
                        lambda f: f[0].update(registry_sha256="0" * 64),
                        lambda f: f[1].update(registry_sha256="0" * 64),
                        lambda f: f[1].update(implementation_sha256="0" * 64),
                        lambda f: f[1].update(public_functions=["other"]),
                        lambda f: f[1].update(pytest_version="0.0.0"),
                        lambda f: f[1]["reports"].pop(),
                        lambda f: f[1].update(transcript="changed"),
                        lambda f: f[1].update(pytest_exit_code=1),
                        lambda f: f[1].update(suite_completed=False),
                        lambda f: f[1].update(extra=True),
                    ]
                    for mutate in mutations:
                        changed = copy.deepcopy(frames)
                        mutate(changed)
                        wire = ("\n".join(json.dumps(frame) for frame in changed) + "\n").encode()
                        self.assertEqual(
                            restricted_report.report_evidence(
                                wire,
                                all_requests[0],
                                outer,
                                transport_complete=True,
                            ).status,
                            "infrastructure_error",
                        )
                    for wire in (raw + b"{}\n", raw.splitlines()[1]):
                        self.assertEqual(
                            restricted_report.report_evidence(
                                wire,
                                all_requests[0],
                                outer,
                                transport_complete=True,
                            ).status,
                            "infrastructure_error",
                        )
                    self.assertEqual(
                        restricted_report.report_evidence(
                            raw,
                            all_requests[0],
                            replace(outer, cleanup_confirmed=False),
                            transport_complete=True,
                        ).status,
                        "infrastructure_error",
                    )
                    raise RuntimeError("synthetic interruption")
            self.assertEqual(implementation_registry.REGISTRY_PATH, default)
            with driver.fixed_registry():
                self.assertEqual(driver.adoption_replay(), replay)
            self.assertEqual(implementation_registry.REGISTRY_PATH, default)
            self.assertEqual(driver.original_attempt(), original)

    def test_adoption_refuses_changed_custody_capture_boundary_and_source(self):
        original = driver.original_attempt()
        with batch.image_profile(), driver.fixed_registry():
            for file, field, value in (
                ("request-00.json", "cleanup_confirmed", False),
                ("probe.json", "boundary_verified", False),
                ("request-00.json", "output_sha256", "0" * 64),
            ):
                changed = copy.deepcopy(original)
                changed[file][field] = value
                with patch.object(driver, "original_attempt", return_value=changed):
                    with self.assertRaises(ValueError):
                        driver.adoption_replay()
            changed = copy.deepcopy(original)
            changed["request-00.json"]["capture"]["input_complete"] = False
            with patch.object(driver, "original_attempt", return_value=changed):
                with self.assertRaisesRegex(ValueError, "capture differs"):
                    driver.adoption_replay()
            ordinary = batch.read
            for path in (
                f"{driver.RECORDS}/attempt-01-custody.json",
                f"{driver.RECORDS}/attempt-01/request-00.json",
            ):
                with patch.object(
                    batch,
                    "read",
                    side_effect=lambda name, path=path: ordinary(name) + (b" " if name == path else b""),
                ):
                    with self.assertRaisesRegex(ValueError, "custody differs|artifact differs"):
                        driver.adoption_replay()
            with patch.object(driver, "source_snapshot", return_value={}):
                with self.assertRaisesRegex(ValueError, "source, authority or denominator"):
                    driver.adoption_replay()

    def test_continuation_executes_only_remaining_indices_and_counts_both_probes(self):
        plan, requests = driver.verified_plan()
        self.assertEqual(plan["execution_authorized"], driver.EXECUTION_AUTHORIZED)
        self.assertEqual([row["request_index"] for row in plan["schedule"]], list(range(1, 30)))
        original = driver.original_attempt()
        seen: list[int] = []

        @contextmanager
        def synthetic_runtime(manifest):
            yield object(), manifest["image_id"], {}, Path("unused"), {"synthetic": True}

        def synthetic_run(control, image, profile, path, case, *, boundary_verified, request=None):
            # Explicit synthetic outer fixtures test orchestration only; no candidate runs.
            if case == "probe":
                return {"boundary_verified": True, "cleanup_confirmed": True, "container_id": "fresh-probe"}
            index = len(seen)
            self.assertEqual(request, requests[index])
            seen.append(plan["schedule"][index]["request_index"])
            expected = plan["schedule"][index]["expected_outcome"]
            prepared = driver.prepare(request)
            return {
                "boundary_verified": True,
                "cleanup_confirmed": True,
                "container_id": f"new-{index}",
                "outcome": {
                    "status": expected[0],
                    "collected": expected[1],
                    "passed": expected[2],
                    "failed": expected[3],
                    "suite_sha256": prepared.suite_sha256,
                    "implementation_sha256": prepared.implementation_sha256,
                },
                "raw_output": "{}\n"
                + json.dumps(
                    {
                        "transcript_complete": True,
                        "transcript": "E   AssertionError\nFAILED test_suite.py::test_witness - AssertionError\n",
                    }
                )
                + "\n",
            }

        with (
            tempfile.TemporaryDirectory() as temporary,
            patch.object(driver, "PRIVATE_RECORDS", Path(temporary).resolve()),
            patch.object(
                driver, "_verified_plan", return_value=({**plan, "execution_authorized": True}, requests)
            ),
            patch.object(driver, "verified_runtime", side_effect=synthetic_runtime),
            patch.object(driver, "service_snapshot", return_value=[]),
            patch.object(driver, "_run_one", side_effect=synthetic_run),
            patch.object(subprocess, "Popen", side_effect=AssertionError("no processes")),
        ):
            result = driver.execute()
            self.assertTrue(result["complete"], result)
            self.assertEqual(seen, list(range(1, 30)))
            self.assertEqual(result["confirmed_distinct_cleaned_containers"], 32)
            self.assertEqual(result["started_requests"], 29)
            self.assertEqual(result["adopted_prior_requests"], 1)
        self.assertEqual(driver.original_attempt(), original)

    def test_runtime_envelope_preserves_build_and_refuses_coherent_extra_changes(self):
        with (
            patch.object(ast, "parse", side_effect=AssertionError("no host candidate parser")),
            patch.object(builtins, "compile", side_effect=AssertionError("no host candidate compiler")),
            patch.object(subprocess, "Popen", side_effect=AssertionError("no processes permitted")),
            patch.object(driver, "verified_runtime", side_effect=AssertionError("no runtime effects")),
        ):
            plan, requests = driver.verified_plan()
            build = driver.common.json_value(batch.read(f"{driver.RECORDS}/build-image.json"))
            runtime = driver.common.json_value(batch.read(plan["image_manifest_path"]))
            build_plan = driver.common.json_value(batch.read(f"{driver.RECORDS}/build-plan.json"))
            self.assertFalse(build_plan["execution_authorized"])
            self.assertEqual(plan["execution_authorized"], driver.EXECUTION_AUTHORIZED)
            self.assertEqual(len(requests), 29)
            self.assertEqual(plan["schedule"], build_plan["schedule"][1:])
            self.assertEqual(plan["resources"], build_plan["resources"])
            self.assertEqual(plan["aggregate_bounds"]["containers"], 30)
            self.assertEqual(len(runtime["inputs_sha256"]), 38)
            self.assertEqual(len(runtime["host_inputs_sha256"]), 26)
            self.assertEqual({key for key in runtime if runtime[key] != build[key]}, {"host_inputs_sha256"})
            self.assertEqual(
                {
                    key
                    for key, value in runtime["host_inputs_sha256"].items()
                    if value != build["host_inputs_sha256"][key]
                },
                {driver.DRIVER},
            )
            for flag in ("runtime_verified", "probe_verified", "qualified"):
                self.assertNotIn(flag, runtime)
            binding = driver.common.json_value(batch.read(plan["runtime_host_binding_path"]))
            self.assertEqual(
                binding["runtime_plan"]["sha256"], driver.common.digest(driver.common.encoded(plan))
            )
            ordinary = batch.read
            altered = []
            for field in ("image_id", "profile_sha256", "qualified"):
                changed = copy.deepcopy(runtime)
                changed[field] = True if field == "qualified" else "synthetic changed identity"
                altered.append((changed, plan))
            for field in ("inputs_sha256", "host_inputs_sha256", "source_map"):
                changed = copy.deepcopy(runtime)
                changed[field][next(key for key in changed[field] if key != driver.DRIVER)] = "changed"
                altered.append((changed, plan))
            changed = copy.deepcopy(runtime)
            changed["host_inputs_sha256"][driver.DRIVER] = "0" * 64
            coherent_plan = copy.deepcopy(plan)
            coherent_plan["host_inputs_sha256"][driver.DRIVER] = "0" * 64
            altered.append((changed, coherent_plan))
            for changed, selected_plan in altered:
                raw = driver.common.encoded(changed)
                selected_plan = {**selected_plan, "image_manifest_sha256": driver.common.digest(raw)}
                with (
                    patch.object(
                        batch,
                        "read",
                        side_effect=lambda path, raw=raw: (
                            raw if path == plan["image_manifest_path"] else ordinary(path)
                        ),
                    ),
                    batch.image_profile(),
                    self.assertRaisesRegex(ValueError, "runtime envelope|identity mismatch"),
                ):
                    driver.runtime_host_binding(selected_plan)
            for name in driver.BUILD_ARTIFACTS:
                path = f"{driver.RECORDS}/{name}"
                with patch.object(
                    batch,
                    "read",
                    side_effect=lambda selected, path=path: (
                        ordinary(selected) + b" " if selected == path else ordinary(selected)
                    ),
                ):
                    with self.assertRaisesRegex(ValueError, "accepted build artifact differs"):
                        driver.inputs()

    def test_module_cli_uses_profiled_canonical_builder_and_restores_on_refusal(self):
        plan, _ = driver.verified_plan()
        self.assertEqual(plan["build_authorized"], driver.BUILD_AUTHORIZED)
        self.assertEqual(plan["execution_authorized"], driver.EXECUTION_AUTHORIZED)
        before = (
            copy.deepcopy(restricted_image.DEPENDENCY_BASE),
            copy.deepcopy(builder.DEPENDENCY_BASE),
            list(builder.SMALL_BATCH_TAG_COMMAND),
        )
        metadata_calls = []

        class MetadataBoundary(Exception):
            pass

        class InertControl(DockerControl):
            def __init__(self):
                super().__init__(["unused"], {})

            def metadata(self, arguments, *, seconds=10):
                metadata_calls.append(arguments)
                raise MetadataBoundary("inert metadata boundary; no Docker")

            def command(self, arguments, *, seconds=10):
                raise AssertionError("no Docker command permitted")

        def inspect_dispatch(operator, reviewed_plan, *, target):
            self.assertEqual(operator, plan["build_operator_sha256"])
            self.assertEqual(reviewed_plan, driver.common.digest(driver.common.encoded(plan)))
            self.assertEqual(target, batch.TARGET)
            self.assertEqual(builder.DEPENDENCY_BASE, plan["dependency_base"])
            self.assertEqual(builder.SMALL_BATCH_TAG_COMMAND, plan["dependency_tag_command"])
            self.assertEqual(restricted_image.DEPENDENCY_BASE, plan["dependency_base"])
            with (
                patch.object(ast, "parse", side_effect=AssertionError("no host candidate parser")),
                patch.object(builtins, "compile", side_effect=AssertionError("no host candidate compiler")),
            ):
                control = InertControl()
                with self.assertRaisesRegex(MetadataBoundary, "inert metadata boundary"):
                    builder.prepare_cached_dependency(control, plan)
                self.assertEqual(metadata_calls[-1][-1], batch.DEPENDENCY_BASE["image_id"])
                for field, message in (
                    ("dependency_base", "cached dependency identity differs"),
                    ("dependency_tag_command", "cached dependency tag command differs"),
                ):
                    changed = {**plan, field: "synthetic changed value"}
                    with self.assertRaisesRegex(ValueError, message):
                        builder.prepare_cached_dependency(control, changed)
                self.assertEqual(len(metadata_calls), 1)
            raise RuntimeError("synthetic interruption before build body")

        argv = [
            driver.common.digest(driver.common.encoded(plan)) if part == "$PLAN_SHA256" else part
            for part in plan["build_operator_command"][2:]
        ]
        with (
            warnings.catch_warnings(),
            patch.object(sys, "argv", argv),
            patch.object(subprocess, "Popen", side_effect=AssertionError("no processes permitted")),
            patch.object(builder, "capture", side_effect=AssertionError("no Docker effects")),
            patch.object(builder, "_build", side_effect=inspect_dispatch) as dispatch,
        ):
            # runpy warns because the test also imports the canonical API for interception.
            warnings.filterwarnings("ignore", category=RuntimeWarning, module="runpy")
            with self.assertRaisesRegex(RuntimeError, "synthetic interruption before build body"):
                runpy.run_module("scripts.curation.build_supplement", run_name="__main__", alter_sys=True)
            dispatch.assert_called_once()
        self.assertFalse(batch._ACTIVE)
        self.assertEqual(
            before,
            (
                restricted_image.DEPENDENCY_BASE,
                builder.DEPENDENCY_BASE,
                builder.SMALL_BATCH_TAG_COMMAND,
            ),
        )

    def test_cli_plan_equals_api_and_retained_bytes_without_effects(self):
        with (
            patch.object(ast, "parse", side_effect=AssertionError("no host candidate parser")),
            patch.object(builtins, "compile", side_effect=AssertionError("no host candidate compiler")),
            patch.object(builder, "capture", side_effect=AssertionError("no Docker effects")),
            patch.object(driver, "verified_runtime", side_effect=AssertionError("no runtime effects")),
            patch.object(sys, "argv", [driver.DRIVER, "--plan"]),
            patch.object(sys, "stdout", new_callable=io.StringIO) as output,
        ):
            self.assertEqual(driver.main(), 0)
            plan, _ = driver.verified_plan()
            self.assertEqual(output.getvalue().encode(), driver.common.encoded(plan))
            self.assertEqual(
                output.getvalue().encode(), batch.read(f"{driver.RECORDS}/continuation-plan.json")
            )

    def test_live_previous_helper_byte_change_fails_ordinary_manifest_verifier(self):
        name = "scripts/curation/development_small_batch01.py"
        with batch.image_profile(), driver.fixed_registry(), tempfile.TemporaryDirectory() as temporary:
            plan, _ = driver._inputs()
            self.assertEqual(plan["host_inputs_sha256"][name], hashlib.sha256(batch.read(name)).hexdigest())
            manifest = {key: copy.deepcopy(plan[key]) for key in driver.IMAGE_KEYS}
            manifest["image_id"] = "sha256:" + "a" * 64
            root = Path(temporary)
            for path in (
                set(plan["source_map"]) | set(plan["host_inputs_sha256"]) | {"config/sandbox/seccomp.json"}
            ):
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(batch.read(path))
            with patch.object(restricted_image, "ROOT", root):
                self.assertEqual(restricted_image.verify_inputs(manifest), manifest["image_id"])
                helper = root / name
                helper.write_bytes(helper.read_bytes() + b"\n# synthetic changed helper\n")
                with self.assertRaisesRegex(ValueError, "identity mismatch"):
                    restricted_image.verify_inputs(manifest)

    def test_wrong_value_failure_is_distinct_from_source_exception(self):
        def evidence(transcript, complete=True):
            return {
                "raw_output": "{}\n"
                + json.dumps({"transcript": transcript, "transcript_complete": complete})
                + "\n"
            }

        assertion = "E   AssertionError\nFAILED test_suite.py::test_witness - AssertionError\n"
        self.assertTrue(driver.assertion_mismatch(evidence(assertion)))
        for item in (
            evidence(assertion, False),
            evidence("E   ValueError\nFAILED test_suite.py::test_witness - ValueError\n"),
            evidence("The word AssertionError does not prove an assertion mismatch."),
            {"raw_output": "not a report"},
        ):
            self.assertFalse(driver.assertion_mismatch(item))

    def test_fixed_pairs_and_disabled_effects_with_candidate_parser_denied(self):
        with (
            patch.object(ast, "parse", side_effect=AssertionError("no host candidate parser")),
            patch.object(builtins, "compile", side_effect=AssertionError("no host candidate compiler")),
            patch.object(builder, "capture", side_effect=AssertionError("no Docker effects")),
            patch.object(driver, "verified_runtime", side_effect=AssertionError("no runtime effects")),
        ):
            plan, requests = driver.verified_plan()
            self.assertEqual(len(requests), 29)
            self.assertEqual(plan["expected_distinct_cleaned_containers"], 32)
            self.assertEqual(plan["build_authorized"], driver.BUILD_AUTHORIZED)
            self.assertEqual(plan["execution_authorized"], driver.EXECUTION_AUTHORIZED)
            self.assertNotIn("Mbpp/429", {r["task_id"] for r in plan["schedule"]})
            for index in range(1, 29, 2):
                self.assertEqual(requests[index].suite, requests[index + 1].suite)
                self.assertEqual(plan["schedule"][index]["expected_outcome"], ["passed", 1, 1, 0])
                self.assertEqual(plan["schedule"][index + 1]["expected_outcome"], ["failed", 1, 0, 1])
            disabled = {**plan, "build_authorized": False, "execution_authorized": False}
            with patch.object(driver, "_verified_plan", return_value=(disabled, requests)):
                with self.assertRaisesRegex(ValueError, "not authorized"):
                    driver.execute()
            ordinary = builder.ordinary_bytes
            with patch.object(
                builder,
                "ordinary_bytes",
                side_effect=lambda path: (
                    driver.common.encoded(disabled) if path.name == "execution-plan.json" else ordinary(path)
                ),
            ):
                with self.assertRaisesRegex(ValueError, "not authorized"):
                    builder.build(
                        plan["build_operator_sha256"],
                        driver.common.digest(driver.common.encoded(disabled)),
                        target=batch.TARGET,
                    )

    def test_fixed_profile_preserves_old_three_and_restores_on_failure(self):
        before = (
            dict(restricted_image.SOURCE_MAP),
            set(restricted_image.HOST_INPUTS),
            restricted_image.CACHED_DOCKERFILE,
            copy.deepcopy(restricted_image.DEPENDENCY_BASE),
            copy.deepcopy(builder.DEPENDENCY_BASE),
            list(builder.SMALL_BATCH_TAG_COMMAND),
        )
        with self.assertRaisesRegex(RuntimeError, "synthetic interruption"):
            with batch.image_profile():
                self.assertEqual(restricted_image.DEPENDENCY_BASE, batch.DEPENDENCY_BASE)
                self.assertTrue(
                    set(before[0])
                    - {
                        "config/sandbox/development-small-batch01.Dockerfile",
                        "config/sandbox/restricted_entry.py",
                        "config/sandbox/implementation-registry.json",
                    }
                    <= set(restricted_image.SOURCE_MAP)
                )
                with self.assertRaisesRegex(ValueError, "profile"):
                    with batch.image_profile():
                        self.fail("nested profile admitted")
                raise RuntimeError("synthetic interruption")
        self.assertEqual(
            before,
            (
                restricted_image.SOURCE_MAP,
                restricted_image.HOST_INPUTS,
                restricted_image.CACHED_DOCKERFILE,
                restricted_image.DEPENDENCY_BASE,
                builder.DEPENDENCY_BASE,
                builder.SMALL_BATCH_TAG_COMMAND,
            ),
        )

    def test_actual_strict_manifest_verifier_and_context_copy_remain_active(self):
        with batch.image_profile(), driver.fixed_registry():
            plan, _ = driver._inputs()
            manifest = {key: copy.deepcopy(plan[key]) for key in driver.IMAGE_KEYS}
            manifest["image_id"] = "sha256:" + "a" * 64
            self.assertEqual(restricted_image.verify_inputs(manifest), manifest["image_id"])
            for key in ("inputs_sha256", "host_inputs_sha256", "dependency_base"):
                modified = copy.deepcopy(manifest)
                modified[key][next(iter(modified[key]))] = "changed"
                with self.assertRaisesRegex(ValueError, "identity"):
                    restricted_image.verify_inputs(modified)
            with tempfile.TemporaryDirectory() as temporary:
                context = Path(temporary)
                self.assertEqual(restricted_image.prepare_context(context), plan["inputs_sha256"])
                self.assertEqual((context / "Dockerfile").read_bytes(), batch.read(batch.DOCKERFILE))
                self.assertIn(b"validate_fixed_materials()", (context / "restricted_entry.py").read_bytes())
                self.assertIn(
                    b"validate_remaining_materials()", (context / "restricted_entry.py").read_bytes()
                )
                self.assertEqual(
                    (context / "config/sandbox/implementation-registry.json").read_bytes(),
                    batch.enrolled_registry(),
                )
