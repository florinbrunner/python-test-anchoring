"""Replay one prospective A/B estimate across the original allocation roots."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from ..analysis.paired import AnalysisManifest, IncompleteAnalysis, analyze_primary
from ..data.review_timing import AUTOMATED_RUN_PREFIX, automated
from ..inference import primary_successor
from ..inference.manifest import digest, keys, sha
from ..inference.response_envelope import _context, execution_input
from ..inference.review_timing import automated_batches, bound, released_batch, verify
from .artifacts import PRIMARY_AB, _implementations, _index, collect, ordinary, pinned
from .records import EvaluationRecord

GATE = "config/freeze"
PARENT_FREEZE = {
    "path": f"{GATE}/review-timing.json",
    "sha256": "bd234ca77e63e17e6d3edb14640e67102ea6bbd23326917bde6b3640bf7ab314",  # pragma: allowlist secret
}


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
    *,
    successor: bool = False,
    check_receipts: bool = False,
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
    run_id = manifest["run_id"]
    expected_run = (
        run_id == primary_successor.RUN_ID
        if successor
        else run_id.startswith(AUTOMATED_RUN_PREFIX) and run_id != primary_successor.RUN_ID
    )
    if not expected_run or "method_id" in manifest or digest(manifest) != manifest_sha:
        raise ValueError("allocation differs from the exact prospective manifest")
    timing = authority.get("review_timing", {})
    shards = selection["shards"]
    if timing != {"freeze": review_timing["freeze"], "shards": shards}:
        raise ValueError("allocation differs from its original frozen shard authority")
    freeze = bound(root, review_timing["freeze"])
    if not successor and not automated(freeze):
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
    if (
        successor
        and implementations[primary_successor.TASK_ID] != primary_successor.assessment_material(root)[0]
    ):
        raise ValueError("successor scoring plan must bind its exact repaired reference and B1")
    requests = {r["request_id"]: r for r in manifest["requests"] if r["shard"] in shards}
    if (
        check_receipts
        and not successor
        and any(r["task_id"] == primary_successor.TASK_ID for r in requests.values())
    ):
        raise ValueError("campaign cannot select the superseded Mbpp/56 v1 shard")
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
        request = requests[request_id]
        if check_receipts and row["directory"] != (
            f"records/runs/generations/{manifest_sha}/{request['ordinal']:08d}"
        ):
            raise ValueError("generation must retain its original manifest and ordinal directory")
        directory = ordinary(root, row["directory"], directory=True)
        sha(row["receipt_sha256"])
        attempt, _ = pinned(
            root,
            {"path": str(directory.relative_to(root) / "attempt.json"), "sha256": row["attempt_sha256"]},
        )
        if attempt.get("request") != request or attempt.get("authority") != authority:
            raise ValueError("attempt differs from its original allocation and frozen request")
        if check_receipts:
            receipt, _ = pinned(
                root,
                {
                    "path": str(directory.relative_to(root) / "receipt.json"),
                    "sha256": row["receipt_sha256"],
                },
            )
            if (
                type(receipt.get("version")) is not int
                or receipt["version"] != 1
                or receipt.get("request_id") != request_id
                or receipt.get("request_sha256") != digest(request)
                or receipt.get("manifest_sha256") != manifest_sha
                or receipt.get("status") not in {"completed", "infrastructure_error"}
            ):
                raise ValueError("generation receipt differs from its original allocation and frozen request")
    allocation = Allocation(
        root, selection, set(requests), set(generations), execution, digest(implementations)
    )
    return allocation, manifest, freeze


@dataclass(frozen=True)
class ReplaySource:
    manifest: dict[str, Any]
    freeze: dict[str, Any]
    timing: dict[str, Any]
    allocations: list[Allocation]


def _checkout(root: Path, selection: Any, allocations: list[Allocation]) -> Path:
    keys(selection, {"checkout", "shards", "plan", "snapshot", "execution"}, "campaign allocation")
    checkout = ordinary(root, selection["checkout"], directory=True)
    if any(
        a.root == checkout or a.root in checkout.parents or checkout in a.root.parents for a in allocations
    ):
        raise ValueError("campaign requires distinct, nonnested original allocation roots")
    return checkout


def _original_source(root: Path, campaign: dict[str, Any]) -> ReplaySource:
    manifest_sha = campaign["manifest_sha256"]
    sha(manifest_sha)
    timing = campaign["review_timing"]
    keys(timing, {"freeze", "state"}, "campaign review timing")
    if campaign["version"] == 2 and timing["freeze"] != PARENT_FREEZE:
        raise ValueError("successor replay requires the exact registered parent review freeze")
    selections = campaign["allocations"]
    if type(selections) is not list or not 1 <= len(selections) <= 600:
        raise ValueError("campaign requires a bounded nonempty allocation list")
    allocations: list[Allocation] = []
    manifest: dict[str, Any] = {}
    freeze: dict[str, Any] = {}
    previous = -1
    for selection in selections:
        checkout = _checkout(root, selection, allocations)
        allocation, candidate, candidate_freeze = _allocation(
            checkout, selection, timing, manifest_sha, check_receipts=campaign["version"] == 2
        )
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
    return ReplaySource(manifest, freeze, timing, allocations)


def _successor_source(root: Path, value: Any, original: ReplaySource) -> ReplaySource:
    keys(value, {"manifest_sha256", "review_timing", "allocation"}, "campaign successor")
    manifest_sha = value["manifest_sha256"]
    sha(manifest_sha)
    timing = value["review_timing"]
    keys(timing, {"freeze", "state"}, "successor review timing")
    selection = value["allocation"]
    checkout = _checkout(root, selection, original.allocations)
    allocation, manifest, freeze = _allocation(
        checkout, selection, timing, manifest_sha, successor=True, check_receipts=True
    )
    if any(
        manifest[key] != original.manifest[key] for key in ("purpose", "model", "settings", "instructions")
    ):
        raise ValueError("successor model, settings and instructions must match the original run")
    return ReplaySource(manifest, freeze, timing, [allocation])


def _cell(row: dict[str, Any]) -> tuple[str, str, int]:
    return row["task_id"], row["condition"], row["seed"]


def _replace_cells(
    primary: dict[str, dict[str, Any]], original: ReplaySource, successor: ReplaySource
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    task_id = primary_successor.TASK_ID
    old = {_cell(row): row for row in primary.values() if row["task_id"] == task_id}
    new = {_cell(row): row for row in successor.manifest["requests"]}
    if (
        len(old) != 6
        or len(new) != 6
        or len(successor.manifest["requests"]) != 6
        or old.keys() != new.keys()
        or any(old[cell]["material_sha256"] == new[cell]["material_sha256"] for cell in old)
    ):
        raise ValueError("successor must replace the six exact Mbpp/56 A/B cells")
    replaced_ids = {row["request_id"] for row in old.values()}
    retained = {identity: row for identity, row in primary.items() if identity not in replaced_ids}
    original_scopes = set().union(*(allocation.requests for allocation in original.allocations))
    successor_ids = {row["request_id"] for row in new.values()}
    if (
        len(retained) != 594
        or not original_scopes <= set(retained)
        or len(successor_ids) != 6
        or successor_ids & set(primary)
        or successor.allocations[0].requests != successor_ids
    ):
        raise ValueError("campaign scopes must use only original 594 cells and six separate successor cells")
    lineage = [
        {
            "task_id": cell[0],
            "condition": cell[1],
            "seed": cell[2],
            "original_request_id": old[cell]["request_id"],
            "original_material_sha256": old[cell]["material_sha256"],
            "successor_request_id": new[cell]["request_id"],
            "successor_material_sha256": new[cell]["material_sha256"],
        }
        for cell in sorted(old)
    ]
    return retained | {row["request_id"]: row for row in new.values()}, lineage


def _verify_final_release(original: ReplaySource, successor: ReplaySource | None) -> None:
    for allocation in original.allocations:
        statuses, _ = verify(
            allocation.root,
            original.manifest,
            original.timing["freeze"],
            original.timing["state"],
            final=successor is None,
        )
        if successor is not None:
            expected = set(original.freeze["evaluation"]) | set(original.freeze["development"])
            hold = primary_successor.TASK_ID
            if (
                len(expected) != 120
                or set(statuses) != expected
                or statuses.get(hold) not in {"validation_pending", "invalidated"}
                or any(statuses[task] != "released" for task in expected - {hold})
            ):
                raise ValueError("original final release requires every frozen task except held Mbpp/56 v1")
    if successor is not None:
        verify(
            successor.allocations[0].root,
            successor.manifest,
            successor.timing["freeze"],
            successor.timing["state"],
            final=True,
        )


def _collect_source(
    source: ReplaySource, remaining: set[str], *, analysis_run_id: str, successor: bool = False
) -> list[EvaluationRecord]:
    records = []
    for allocation in source.allocations:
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
            primary_successor=successor,
        )
        remaining.update(
            cell["request_id"]
            for cell in result["cells"]
            if cell["request_id"] in allocation.requests and cell["status"] != "scored"
        )
        if successor:
            allowed_cells = {_cell(request) for request in source.manifest["requests"]}
            for row in result["records"]:
                record = EvaluationRecord.from_dict(row)
                if record.run_id != source.manifest["run_id"] or record.cell not in allowed_cells:
                    raise ValueError("foreign record in successor scoring output")
                # Only this admitted successor enters the original paired design in memory.
                records.append(replace(record, run_id=analysis_run_id))
        else:
            records.extend(EvaluationRecord.from_dict(row) for row in result["records"])
    return records


def _source_identity(source: ReplaySource, cells: int) -> dict[str, Any]:
    return {
        "run_id": source.manifest["run_id"],
        "manifest_sha256": digest(source.manifest),
        "primary_cells": cells,
        "review_timing": source.timing,
        "allocations": [allocation.selection for allocation in source.allocations],
    }


def primary_batch_estimate(root: Path, campaign_path: str, campaign_sha256: str) -> dict[str, Any]:
    """Preflight all independent allocations before reading any scored outcomes."""
    campaign, _ = pinned(root, {"path": campaign_path, "sha256": campaign_sha256})
    version = campaign.get("version") if type(campaign) is dict else None
    if type(version) is not int or version not in {1, 2}:
        raise ValueError("unsupported campaign version")
    fields = {"version", "manifest_sha256", "review_timing", "allocations"}
    keys(campaign, fields | ({"successor"} if version == 2 else set()), "reviewed campaign")
    if version == 2 and campaign["manifest_sha256"] != primary_successor.PARENT_MANIFEST_SHA256:
        raise ValueError("successor replay requires the exact registered parent manifest")
    original = _original_source(root, campaign)
    manifest = original.manifest
    primary = {r["request_id"]: r for r in manifest["requests"] if r["condition"] in PRIMARY_AB}
    successor = None
    provenance: dict[str, Any] = {}
    allocations = original.allocations
    if version == 2:
        successor = _successor_source(root, campaign["successor"], original)
        primary, lineage = _replace_cells(primary, original, successor)
        allocations = allocations + successor.allocations
        provenance = {
            "expected_primary_cells": len(primary),
            "source_lineage": {
                "original": _source_identity(original, 594),
                "successor": _source_identity(successor, 6),
                "replacements": lineage,
            },
        }
    remaining = set(primary) - set().union(*(allocation.generations for allocation in allocations))

    def missing_cells(ids: set[str]) -> list[tuple[str, str, int]]:
        return sorted(_cell(primary[identity]) for identity in ids)

    if remaining:
        raise IncompleteAnalysis(missing_cells(remaining), {})
    if successor is not None:
        held_shards = {
            row["shard"]
            for row in manifest["requests"]
            if row["task_id"] == primary_successor.TASK_ID and row["condition"] in PRIMARY_AB
        }
        expected_batches = [batch for batch in original.freeze["batches"] if held_shards.isdisjoint(batch)]
        if (
            len(expected_batches) != 7
            or [a.selection["shards"] for a in original.allocations] != expected_batches
        ):
            raise ValueError("successor replay requires all seven original allocations in frozen order")
    _verify_final_release(original, successor)
    run_id = manifest["run_id"]
    records = _collect_source(original, remaining, analysis_run_id=run_id)
    if successor is not None:
        _verify_final_release(original, successor)
        records.extend(_collect_source(successor, remaining, analysis_run_id=run_id, successor=True))
    if remaining:
        raise IncompleteAnalysis(missing_cells(remaining), {})
    _verify_final_release(original, successor)
    design = AnalysisManifest(
        run_id,
        "heldout_primary",
        manifest["model"]["id"],
        tuple(sorted({r["task_id"] for r in primary.values()})),
        tuple(sorted({r["seed"] for r in primary.values()})),
        campaign_path,
    )
    return {
        "campaign_sha256": campaign_sha256,
        "manifest_sha256": campaign["manifest_sha256"],
        "manifest_expected_cells": len(manifest["requests"]),
        "scoring_scope": "primary_ab",
        "estimate": asdict(analyze_primary(design, records)),
    } | provenance
