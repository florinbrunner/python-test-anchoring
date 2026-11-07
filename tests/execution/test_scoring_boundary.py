"""Inert observations cross the real execution-to-scoring boundary."""

import json
import unittest
from dataclasses import replace

from src.test_anchoring.execution import classify
from src.test_anchoring.scoring.records import EvaluationRecord, ExecutionEvidence, score_suite
from tests.execution.test_contract import SUITE, completed


def ingest(observation):
    return ExecutionEvidence.from_dict(json.loads(json.dumps(classify(observation).to_dict())))


def record(reference, defect=None, **kwargs):
    return EvaluationRecord(
        run_id="boundary-fixture",
        task_id="synthetic-task",
        condition="A",
        seed=11,
        suite_sha256=SUITE,
        generation_record="synthetic-record",
        permitted=True,
        reference=reference,
        defect=defect,
        **kwargs,
    )


class ScoringBoundaryTests(unittest.TestCase):
    def test_verified_timeout_and_abnormal_exit_count_as_zero_on_either_side(self):
        passed = ingest(completed())
        for observation in (
            replace(completed(), deadline_exceeded=True, suite_completed=False),
            replace(completed(), suite_completed=False),
        ):
            evidence = ingest(observation)
            with self.subTest(status=evidence.status):
                self.assertTrue(evidence.trusted_outer_completion)
                self.assertEqual(score_suite(record(evidence)).value, 0)
                self.assertEqual(score_suite(record(passed, evidence)).value, 0)

    def test_missing_infrastructure_evidence_remains_unresolved_on_either_side(self):
        passed = ingest(completed())
        timeout = replace(completed(), deadline_exceeded=True, suite_completed=False)
        for observation in (
            replace(timeout, cleanup_confirmed=False),
            replace(timeout, outer_observer_healthy=False),
            replace(timeout, trusted_outer_completion=False),
        ):
            evidence = ingest(observation)
            with self.subTest(reason=evidence.reason):
                self.assertEqual(evidence.status, "infrastructure_error")
                self.assertIsNone(score_suite(record(evidence)).value)
                self.assertIsNone(score_suite(record(passed, evidence)).value)

    def test_all_outcomes_require_provenance_before_serialization(self):
        observations = (
            completed(),
            replace(completed(), passed=1, failed=1, exit_code=1),
            replace(completed(), malformed=True),
            replace(completed(), deadline_exceeded=True, suite_completed=False),
            replace(completed(), boundary_verified=False),
        )
        for observation in observations:
            evidence = ingest(observation)
            with self.subTest(status=evidence.status), self.assertRaises(ValueError):
                classify(replace(observation, runtime_provenance={}))

    def test_designated_failure_needs_passing_reference_and_attribution(self):
        passed = ingest(completed())
        failed = ingest(replace(completed(), passed=1, failed=1, exit_code=1))
        self.assertIsNone(score_suite(record(passed, failed)).value)
        attributed = {
            "attribution": "designated_valid_input",
            "attribution_evidence": "synthetic valid-input witness",
        }
        self.assertEqual(score_suite(record(passed, failed, **attributed)).value, 1)
        self.assertEqual(score_suite(record(failed, failed, **attributed)).value, 0)


if __name__ == "__main__":
    unittest.main()
