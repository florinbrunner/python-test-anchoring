"""Admission for the six predeclared replacements of the held Mbpp/56 cells."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..data.evaluation_contracts import EvaluationDataTask
from ..data.review_timing import automated_disposition
from .adapter import MANIFEST_LIMIT, read_record
from .manifest import SEEDS, digest, keys, manifest_digest, sha_text

TASK_ID = "Mbpp/56"
PARENT_RUN_ID = "team18-primary-prospective-103fed88c1a2b47f"
RUN_ID = "team18-primary-mbpp56-v2-103fed88c1a2b47f"
PARENT_MANIFEST_SHA256 = (
    "d65a93b84bbd0a791c8df4c2a34b9abc5f097e72e02de04fca4900bb181914be"  # pragma: allowlist secret
)
PARENT_MANIFEST_FILE_SHA256 = (
    "7779e564e4983a976d5b474a20069e8e7180b101e451d8e389b4cd7a6ef6685c"  # pragma: allowlist secret
)
PARENT_SCOPE_SHA256 = (
    "93b74583b64b47947e8f6a4b89ad7948b283239242f2fbd6666a6cc28d129dd9"  # pragma: allowlist secret
)
PARENT_RECORD = {
    "path": "records/curation/evaluation-v1/candidates/mbpp-56-task.json",
    "sha256": "3c957d95c82e41a11558ac68917d039b2640a9fbe17c54e09627d07e6b3b9c4d",  # pragma: allowlist secret
}
MATERIAL_DIR = "records/curation/evaluation-v1/mbpp-56-repair"
MATERIAL = {
    "path": f"{MATERIAL_DIR}/primary-v2.json",
    "sha256": "9642b34d43b7ff4b6f4c29abda81e879097fed017f08c01740a19e44a16b1ba0",  # pragma: allowlist secret
}
QUALIFICATION = {
    "path": f"{MATERIAL_DIR}/qualification-v2.json",
    "sha256": "a3d6e772739750e810ae39f913988a7eeaf3300b3bec762be7872113a4e37d97",  # pragma: allowlist secret
}
LINEAGE = {
    "path": f"{MATERIAL_DIR}/v2-lineage.json",
    "sha256": "22be93116cc7c4ab70d14bccca17aa8c3cf4bc9cbde701ad58ff1b726bf86492",  # pragma: allowlist secret
}
RENDER_INPUT_SHA256 = (
    "fccea33053ab68c1aaa2cd5662ac231d188ba3acbb087d8efa6045f23a222e21"  # pragma: allowlist secret
)
ASSESSMENT_REGISTRY_SHA256 = (
    "5526823b019471162819276c828e1375f728b1f483d6ce50e7b9ce2adc89f156"  # pragma: allowlist secret
)
STATE_PATH = "config/freeze/mbpp56-successor-review-state.json"
FLAG = "Mbpp/56 version 2 prospective digit-limit repair"


def assessment_material(root: Path) -> tuple[dict[str, str], dict[str, bytes]]:
    from .review_timing import bound

    task = EvaluationDataTask(bound(root, MATERIAL))
    evaluator = task.evaluator_bundle()["evaluator"]
    source = {"reference": evaluator["reference"], "defect": evaluator["designated_bug"]["source"]}
    return {
        "task_id": TASK_ID,
        "material_sha256": task.material_sha256,
        **{f"{role}_sha256": sha_text(value) for role, value in source.items()},
    }, {role: value.encode() for role, value in source.items()}


def validate_schedule(manifest: dict[str, Any]) -> str:
    identity = manifest_digest(manifest)
    cells = [(r["task_id"], r["condition"], r["seed"], r["shard"]) for r in manifest["requests"]]
    if (
        manifest["run_id"] != RUN_ID
        or manifest["purpose"] != "evaluation"
        or manifest["shard_size"] != 6
        or cells != [(TASK_ID, arm, seed, 0) for arm in ("A", "B") for seed in SEEDS]
    ):
        raise ValueError("successor must contain only the six frozen Mbpp/56 A/B slots")
    return identity


def validate(
    root: Path,
    manifest: dict[str, Any],
    freeze_ref: Any,
    state_ref: Any = None,
) -> tuple[dict[str, str], dict[str, Any]]:
    from .review_timing import bound

    identity = validate_schedule(manifest)
    freeze = bound(root, freeze_ref)
    keys(
        freeze,
        {
            "version",
            "evidence_type",
            "manifest_sha256",
            "batches",
            "parent_manifest",
            "parent_scope",
            "material",
            "lineage",
            "qualification",
            "B_render",
            "review_state_path",
        },
        "Mbpp/56 successor freeze",
    )
    if (
        type(freeze["version"]) is not int
        or freeze["version"] != 3
        or freeze["evidence_type"] != "review_timing_freeze"
        or freeze["manifest_sha256"] != identity
        or freeze["batches"] != [[0]]
        or freeze["material"] != MATERIAL
        or freeze["lineage"] != LINEAGE
        or freeze["qualification"] != QUALIFICATION
        or freeze["review_state_path"] != STATE_PATH
    ):
        raise ValueError("successor freeze differs from the exact reviewed repair")
    parent_ref = freeze["parent_manifest"]
    keys(parent_ref, {"path", "sha256"}, "original campaign manifest reference")
    if parent_ref["sha256"] != PARENT_MANIFEST_FILE_SHA256:
        raise ValueError("successor requires the immutable original manifest bytes")
    parent = bound(root, parent_ref, limit=MANIFEST_LIMIT)
    if parent["run_id"] != PARENT_RUN_ID or any(
        parent[k] != manifest[k] for k in ("model", "settings", "instructions")
    ):
        raise ValueError("successor differs from the frozen primary campaign")
    scope_ref = freeze["parent_scope"]
    keys(scope_ref, {"path", "sha256"}, "original approved campaign proposal")
    if scope_ref["sha256"] != PARENT_SCOPE_SHA256:
        raise ValueError("successor requires the exact campaign scope that excluded the held shard")
    scope = bound(root, scope_ref)
    if (
        scope["run_id"] != PARENT_RUN_ID
        or scope["requests"] != 594
        or scope["held_requests"] != {"task": TASK_ID, "count": 6, "shard": 98}
        or any(98 in allocation["shards"] for allocation in scope["allocations"])
    ):
        raise ValueError("original campaign approval did not exclude the six held cells")
    original = {
        (r["condition"], r["seed"]): r
        for r in parent["requests"]
        if r["task_id"] == TASK_ID and r["condition"] in {"A", "B"} and r["shard"] == 98
    }
    if set(original) != {(a, s) for a in ("A", "B") for s in SEEDS}:
        raise ValueError("original campaign lacks the six held cells")
    v1 = EvaluationDataTask(bound(root, PARENT_RECORD))
    v2 = EvaluationDataTask(bound(root, MATERIAL))
    lineage = bound(root, LINEAGE)
    qualification = bound(root, QUALIFICATION)
    if (
        lineage["original_record_sha256"] != PARENT_RECORD["sha256"]
        or qualification["exact_v2_record_sha256"] != MATERIAL["sha256"]
        or qualification["lineage_sha256"] != LINEAGE["sha256"]
        or qualification["isolated_qualification"] != "pass"
        or any(row["material_sha256"] != v1.material_sha256 for row in original.values())
    ):
        raise ValueError("successor isolated qualification or material lineage differs")
    render = bound(root, freeze["B_render"])
    keys(
        render,
        {
            "task_id",
            "material_version",
            "condition",
            "input_sha256",
            "bundle_sha256",
            "tokenizer",
            "prompt",
            "prompt_sha256",
            "prompt_token_ids",
            "prompt_tokens",
            "new_gpu_seconds",
            "generation_authorized",
        },
        "Mbpp/56 B render",
    )
    if (
        (render["task_id"], render["material_version"], render["condition"]) != (TASK_ID, 2, "B")
        or render["input_sha256"] != RENDER_INPUT_SHA256
        or render["tokenizer"] != manifest["model"]
        or type(render["material_version"]) is not int
        or type(render["new_gpu_seconds"]) is not int
        or render["new_gpu_seconds"] != 0
        or render["generation_authorized"] is not False
    ):
        raise ValueError("successor requires the exact pinned CPU tokenizer receipt")
    fields = ("bundle_sha256", "prompt", "prompt_sha256", "prompt_token_ids", "prompt_tokens")
    for row in manifest["requests"]:
        arm, seed = row["condition"], row["seed"]
        if (
            row["material_sha256"] != v2.material_sha256
            or row["bundle_sha256"] != digest(v2.generation_bundle(arm, preparation=True))
            or any(row[k] != (original[arm, seed] if arm == "A" else render)[k] for k in fields)
            or (arm == "A" and row["messages"] != original[arm, seed]["messages"])
        ):
            raise ValueError("successor prompt or material does not match the verified rendering")
    _, live_digest = read_record(root, STATE_PATH)
    live_ref = {"path": STATE_PATH, "sha256": live_digest}
    if state_ref is not None and state_ref != live_ref:
        raise ValueError("successor disposition snapshot is not current")
    state = bound(root, live_ref)
    keys(state, {"version", "freeze", "tasks"}, "successor review state")
    if (
        type(state["version"]) is not int
        or state["version"] != 3
        or state["freeze"] != freeze_ref
        or type(state["tasks"]) is not list
        or len(state["tasks"]) != 1
    ):
        raise ValueError("successor disposition differs from the exact freeze")
    row = state["tasks"][0]
    keys(
        row,
        {
            "task_id",
            "material_sha256",
            "task",
            "critical_reason",
            "disputes_resolved",
            "outcome_exposed_humans",
            "material_flag",
            "human_resolution",
        },
        "successor disposition",
    )
    if row["task_id"] != TASK_ID or row["task"] != MATERIAL or row["material_flag"] != FLAG:
        raise ValueError("successor disposition must resolve the exact repair flag")
    resolution = bound(root, row["human_resolution"]) if row["human_resolution"] is not None else None
    return {TASK_ID: automated_disposition(v2, row, FLAG, resolution, material_version=2)}, live_ref
