"""Replay one prospective A/B estimate across the original allocation roots."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ..analysis.paired import AnalysisManifest, IncompleteAnalysis, analyze_primary
from ..data.review_timing import AUTOMATED_RUN_PREFIX, automated
from ..inference.manifest import digest, keys, sha
from ..inference.response_envelope import _context, execution_input
from ..inference.review_timing import automated_batches, bound, released_batch, verify
from .artifacts import PRIMARY_AB, _implementations, _index, collect, ordinary, pinned
from .records import EvaluationRecord

GATE = "config/freeze"


@dataclass(frozen=True)
class Allocation:
    root: Path
    selection: dict[str, Any]
    requests: set[str]
    generations: set[str]
    execution: dict[str, str] | None
    implementations_sha256: str


def _execution_bindings(
    root: Path,
    selection: Any,
    assessments: set[str],
    generations: dict[str, dict[str, Any]],
    expected_pairs: dict[str, set[str]],
) -> dict[str, str] | None:
    if selection is None:
        if assessments:
            raise ValueError("assessed allocation requires pinned execution authority")
        return None
    keys(selection, {"authorization", "inputs"}, "allocation execution authority")
    authorization, inputs = selection["authorization"], selection["inputs"]
    if (
        authorization["path"] != f"{GATE}/execution-authorization.json"
        or inputs["path"] != "records/runs/execution-inputs.json"
    ):
        raise ValueError("allocation must retain the original evaluation execution records")
    approval, authorization_sha = pinned(root, authorization)
    input_index, inputs_sha = pinned(root, inputs)
    keys(
        approval,
        {
            "version",
            "purpose",
            "image_manifest_sha256",
            "registry_sha256",
            "research_sha256",
            "schedule_sha256",
            "evidence",
        },
        "original execution approval",
    )
    if (
        type(approval["version"]) is not int
        or approval["version"] != 1
        or approval["purpose"] != "evaluation"
    ):
        raise ValueError("allocation execution authority must be evaluation")
    schedule, _ = pinned(
        root, {"path": f"{GATE}/execution-schedule.json", "sha256": approval["schedule_sha256"]}
    )
    keys(schedule, {"version", "requests"}, "original execution schedule")
    keys(input_index, {"version", "inputs"}, "original execution input index")
    for item in (schedule, input_index):
        if type(item["version"]) is not int or item["version"] != 1:
            raise ValueError("unsupported allocation execution record version")
    scheduled = _index(schedule["requests"], "request_id", set(expected_pairs))
    for request_id, row in scheduled.items():
        keys(row, {"request_id", "implementation_sha256s"}, "execution schedule row")
        pair = row["implementation_sha256s"]
        if (
            type(pair) is not list
            or len(pair) != 2
            or any(type(identity) is not str for identity in pair)
            or set(pair) != expected_pairs[request_id]
        ):
            raise ValueError("execution schedule does not bind the frozen reference and defect")
    inputs_by_request = _index(input_index["inputs"], "request_id", set(scheduled) & set(generations))
    if not assessments <= set(inputs_by_request):
        raise ValueError("assessment is absent from its original execution input index")
    for request_id, row in inputs_by_request.items():
        admission_ref = generations[request_id]["admission"]
        admission, _ = pinned(root, admission_ref)
        expected = execution_input(admission, admission_ref)
        if expected is None or expected["request_id"] != request_id or row != expected:
            raise ValueError("execution input differs from the pinned response admission")
        sha(expected["suite_sha256"])
    sha(approval["registry_sha256"])
    return {
        "authorization_sha256": authorization_sha,
        "input_index_sha256": inputs_sha,
        "registry_sha256": approval["registry_sha256"],
    }


def _allocation(
    root: Path,
    selection: dict[str, Any],
    review_timing: dict[str, Any],
    manifest_sha: str,
) -> tuple[Allocation, dict[str, Any], dict[str, Any]]:
    plan, plan_sha = pinned(root, selection["plan"])
    keys(
        plan,
        {
            "version",
            "evidence_kind",
            "manifest",
            "implementations",
            "response_context",
            "primary_response_context",
            "review_timing",
        },
        "allocation scoring plan",
    )
    if (
        type(plan["version"]) is not int
        or plan["version"] != 3
        or plan["evidence_kind"] != "heldout"
        or plan["primary_response_context"] is not None
        or plan["review_timing"] != review_timing
        or plan["response_context"]["manifest"] != plan["manifest"]
        or plan["manifest"]["path"] != f"{GATE}/generation-manifest.json"
        or plan["response_context"]["authorization"]["path"] != f"{GATE}/generation-authorization.json"
    ):
        raise ValueError("allocation is not bound to the original prospective primary scoring plan")

    manifest, authority = _context(root, plan["response_context"])
    if (
        not manifest["run_id"].startswith(AUTOMATED_RUN_PREFIX)
        or "method_id" in manifest
        or digest(manifest) != manifest_sha
    ):
        raise ValueError("allocation differs from the exact prospective manifest")
    timing = authority.get("review_timing", {})
    shards = selection["shards"]
    if timing != {"freeze": review_timing["freeze"], "shards": shards}:
        raise ValueError("allocation differs from its original frozen shard authority")
    freeze = bound(root, review_timing["freeze"])
    if not automated(freeze):
        raise ValueError("campaign requires an automated review freeze")
    batches = automated_batches(freeze, manifest)
    statuses, _ = verify(root, manifest, review_timing["freeze"], review_timing["state"])
    if not released_batch(manifest, batches, shards, statuses):
        raise ValueError("selected allocation is not released for replay")

    implementations = _implementations(plan["implementations"], {r["task_id"] for r in manifest["requests"]})
    if any(
        implementations[r["task_id"]]["material_sha256"] != r["material_sha256"] for r in manifest["requests"]
    ):
        raise ValueError("campaign implementation plan differs from the frozen material")
    requests = {r["request_id"]: r for r in manifest["requests"] if r["shard"] in shards}
    snapshot, _ = pinned(root, selection["snapshot"])
    keys(snapshot, {"version", "plan_sha256", "generations", "assessments"}, "allocation snapshot")
    if (
        type(snapshot["version"]) is not int
        or snapshot["version"] != 1
        or snapshot["plan_sha256"] != plan_sha
    ):
        raise ValueError("allocation snapshot is not bound to its scoring plan")
    generations = _index(snapshot["generations"], "request_id", set(requests))
    assessments = _index(snapshot["assessments"], "request_id", set(generations))
    expected_pairs = {
        request_id: {
            implementations[request["task_id"]][role] for role in ("reference_sha256", "defect_sha256")
        }
        for request_id, request in requests.items()
    }
    execution = _execution_bindings(
        root, selection["execution"], set(assessments), generations, expected_pairs
    )
    for request_id, row in generations.items():
        keys(row, {"request_id", "directory", "receipt_sha256", "attempt_sha256", "admission"}, "generation")
        if request_id in assessments and row["admission"] is None:
            raise ValueError("assessment has no reviewed response admission")
        directory = ordinary(root, row["directory"], directory=True)
        sha(row["receipt_sha256"])
        attempt, _ = pinned(
            root,
            {"path": str(directory.relative_to(root) / "attempt.json"), "sha256": row["attempt_sha256"]},
        )
        if attempt.get("request") != requests[request_id] or attempt.get("authority") != authority:
            raise ValueError("attempt differs from its original allocation and frozen request")
    allocation = Allocation(
        root, selection, set(requests), set(generations), execution, digest(implementations)
    )
    return allocation, manifest, freeze


def primary_batch_estimate(root: Path, campaign_path: str, campaign_sha256: str) -> dict[str, Any]:
    """Preflight all independent allocations before reading any scored outcomes."""
    campaign, _ = pinned(root, {"path": campaign_path, "sha256": campaign_sha256})
    keys(campaign, {"version", "manifest_sha256", "review_timing", "allocations"}, "reviewed campaign")
    manifest_sha = campaign["manifest_sha256"]
    sha(manifest_sha)
    timing = campaign["review_timing"]
    keys(timing, {"freeze", "state"}, "campaign review timing")
    selections = campaign["allocations"]
    if type(campaign["version"]) is not int or campaign["version"] != 1:
        raise ValueError("unsupported campaign version")
    if type(selections) is not list or not 1 <= len(selections) <= 600:
        raise ValueError("campaign requires a bounded nonempty allocation list")
    allocations: list[Allocation] = []
    manifest: dict[str, Any] = {}
    freeze: dict[str, Any] = {}
    previous = -1
    for selection in selections:
        keys(selection, {"checkout", "shards", "plan", "snapshot", "execution"}, "campaign allocation")
        checkout = ordinary(root, selection["checkout"], directory=True)
        if any(
            a.root == checkout or a.root in checkout.parents or checkout in a.root.parents
            for a in allocations
        ):
            raise ValueError("campaign requires distinct, nonnested original allocation roots")
        allocation, candidate, candidate_freeze = _allocation(checkout, selection, timing, manifest_sha)
        if allocations and (
            candidate != manifest
            or candidate_freeze != freeze
            or allocation.implementations_sha256 != allocations[0].implementations_sha256
        ):
            raise ValueError(
                "allocations must share the exact manifest, review freeze and implementation plan"
            )
        manifest, freeze = candidate, candidate_freeze
        index = freeze["batches"].index(selection["shards"])
        if index <= previous:
            raise ValueError("campaign allocations must follow the disjoint frozen batch order")
        previous = index
        allocations.append(allocation)

    primary = {r["request_id"]: r for r in manifest["requests"] if r["condition"] in PRIMARY_AB}
    remaining = set(primary) - set().union(*(a.generations for a in allocations))

    def missing_cells(ids: set[str]) -> list[tuple[str, str, int]]:
        return sorted((primary[k]["task_id"], primary[k]["condition"], primary[k]["seed"]) for k in ids)

    if remaining:
        raise IncompleteAnalysis(missing_cells(remaining), {})
    for allocation in allocations:
        verify(allocation.root, manifest, timing["freeze"], timing["state"], final=True)
    records: list[EvaluationRecord] = []
    for allocation in allocations:
        selection = allocation.selection
        plan, snapshot = selection["plan"], selection["snapshot"]
        result = collect(
            allocation.root,
            plan["path"],
            plan["sha256"],
            snapshot["path"],
            snapshot["sha256"],
            primary_ab_only=True,
            execution_bindings=allocation.execution,
        )
        remaining.update(
            cell["request_id"]
            for cell in result["cells"]
            if cell["request_id"] in allocation.requests and cell["status"] != "scored"
        )
        records.extend(EvaluationRecord.from_dict(row) for row in result["records"])
    if remaining:
        raise IncompleteAnalysis(missing_cells(remaining), {})
    for allocation in allocations:
        verify(allocation.root, manifest, timing["freeze"], timing["state"], final=True)
    design = AnalysisManifest(
        manifest["run_id"],
        "heldout_primary",
        manifest["model"]["id"],
        tuple(sorted({r["task_id"] for r in primary.values()})),
        tuple(sorted({r["seed"] for r in primary.values()})),
        campaign_path,
    )
    return {
        "campaign_sha256": campaign_sha256,
        "manifest_sha256": manifest_sha,
        "manifest_expected_cells": len(manifest["requests"]),
        "scoring_scope": "primary_ab",
        "estimate": asdict(analyze_primary(design, records)),
    }
