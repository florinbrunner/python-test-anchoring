"""The exact 600-cell prospective native Mistral A/B input scope."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from .adapter import Backend, unique_object
from .manifest import SEEDS, digest, sha, validate_manifest
from .native_mistral_backend import MODEL, REVISION, TOKENIZER_VERSION

RUN_ID = "team18-mistral-mbpp-ab-20261130"
ARMS = ("A", "B")
EXPECTED_TASKS = 100
ROWS_PER_TASK = len(ARMS) * len(SEEDS)
# Exact native tokenizer readback approved with the distinct production scope.
NATIVE_REVIEW_SHA256 = (
    "f51dd63616fbdbd956e470ae5f4c5331feb0c516234f232e39b8f65813be8f6c"  # pragma: allowlist secret
)
ROUTE = "mistral-ab"
GATE = "config/freeze/mistral-ab"
MANIFEST = f"{GATE}/generation-manifest.json"
COLLECTION = "mistral-ab-generations"
RUNTIME = "config/freeze/evaluation-runtime.json"
COMPARATOR = f"{GATE}/released-comparator-inputs.json"
NATIVE_REVIEW = f"{GATE}/native-review.json"
OWNER = f"{GATE}/owner-approval.json"
PREFLIGHT = f"{GATE}/compute-preflight.json"
POLICY = f"{GATE}/response-policy.json"
RELEASE = f"{GATE}/material-release.json"
ENVIRONMENT = "records/freeze/environment.json"
NATIVE_FILES = f"{GATE}/native-files-receipt.json"
GPU_SMOKE = f"{GATE}/gpu-smoke-receipt.json"
# Pinned approved nonsecret evidence and the complete exact preflight scope.
OWNER_SHA256 = "3ae4eedf9ffb220ab82866f7be12438fcd533d1e861c07409f7b112286909595"  # pragma: allowlist secret
ENVIRONMENT_SHA256 = (
    "91a3f0018cd061107711bf5a1e96d3a5af31554e0c78ab5e91c140cc044dafd0"  # pragma: allowlist secret
)
NATIVE_FILES_SHA256 = (
    "8178d2af97bbbdc74c5ad4b76d6786eeb0d0d7f00761199a9be8cdaca189691a"  # pragma: allowlist secret
)
GPU_SMOKE_SHA256 = (
    "4880be180a5207b1847f7dcfe4f5420e01e10a85890a14c6664e79eff6812854"  # pragma: allowlist secret
)
COMPARATOR_SHA256 = (
    "f6eaf75119f468394a16c8af1b13ebd2a16e4d5c2ab15ef30f70a2c3c5dd8c98"  # pragma: allowlist secret
)
GO_NO_GO = 1796144400  # December 1 noon ET
INCLUSION = 1796230800  # December 2 noon ET
ALLOCATIONS = [list(range(i, i + 6)) for i in range(0, 90, 6)] + [list(range(90, 95)), list(range(95, 100))]


def native_prompt_contract(tokenizer_sha256: str) -> str:
    """Identify the native tokenizer protocol used in place of a text Jinja template."""
    sha(tokenizer_sha256)
    return digest(
        {
            "version": 1,
            "algorithm": "mistral-common native ChatCompletionRequest with KEEP rendering",
            "roles": ["system", "user"],
            "checkpoint": REVISION,
            "mistral_common": TOKENIZER_VERSION,
            "tokenizer_sha256": tokenizer_sha256,
        }
    )


def verify_manifest(manifest: dict[str, Any]) -> str:
    """Require the distinct run, six cells per task, and native token range."""
    validate_manifest(manifest)
    model = manifest["model"]
    rows = manifest["requests"]
    tasks = {r["task_id"] for r in rows}
    if (
        manifest["run_id"] != RUN_ID
        or manifest["purpose"] != "evaluation"
        or (model["id"], model["revision"], model["tokenizer_revision"]) != (MODEL, REVISION, REVISION)
        or manifest["shard_size"] != ROWS_PER_TASK
        or len(tasks) != EXPECTED_TASKS
        or len(rows) != EXPECTED_TASKS * ROWS_PER_TASK
        or {(r["task_id"], r["condition"], r["seed"]) for r in rows}
        != {(task, arm, seed) for task in tasks for arm in ARMS for seed in SEEDS}
        or any(token >= 32768 for r in rows for token in r["prompt_token_ids"])
    ):
        raise ValueError("Mistral replication requires the exact 600 native A/B cells")
    return digest(manifest)


def verify_comparator(manifest: dict[str, Any], released_ab_rows: Iterable[dict[str, Any]]) -> None:
    """Compare inputs with already verified Llama A/B rows, including the adopted successor."""
    verify_manifest(manifest)
    expected: dict[tuple[str, str, int], tuple[Any, ...]] = {}
    for row in released_ab_rows:
        cell = (row["task_id"], row["condition"], row["seed"])
        if cell in expected or row["condition"] not in ARMS:
            raise ValueError("Llama A/B comparison inputs must identify each logical cell once")
        expected[cell] = (row["material_sha256"], row["bundle_sha256"], row["messages"])
    actual = {
        (row["task_id"], row["condition"], row["seed"]): (
            row["material_sha256"],
            row["bundle_sha256"],
            row["messages"],
        )
        for row in manifest["requests"]
    }
    if actual != expected:
        raise ValueError("Mistral inputs differ from the released exact Llama comparator scope")


def verify_rendered_candidate(
    manifest: dict[str, Any], candidate_raw: bytes, *, tokenizer_sha256: str, environment_sha256: str
) -> None:
    """Only the renderer protocol and environment identities complete the reviewed rows."""
    sha(environment_sha256)
    if hashlib.sha256(candidate_raw).hexdigest() != NATIVE_REVIEW_SHA256:
        raise ValueError("Mistral native review candidate bytes changed")
    candidate = json.loads(candidate_raw, object_pairs_hook=unique_object)
    candidate["model"] = candidate["model"] | {
        "chat_template_sha256": native_prompt_contract(tokenizer_sha256),
        "environment_sha256": environment_sha256,
    }
    verify_manifest(manifest)
    if manifest != candidate:
        raise ValueError("Mistral production manifest differs from the reviewed native render")


def verify_native_qualification(
    root: Path, references: dict[str, dict[str, str]], runtime: dict[str, Any], model: dict[str, Any]
) -> None:
    """Tie the native runtime to the measured file inventory and A100 capability receipt."""
    from .native_mistral_checkpoint import checkpoint_layout
    from .response_envelope import pinned

    expected = {
        ENVIRONMENT: ENVIRONMENT_SHA256,
        NATIVE_FILES: NATIVE_FILES_SHA256,
        GPU_SMOKE: GPU_SMOKE_SHA256,
    }
    for path, sha256 in expected.items():
        if references.get(path) != {"path": path, "sha256": sha256}:
            raise ValueError("Mistral runtime requires the exact environment and qualification evidence")
    if runtime["environment"] != references[ENVIRONMENT]:
        raise ValueError("Mistral runtime environment differs from the measured course environment")
    environment = pinned(root, references[ENVIRONMENT])
    inventory = pinned(root, references[NATIVE_FILES])
    smoke = pinned(root, references[GPU_SMOKE])["receipt"]
    checkpoint = runtime["checkpoint"]
    checkpoint_layout(checkpoint, model)
    files = {
        name: {
            "bytes": entry["bytes"],
            "sha256": entry["sha256"],
            "kind": "lfs" if entry["upstream_algorithm"] == "sha256" else "git",
            "upstream_oid": entry["upstream_digest"],
        }
        for name, entry in inventory["files"].items()
    }
    if checkpoint["files"] != files or checkpoint["weights_target"] != inventory["resolved_weights_target"]:
        raise ValueError("Mistral checkpoint differs from the measured native inventory")
    if any(environment["packages"].get(package) != version for package, version in smoke["runtime"].items()):
        raise ValueError("Mistral locked package versions differ from the GPU smoke test")


def authorize(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Require the separately frozen Mistral approval before either inference or intake."""
    from .adapter import MANIFEST_LIMIT, _authorize_records
    from .response_envelope import _validate_policy, ordinary, pinned

    manifest, authority = _authorize_records(root, "evaluation", GATE, verify_manifest)
    references = {item["path"]: item for item in authority["evidence"]}
    required = {COMPARATOR, NATIVE_REVIEW, OWNER, RUNTIME, PREFLIGHT, POLICY, RELEASE}
    if not required <= references.keys():
        raise ValueError("Mistral generation lacks separately pinned scope or release evidence")

    owner_ref = references[OWNER]
    if owner_ref["sha256"] != OWNER_SHA256:
        raise ValueError("Mistral generation requires the exact conditional owner approval")
    owner = pinned(root, owner_ref)
    if owner["status"] != "conditional_owner_approval_pending_production_readiness":
        raise ValueError("Mistral owner approval has the wrong scope")
    preflight = pinned(root, references[PREFLIGHT])
    manifest_ref = {"path": MANIFEST, "sha256": authority["manifest_file_sha256"]}
    if (
        preflight.get("task") != "T098"
        or preflight.get("owner_approval_sha256") != OWNER_SHA256
        or preflight.get("manifest") != manifest_ref
        or preflight.get("scope_complete_by") != INCLUSION
        or type(preflight.get("approved_go_at")) is not int
        or not 0 < preflight["approved_go_at"] <= GO_NO_GO
        or preflight.get("readiness_verified") is not True
    ):
        raise ValueError("Mistral production readiness and timing approval required")
    _validate_policy(pinned(root, references[POLICY]), manifest_ref)

    release = pinned(root, references[RELEASE])
    material = {row["task_id"]: row["material_sha256"] for row in manifest["requests"]}
    if release != {
        "version": 1,
        "evidence_type": "mistral_ab_material_release",
        "manifest": manifest_ref,
        "released_material": material,
    }:
        raise ValueError("Mistral generation requires every exact task version released")
    comparator_ref = references[COMPARATOR]
    if comparator_ref["sha256"] != COMPARATOR_SHA256:
        raise ValueError("Mistral requires the exact previously reconciled Llama comparator inputs")
    comparator = pinned(root, comparator_ref, limit=MANIFEST_LIMIT)
    verify_comparator(manifest, comparator["requests"])

    runtime = pinned(root, references[RUNTIME])
    verify_native_qualification(root, references, runtime, manifest["model"])
    checkpoint = runtime["checkpoint"]
    review_ref = references[NATIVE_REVIEW]
    if review_ref["sha256"] != NATIVE_REVIEW_SHA256:
        raise ValueError("Mistral native render identity differs")
    with ordinary(root, review_ref["path"]).open("rb") as stream:
        raw = stream.read(MANIFEST_LIMIT + 1)
    verify_rendered_candidate(
        manifest,
        raw,
        tokenizer_sha256=checkpoint["files"]["tokenizer.model.v3"]["sha256"],
        environment_sha256=runtime["environment"]["sha256"],
    )
    shards = runtime.get("shards")
    if runtime.get("route") != ROUTE or shards not in ALLOCATIONS:
        raise ValueError("Mistral replication requires one of the 17 exact serial allocations")
    authority["review_timing"] = {"shards": shards}
    authority["mistral_release"] = references[RELEASE]
    authority["mistral_owner"] = owner_ref
    return manifest, authority


def run_shard(
    root: Path, *, shard: int, backend_factory: Callable[[dict[str, Any]], Backend]
) -> list[dict[str, Any]]:
    from .adapter import _run_shard, read_record
    from .evaluation_runtime import BINDING, COURSE, validate_job

    def admit() -> tuple[dict[str, Any], dict[str, Any], dict[int, dict[str, Any]]]:
        manifest, authority = authorize(root)
        runtime, runtime_sha = read_record(root, RUNTIME)
        job = runtime["job"] | {"id": os.environ.get("SLURM_JOB_ID")}
        validate_job(job)
        binding, _ = read_record(root, BINDING)
        reservation, _ = read_record(COURSE / "state", f"evaluation-job-{job['id']}.json")
        if (
            os.environ.get("SLURM_CLUSTER_NAME") != job["cluster"]
            or os.environ.get("SLURM_JOB_USER") != job["principal"]
            or os.environ.get("SLURM_JOB_NAME") != job["name"]
            or binding
            != {
                "version": 1,
                "runtime_sha256": runtime_sha,
                "generation_authorization_sha256": authority["authorization_sha256"],
                "manifest_sha256": authority["manifest_sha256"],
                "job": job,
            }
            or reservation
            != {
                "version": 1,
                "runtime_sha256": runtime_sha,
                "budget_sha256": runtime["budget"]["sha256"],
                "job": job,
            }
        ):
            raise ValueError("Mistral shard requires its immutable bound Slurm allocation and reservation")
        return manifest, authority, {}

    return _run_shard(root, "evaluation", shard, backend_factory, admit, COLLECTION)
