"""Preregistered A minus B estimator with paired, equal-weight task clusters."""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass
from math import floor
from typing import Any

from ..scoring.records import EvaluationRecord, require_text, score_suite

PRIMARY_MODEL = "meta-llama/Llama-3.1-8B-Instruct"
PRIMARY_SEEDS = (11, 22, 33)
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 42
DECISION_DELTA_PP = 5


@dataclass(frozen=True)
class AnalysisManifest:
    """Predeclared expected cells, independent of which records arrived."""

    run_id: str
    evidence_kind: str
    model: str
    task_ids: tuple[str, ...]
    seeds: tuple[int, ...]
    provenance_record: str

    def __post_init__(self) -> None:
        for name in ("run_id", "model", "provenance_record"):
            require_text(getattr(self, name), name)
        if self.evidence_kind not in {"fixture", "development", "heldout_primary"}:
            raise ValueError("evidence_kind must be fixture, development, or heldout_primary")
        if not self.task_ids or len(set(self.task_ids)) != len(self.task_ids):
            raise ValueError("Manifest requires unique task IDs")
        for task_id in self.task_ids:
            require_text(task_id, "task_id")
        if not self.seeds or any(type(seed) is not int for seed in self.seeds):
            raise ValueError("Manifest requires integer seeds")
        if len(set(self.seeds)) != len(self.seeds):
            raise ValueError("Manifest requires unique seeds")
        if self.evidence_kind == "heldout_primary":
            if len(self.task_ids) != 100 or self.seeds != PRIMARY_SEEDS or self.model != PRIMARY_MODEL:
                raise ValueError("Held-out primary requires 100 tasks, seeds 11/22/33, and the primary model")
        if self.evidence_kind == "development" and len(self.task_ids) > 20:
            raise ValueError("Development manifest cannot exceed the 20-task development set")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AnalysisManifest:
        fields = dict(data)
        fields["task_ids"] = tuple(fields["task_ids"])
        fields["seeds"] = tuple(fields["seeds"])
        return cls(**fields)

    @property
    def expected_cells(self) -> set[tuple[str, str, int]]:
        return {
            (task, condition, seed)
            for task in self.task_ids
            for condition in ("A", "B")
            for seed in self.seeds
        }


class IncompleteAnalysis(ValueError):
    """No estimate may be emitted until all expected observations are resolved."""

    def __init__(self, missing: list[tuple[str, str, int]], unresolved: dict[tuple[str, str, int], str]):
        self.missing = missing
        self.unresolved = unresolved
        super().__init__(
            f"Final estimate blocked: {len(missing)} missing and {len(unresolved)} unresolved cells"
        )


@dataclass(frozen=True)
class PrimaryEstimate:
    run_id: str
    evidence_kind: str
    model: str
    task_count: int
    repetitions_per_task: int
    denominator_per_condition: int
    bdr_a: float
    bdr_b: float
    delta_pp: float
    ci_lower_pp: float
    ci_upper_pp: float
    decision_rule_met: bool
    interpretation: str
    score_reasons: dict[str, dict[str, int]]
    bootstrap_resamples: int = BOOTSTRAP_RESAMPLES
    bootstrap_seed: int = BOOTSTRAP_SEED
    confidence_level: float = 0.95
    percentile_method: str = "linear interpolation at (n - 1) * p"
    bootstrap_unit: str = "task; retain every seed and both paired conditions"


def percentile(sorted_values: list[float], probability: float) -> float:
    """Linear empirical quantile; the interpolation convention is part of the record."""
    if not sorted_values or not 0 <= probability <= 1:
        raise ValueError("A percentile requires observations and a probability in [0, 1]")
    position = (len(sorted_values) - 1) * probability
    lower = floor(position)
    upper = min(lower + 1, len(sorted_values) - 1)
    return sorted_values[lower] + (position - lower) * (sorted_values[upper] - sorted_values[lower])


def analyze_primary(manifest: AnalysisManifest, records: list[EvaluationRecord]) -> PrimaryEstimate:
    """Refuse missing/duplicate/extra/mixed-run cells before computing any estimate."""
    expected = manifest.expected_cells
    scores: dict[tuple[str, str, int], int] = {}
    seen: set[tuple[str, str, int]] = set()
    unresolved: dict[tuple[str, str, int], str] = {}
    reasons: dict[str, Counter[str]] = {"A": Counter(), "B": Counter()}
    for record in records:
        if record.run_id != manifest.run_id:
            raise ValueError("Cannot mix runs/models in a primary analysis")
        if record.cell not in expected:
            raise ValueError(f"Unexpected cell outside the A/B manifest: {record.cell}")
        if record.cell in seen:
            raise ValueError(f"Duplicate cell (retries are not new observations): {record.cell}")
        seen.add(record.cell)
        score = score_suite(record)
        reasons[record.condition][score.reason] += 1
        if score.value is None:
            unresolved[record.cell] = score.reason
        else:
            scores[record.cell] = score.value
    missing = sorted(expected - seen)
    if missing or unresolved:
        raise IncompleteAnalysis(missing, unresolved)

    # Canonical order makes resampling independent of input row/manifest order.
    tasks = sorted(manifest.task_ids)
    task_totals = {
        condition: [sum(scores[task, condition, seed] for seed in manifest.seeds) for task in tasks]
        for condition in ("A", "B")
    }
    n = len(tasks)
    denominator = n * len(manifest.seeds)
    bdr_a = sum(task_totals["A"]) / denominator
    bdr_b = sum(task_totals["B"]) / denominator
    differences = [a - b for a, b in zip(task_totals["A"], task_totals["B"], strict=True)]
    # Sum integer successes before division so an exact 5 pp is never rounded
    # below the decision threshold by averaging recurring task fractions.
    delta = 100 * sum(differences) / denominator
    rng = random.Random(BOOTSTRAP_SEED)
    draws = sorted(
        100 * sum(differences[rng.randrange(n)] for _ in range(n)) / denominator
        for _ in range(BOOTSTRAP_RESAMPLES)
    )
    lower, upper = percentile(draws, 0.025), percentile(draws, 0.975)
    rule_met = 100 * sum(differences) >= DECISION_DELTA_PP * denominator and lower > 0
    if manifest.evidence_kind == "heldout_primary":
        interpretation = "supported" if rule_met else "not supported; this does not establish equivalence"
    else:
        interpretation = f"{manifest.evidence_kind} evidence only; no held-out hypothesis conclusion"
    return PrimaryEstimate(
        run_id=manifest.run_id,
        evidence_kind=manifest.evidence_kind,
        model=manifest.model,
        task_count=n,
        repetitions_per_task=len(manifest.seeds),
        denominator_per_condition=denominator,
        bdr_a=bdr_a,
        bdr_b=bdr_b,
        delta_pp=delta,
        ci_lower_pp=lower,
        ci_upper_pp=upper,
        decision_rule_met=rule_met,
        interpretation=interpretation,
        score_reasons={condition: dict(counts) for condition, counts in reasons.items()},
    )
