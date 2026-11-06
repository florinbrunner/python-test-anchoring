"""Pure scoring of retained evidence; this package never executes model output."""

from .records import EvaluationRecord, ExecutionEvidence, SuiteScore, score_suite

__all__ = ["EvaluationRecord", "ExecutionEvidence", "SuiteScore", "score_suite"]
