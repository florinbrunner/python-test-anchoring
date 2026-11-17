"""Read existing task attestations under one prospective timing freeze.

The live disposition is re-read before every new call. Scoring uses a separately
pinned snapshot of that same record; all outputs stay in existing artifact custody.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any

from ..data.contracts import DataTask, exact_keys
from ..data.review_timing import disposition, require_task, validate_freeze
from .adapter import read_record
from .manifest import digest


def bound(root: Path, ref: Any) -> Any:
    exact_keys(ref, {"path", "sha256"}, "review timing reference")
    if type(ref["path"]) is not str:
        raise ValueError("review timing path must be text")
    parts = PurePosixPath(ref["path"])
    cursor = root
    for part in parts.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ValueError("symlinked review timing evidence")
    value, identity = read_record(root, ref["path"])
    if identity != ref["sha256"]:
        raise ValueError("review timing evidence changed")
    return value


def verify(
    root: Path, manifest: dict[str, Any], freeze_ref: Any, state_ref: Any = None
) -> tuple[dict[str, str], dict[str, Any]]:
    freeze = bound(root, freeze_ref)
    validate_freeze(freeze)
    if freeze["manifest_sha256"] != digest(manifest):
        raise ValueError("review timing freeze differs from generation manifest")
    for ref in freeze["frozen"].values():
        bound(root, ref)
    if manifest["purpose"] == "evaluation" and freeze["development_closed"] is not True:
        raise ValueError("development tuning and exposure must close before held-out generation")
    _, identity = read_record(root, freeze["review_state_path"])
    live_ref = {"path": freeze["review_state_path"], "sha256": identity}
    bound(root, live_ref)
    if state_ref is None:
        state_ref = live_ref
    elif state_ref.get("sha256") != identity:
        raise ValueError("review disposition snapshot is not current; eligibility must be reconciled")
    state = bound(root, state_ref)
    exact_keys(state, {"version", "freeze", "tasks"}, "review timing state")
    if type(state["version"]) is not int or state["version"] != 1 or state["freeze"] != freeze_ref:
        raise ValueError("review state differs from prospective freeze")
    requests = {r["task_id"]: r["material_sha256"] for r in manifest["requests"]}
    if type(state["tasks"]) is not list:
        raise ValueError("review timing task dispositions required")
    statuses = {}
    for row in state["tasks"]:
        if type(row) is not dict or row.get("task_id") not in requests or row["task_id"] in statuses:
            raise ValueError("foreign or duplicate review timing task")
        task = DataTask(bound(root, row["task"]))
        require_task(freeze, task)
        if task.material_sha256 != requests[row["task_id"]]:
            raise ValueError("request differs from frozen review materials")
        statuses[row["task_id"]] = disposition(task, row)
    if set(statuses) != set(requests):
        raise ValueError("every expected task requires a review disposition")
    return statuses, state_ref
