"""Separate mutation and assertion denominators; neither changes a primary score."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from ..scoring.records import require_text


@dataclass(frozen=True)
class MutantObservation:
    mutant_id: str
    eligibility: str
    outcome: str | None = None
    exclusion_reason: str | None = None

    def __post_init__(self) -> None:
        require_text(self.mutant_id, "mutant_id")
        if self.eligibility not in {"eligible", "designated", "equivalent", "invalid"}:
            raise ValueError("Unknown mutant eligibility")
        if self.outcome not in {None, "killed", "survived", "timeout", "infrastructure_error"}:
            raise ValueError("Unknown mutant outcome")
        if self.eligibility != "eligible":
            require_text(self.exclusion_reason, "exclusion_reason")
        elif self.exclusion_reason is not None:
            raise ValueError("Eligible mutants cannot have exclusion reasons")


@dataclass(frozen=True)
class MutationSummary:
    eligible_mutants: int
    kills: int
    unresolved_mutants: int
    score: float | None
    exclusions: dict[str, str]
    reason: str
    analysis: str = "secondary mutation score"


def summarize_mutation(mutants: list[MutantObservation], *, suite_valid: bool | None) -> MutationSummary:
    """Summarize one suite/task; a timeout is observed non-kill, not an exclusion.

    suite_valid means permitted, nonempty and all-reference-pass. False includes
    invalid/reference-failing suites; None denotes unresolved suite assessment.
    """
    if suite_valid is not None and type(suite_valid) is not bool:
        raise ValueError("suite_valid must be boolean or null")
    if len({item.mutant_id for item in mutants}) != len(mutants):
        raise ValueError("Duplicate mutant ID")
    eligible = [item for item in mutants if item.eligibility == "eligible"]
    exclusions = {
        item.mutant_id: item.exclusion_reason or item.eligibility
        for item in mutants
        if item.eligibility != "eligible"
    }
    if not eligible:
        return MutationSummary(0, 0, 0, None, exclusions, "no_eligible_mutants; exclude task with reasons")
    if suite_valid is False:
        return MutationSummary(len(eligible), 0, 0, 0.0, exclusions, "invalid_or_reference_failing_suite")
    unresolved = sum(item.outcome in {None, "infrastructure_error"} for item in eligible)
    if suite_valid is None:
        return MutationSummary(len(eligible), 0, len(eligible), None, exclusions, "suite_unresolved")
    kills = sum(item.outcome == "killed" for item in eligible)
    return MutationSummary(
        len(eligible),
        kills,
        unresolved,
        None if unresolved else kills / len(eligible),
        exclusions,
        "mutants_unresolved" if unresolved else "complete",
    )


@dataclass(frozen=True)
class AssertionObservation:
    suite_id: str
    assertion_id: str
    label: str

    def __post_init__(self) -> None:
        require_text(self.suite_id, "suite_id")
        require_text(self.assertion_id, "assertion_id")
        if self.label not in {"aligned", "not_aligned", "ambiguous", "not_auditable"}:
            raise ValueError("Unknown assertion audit label")


@dataclass(frozen=True)
class AssertionSummary:
    total_suites: int
    audited_suites: int
    unaudited_suites: int
    audited_suites_without_assertions: int
    total_assertions: int
    label_counts: dict[str, int]
    analysis: str = "secondary assertion audit; labels require independent human review"


def summarize_assertions(
    expected_suite_ids: list[str],
    audited_suite_ids: list[str],
    observations: list[AssertionObservation],
    *,
    assessment_method: str = "human",
) -> AssertionSummary:
    """Retain invalid/empty suites in the audit denominator and ambiguous labels.

    This summarizes supplied adjudicated labels; it does not perform annotation,
    verify two-human review, or infer anchoring from a primary detection loss.
    """
    if assessment_method not in {"human", "automated"}:
        raise ValueError("declare human or automated assertion assessment")
    for values in (expected_suite_ids, audited_suite_ids):
        if len(set(values)) != len(values):
            raise ValueError("Duplicate suite ID")
        for value in values:
            require_text(value, "suite_id")
    expected, audited = set(expected_suite_ids), set(audited_suite_ids)
    if not audited <= expected:
        raise ValueError("Audited suite outside the expected population")
    keys = [(row.suite_id, row.assertion_id) for row in observations]
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate assertion; adjudicate reviewer labels before summarizing")
    observed = {row.suite_id for row in observations}
    if not observed <= audited:
        raise ValueError("Assertion belongs to an unaudited suite")
    counts = Counter(row.label for row in observations)
    return AssertionSummary(
        len(expected),
        len(audited),
        len(expected - audited),
        len(audited - observed),
        len(observations),
        {label: counts[label] for label in ("aligned", "not_aligned", "ambiguous", "not_auditable")},
        "exploratory agent-assessed assertion audit; no independent human validation"
        if assessment_method == "automated"
        else "secondary assertion audit; labels require independent human review",
    )
