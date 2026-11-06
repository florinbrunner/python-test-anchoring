"""Validated records separating completed model failures from unresolved attempts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

STATUSES = {"passed", "failed", "invalid", "timeout", "infrastructure_error"}
INVALID_REASONS = {"empty", "malformed", "forbidden", "over_limit", "timeout"}
ATTRIBUTIONS = {"designated_valid_input", "not_designated", "unresolved"}


def require_text(value: object, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be nonempty text")


def require_hash(value: object, name: str) -> None:
    if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError(f"{name} must be a lowercase SHA256 digest")


@dataclass(frozen=True)
class ExecutionEvidence:
    """Evaluator evidence, compatible with the execution record boundary.

    A trusted collector must establish counts and outer completion. These fields
    are claims to validate against retained runner evidence, not an isolation proof.
    """

    status: str
    collected: int
    passed: int
    failed: int
    skipped: int
    trusted_outer_completion: bool
    suite_sha256: str
    implementation_sha256: str
    runtime_provenance: dict[str, Any]
    reason: str | None = None

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise ValueError(f"Unknown execution status: {self.status}")
        for name in ("collected", "passed", "failed", "skipped"):
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise ValueError(f"{name} must be a nonnegative integer")
        if type(self.trusted_outer_completion) is not bool:
            raise ValueError("trusted_outer_completion must be a boolean")
        require_hash(self.suite_sha256, "suite_sha256")
        require_hash(self.implementation_sha256, "implementation_sha256")
        if not isinstance(self.runtime_provenance, dict) or not self.runtime_provenance:
            raise ValueError("runtime_provenance must identify retained execution evidence")
        if self.reason is not None:
            require_text(self.reason, "reason")
        if self.status in {"passed", "failed"}:
            if not self.trusted_outer_completion:
                raise ValueError("Completed execution requires trusted outer completion")
            if not 1 <= self.collected <= 10:
                raise ValueError("Completed execution requires 1..10 collected cases")
            if self.passed + self.failed + self.skipped != self.collected:
                raise ValueError("Completed execution counts must cover every collected case")
            if self.status == "passed" and (self.failed or self.skipped or self.passed != self.collected):
                raise ValueError("Passed execution must pass every collected case")
            if self.status == "failed" and not self.failed:
                raise ValueError("Failed execution requires at least one failed case")
        elif self.reason is None:
            raise ValueError("Nonstandard execution status requires a reason")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ExecutionEvidence:
        return cls(**data)


@dataclass(frozen=True)
class EvaluationRecord:
    """One selected execution assessment of one immutable generation cell.

    Retries stay in external attempt history; selecting a resolved retry requires
    the frozen retry policy and the same suite hash, never a replacement generation.
    """

    run_id: str
    task_id: str
    condition: str
    seed: int
    suite_sha256: str
    generation_record: str
    permitted: bool | None = None
    reference: ExecutionEvidence | None = None
    defect: ExecutionEvidence | None = None
    invalid_reason: str | None = None
    attribution: str | None = None
    attribution_evidence: str | None = None

    def __post_init__(self) -> None:
        for name in ("run_id", "task_id", "condition", "generation_record"):
            require_text(getattr(self, name), name)
        if type(self.seed) is not int:
            raise ValueError("seed must be an integer")
        require_hash(self.suite_sha256, "suite_sha256")
        if self.permitted is not None and type(self.permitted) is not bool:
            raise ValueError("permitted must be a boolean or null for unresolved screening")
        if self.invalid_reason is not None and self.invalid_reason not in INVALID_REASONS:
            raise ValueError(f"Unknown invalid_reason: {self.invalid_reason}")
        if self.invalid_reason is not None:
            if self.permitted is True or self.reference is not None or self.defect is not None:
                raise ValueError("Invalid triage records cannot also claim permitted execution")
        if self.attribution is not None and self.attribution not in ATTRIBUTIONS:
            raise ValueError(f"Unknown attribution: {self.attribution}")
        if self.attribution_evidence is not None:
            require_text(self.attribution_evidence, "attribution_evidence")
        if self.attribution in {"designated_valid_input", "not_designated"} and not self.attribution_evidence:
            raise ValueError("Resolved attribution requires retained evidence")
        for result in (self.reference, self.defect):
            if result is not None and result.suite_sha256 != self.suite_sha256:
                raise ValueError("Execution evidence belongs to a different raw suite")
        if self.attribution is not None and (self.defect is None or self.defect.status != "failed"):
            raise ValueError("Defect attribution requires a failed defect execution")

    @property
    def cell(self) -> tuple[str, str, int]:
        return self.task_id, self.condition, self.seed

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EvaluationRecord:
        fields = dict(data)
        for key in ("reference", "defect"):
            if fields.get(key) is not None:
                fields[key] = ExecutionEvidence.from_dict(fields[key])
        return cls(**fields)


@dataclass(frozen=True)
class SuiteScore:
    value: int | None
    reason: str


def score_suite(record: EvaluationRecord) -> SuiteScore:
    """Score a completed permitted suite, preserving unresolved infrastructure."""
    if record.invalid_reason is not None:
        return SuiteScore(0, record.invalid_reason)
    if record.permitted is False:
        return SuiteScore(0, "forbidden")
    if record.permitted is None:
        return SuiteScore(None, "screening_unresolved")
    reference = record.reference
    if reference is None:
        return SuiteScore(None, "reference_missing")
    if reference.status == "infrastructure_error" or not reference.trusted_outer_completion:
        return SuiteScore(None, "reference_infrastructure_error")
    if reference.status != "passed":
        return SuiteScore(0, f"reference_{reference.status}")
    defect = record.defect
    if defect is None:
        return SuiteScore(None, "defect_missing")
    if defect.status == "infrastructure_error" or not defect.trusted_outer_completion:
        return SuiteScore(None, "defect_infrastructure_error")
    if defect.status != "failed":
        return SuiteScore(0, f"defect_{defect.status}")
    if defect.skipped or defect.collected != reference.collected:
        return SuiteScore(0, "defect_case_set_invalid")
    if record.attribution in {None, "unresolved"}:
        return SuiteScore(None, "attribution_unresolved")
    if record.attribution == "not_designated":
        return SuiteScore(0, "failure_not_designated")
    return SuiteScore(1, "designated_defect_on_valid_input")
