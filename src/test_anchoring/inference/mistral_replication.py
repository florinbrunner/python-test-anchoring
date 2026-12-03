"""The exact 600-cell prospective native Mistral A/B input scope."""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections.abc import Callable, Iterable
from datetime import datetime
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
PACE_ACCOUNTING = f"{GATE}/pace-accounting.json"
PREDECESSORS = f"{GATE}/predecessor-inventory.json"
FORECAST = f"{GATE}/reviewed-end-to-end-forecast.json"
OWNER_TIMING = f"{GATE}/owner-launch-timing-decision.json"
OWNER_TIMING_SHA256 = (
    "3d9b3f621327666f8f5b4209fb0f878c5fb0925458088011bcfe5b6c064a6c91"  # pragma: allowlist secret
)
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
PREDECESSORS_SHA256 = (
    "1f0b3f12bd9322bcec94dc375d110ee50b4f82afff33c6d996e25b35bad263f1"  # pragma: allowlist secret
)
ACCOUNTING_PROGRAM_SHA256 = (
    "0b070a78cfb7c0c52ef1a64cb315acd2429943d7210b30776d5a3b6ab673c3a3"  # pragma: allowlist secret
)
PILOT_RESERVATION_SHA256 = (
    "240a119efcae73e3038a875e3d9becbbdf87873fe98837412b1edcbf23ed67af"  # pragma: allowlist secret
)
COMPARATOR_SHA256 = (
    "f6eaf75119f468394a16c8af1b13ebd2a16e4d5c2ab15ef30f70a2c3c5dd8c98"  # pragma: allowlist secret
)
GO_NO_GO = 1796144400  # December 1 noon ET
INCLUSION = 1796230800  # December 2 noon ET; historical approval and preflight
EXTENDED_INCLUSION = 1796266800  # December 2 10 p.m. ET
DEADLINE_EXTENSION = f"{GATE}/owner-deadline-extension-20261202.json"
DEADLINE_EXTENSION_SHA256 = (
    "1463b4810168344cc4cbfc5bc3472324c9bc246709be99b212c14c269bf28933"  # pragma: allowlist secret
)
EXTENDED_ORIGINAL_JOBS = frozenset(str(job) for job in range(7446364, 7446372))
EXTENDED_STANDBY_JOB = "7476758"
STANDBY_MIDNIGHT = 1796274000  # December 3 midnight ET
STANDBY_MIDNIGHT_EXTENSION = f"{GATE}/owner-standby-midnight-extension-20261202.json"
STANDBY_MIDNIGHT_SHA256 = (
    "5a60c101b35ee2022be2ebe465ae6117b8962a493179d5278edf6a5760f95afd"  # pragma: allowlist secret
)
STANDBY_NEXT_NOON = 1796317200  # December 3 noon ET
STANDBY_NOON_EXTENSION = f"{GATE}/owner-standby-next-noon-extension-20261202.json"
STANDBY_NOON_SHA256 = (
    "bdd852c54a6476f90a861c71ab74b40a74e769a2bd4e0671c1f4cd17062632e9"  # pragma: allowlist secret
)
ALLOCATIONS = [list(range(i, i + 6)) for i in range(0, 90, 6)] + [list(range(90, 95)), list(range(95, 100))]


def deadline_amendment(root: Path, job_id: str, manifest_sha256: str) -> dict[str, Any] | None:
    """Read the reviewed extension only for an exact remaining first allocation."""
    from .mistral_standby import MANIFEST_SHA256
    from .response_envelope import pinned

    midnight = os.path.lexists(root / STANDBY_MIDNIGHT_EXTENSION)
    noon = os.path.lexists(root / STANDBY_NOON_EXTENSION)
    if not os.path.lexists(root / DEADLINE_EXTENSION):
        if midnight or noon:
            raise ValueError("extended standby requires the prior 10 p.m. amendment")
        return None
    if job_id not in EXTENDED_ORIGINAL_JOBS | {EXTENDED_STANDBY_JOB} or manifest_sha256 != MANIFEST_SHA256:
        raise ValueError(
            "Mistral deadline amendment applies only to the existing unfinished allocation roster"
        )
    reference = {"path": DEADLINE_EXTENSION, "sha256": DEADLINE_EXTENSION_SHA256}
    pinned(root, reference)
    if (midnight or noon) and job_id != EXTENDED_STANDBY_JOB:
        raise ValueError("later deadlines apply only to the existing standby")
    result: dict[str, Any] = {"approval": reference, "job_id": job_id, "expires_at": EXTENDED_INCLUSION}
    if midnight:
        later = {"path": STANDBY_MIDNIGHT_EXTENSION, "sha256": STANDBY_MIDNIGHT_SHA256}
        pinned(root, later)
        result = result | {"approval": later, "previous_approval": reference, "expires_at": STANDBY_MIDNIGHT}
    if noon:
        latest = {"path": STANDBY_NOON_EXTENSION, "sha256": STANDBY_NOON_SHA256}
        pinned(root, latest)
        if midnight:
            result["initial_approval"] = reference
        result = result | {
            "approval": latest,
            "previous_approval": result["approval"],
            "expires_at": STANDBY_NEXT_NOON,
        }
    return result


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


def authorize(root: Path, *, live: bool = False) -> tuple[dict[str, Any], dict[str, Any]]:
    """Require the separately frozen Mistral approval before either inference or intake."""
    from . import mistral_standby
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
    standby = mistral_standby.OWNER in references or mistral_standby.CUTOVER in references
    if not standby and (
        preflight.get("evidence_type") != "compute_preflight"
        or preflight.get("launch_authorized") is not True
        or preflight.get("task") != "T098"
        or preflight.get("owner_approval_sha256") != OWNER_SHA256
        or preflight.get("manifest") != manifest_ref
        or preflight.get("scope_complete_by") != INCLUSION
        or type(preflight.get("approved_go_at")) is not int
        or not 0 < preflight["approved_go_at"] <= GO_NO_GO
        or preflight.get("readiness_verified") is not True
    ):
        raise ValueError("Mistral production readiness and timing approval required")
    if not standby and live and preflight["approved_go_at"] > time.time():
        raise ValueError("Mistral production approval is not yet effective")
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
    if standby:
        authority["mistral_standby"] = mistral_standby.admit(
            root, manifest, manifest_ref, references, runtime, preflight
        )
        if live and preflight["approved_go_at"] > time.time():
            raise ValueError("Mistral standby approval is not yet effective")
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
    if not standby and (runtime.get("route") != ROUTE or shards not in ALLOCATIONS):
        raise ValueError("Mistral replication requires one of the 17 exact serial allocations")
    job_id = runtime["job"]["id"] if standby else str(7446355 + ALLOCATIONS.index(shards))
    amendment = deadline_amendment(root, job_id, manifest_ref["sha256"])
    if amendment is not None:
        if live and (os.environ.get("SLURM_JOB_ID") != job_id or time.time() >= amendment["expires_at"]):
            raise ValueError("Mistral deadline amendment is expired or differs from the running allocation")
        authority["mistral_deadline_amendment"] = amendment
    authority["review_timing"] = {"shards": shards}
    authority["mistral_release"] = references[RELEASE]
    authority["mistral_owner"] = owner_ref
    return manifest, authority


def verify_launch_budget(
    root: Path,
    authority: dict[str, Any],
    runtime: dict[str, Any],
    budget: dict[str, Any],
    reservations: dict[str, dict[str, Any]],
) -> None:
    """Charge the exact predecessor roster, the timeout, and the A100 smoke once."""
    from .response_envelope import pinned

    refs = {row["path"]: row for row in authority["evidence"]}
    predecessor_ref = {"path": PREDECESSORS, "sha256": PREDECESSORS_SHA256}
    if (
        refs.get(PREDECESSORS) != predecessor_ref
        or not {PREFLIGHT, PACE_ACCOUNTING} <= refs.keys()
        or budget["version"] != 2
        or budget["total_gpu_seconds"] != 135015
        or budget["prior_gpu_seconds"] != 5415
    ):
        raise ValueError(
            "Mistral budget requires the approved timeout, smoke and exact predecessor inventory"
        )
    prior = pinned(root, predecessor_ref)
    expected = prior["reservations"] | {"7421713": PILOT_RESERVATION_SHA256}
    if set(reservations) != set(expected) or any(
        entry["reservation_sha256"] != expected[job] or entry["reserved_gpu_seconds"] != 3600
        for job, entry in reservations.items()
    ):
        raise ValueError("Mistral predecessor reservation identities or charges changed")
    preflight = pinned(root, refs[PREFLIGHT])
    if (
        preflight.get("pace_accounting") != refs[PACE_ACCOUNTING]
        or preflight.get("budget") != runtime["budget"]
        or preflight.get("shards") != runtime["shards"]
        or preflight.get("attempts_per_allocation") != 1
    ):
        raise ValueError(
            "Mistral affirmative preflight must bind the exact reviewed budget, schedule and allocation"
        )

    captured = pinned(root, refs[PACE_ACCOUNTING])
    snapshot = captured["snapshot"]
    observed = datetime.fromisoformat(snapshot["observed_utc"])
    go = preflight["approved_go_at"]
    if (
        captured.get("accounting_program_sha256") != ACCOUNTING_PROGRAM_SHA256
        or captured.get("predecessors_sha256") != PREDECESSORS_SHA256
        or captured.get("remote_snapshot_sha256") != digest(snapshot)
        or observed.tzinfo is None
        or not 0 <= go - observed.timestamp() <= 300
        or snapshot["status"] != "ACCOUNTING_VERIFIED_QUEUE_CLEAR"
        or snapshot["active_course_gpu_jobs"] != []
        or snapshot["inclusive_prior_gpu_seconds"] != 73815
        or snapshot["additional_approved_gpu_seconds"] != 61200
        or snapshot["inclusive_gpu_limit"] != 135015
    ):
        raise ValueError(
            "Mistral requires fresh authenticated queue and baseline evidence at the go decision"
        )
    jobs = snapshot["course_jobs"]
    known = prior["jobs"] | {"7421713": ["COMPLETED", "0:0", 120, "2026-11-30T06:40:24"]}
    if set(jobs) != set(known) | {"7422344"}:
        raise ValueError("Mistral accounting includes an unknown job or lacks an approved predecessor")
    for job, (state, error, seconds, submitted) in known.items():
        if jobs[job] != {
            "name": "team18-evaluation",
            "state": state,
            "elapsed_seconds": seconds,
            "submit_utc": submitted,
            "wall_limit_seconds": 3600,
        }:
            raise ValueError("Mistral historical scheduler row changed")
        if job in reservations and (
            reservations[job]["terminal_state"],
            reservations[job]["exit_code"],
            reservations[job]["elapsed_seconds"],
        ) != (state, error, seconds):
            raise ValueError("Mistral predecessor charge does not match terminal accounting")
    smoke = jobs["7422344"]
    if (
        smoke["name"] != "team18-mistral-gpu-preflight"
        or smoke["state"] != "COMPLETED"
        or smoke["wall_limit_seconds"] != 1800
        or not 0 < smoke["elapsed_seconds"] <= 1800
    ):
        raise ValueError("Mistral account must include the exact completed A100 smoke within its limit")
    verify_launch_timing(root, refs, preflight, go)


def verify_launch_timing(root: Path, refs: dict[str, Any], preflight: dict[str, Any], go: int) -> None:
    """Accept a reviewed forecast or the exact owner amendment for this run."""
    from .response_envelope import pinned

    if OWNER_TIMING in refs or "owner_launch_timing" in preflight:
        expected = {"path": OWNER_TIMING, "sha256": OWNER_TIMING_SHA256}
        if (
            refs.get(OWNER_TIMING) != expected
            or preflight.get("owner_launch_timing") != expected
            or FORECAST in refs
            or "forecast" in preflight
            or "verified_complete_by" in preflight
        ):
            raise ValueError("Mistral revised launch timing requires the exact owner amendment alone")
        decision = pinned(root, expected)
        if (
            decision["run_id"] != RUN_ID
            or decision["decision"] != "launch_without_verified_completion_forecast"
            or decision["manifest_sha256"] != preflight["manifest"]["sha256"]
            or decision["prior_owner_approval_sha256"] != preflight["owner_approval_sha256"]
            or decision["inclusion_cutoff"] != preflight["scope_complete_by"]
            or decision["inclusion_cutoff"] != INCLUSION
        ):
            raise ValueError("Mistral owner timing amendment does not bind this launch")
        return
    if FORECAST not in refs or preflight.get("forecast") != refs[FORECAST]:
        raise ValueError("Mistral launch requires exact timing evidence")
    forecast = pinned(root, refs[FORECAST])
    finish = forecast.get("verified_complete_by")
    if (
        forecast.get("status") != "independently_verified_ready"
        or forecast.get("manifest") != preflight["manifest"]
        or forecast.get("pace_accounting") != refs[PACE_ACCOUNTING]
        or forecast.get("serial_shards") != ALLOCATIONS
        or forecast.get("includes") != ["generation", "release", "scoring", "independent replay"]
        or type(finish) is not int
        or not go < finish <= INCLUSION
    ):
        raise ValueError("Mistral launch requires the bound end-to-end forecast through verified replay")


def run_shard(
    root: Path, *, shard: int, backend_factory: Callable[[dict[str, Any]], Backend]
) -> list[dict[str, Any]]:
    from . import mistral_standby
    from .adapter import _run_shard, read_record
    from .evaluation_runtime import BINDING, COURSE, validate_job

    def admit() -> tuple[dict[str, Any], dict[str, Any], dict[int, dict[str, Any]]]:
        manifest, authority = authorize(root, live=True)
        runtime, runtime_sha = read_record(root, RUNTIME)
        job = runtime["job"] | {"id": os.environ.get("SLURM_JOB_ID")}
        if runtime["route"] == mistral_standby.ROUTE:
            mistral_standby.validate_job(job)
            if runtime["job"] != job:
                raise ValueError("standby allocation differs from the one-shot activation")
            reservation_name = mistral_standby.reservation_name(job["id"])
        else:
            validate_job(job)
            reservation_name = f"evaluation-job-{job['id']}.json"
        binding, _ = read_record(root, BINDING)
        reservation, _ = read_record(COURSE / "state", reservation_name)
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
