"""Read existing task attestations under one prospective timing freeze.

The live disposition is re-read before every new call. Scoring uses a separately
pinned snapshot of that same record; all outputs stay in existing artifact custody.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any

from ..data.contracts import DataTask, exact_keys
from ..data.evaluation_contracts import EvaluationDataTask
from ..data.evaluation_domains import DOMAIN_IDS as EVALUATION_DOMAIN_IDS
from ..data.review_timing import (
    AUTOMATED_PROPOSAL,
    AUTOMATED_RECORDS,
    automated,
    automated_disposition,
    cd_review,
    disposition,
    qualification_flag,
    require_task,
    validate_freeze,
)
from .adapter import LIMIT, read_record
from .manifest import digest
from .primary_successor import CD_RUN_ID, CD_STATES, PARENT_RUN_ID, cd_approval, cd_batches, cd_tokenizer
from .primary_successor import RUN_ID as SUCCESSOR_RUN_ID
from .primary_successor import TASK_ID as SUCCESSOR_TASK_ID
from .primary_successor import validate as validate_successor
from .primary_successor import validate_schedule as validate_successor_schedule


def bound(root: Path, ref: Any, *, limit: int = LIMIT) -> Any:
    exact_keys(ref, {"path", "sha256"}, "review timing reference")
    if type(ref["path"]) is not str:
        raise ValueError("review timing path must be text")
    parts = PurePosixPath(ref["path"])
    cursor = root
    for part in parts.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ValueError("symlinked review timing evidence")
    value, identity = read_record(root, ref["path"], limit=limit)
    if identity != ref["sha256"]:
        raise ValueError("review timing evidence changed")
    return value


def _task_from_record(record: Any) -> DataTask:
    """Select the held-out contract only for a registered evaluation domain."""
    public = record.get("public") if type(record) is dict else None
    if type(public) is dict and public.get("split") == "evaluation":
        domain = public.get("domain")
        domain_id = domain.get("id") if type(domain) is dict else None
        if type(domain_id) is str and domain_id in EVALUATION_DOMAIN_IDS:
            return EvaluationDataTask(record)
    return DataTask(record)


def automated_batches(freeze: Any, manifest: dict[str, Any], *, root: Path | None = None) -> list[list[int]]:
    """Require disjoint frozen allocations covering the exact primary scopes."""
    if cd_review(freeze) or manifest["run_id"] == CD_RUN_ID:
        run = manifest["run_id"]
        if root is None or run not in CD_STATES or not cd_review(freeze):
            raise ValueError("C/D requires its exact distinct reviewed freeze")
        records = freeze if run == CD_RUN_ID else freeze["frozen"]
        batches = cd_batches(root, records["cd_scope"], manifest)
        if freeze["batches"] != batches or freeze["review_state_path"] != CD_STATES[run]:
            raise ValueError("C/D reviewed freeze differs from its exact batches or state path")
        return batches
    if manifest["run_id"] == SUCCESSOR_RUN_ID:
        validate_successor_schedule(manifest)
        if freeze["batches"] != [[0]]:
            raise ValueError("successor requires its single frozen allocation")
        return [[0]]
    if (
        manifest["purpose"] != "evaluation"
        or manifest["model"]["id"] != "meta-llama/Llama-3.1-8B-Instruct"
        or len(manifest["requests"]) != 1200
    ):
        raise ValueError("automation is restricted to the registered prospective primary manifest")
    requests = manifest["requests"]
    primary = [r for r in requests if r["condition"] in {"A", "B"}]
    eligible_shards = {r["shard"] for r in primary}
    if (
        len(primary) != 600
        or eligible_shards & {r["shard"] for r in requests if r["condition"] not in {"A", "B"}}
        or {(r["task_id"], r["condition"], r["seed"]) for r in primary}
        != {
            (task, condition, seed)
            for task in freeze["evaluation"]
            for condition in ("A", "B")
            for seed in (11, 22, 33)
        }
    ):
        raise ValueError("automated review requires the fixed A/B denominator on separate shards")
    batches = freeze["batches"]
    if type(batches) is not list or any(
        type(batch) is not list
        or not batch
        or any(type(shard) is not int for shard in batch)
        or batch != sorted(set(batch))
        for batch in batches
    ):
        raise ValueError("invalid frozen automated-review batches")
    shards = [shard for batch in batches for shard in batch]
    if set(shards) != eligible_shards or len(shards) != len(eligible_shards):
        raise ValueError("automated-review batches must partition the fixed A/B shards")
    return batches


def released_batch(
    manifest: dict[str, Any], batches: list[list[int]], shards: Any, statuses: dict[str, str]
) -> bool:
    if type(shards) is not list or any(type(shard) is not int for shard in shards) or shards not in batches:
        raise ValueError("selected shards do not match a frozen automated-review batch")
    return all(statuses.get(r["task_id"]) == "released" for r in manifest["requests"] if r["shard"] in shards)


def _qualification(root: Path, freeze: dict[str, Any], manifest: dict[str, Any]) -> dict[str, Any]:
    automated_batches(freeze, manifest, root=root)
    decision_ref = freeze["frozen"]["automated_decision"]
    if decision_ref != {"path": f"{AUTOMATED_RECORDS}/decision.json", "sha256": AUTOMATED_PROPOSAL}:
        raise ValueError("automated review requires the approved dated decision")
    decision = bound(root, decision_ref)
    if f"sha256:{freeze['manifest_sha256']}" != decision["manifest_sha256"]:
        raise ValueError("automation is restricted to the reviewed prospective manifest")
    reference = freeze["frozen"]["technical_validation"]
    if {"path": reference["path"], "sha256": f"sha256:{reference['sha256']}"} != decision["qualification"]:
        raise ValueError("automated review requires the reviewed exact qualification projection")
    basis = bound(root, reference)
    exact_keys(basis, {"version", "development", "evaluation"}, "automated qualification projection")
    if type(basis["version"]) is not int or basis["version"] != 1:
        raise ValueError("unsupported automated qualification projection")
    for split in ("development", "evaluation"):
        if type(basis[split]) is not dict or set(basis[split]) != set(freeze[split]):
            raise ValueError("automated qualification must cover the exact frozen task IDs")
    return basis


def verify(
    root: Path, manifest: dict[str, Any], freeze_ref: Any, state_ref: Any = None, *, final: bool = False
) -> tuple[dict[str, str], dict[str, Any]]:
    if manifest["run_id"] in {SUCCESSOR_RUN_ID, CD_RUN_ID}:
        statuses, live_ref = validate_successor(root, manifest, freeze_ref, state_ref)
        if final and set(statuses.values()) != {"released"}:
            raise ValueError("final primary estimate requires released Mbpp/56 v2 material")
        return statuses, live_ref
    freeze = bound(root, freeze_ref)
    materials = validate_freeze(freeze)
    if freeze["manifest_sha256"] != digest(manifest):
        raise ValueError("review timing freeze differs from generation manifest")
    for ref in freeze["frozen"].values():
        bound(root, ref)
    if manifest["purpose"] == "evaluation" and freeze["development_closed"] is not True:
        raise ValueError("development tuning and exposure must close before held-out generation")
    basis = _qualification(root, freeze, manifest) if automated(freeze) else None
    if cd_review(freeze):
        if manifest["run_id"] != PARENT_RUN_ID:
            raise ValueError("C/D original release requires the registered parent manifest")
        _, remote = cd_approval(root, freeze["frozen"])
        cd_tokenizer(root, freeze["frozen"], manifest, remote["tokenizer"])
    _, identity = read_record(root, freeze["review_state_path"])
    live_ref = {"path": freeze["review_state_path"], "sha256": identity}
    bound(root, live_ref)
    if state_ref is None:
        state_ref = live_ref
    else:
        exact_keys(state_ref, {"path", "sha256"}, "review disposition snapshot")
        if state_ref["sha256"] != identity:
            raise ValueError("review disposition snapshot is not current; eligibility must be reconciled")
    state = bound(root, state_ref)
    exact_keys(state, {"version", "freeze", "tasks"}, "review timing state")
    if (
        type(state["version"]) is not int
        or state["version"] != freeze["version"]
        or state["freeze"] != freeze_ref
    ):
        raise ValueError("review state differs from prospective freeze")
    requests = {r["task_id"]: r["material_sha256"] for r in manifest["requests"]}
    if type(state["tasks"]) is not list:
        raise ValueError("review timing task dispositions required")
    statuses = {}
    for row in state["tasks"]:
        if type(row) is not dict or row.get("task_id") not in materials or row["task_id"] in statuses:
            raise ValueError("foreign or duplicate review timing task")
        task = _task_from_record(bound(root, row["task"]))
        require_task(freeze, task)
        split = task.evaluator_bundle()["public"]["split"]
        if row["task_id"] in requests:
            if task.material_sha256 != requests[row["task_id"]]:
                raise ValueError("request differs from frozen review materials")
            expected_split = "development" if manifest["purpose"] == "pilot" else "evaluation"
            if split != expected_split:
                raise ValueError("task split differs from generation purpose")
            if "method_id" not in manifest:
                for request in manifest["requests"]:
                    if request["task_id"] == row["task_id"]:
                        bundle = task.generation_bundle(request["condition"], prospective_freeze=freeze)
                        if digest(bundle) != request["bundle_sha256"]:
                            raise ValueError("generation context differs from frozen task material")
        if basis is None:
            statuses[row["task_id"]] = disposition(task, row)
        else:
            if not {"material_flag", "human_resolution"} <= row.keys():
                raise ValueError("automated review requires explicit current flag and resolution fields")
            flag = qualification_flag(basis, row["task_id"], task.material_sha256, split)
            resolution = bound(root, row["human_resolution"]) if row["human_resolution"] is not None else None
            statuses[row["task_id"]] = automated_disposition(task, row, flag, resolution)
    if basis is not None:
        for task_id in materials.keys() - statuses.keys():
            statuses[task_id] = "validation_pending"
    if not set(requests) <= set(statuses):
        raise ValueError("every expected task requires a review disposition")
    if cd_review(freeze) and statuses.get(SUCCESSOR_TASK_ID) == "released":
        raise ValueError("Mbpp/56 v1 must remain held in the original C/D release")
    if final and (set(statuses) != set(materials) or any(s != "released" for s in statuses.values())):
        if basis is not None:
            raise ValueError(
                "final primary estimate requires qualification and resolved flags for all 120 tasks"
            )
        raise ValueError(
            "final primary estimate requires current released human reviews for all 120 frozen tasks"
        )
    return statuses, state_ref
