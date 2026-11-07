"""Deterministic development selection with explicit exposure and review gates.

This module handles identifiers and reviewed records only. It never imports or
executes stored implementations, reads model outputs, or authorizes execution.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .contracts import DataTask, exact_keys

CATEGORIES = ("arithmetic", "boundary", "collection", "conditional")
PRIOR_EXPOSURE = frozenset({"Mbpp/2", "Mbpp/3", "Mbpp/4", "Mbpp/601"})
FIXED_TASK = "Mbpp/4"
QUOTA = 5
EVALUATION_RESERVE = 100
RANK_PREFIX = "development-v1:42:"


def _identity(value: Any) -> str:
    if not isinstance(value, str) or re.fullmatch(r"Mbpp/[1-9][0-9]*", value) is None:
        raise ValueError("Expected a canonical positive Mbpp task identity")
    return value


def candidate_order(source_ids: Iterable[str]) -> list[str]:
    """Rank source identities without inspecting their code, tests or outcomes."""
    ids = [_identity(v) for v in source_ids]
    if len(ids) != len(set(ids)) or FIXED_TASK not in ids:
        raise ValueError("Source identities must be unique and include the fixed development task")
    return sorted(
        (v for v in ids if v not in PRIOR_EXPOSURE),
        key=lambda v: (hashlib.sha256((RANK_PREFIX + v).encode()).digest(), v),
    )


def inspect_progress(order: Sequence[str], decisions: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Validate an append-only prefix and retain rejected identities as exposed.

    Retain means a proposed candidate, not an approved scientific task. Callers
    must durably append a decision before advancing; this pure function provides
    no concurrent writer, lease, filesystem or human-authentication authority.
    """
    ids = [_identity(v) for v in order]
    if len(ids) != len(set(ids)) or set(ids) & PRIOR_EXPOSURE:
        raise ValueError("Candidate order must be unique and exclude all prior exposure")
    if len(decisions) > len(ids):
        raise ValueError("Decision ledger exceeds candidate order")
    if len(ids) - len(decisions) < EVALUATION_RESERVE:
        raise ValueError(
            "Preserve at least 100 uninspected source IDs; reconcile any excess exposure by amendment"
        )
    retained: dict[str, list[str]] = {category: [] for category in CATEGORIES}
    retained["collection"].append(FIXED_TASK)
    exposed = set(PRIOR_EXPOSURE)
    for expected_id, decision in zip(ids, decisions, strict=False):
        if all(len(v) == QUOTA for v in retained.values()):
            raise ValueError("Roster already complete; preserve any extra exposure in a reviewed amendment")
        exact_keys(dict(decision), {"task_id", "disposition", "category", "reason"}, "decision")
        if decision["task_id"] != expected_id:
            raise ValueError("Decisions must follow the complete frozen-order prefix without gaps")
        if not isinstance(decision["reason"], str) or not decision["reason"].strip():
            raise ValueError("Every disposition requires a concrete reason")
        exposed.add(expected_id)
        disposition, category = decision["disposition"], decision["category"]
        if disposition == "reject":
            if category is not None and category not in CATEGORIES:
                raise ValueError("Rejected category must be known or null")
        elif disposition == "retain":
            if category not in CATEGORIES:
                raise ValueError("Retained candidates require one designated defect category")
            if len(retained[category]) >= QUOTA:
                raise ValueError("Category quota already full; record an explicit rejection")
            retained[category].append(expected_id)
        else:
            raise ValueError("Disposition must be retain or reject")
    complete = all(len(v) == QUOTA for v in retained.values())
    return {
        "retained": retained,
        "exposed_task_ids": sorted(exposed),
        "next_task_id": (
            ids[len(decisions)] if not complete and len(ids) - len(decisions) > EVALUATION_RESERVE else None
        ),
        "candidate_roster_complete": complete,
    }


def approve_panel(
    order: Sequence[str], decisions: Sequence[Mapping[str, Any]], records: Sequence[DataTask]
) -> dict[str, Any]:
    """Return twenty reviewed development identities, or refuse partial material.

    Record attestations still require lead verification of actual human evidence.
    This validates contract state; it is not a research-run or protocol approval.
    """
    progress = inspect_progress(order, decisions)
    if not progress["candidate_roster_complete"]:
        raise ValueError("All four five-task category quotas must be filled")
    wanted = {v for group in progress["retained"].values() for v in group}
    seen: set[str] = set()
    for task in records:
        bundle = task.generation_bundle("A")  # Refuses missing human attestations.
        task_id = bundle["task_id"]
        if bundle["split"] != "development" or task_id not in wanted or task_id in seen:
            raise ValueError("Panel records must be unique development records matching the roster")
        category = task.evaluator_bundle()["evaluator"]["designated_bug"]["category"]
        if task_id not in progress["retained"].get(category, []):
            raise ValueError("Record category does not match the designated defect decision")
        seen.add(task_id)
        progress["exposed_task_ids"] = sorted(
            set(progress["exposed_task_ids"])
            | {_identity(v) for v in task.evaluator_bundle()["evaluator"]["exposed_task_ids"]}
        )
    if seen != wanted or len(seen) != 20:
        raise ValueError("Exactly twenty reviewed records are required; partial panels cannot freeze")
    return progress


def check_evaluation_exposure(progress: Mapping[str, Any], evaluation_ids: Iterable[str]) -> None:
    """Refuse every inspected development identity, including rejected candidates."""
    exposed = set(progress["exposed_task_ids"])
    ids = [_identity(v) for v in evaluation_ids]
    if len(ids) != len(set(ids)) or exposed.intersection(ids):
        raise ValueError("Evaluation identities duplicate or overlap development exposure")
