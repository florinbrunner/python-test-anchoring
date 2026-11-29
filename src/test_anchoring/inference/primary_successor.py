"""Admission for the six predeclared replacements of the held Mbpp/56 cells."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..data.evaluation_contracts import EvaluationDataTask
from ..data.review_timing import CD_FREEZE_EVIDENCE, CD_PROPOSAL, automated_disposition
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

CD_RUN_ID = "team18-primary-mbpp56-v2-cd-103fed88c1a2b47f"
CD_SUCCESSOR_SHA256 = (
    "361d2c91f2f1c4d2befdbe88958a9c01bcd11008b53b3c80a1c538b7f7101794"  # pragma: allowlist secret
)
CD_TOKENIZER_INPUT_SHA256 = (
    "99ef04994d6d73efce29521397439453749c8c6c8e1592596049047025148d52"  # pragma: allowlist secret
)
# Exact independently reviewed offline readback, authorized in owner item
# 01a2255d-a344-7c01-900b-e1d568600dde. It has no PACE job identifier.
CD_LOCAL_TOKENIZER_SHA256 = (
    "474f3e2c0fd4e21de3d69473bbfbc8314453dc3763ea4e61d6810bd218ccff04"  # pragma: allowlist secret
)
CD_OWNER_ITEM = "01a224aa-cea1-7ef3-b339-2103f446b151"
CD_EXPIRY = 1796144400  # 2026-12-01 12:00 ET
CD_OWNER_AT = 1795911503
CD_PREDECESSORS = {
    "7337954": "28e382aa49e7730d72cc5ae8502f69ec1d9754f3986cc698da7cda98a0e0bee8",  # pragma: allowlist secret
    "7370370": "5b520f4ca2b1edfdf6f7d68831ec6f930b506f72a75dcf5d7897f68cd1f67320",  # pragma: allowlist secret
    "7386269": "76070a29046979de4f25fd64d73cc99d30b891a796046019c642674e7bf032d2",  # pragma: allowlist secret
    "7386270": "13f76aad00324dc383baba29ea48b3f851af28e5507356e740136b2b79a86c26",  # pragma: allowlist secret
    "7386271": "54c0becc8d0d4ced362ceb1081c1821f4aae6bf509c722ab889ee9507a914efc",  # pragma: allowlist secret
    "7386272": "948b7e22e25bbdcf55ea40776f496520a3de296ab4f08630b58f27224b662770",  # pragma: allowlist secret
    "7386273": "94436acca5676473b31d3cdb3949fc110fd2e590fc23906cbeac8264acc9d231",  # pragma: allowlist secret
    "7386274": "ff2bf26cf1dbdc1010f47d3e186cc7b488108926e962581ef2e881fdfce0fc1e",  # pragma: allowlist secret
    "7386275": "5a16e69d731fdf6ffdb4a272af4240bd4c481978129b77cd287dacf27c2ae065",  # pragma: allowlist secret
    "7403847": "ea2aef9ededadce3175474673293d9db615a666f17ba537eef8c6ef05353d5b7",  # pragma: allowlist secret
}
CD_STATES = {
    PARENT_RUN_ID: "config/freeze/primary-cd-review-state.json",
    CD_RUN_ID: "config/freeze/mbpp56-cd-successor-review-state.json",
}
CD_ARMS = ("C", "D")
CD_HELD_SHARD = 99


def cd_batches(root: Path, reference: Any, manifest: dict[str, Any]) -> list[list[int]]:
    """Verify the exact owner-pinned schedule without admitting any other C/D run."""
    from .review_timing import bound

    scope = bound(root, reference)
    if (
        reference["sha256"] != CD_PROPOSAL
        or scope["original_manifest_sha256"] != PARENT_MANIFEST_FILE_SHA256
        or scope["successor_manifest"]["sha256"] != CD_SUCCESSOR_SHA256
    ):
        raise ValueError("C/D scope differs from the exact owner-reviewed bytes")
    identity = manifest_digest(manifest)
    run_id = manifest["run_id"]
    if run_id == PARENT_RUN_ID and identity == PARENT_MANIFEST_SHA256:
        expected = [
            row
            for row in manifest["requests"]
            if row["condition"] in CD_ARMS and row["shard"] != CD_HELD_SHARD
        ]
        allocations = scope["allocations"][:-1]
        if [entry["count"] for entry in allocations] != [36, 96, 96, 96, 96, 96, 78]:
            raise ValueError("C/D originals require exactly seven reviewed allocations")
    elif run_id == CD_RUN_ID and identity == CD_SUCCESSOR_SHA256:
        validate_schedule(manifest)
        expected = manifest["requests"]
        allocations = scope["allocations"][-1:]
    else:
        raise ValueError("C/D requires the exact reviewed original or successor manifest")
    covered = []
    batches = []
    for allocation in allocations:
        shards = allocation["shards"]
        rows = [row for row in expected if row["shard"] in shards]
        if (
            not shards
            or shards != sorted(set(shards))
            or allocation["run_id"] != run_id
            or len(rows) != allocation["count"]
            or digest(rows) != allocation["request_rows_sha256"]
            or [row["request_id"] for row in rows] != allocation["requests"]
        ):
            raise ValueError("C/D allocation does not bind the exact ordered request rows")
        covered.extend(rows)
        batches.append(shards)
    if covered != expected:
        raise ValueError("C/D allocations must partition the exact manifest scope in order")
    return batches


def cd_approval(root: Path, records: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Read the reviewed decision and its fresh accounting; never infer approval."""
    from .review_timing import bound

    owner = bound(root, records["cd_approval"])
    keys(
        owner,
        {
            "version",
            "evidence_type",
            "approved",
            "scope_sha256",
            "owner_item",
            "budget",
            "pace_preflight",
            "expires_at",
        },
        "C/D owner approval",
    )
    if (
        type(owner["version"]) is not int
        or owner["version"] != 1
        or owner["evidence_type"] != "cd_owner_approval"
        or owner["approved"] is not True
        or owner["scope_sha256"] != CD_PROPOSAL
        or records["cd_scope"]["sha256"] != CD_PROPOSAL
        or owner["owner_item"] != CD_OWNER_ITEM
        or owner["expires_at"] != CD_EXPIRY
    ):
        raise ValueError("exact affirmative C/D owner scope required")
    preflight = bound(root, owner["pace_preflight"])
    local = type(preflight) is dict and "local_tokenizer" in preflight
    fields = {"prior_budget_verified", "remote_receipt_sha256", "remote_receipt"}
    keys(preflight, fields | ({"local_tokenizer"} if local else set()), "verified C/D return")
    remote = preflight["remote_receipt"]
    keys(remote, {"accounting"} if local else {"accounting", "cpu_job_id", "tokenizer"}, "C/D PACE return")
    accounting = remote["accounting"]
    if (
        preflight["prior_budget_verified"] is not True
        or digest(accounting if local else remote) != preflight["remote_receipt_sha256"]
    ):
        raise ValueError("C/D requires the exact verified PACE return")
    if local:
        reference = preflight["local_tokenizer"]
        keys(reference, {"path", "sha256"}, "C/D local tokenizer reference")
        if reference["sha256"] != CD_LOCAL_TOKENIZER_SHA256:
            raise ValueError("C/D requires the exact reviewed local tokenizer receipt")
        remote = {"accounting": accounting, "tokenizer": bound(root, reference)["tokenizer"]}
    elif type(remote["cpu_job_id"]) is not str or re.fullmatch(r"[1-9][0-9]*", remote["cpu_job_id"]) is None:
        raise ValueError("C/D requires the exact verified PACE return")
    keys(
        accounting,
        {
            "observed_utc",
            "scheduler_rows",
            "journal_sha256_by_job",
            "active_course_evaluation_gpu_rows",
            "confirmed_prior_gpu_seconds",
            "scope_sha256",
        },
        "C/D PACE accounting",
    )
    observed = datetime.fromisoformat(accounting["observed_utc"])
    rows = accounting["scheduler_rows"]
    if (
        observed.tzinfo is None
        or not CD_OWNER_AT <= observed.timestamp() < CD_EXPIRY
        or observed > datetime.now(UTC)
        or accounting["scope_sha256"] != CD_PROPOSAL
        or accounting["journal_sha256_by_job"] != CD_PREDECESSORS
        or accounting["confirmed_prior_gpu_seconds"] != 36000
        or accounting["active_course_evaluation_gpu_rows"] != []
        or type(rows) is not list
        or len(rows) != len(CD_PREDECESSORS)
        or any(
            type(row) is not list
            or len(row) != 12
            or any(type(value) is not str for value in row)
            or row[1:7] != ["team18-evaluation", "fbrunner3", "coc", "coc-gpu", "COMPLETED", "0:0"]
            or re.fullmatch(r"[0-9]+", row[7]) is None
            or not 0 <= int(row[7]) <= 3600
            or row[8] != "60"
            or "gres/gpu:a100=1" not in row[9].split(",")
            for row in rows
        )
        or {row[0] for row in rows} != set(CD_PREDECESSORS)
    ):
        raise ValueError("C/D requires fresh verified accounting for the exact ten predecessors")
    bound(root, owner["budget"])
    return owner, remote


def cd_tokenizer(
    root: Path, records: dict[str, Any], manifest: dict[str, Any], receipt: dict[str, Any]
) -> None:
    """Bind the reviewed CPU readback to the five exact immutable render inputs."""
    from .review_timing import bound

    inputs = bound(root, records["cd_tokenizer_input"])
    if (
        records["cd_tokenizer_input"]["sha256"] != CD_TOKENIZER_INPUT_SHA256
        or inputs["model"] != manifest["model"]
        or inputs["successor_manifest_sha256"] != CD_SUCCESSOR_SHA256
        or len(inputs["rows"]) != 5
        or receipt
        != {
            "evidence_type": "cd_pinned_tokenizer_cpu_readback",
            "status": "all_five_baseline_and_candidate_renders_matched",
            "successor_manifest_sha256": CD_SUCCESSOR_SHA256,
            "input_sha256": CD_TOKENIZER_INPUT_SHA256,
            "tokenizer_revision": manifest["model"]["tokenizer_revision"],
            "rows": [
                {key: row[key] for key in ("condition", "prompt_sha256", "prompt_tokens")}
                for row in inputs["rows"]
            ],
            "new_gpu_seconds": 0,
            "generation_authorized": False,
        }
        or type(receipt["new_gpu_seconds"]) is not int
        or receipt["generation_authorized"] is not False
    ):
        raise ValueError("C/D requires an exact and independently verified CPU tokenizer readback")
    if manifest["run_id"] == CD_RUN_ID:
        fields = ("messages", "prompt", "prompt_sha256", "prompt_token_ids", "prompt_tokens")
        for row in manifest["requests"]:
            if not any(
                checked["condition"] == row["condition"] and all(checked[k] == row[k] for k in fields)
                for checked in inputs["rows"]
            ):
                raise ValueError("C/D successor prompt differs from the verified CPU rendering")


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
    arms = CD_ARMS if manifest["run_id"] == CD_RUN_ID else ("A", "B")
    if (
        manifest["run_id"] not in {RUN_ID, CD_RUN_ID}
        or manifest["purpose"] != "evaluation"
        or manifest["shard_size"] != 6
        or cells != [(TASK_ID, arm, seed, 0) for arm in arms for seed in SEEDS]
    ):
        raise ValueError("successor must contain only its six frozen Mbpp/56 slots")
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
    is_cd = manifest["run_id"] == CD_RUN_ID
    version = 4 if is_cd else 3
    state_path = CD_STATES[CD_RUN_ID] if is_cd else STATE_PATH
    arms = CD_ARMS if is_cd else ("A", "B")
    held_shard = CD_HELD_SHARD if is_cd else 98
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
            "review_state_path",
        }
        | (CD_FREEZE_EVIDENCE if is_cd else {"B_render"}),
        "Mbpp/56 successor freeze",
    )
    if (
        type(freeze["version"]) is not int
        or freeze["version"] != version
        or freeze["evidence_type"] != "review_timing_freeze"
        or freeze["manifest_sha256"] != identity
        or freeze["batches"] != [[0]]
        or freeze["material"] != MATERIAL
        or freeze["lineage"] != LINEAGE
        or freeze["qualification"] != QUALIFICATION
        or freeze["review_state_path"] != state_path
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
    if scope_ref["sha256"] != (CD_PROPOSAL if is_cd else PARENT_SCOPE_SHA256):
        raise ValueError("successor requires the exact campaign scope that excluded the held shard")
    scope = bound(root, scope_ref)
    if is_cd:
        if scope_ref != freeze["cd_scope"] or cd_batches(root, scope_ref, manifest) != [[0]]:
            raise ValueError("C/D successor must bind both its held parent scope and separate allocation")
        _, remote = cd_approval(root, freeze)
        cd_tokenizer(root, freeze, manifest, remote["tokenizer"])
    elif (
        scope["run_id"] != PARENT_RUN_ID
        or scope["requests"] != 594
        or scope["held_requests"] != {"task": TASK_ID, "count": 6, "shard": 98}
        or any(98 in allocation["shards"] for allocation in scope["allocations"])
    ):
        raise ValueError("original campaign approval did not exclude the six held cells")
    original = {
        (r["condition"], r["seed"]): r
        for r in parent["requests"]
        if r["task_id"] == TASK_ID and r["condition"] in arms and r["shard"] == held_shard
    }
    if set(original) != {(arm, seed) for arm in arms for seed in SEEDS}:
        raise ValueError("original campaign lacks the six held cells")
    if is_cd and scope["repair"]["mapping"] != [
        {
            "condition": row["condition"],
            "seed": row["seed"],
            "original_held_id": original[row["condition"], row["seed"]]["request_id"],
            "original_ordinal": original[row["condition"], row["seed"]]["ordinal"],
            "original_shard": held_shard,
            "successor_id": row["request_id"],
            "prompt_sha256": row["prompt_sha256"],
            "prompt_tokens": row["prompt_tokens"],
        }
        for row in manifest["requests"]
    ]:
        raise ValueError("C/D successor differs from its exact one-to-one held-slot lineage")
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
    if is_cd:
        for row in manifest["requests"]:
            if row["material_sha256"] != v2.material_sha256 or row["bundle_sha256"] != digest(
                v2.generation_bundle(row["condition"], preparation=True)
            ):
                raise ValueError("C/D successor bundle does not match the qualified v2 material")
    else:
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
    _, live_digest = read_record(root, state_path)
    live_ref = {"path": state_path, "sha256": live_digest}
    if state_ref is not None and state_ref != live_ref:
        raise ValueError("successor disposition snapshot is not current")
    state = bound(root, live_ref)
    keys(state, {"version", "freeze", "tasks"}, "successor review state")
    if (
        type(state["version"]) is not int
        or state["version"] != version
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
