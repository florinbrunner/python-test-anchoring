"""Finite profile, preservation and refusal checks; no candidate parsing or Docker."""

import ast
import builtins
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.curation import build_supplement as builder
from scripts.curation import development_materials_batch02 as batch
from scripts.curation import validate_development_materials_batch02 as driver
from src.test_anchoring.execution import restricted_image


class RemainingDevelopmentTests(unittest.TestCase):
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
            self.assertEqual(len(requests), 30)
            self.assertEqual(plan["expected_distinct_cleaned_containers"], 31)
            self.assertFalse(plan["build_authorized"])
            self.assertFalse(plan["execution_authorized"])
            self.assertNotIn("Mbpp/429", {r["task_id"] for r in plan["schedule"]})
            for index in range(0, 30, 2):
                self.assertEqual(requests[index].suite, requests[index + 1].suite)
                self.assertEqual(plan["schedule"][index]["expected_outcome"], ["passed", 1, 1, 0])
                self.assertEqual(plan["schedule"][index + 1]["expected_outcome"], ["failed", 1, 0, 1])
            with self.assertRaisesRegex(ValueError, "not authorized"):
                driver.execute()
            with self.assertRaisesRegex(ValueError, "not authorized"):
                builder.build(
                    plan["build_operator_sha256"],
                    driver.common.digest(driver.common.encoded(plan)),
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
        with batch.image_profile():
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
