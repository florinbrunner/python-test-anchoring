import unittest
from dataclasses import asdict, replace
from typing import Any

from src.test_anchoring.scoring import EvaluationRecord, ExecutionEvidence, score_suite


def execution(status="passed", **changes):
    fields = {
        "status": status,
        "collected": 1,
        "passed": int(status == "passed"),
        "failed": int(status == "failed"),
        "skipped": 0,
        "trusted_outer_completion": status != "infrastructure_error",
        "suite_sha256": "a" * 64,
        "implementation_sha256": "b" * 64,
        "runtime_provenance": {"evidence_kind": "fixture", "execution_record": "fixture-only"},
        "reason": None if status in {"passed", "failed"} else "fixture-status",
    }
    fields.update(changes)
    return ExecutionEvidence.from_dict(fields)


def record(**changes):
    fields = {
        "run_id": "fixture-run",
        "task_id": "fixture-task",
        "condition": "A",
        "seed": 11,
        "suite_sha256": "a" * 64,
        "generation_record": "fixture-generation",
        "permitted": True,
        "reference": execution(),
        "defect": execution("failed"),
        "attribution": "designated_valid_input",
        "attribution_evidence": "fixture-reviewed-input-and-faulty-rule",
    }
    fields.update(changes)
    return EvaluationRecord(**fields)


class ScoringTests(unittest.TestCase):
    def test_only_permitted_all_reference_pass_designated_failure_scores_one(self):
        self.assertEqual(score_suite(record()).value, 1)
        # This retained attribution can also describe a valid-input unexpected exception.
        result = record(attribution_evidence="fixture-unexpected-exception-on-valid-input")
        self.assertEqual(score_suite(result).value, 1)
        self.assertEqual(EvaluationRecord.from_dict(asdict(result)), result)

    def test_every_completed_invalid_reason_is_zero(self):
        for reason in ("empty", "malformed", "forbidden", "over_limit", "timeout"):
            with self.subTest(reason=reason):
                result = record(
                    permitted=False,
                    invalid_reason=reason,
                    reference=None,
                    defect=None,
                    attribution=None,
                    attribution_evidence=None,
                )
                self.assertEqual(score_suite(result).value, 0)
                self.assertEqual(score_suite(result).reason, reason)
        self.assertEqual(score_suite(record(permitted=False)).value, 0)
        self.assertIsNone(score_suite(record(permitted=None)).value)

    def test_reference_failures_and_timeouts_never_detect_defect(self):
        for status in ("failed", "invalid", "timeout"):
            with self.subTest(status=status):
                self.assertEqual(score_suite(record(reference=execution(status))).value, 0)
        self.assertEqual(score_suite(record(defect=execution("timeout"), attribution=None)).value, 0)
        self.assertEqual(score_suite(record(defect=execution(), attribution=None)).value, 0)

    def test_infrastructure_missing_execution_and_unresolved_attribution_stay_missing(self):
        for field in ("reference", "defect"):
            for result in (None, execution("infrastructure_error")):
                with self.subTest(field=field, result=result):
                    self.assertIsNone(score_suite(record(**{field: result, "attribution": None})).value)
        self.assertIsNone(score_suite(record(attribution="unresolved")).value)
        self.assertIsNone(score_suite(record(attribution=None)).value)
        self.assertEqual(score_suite(record(attribution="not_designated")).value, 0)

    def test_mismatched_collection_or_skips_cannot_score_one(self):
        skipped = execution("failed", collected=2, failed=1, skipped=1)
        self.assertEqual(score_suite(record(defect=skipped)).value, 0)
        fewer_cases = record(reference=execution(collected=2, passed=2))
        self.assertEqual(score_suite(fewer_cases).value, 0)

    def test_tampered_or_incomplete_execution_claims_are_rejected(self):
        changes: dict[str, Any]
        for changes in (
            {"collected": 0},
            {"collected": 11, "passed": 11},
            {"passed": 0},
            {"trusted_outer_completion": False},
            {"skipped": 1},
            {"collected": True},
            {"status": "exit_zero"},
            {"runtime_provenance": {}},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                execution(**changes)
        with self.assertRaises(ValueError):
            record(defect=execution("failed", suite_sha256="c" * 64))
        with self.assertRaises(ValueError):
            record(attribution_evidence=None)
        with self.assertRaises(ValueError):
            record(invalid_reason="empty")

    def test_untrusted_timeout_is_infrastructure_not_model_zero(self):
        evidence = replace(execution("timeout"), trusted_outer_completion=False)
        self.assertIsNone(score_suite(record(reference=evidence)).value)
