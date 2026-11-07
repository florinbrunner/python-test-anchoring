"""Synthetic observation fixtures, not live sandbox or research evidence."""

import hashlib
import json
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

from src.test_anchoring.execution import (
    ExecutionEvidence,
    ExecutionRequest,
    Observation,
    classify,
    execute,
    prepare,
)
from src.test_anchoring.execution.contract import MAX_COLLECTED, WALL_SECONDS
from src.test_anchoring.execution.preparation import MAX_INPUT_BYTES

SUITE = hashlib.sha256(b"raw suite").hexdigest()
IMPLEMENTATION = hashlib.sha256(b"one implementation").hexdigest()


def completed() -> Observation:
    return Observation(
        suite_sha256=SUITE,
        implementation_sha256=IMPLEMENTATION,
        runtime_provenance={"evidence_type": "synthetic contract fixture"},
        boundary_verified=True,
        fresh_environment=True,
        cleanup_confirmed=True,
        outer_observer_healthy=True,
        trusted_outer_completion=True,
        suite_completed=True,
        collection_completed=True,
        exit_code=0,
        collected=2,
        passed=2,
    )


class ContractTests(unittest.TestCase):
    def test_all_pass_and_failure_are_distinct(self):
        self.assertEqual(classify(completed()).status, "passed")
        self.assertEqual(classify(replace(completed(), passed=1, failed=1, exit_code=1)).status, "failed")

    def test_zero_exit_is_not_completion(self):
        evidence = classify(replace(completed(), suite_completed=False))
        self.assertEqual((evidence.status, evidence.reason), ("invalid", "abnormal_exit"))

    def test_empty_skip_malformed_overlimit_and_forbidden_are_invalid(self):
        cases = [
            (replace(completed(), collected=0, passed=0), "empty"),
            (replace(completed(), passed=0, skipped=2), "skipped_cases"),
            (replace(completed(), passed=1, skipped=1), "skipped_cases"),
            (replace(completed(), malformed=True), "malformed"),
            (replace(completed(), collected=11, passed=11), "over_limit"),
            (replace(completed(), forbidden=True), "forbidden"),
            (replace(completed(), collection_completed=False), "collection_incomplete"),
            (replace(completed(), passed=1), "incomplete_cases"),
            (replace(completed(), exit_code=5), "inconsistent_exit"),
            (replace(completed(), output_limit_exceeded=True), "output_limit"),
        ]
        for observation, reason in cases:
            with self.subTest(reason=reason):
                self.assertEqual(
                    (classify(observation).status, classify(observation).reason), ("invalid", reason)
                )

    def test_collection_loop_deadline_is_timeout_only_after_cleanup(self):
        observation = replace(completed(), deadline_exceeded=True, suite_completed=False)
        self.assertEqual(classify(observation).status, "timeout")
        self.assertEqual(
            classify(replace(observation, cleanup_confirmed=False)).status, "infrastructure_error"
        )

    def test_child_survival_and_state_leakage_are_infrastructure_errors(self):
        for observation in (
            replace(completed(), boundary_verified=False),
            replace(completed(), cleanup_confirmed=False),
            replace(completed(), fresh_environment=False),
            replace(completed(), outer_observer_healthy=False),
            replace(completed(), trusted_outer_completion=False),
        ):
            with self.subTest(observation=observation):
                self.assertEqual(classify(observation).status, "infrastructure_error")

    def test_infrastructure_failure_precedes_invalidity(self):
        self.assertEqual(
            classify(replace(completed(), boundary_verified=False, forbidden=True)).status,
            "infrastructure_error",
        )

    def test_evidence_rejects_impossible_or_untrusted_success(self):
        record = classify(completed())
        invalid_updates: list[dict[str, Any]] = [
            {"trusted_outer_completion": False},
            {"collected": 0},
            {"failed": 1},
            {"collected": 11, "passed": 11},
            {"skipped": 1},
            {"passed": True},
            {"runtime_provenance": {}},
            {"suite_sha256": "path/to/file"},
        ]
        for update in invalid_updates:
            with self.subTest(update=update), self.assertRaises(ValueError):
                replace(record, **update)
        with self.assertRaises(ValueError):
            replace(completed(), boundary_verified=1)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            replace(completed(), exit_code=False)

    def test_serialized_record_round_trips_without_mutating_provenance(self):
        record = classify(completed())
        self.assertEqual(ExecutionEvidence(**json.loads(json.dumps(record.to_dict()))), record)
        serialized = record.to_dict()
        serialized["runtime_provenance"] = {}
        self.assertTrue(record.runtime_provenance)

    def test_limits_match_registered_primary_contract(self):
        config = json.loads(Path("config/research.json").read_text())["primary"]
        self.assertEqual(MAX_COLLECTED, config["max_collected_cases"])
        self.assertEqual(WALL_SECONDS, config["suite_timeout_seconds"])


class PreparationTests(unittest.TestCase):
    def test_exact_bytes_and_neutral_names_are_preserved(self):
        request = ExecutionRequest(b"\xff\r\nraw\x00", b"implementation\r\n")
        prepared = prepare(request)
        self.assertEqual(
            prepared.files(), {"test_suite.py": request.suite, "implementation.py": request.implementation}
        )
        self.assertEqual(prepared.suite_sha256, hashlib.sha256(request.suite).hexdigest())
        self.assertNotEqual(
            prepared.suite_sha256, prepare(ExecutionRequest(b"raw", request.implementation)).suite_sha256
        )

    def test_nonbytes_or_oversized_inputs_are_refused_without_trimming(self):
        with self.assertRaises(TypeError):
            ExecutionRequest("source", b"implementation")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            ExecutionRequest(b"x" * (MAX_INPUT_BYTES + 1), b"implementation")

    def test_attack_sources_are_inert_and_execution_is_unconditionally_closed(self):
        # These strings must never be imported, compiled, collected or executed here.
        sources = [
            b"import os; os._exit(0)",
            b"while True: pass",
            b"pytest_plugins = ['attacker_plugin']",
            b"import subprocess; subprocess.Popen(['sleep', '100'])",
            b"open('/tmp/previous-run', 'w').write('leak')",
            b"import socket; socket.create_connection(('example.com', 443))",
        ]
        with patch("subprocess.Popen", side_effect=AssertionError("host process launch")):
            for suite in sources:
                with self.subTest(suite=suite):
                    result = execute(ExecutionRequest(suite, b"def target(): return 1"))
                    self.assertEqual(result.status, "infrastructure_error")
                    self.assertFalse(result.trusted_outer_completion)
                    self.assertEqual(result.suite_sha256, hashlib.sha256(suite).hexdigest())
