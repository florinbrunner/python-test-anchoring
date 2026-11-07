"""Validate observations supplied by a future, independently verified outer runner.

These types do not authenticate reports from untrusted pytest or establish isolation.
Never construct trusted observations directly from a suite's stdout or exit status.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Literal

Status = Literal["passed", "failed", "invalid", "timeout", "infrastructure_error"]
MAX_COLLECTED = 10
WALL_SECONDS = 10


def digest_valid(value: str) -> bool:
    """Recognize a lowercase SHA256, without accepting arbitrary artifact paths."""
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


@dataclass(frozen=True)
class ExecutionEvidence:
    """One implementation's outcome, not a designated-defect attribution or score."""

    status: Status
    collected: int
    passed: int
    failed: int
    skipped: int
    trusted_outer_completion: bool
    suite_sha256: str
    implementation_sha256: str
    runtime_provenance: dict[str, str]
    reason: str | None = None

    def __post_init__(self) -> None:
        if self.status not in {"passed", "failed", "invalid", "timeout", "infrastructure_error"}:
            raise ValueError("Unknown execution status")
        counts = (self.collected, self.passed, self.failed, self.skipped)
        if any(type(n) is not int or n < 0 for n in counts):
            raise ValueError("Execution counts must be nonnegative integers")
        if self.passed + self.failed + self.skipped > self.collected:
            raise ValueError("Outcome counts exceed collection")
        if type(self.trusted_outer_completion) is not bool:
            raise ValueError("Completion must be an explicit boolean")
        if not digest_valid(self.suite_sha256) or not digest_valid(self.implementation_sha256):
            raise ValueError("Evidence must bind both exact input hashes")
        if (
            not isinstance(self.runtime_provenance, dict)
            or not self.runtime_provenance
            or any(
                not isinstance(key, str) or not isinstance(value, str)
                for key, value in self.runtime_provenance.items()
            )
        ):
            raise ValueError("Runtime provenance must be nonempty with string keys and values")
        if self.status != "infrastructure_error" and not self.trusted_outer_completion:
            raise ValueError("Model outcomes require a trusted outer disposition")
        if self.status in {"passed", "failed"}:
            if not self.trusted_outer_completion or not 1 <= self.collected <= MAX_COLLECTED:
                raise ValueError("Completed outcomes need trusted completion and 1..10 collected cases")
            if self.passed + self.failed + self.skipped != self.collected or self.skipped:
                raise ValueError("Completed outcomes need every case accounted, with no skips")
            if self.status == "passed" and self.passed != self.collected:
                raise ValueError("Passing requires every collected case to pass")
            if self.status == "failed" and self.failed == 0:
                raise ValueError("Failure requires at least one failed case")
        elif not self.reason:
            raise ValueError("Non-completed outcomes require an explicit reason")

    def to_dict(self) -> dict[str, object]:
        """Return an independent JSON-serializable record for scoring."""
        return asdict(self)


@dataclass(frozen=True)
class Observation:
    """Proposed outer-runner evidence; flags must come from outside the suite.

    False infrastructure flags take precedence over suite faults. This distinction
    keeps missing containment or cleanup evidence out of the model-zero denominator.
    """

    suite_sha256: str
    implementation_sha256: str
    runtime_provenance: dict[str, str]
    boundary_verified: bool = False
    fresh_environment: bool = False
    cleanup_confirmed: bool = False
    outer_observer_healthy: bool = False
    deadline_exceeded: bool = False
    output_limit_exceeded: bool = False
    trusted_outer_completion: bool = False
    suite_completed: bool = False
    collection_completed: bool = False
    forbidden: bool = False
    malformed: bool = False
    exit_code: int | None = None
    collected: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0

    def __post_init__(self) -> None:
        for flag in (
            self.boundary_verified,
            self.fresh_environment,
            self.cleanup_confirmed,
            self.outer_observer_healthy,
            self.deadline_exceeded,
            self.output_limit_exceeded,
            self.trusted_outer_completion,
            self.suite_completed,
            self.collection_completed,
            self.forbidden,
            self.malformed,
        ):
            if type(flag) is not bool:
                raise ValueError("Observation flags must be explicit booleans")
        if self.exit_code is not None and type(self.exit_code) is not int:
            raise ValueError("Exit code must be an integer or missing")


def classify(observation: Observation) -> ExecutionEvidence:
    """Classify trusted observations without importing, collecting, or repairing code."""
    item = observation

    def result(status: Status, reason: str | None) -> ExecutionEvidence:
        return ExecutionEvidence(
            status=status,
            collected=item.collected,
            passed=item.passed,
            failed=item.failed,
            skipped=item.skipped,
            trusted_outer_completion=item.trusted_outer_completion,
            suite_sha256=item.suite_sha256,
            implementation_sha256=item.implementation_sha256,
            runtime_provenance=dict(item.runtime_provenance),
            reason=reason,
        )

    for verified, reason in (
        (item.boundary_verified, "unverified_boundary"),
        (item.fresh_environment, "environment_not_fresh"),
        (item.cleanup_confirmed, "cleanup_unconfirmed"),
        (item.outer_observer_healthy, "outer_observer_failure"),
        (item.trusted_outer_completion, "outer_completion_unconfirmed"),
    ):
        if verified is not True:
            return result("infrastructure_error", reason)
    if item.deadline_exceeded:
        return result("timeout", "wall_deadline")
    if item.output_limit_exceeded:
        return result("invalid", "output_limit")
    if item.forbidden:
        return result("invalid", "forbidden")
    if item.malformed:
        return result("invalid", "malformed")
    if not item.suite_completed:
        return result("invalid", "abnormal_exit")
    if not item.collection_completed:
        return result("invalid", "collection_incomplete")
    if item.collected == 0:
        return result("invalid", "empty")
    if item.collected > MAX_COLLECTED:
        return result("invalid", "over_limit")
    if item.skipped:
        return result("invalid", "skipped_cases")
    if item.passed + item.failed != item.collected:
        return result("invalid", "incomplete_cases")
    expected_exit = 1 if item.failed else 0
    if item.exit_code != expected_exit:
        return result("invalid", "inconsistent_exit")
    return result("failed" if item.failed else "passed", None)
