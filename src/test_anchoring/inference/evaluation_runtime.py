"""Offline evaluation admission around the existing immutable generation adapters."""

from __future__ import annotations

import fcntl
import hashlib
import importlib
import json
import os
import re
import stat
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from scripts.slurm.pilot import (
    COURSE,
    FILES,
    SHARED_REVISION,
    SHARED_SHARDS,
    check_job,
    observe_job,
    ordinary,
    verify_environment,
)
from scripts.slurm.pilot import (
    verify_checkpoint as verify_native_checkpoint,
)

from . import mistral_replication, mistral_standby, native_mistral_checkpoint, one_block_pilot
from .adapter import Backend, BackendOutput, GenerationInput, authorize, read_record, run_shard, write_once
from .manifest import CONDITIONS, canonical, keys, sha
from .native_mistral_backend import construct_native_mistral
from .primary_successor import CD_EXPIRY, CD_PREDECESSORS, CD_RUN_ID
from .primary_successor import RUN_ID as SUCCESSOR_RUN_ID
from .secondary import authorize_secondary, run_secondary_shard
from .vllm_backend import ChatTokenizer, VllmBackend

RUNTIME = "config/freeze/evaluation-runtime.json"
LLAMA = "meta-llama/Llama-3.1-8B-Instruct"
MISTRAL = "mistralai/Mistral-7B-Instruct-v0.3"
BINDING = "config/freeze/evaluation-job-binding.json"
NATIVE = "llama-pinned-huggingface-cache-v1"
LLAMA_CACHE = Path(
    "/storage/ice1/6/2/fbrunner3/tid-lab/cache/huggingface/hub/models--meta-llama--Llama-3.1-8B-Instruct"
)
STARTUP = "bind-at-startup"
HARDWARE = {"gpu_type": "a100", "gpus": 1, "cpus": 8, "memory_mb": 32768}
TERMINAL_STATES = {
    "BOOT_FAIL",
    "CANCELLED",
    "COMPLETED",
    "DEADLINE",
    "FAILED",
    "NODE_FAIL",
    "OUT_OF_MEMORY",
    "PREEMPTED",
    "REVOKED",
    "TIMEOUT",
}


def validate_job(job: Any) -> None:
    keys(
        job,
        {"id", "cluster", "principal", "name", "seconds", "partition", "account", "qos", *HARDWARE},
        "job",
    )
    if (
        type(job["id"]) is not str
        or not re.fullmatch(r"[1-9][0-9]*", job["id"])
        or job["cluster"] != "ice-slurm"
        or job["principal"] != "fbrunner3"
        or job["name"] != "team18-evaluation"
        or job["partition"] != "coc-gpu"
        or job["account"] != "coc"
        or job["qos"] != "coc-ice"
        or type(job["seconds"]) is not int
        or not 60 <= job["seconds"] <= 3600
        or any(type(job[k]) is not type(v) or job[k] != v for k, v in HARDWARE.items())
    ):
        raise ValueError("job differs from the bounded one-GPU evaluation profile")


def predecessor_accounting(
    root: Path, references: Any, *, authority: list[dict[str, Any]] | None = None
) -> dict[str, dict[str, Any]]:
    """Read exact, separately reviewed terminal accounting for prior reservations."""
    if type(references) is not list:
        raise ValueError("predecessor accounting must be a list of evidence references")
    receipts = {}
    for ref in references:
        keys(ref, {"path", "sha256"}, "predecessor accounting reference")
        if authority is not None and ref not in authority:
            raise ValueError("T013 must separately bind predecessor accounting evidence")
        receipt, identity = read_record(root, ref["path"])
        if identity != ref["sha256"]:
            raise ValueError("reviewed predecessor accounting changed")
        keys(
            receipt,
            {
                "version",
                "evidence_type",
                "approved",
                "job_id",
                "reservation_sha256",
                "scheduler_accounting_sha256",
                "terminal_state",
                "exit_code",
                "elapsed_seconds",
                "reserved_gpu_seconds",
            },
            "predecessor accounting",
        )
        job_id = receipt["job_id"]
        if (
            type(receipt["version"]) is not int
            or receipt["version"] != 1
            or receipt["evidence_type"] != "evaluation_reservation_accounting"
            or receipt["approved"] is not True
            or type(job_id) is not str
            or not re.fullmatch(r"[1-9][0-9]*", job_id)
            or type(receipt["terminal_state"]) is not str
            or receipt["terminal_state"] not in TERMINAL_STATES
            or type(receipt["exit_code"]) is not str
            or not re.fullmatch(r"[0-9]+:[0-9]+", receipt["exit_code"])
            or type(receipt["reserved_gpu_seconds"]) is not int
            or not 60 <= receipt["reserved_gpu_seconds"] <= 3600
            or type(receipt["elapsed_seconds"]) is not int
            or not 0 <= receipt["elapsed_seconds"] <= receipt["reserved_gpu_seconds"]
            or (receipt["terminal_state"] == "COMPLETED" and receipt["exit_code"] != "0:0")
        ):
            raise ValueError("approved terminal predecessor accounting required")
        sha(receipt["reservation_sha256"])
        sha(receipt["scheduler_accounting_sha256"])
        if job_id in receipts:
            raise ValueError("duplicate predecessor job accounting")
        receipts[job_id] = receipt
    return receipts


def _verify_cd_budget(
    root: Path, authority: dict[str, Any], budget: dict[str, Any], receipts: dict[str, dict[str, Any]]
) -> None:
    from .review_timing import bound

    preflight = bound(root, authority["cd_pace_preflight"])
    accounting = preflight["remote_receipt"]["accounting"]
    rows = {row[0]: row for row in accounting["scheduler_rows"]}
    if (
        budget["version"] != 2
        or budget["prior_gpu_seconds"] != 0
        or budget["total_gpu_seconds"] != 64800
        or set(receipts) != set(CD_PREDECESSORS)
        or any(
            receipt["reserved_gpu_seconds"] != 3600
            or receipt["reservation_sha256"] != CD_PREDECESSORS[job]
            or receipt["elapsed_seconds"] != int(rows[job][7])
            or receipt["scheduler_accounting_sha256"] != hashlib.sha256(canonical(rows[job])).hexdigest()
            or receipt["terminal_state"] != rows[job][5]
            or receipt["exit_code"] != rows[job][6]
            for job, receipt in receipts.items()
        )
    ):
        raise ValueError("C/D budget must charge the ten verified reservations once within 64,800 seconds")


def admitted_runtime(
    root: Path,
    *,
    metadata_only: bool = False,
    verify_pilot_staging: bool = True,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    """All records are lead-published evidence, never approval inferred from hashes."""
    runtime, runtime_sha = read_record(root, RUNTIME)
    keys(
        runtime,
        {
            "version",
            "approved",
            "route",
            "course_root",
            "checkout",
            "environment",
            "checkpoint",
            "compatibility",
            "budget",
            "job",
            "shards",
            "expires_at",
        },
        "evaluation runtime",
    )
    route = runtime["route"]
    if route not in {
        "primary",
        "secondary",
        "second-model",
        one_block_pilot.ROUTE,
        mistral_replication.ROUTE,
        mistral_standby.ROUTE,
    }:
        raise ValueError("unsupported evaluation route")
    if metadata_only and route == "secondary":
        raise ValueError(
            "reservation metadata check is limited to primary and second-model routes and the standalone one-block pilot"
        )
    if route == one_block_pilot.ROUTE:
        manifest, authority = one_block_pilot.authorize_once(root, verify_staging=verify_pilot_staging)
    elif route == "secondary":
        manifest, authority = authorize_secondary(root)
    elif route in {mistral_replication.ROUTE, mistral_standby.ROUTE}:
        manifest, authority = mistral_replication.authorize(root, live=True)
    else:
        manifest, authority = authorize(root, "evaluation")
    if {"path": RUNTIME, "sha256": runtime_sha} not in authority["evidence"]:
        raise ValueError("T013 generation authorization must bind this runtime")
    if (
        type(runtime["version"]) is not int
        or runtime["version"] not in {1, 2}
        or runtime["approved"] is not True
        or runtime["course_root"] != str(COURSE)
        or runtime["checkout"] != str(root)
        or type(runtime["expires_at"]) is not int
    ):
        raise ValueError("unapproved, expired or mismatched evaluation runtime")
    amendment = (
        authority.get("mistral_deadline_amendment")
        if route
        in {
            mistral_replication.ROUTE,
            mistral_standby.ROUTE,
        }
        else None
    )
    expires_at = runtime["expires_at"] if amendment is None else amendment["expires_at"]
    if time.time() >= expires_at:
        raise ValueError("unapproved, expired or mismatched evaluation runtime")
    ordinary(root, COURSE)
    shards = runtime["shards"]
    available = {row["shard"] for row in manifest["requests"]}
    if (
        type(shards) is not list
        or not shards
        or any(type(shard) is not int or shard not in available for shard in shards)
        or shards != sorted(set(shards))
    ):
        raise ValueError("reviewed shard subset must be nonempty, unique and in the frozen schedule")
    research, _ = read_record(root, "config/research.json")
    model = manifest["model"]
    mistral = route in {"second-model", mistral_replication.ROUTE, mistral_standby.ROUTE}
    expected = research["secondary_model"] if mistral else research["primary"]["model"]
    if model["id"] != expected or model["id"] != (MISTRAL if mistral else LLAMA):
        raise ValueError("model family differs from the explicit evaluation route")
    cd_budget = authority.get("cd_budget")
    if cd_budget is not None:
        batch = authority["cd_allocation"]
        checkout = COURSE / "checkouts" / f"evaluation-{manifest['run_id']}-cd-allocation-{batch:02d}"
        if (
            route != "primary"
            or runtime["version"] != 2
            or runtime["budget"] != cd_budget
            or runtime["expires_at"] != CD_EXPIRY
            or runtime["job"].get("seconds") != 3600
            or root != checkout
        ):
            raise ValueError("C/D requires the exact approved version-2 checkout, cap and expiry")
    if route == one_block_pilot.ROUTE:
        checkout = COURSE / "checkouts" / f"evaluation-{one_block_pilot.RUN_ID}"
        if (
            root != checkout
            or runtime["version"] != 2
            or runtime["shards"] != [0]
            or runtime["job"].get("seconds") != 3600
            or runtime["budget"] != authority["pilot_budget"]
            or runtime["expires_at"] != authority["pilot_expiry"]
            or authority["pilot_runtime"] != {"path": RUNTIME, "sha256": runtime_sha}
            or not authority["pilot_checked_at"] <= time.time()
            or (
                metadata_only
                and time.time() - authority["pilot_observed_at"] > one_block_pilot.PREFLIGHT_SECONDS
            )
        ):
            raise ValueError("Mbpp/135 pilot requires its distinct approved one-shot allocation")
    elif manifest["run_id"] in {SUCCESSOR_RUN_ID, CD_RUN_ID}:
        if route != "primary" or shards != [0] or runtime["version"] != 2:
            raise ValueError("Mbpp/56 successor requires its exact version-2 primary allocation")
    elif route == mistral_replication.ROUTE:
        batch = mistral_replication.ALLOCATIONS.index(shards) + 1
        checkout = COURSE / "checkouts" / f"evaluation-{mistral_replication.RUN_ID}-{batch:02d}"
        if (
            runtime["version"] != 2
            or runtime["job"].get("seconds") != 3600
            or runtime["expires_at"] != mistral_replication.INCLUSION
            or runtime["checkpoint"].get("format") != native_mistral_checkpoint.FORMAT
            or root != checkout
        ):
            raise ValueError("Mistral requires its exact native startup allocation and inclusion cutoff")
    elif route == mistral_standby.ROUTE:
        checkout = COURSE / "checkouts" / f"evaluation-{mistral_replication.RUN_ID}-standby"
        if root != checkout or runtime["checkpoint"].get("format") != native_mistral_checkpoint.FORMAT:
            raise ValueError("Mistral standby requires its exact distinct course checkout and checkpoint")
    elif route != "secondary":
        tasks = {r["task_id"] for r in manifest["requests"]}
        # The research conditions name the headline contrast. Generation covers all four conditions.
        cells = {(r["task_id"], r["condition"]) for r in manifest["requests"]}
        if len(tasks) != research["primary"]["evaluation_tasks"] or cells != {
            (task, condition) for task in tasks for condition in CONDITIONS
        }:
            raise ValueError("runtime requires the entire frozen evaluation population")
    checkpoint = runtime["checkpoint"]
    if checkpoint.get("format") == native_mistral_checkpoint.FORMAT and route not in {
        mistral_replication.ROUTE,
        mistral_standby.ROUTE,
    }:
        raise ValueError("native Mistral checkpoint is limited to the distinct replication route")
    checkpoint_layout(checkpoint, model)
    job = runtime["job"]
    if runtime["version"] == 2:
        if job.get("id") != STARTUP:
            raise ValueError("version 2 requires explicit startup job binding")
        validate_job(job | {"id": "1"})
    elif route == mistral_standby.ROUTE:
        mistral_standby.validate_job(job)
    else:
        validate_job(job)
    # Both records must be separate, explicitly reviewed and bound at the T013 gate.
    for name in ("budget", "compatibility"):
        ref = runtime[name]
        keys(ref, {"path", "sha256"}, f"{name} reference")
        if ref not in authority["evidence"]:
            raise ValueError(f"T013 authorization must bind separate {name} evidence")
        value, file_sha = read_record(root, ref["path"])
        if file_sha != ref["sha256"]:
            raise ValueError(f"reviewed {name} changed")
        if name == "budget":
            if (
                type(value) is not dict
                or type(value.get("version")) is not int
                or value["version"] not in {1, 2}
            ):
                raise ValueError("unsupported evaluation budget version")
            successor = value["version"] == 2
            if route == one_block_pilot.ROUTE and not successor:
                raise ValueError("Mbpp/135 pilot requires inclusive predecessor accounting")
            keys(
                value,
                {
                    "version",
                    "evidence_type",
                    "approved",
                    "inclusive",
                    "total_gpu_seconds",
                    "prior_gpu_seconds",
                }
                | ({"predecessor_accounting"} if successor else set()),
                "evaluation budget",
            )
            if (
                value["evidence_type"] != "evaluation_budget"
                or value["approved"] is not True
                or value["inclusive"] is not True
                or type(value["total_gpu_seconds"]) is not int
                or value["total_gpu_seconds"] <= 0
                or type(value["prior_gpu_seconds"]) is not int
                or value["prior_gpu_seconds"] < 0
                or value["prior_gpu_seconds"] + job["seconds"] > value["total_gpu_seconds"]
            ):
                raise ValueError("separately approved inclusive evaluation budget required")
            receipts = (
                predecessor_accounting(root, value["predecessor_accounting"], authority=authority["evidence"])
                if successor
                else {}
            )
            if successor and not receipts:
                raise ValueError("successor budget requires predecessor accounting")
            if route == one_block_pilot.ROUTE:
                one_block_pilot.verify_budget(root, authority, value, receipts)
            if cd_budget is not None:
                _verify_cd_budget(root, authority, value, receipts)
            if route == mistral_replication.ROUTE:
                mistral_replication.verify_launch_budget(root, authority, runtime, value, receipts)
            if route == mistral_standby.ROUTE:
                mistral_standby.verify_budget(root, authority, value, receipts)
        elif (
            type(value) is not dict
            or type(value.get("version")) is not int
            or value.get("verified") is not True
            or value
            != {
                "version": 1,
                "evidence_type": "evaluation_runtime_compatibility",
                "verified": True,
                "model": model,
                "checkpoint": checkpoint,
                "environment": runtime["environment"],
                "hardware": HARDWARE,
            }
        ):
            raise ValueError("exact model/layout/environment/hardware compatibility evidence required")
    if runtime["budget"]["path"] == runtime["compatibility"]["path"]:
        raise ValueError("budget and compatibility evidence must be separate")
    return runtime, manifest, runtime_sha


def file_identity(value: os.stat_result) -> tuple[int, ...]:
    """Reads may update atime; only stable content/path identity participates."""
    return (value.st_dev, value.st_ino, value.st_mode, value.st_size, value.st_mtime_ns, value.st_ctime_ns)


def checkpoint_layout(checkpoint: dict[str, Any], model: dict[str, Any]) -> None:
    """Only the pinned native layouts or the retained flat export."""
    if checkpoint.get("format") == native_mistral_checkpoint.FORMAT:
        native_mistral_checkpoint.checkpoint_layout(checkpoint, model)
        return
    native = checkpoint.get("format") == NATIVE
    keys(
        checkpoint,
        {"format", "snapshot", "upstream_revision_url", "files"} | ({"blob_root"} if native else set()),
        "checkpoint",
    )
    if native:
        snapshot = Path(checkpoint["snapshot"])
        if (
            model["id"] != LLAMA
            or model["revision"] != SHARED_REVISION
            or model["tokenizer_revision"] != SHARED_REVISION
            or snapshot != LLAMA_CACHE / "snapshots" / SHARED_REVISION
            or Path(checkpoint["blob_root"]) != LLAMA_CACHE / "blobs"
            or set(checkpoint["files"]) != FILES | SHARED_SHARDS.keys()
        ):
            raise ValueError("native cache requires the exact observed pinned Llama layout")
    elif checkpoint["format"] == "huggingface-safetensors-export-v1":
        ordinary(Path(checkpoint["snapshot"]), COURSE)
    else:
        raise ValueError("unsupported or unverified checkpoint format")


def verify_checkpoint(checkpoint: dict[str, Any], model: dict[str, Any]) -> Path:
    """Reuse the proven read-only native verifier; retain full flat export checks."""
    checkpoint_layout(checkpoint, model)
    if checkpoint["format"] == native_mistral_checkpoint.FORMAT:
        return native_mistral_checkpoint.verify_checkpoint(checkpoint, model)
    if checkpoint["format"] == NATIVE:
        return verify_native_checkpoint({k: v for k, v in checkpoint.items() if k != "format"}, model)
    snapshot = ordinary(Path(checkpoint["snapshot"]), COURSE)
    if (
        checkpoint["format"] != "huggingface-safetensors-export-v1"
        or model["id"] not in {LLAMA, MISTRAL}
        or model["revision"] != model["tokenizer_revision"]
        or snapshot.name != model["revision"]
        or checkpoint["upstream_revision_url"]
        != f"https://huggingface.co/{model['id']}/tree/{model['revision']}"
    ):
        raise ValueError("checkpoint format/revision provenance differs")
    files = checkpoint["files"]
    required = {"config.json", "tokenizer.json", "tokenizer_config.json", "model.safetensors.index.json"}
    if (
        type(files) is not dict
        or not required <= files.keys()
        or set(files) != {p.name for p in snapshot.iterdir()}
    ):
        raise ValueError("incomplete or unexpected checkpoint membership")
    identities = {}
    index = {}
    for name, entry in files.items():
        if (
            Path(name).name != name
            or name in {".", ".."}
            or not (name.endswith((".json", ".safetensors")) or name == "tokenizer.model")
        ):
            raise ValueError("unsupported checkpoint file")
        keys(entry, {"sha256", "bytes", "upstream_oid", "kind"}, f"checkpoint {name}")
        sha(entry["sha256"])
        if type(entry["bytes"]) is not int or entry["bytes"] <= 0 or entry["kind"] not in {"git", "lfs"}:
            raise ValueError("invalid checkpoint file provenance")
        path = ordinary(snapshot / name, COURSE)
        before = file_identity(path.stat())
        if not stat.S_ISREG(before[2]) or before[3] != entry["bytes"]:
            raise ValueError(f"{name}: checkpoint size/type differs")
        content = hashlib.sha256()
        upstream = hashlib.sha1(f"blob {entry['bytes']}\0".encode())
        metadata = bytearray()
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
            if file_identity(os.fstat(stream.fileno())) != before:
                raise ValueError(f"{name}: checkpoint changed before hashing")
            count = 0
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                count += len(chunk)
                if count > entry["bytes"]:
                    raise ValueError(f"{name}: checkpoint grew while hashing")
                content.update(chunk)
                upstream.update(chunk)
                if name in {"model.safetensors.index.json", "config.json"}:
                    if count > 4 * 1024 * 1024:
                        raise ValueError("checkpoint metadata size bound")
                    metadata.extend(chunk)
            if (
                count != entry["bytes"]
                or file_identity(os.fstat(stream.fileno())) != before
                or file_identity(path.stat()) != before
            ):
                raise ValueError(f"{name}: checkpoint changed while hashing")
        oid = content.hexdigest() if entry["kind"] == "lfs" else upstream.hexdigest()
        if content.hexdigest() != entry["sha256"] or oid != entry["upstream_oid"]:
            raise ValueError(f"{name}: checkpoint content/upstream identity differs")
        identities[path] = before
        if name == "model.safetensors.index.json":
            index = json.loads(metadata)
        if name == "config.json" and json.loads(metadata).get("model_type") != (
            "mistral" if model["id"] == MISTRAL else "llama"
        ):
            raise ValueError("checkpoint architecture differs from model family")
    shards = {name for name in files if name.endswith(".safetensors")}
    if not shards or set(index.get("weight_map", {}).values()) != shards:
        raise ValueError("checkpoint index differs from exact shard membership")
    if set(files) != {p.name for p in snapshot.iterdir()} or any(
        path.is_symlink() or file_identity(path.stat()) != before for path, before in identities.items()
    ):
        raise ValueError("checkpoint changed before completion")
    return snapshot


def construct_backend(snapshot: Path, model: dict[str, Any]) -> Backend:
    """Heavy imports happen only after admission, reservation and byte verification."""
    torch = importlib.import_module("torch")
    if (
        not torch.cuda.is_available()
        or torch.cuda.device_count() != 1
        or "A100" not in torch.cuda.get_device_name(0)
        or torch.cuda.get_device_properties(0).total_memory < 40_000_000_000
        or not torch.cuda.is_bf16_supported()
    ):
        raise ValueError("actual hardware differs from the reviewed A100/BF16 profile")
    vllm = importlib.import_module("vllm")
    if snapshot == native_mistral_checkpoint.SNAPSHOT:
        return construct_native_mistral(snapshot, model, vllm)
    transformers = importlib.import_module("transformers")
    tokenizer = transformers.AutoTokenizer.from_pretrained(
        str(snapshot), local_files_only=True, trust_remote_code=False
    )
    chat = ChatTokenizer(tokenizer, model["chat_template_sha256"])
    engine = vllm.LLM(
        model=str(snapshot),
        tokenizer=str(snapshot),
        trust_remote_code=False,
        dtype="bfloat16",
        quantization=None,
        max_model_len=8192,
        generation_config="vllm",
        tensor_parallel_size=1,
        download_dir=str(COURSE / "cache/hf"),
    )
    return VllmBackend(engine, chat, vllm.SamplingParams)


class GuardedBackend:
    def __init__(self, backend: Backend, check: Callable[[], None]) -> None:
        self.backend, self.check = backend, check

    def generate(self, request: GenerationInput) -> BackendOutput:
        self.check()
        return self.backend.generate(request)


def reservation_lock() -> tuple[Path, Path]:
    state = ordinary(COURSE / "state", COURSE)
    if not state.is_dir():
        raise ValueError("course state directory must already exist")
    return state, ordinary(state / "evaluation.lock", COURSE)


def reservation_usage(root: Path, runtime: dict[str, Any], runtime_sha: str, state: Path) -> dict[str, int]:
    """Apply the same inclusive accounting under the shared course lock."""
    budget_ref = runtime["budget"]
    budget, budget_sha = read_record(root, budget_ref["path"])
    if budget_sha != budget_ref["sha256"]:
        raise ValueError("reviewed budget changed before checking reservations")
    predecessors = predecessor_accounting(root, budget.get("predecessor_accounting", []))
    retained = 0
    for path in state.glob("evaluation-job-*.json"):
        ordinary(path, COURSE)
        saved, saved_sha = read_record(state, path.name)
        keys(saved, {"version", "runtime_sha256", "budget_sha256", "job"}, "reservation")
        validate_job(saved["job"])
        sha(saved["runtime_sha256"])
        sha(saved["budget_sha256"])
        job_id, seconds = saved["job"]["id"], saved["job"]["seconds"]
        if (
            type(saved["version"]) is not int
            or saved["version"] != 1
            or path.name != f"evaluation-job-{job_id}.json"
        ):
            raise ValueError("invalid retained allocation identity")
        if saved["budget_sha256"] != budget_sha:
            receipt = predecessors.pop(job_id, None)
            if receipt is None:
                raise ValueError("previous evaluation budget requires lead reconciliation")
            if receipt["reservation_sha256"] != saved_sha or receipt["reserved_gpu_seconds"] != seconds:
                raise ValueError("predecessor accounting differs from the retained reservation")
        if runtime["version"] == 2 and saved["runtime_sha256"] == runtime_sha:
            raise ValueError("startup allocation already reserved; retain uncertain binding without retry")
        retained += seconds
    if predecessors:
        raise ValueError("approved predecessor is missing its earlier-budget reservation")
    prior, proposed, limit = (
        budget["prior_gpu_seconds"],
        runtime["job"]["seconds"],
        budget["total_gpu_seconds"],
    )
    if prior + retained + proposed > limit:
        raise ValueError("inclusive evaluation budget exhausted")
    return {
        "prior_gpu_seconds": prior,
        "retained_gpu_seconds": retained,
        "proposed_gpu_seconds": proposed,
        "total_gpu_seconds": limit,
    }


def check_reservations(root: Path) -> dict[str, Any]:
    """Check an admitted successor under a read-only lock without consulting Slurm."""
    runtime, _, runtime_sha = admitted_runtime(root, metadata_only=True)
    state, lock_path = reservation_lock()
    if not lock_path.is_file():
        raise ValueError("read-only reservation check requires an existing course lock")
    with lock_path.open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        if runtime["version"] == 2 and ordinary(root / BINDING, COURSE).exists():
            raise ValueError("startup job already bound; never restart or rebind this checkout")
        job_id = runtime["job"]["id"]
        if runtime["version"] == 1 and ordinary(state / f"evaluation-job-{job_id}.json", COURSE).exists():
            raise ValueError("evaluation job already reserved")
        return {"runtime_sha256": runtime_sha, **reservation_usage(root, runtime, runtime_sha, state)}


def execute(
    root: Path,
    *,
    builder: Callable[[Path, dict[str, Any]], Backend] = construct_backend,
) -> dict[str, Any]:
    """One bounded allocation; a failed job is charged and never silently relaunched."""
    runtime, manifest, runtime_sha = admitted_runtime(root)
    job = runtime["job"]
    standby = runtime["route"] == mistral_standby.ROUTE
    startup = runtime["version"] == 2 or standby
    if startup and not standby:
        job = job | {"id": os.environ.get("SLURM_JOB_ID")}
        validate_job(job)
    if (
        os.environ.get("SLURM_JOB_ID") != job["id"]
        or os.environ.get("SLURM_CLUSTER_NAME") != job["cluster"]
        or os.environ.get("SLURM_JOB_USER") != job["principal"]
        or os.environ.get("SLURM_JOB_NAME") != job["name"]
    ):
        raise ValueError("not in the bound one-GPU course batch job")
    expires_at = runtime["expires_at"]
    if runtime["route"] in {mistral_replication.ROUTE, mistral_standby.ROUTE}:
        _, manifest_file_sha = read_record(root, mistral_replication.MANIFEST)
        amendment = mistral_replication.deadline_amendment(root, job["id"], manifest_file_sha)
        if amendment is not None:
            expires_at = amendment["expires_at"]
    state, lock_path = reservation_lock()
    with lock_path.open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        binding = None
        binding_sha = None
        if startup:
            ordinary(root / BINDING, COURSE)
            if (root / BINDING).exists():
                raise ValueError("startup job already bound; never restart or rebind this checkout")
            gate = {
                "secondary": "config/freeze/secondary",
                one_block_pilot.ROUTE: one_block_pilot.GATE,
                mistral_replication.ROUTE: mistral_replication.GATE,
                mistral_standby.ROUTE: mistral_replication.GATE,
            }.get(runtime["route"], "config/freeze")
            _, authority_sha = read_record(root, f"{gate}/generation-authorization.json")
            binding = {
                "version": 1,
                "runtime_sha256": runtime_sha,
                "generation_authorization_sha256": authority_sha,
                "manifest_sha256": hashlib.sha256(canonical(manifest)).hexdigest(),
                "job": job,
            }
        if standby:
            mistral_standby.verify_originals(root, state, manifest, runtime)
            reservation_name = mistral_standby.reservation_name(job["id"])
        else:
            reservation_usage(root, runtime, runtime_sha, state)
            reservation_name = f"evaluation-job-{job['id']}.json"
        # Exclusive publication forbids a second invocation of this allocation,
        # including startup failure. Full reserved time includes every failure.
        reservation = ordinary(state / reservation_name, COURSE)
        write_once(
            reservation,
            canonical(
                {
                    "version": 1,
                    "runtime_sha256": runtime_sha,
                    "budget_sha256": runtime["budget"]["sha256"],
                    "job": job,
                }
            ),
        )
        if binding is not None:
            write_once(root / BINDING, canonical(binding))
            _, binding_sha = read_record(root, BINDING)
        # Use the existing ordinary read-only Slurm identity/resource check. Any
        # observation or startup failure leaves the full allocation charge intact.
        observed_at = time.monotonic()
        remaining = check_job(job, observe_job(job))
        deadline = min(observed_at + remaining, time.monotonic() + expires_at - time.time())
        backend: Backend | None = None

        def check() -> None:
            current, current_manifest, current_sha = admitted_runtime(root, verify_pilot_staging=False)
            if startup:
                saved_binding, saved_sha = read_record(root, BINDING)
                _, current_authority_sha = read_record(root, f"{gate}/generation-authorization.json")
                if (
                    saved_binding != binding
                    or saved_sha != binding_sha
                    or current_authority_sha != authority_sha
                    or os.environ.get("SLURM_JOB_ID") != job["id"]
                ):
                    raise ValueError("immutable startup job/authority binding changed")
            if (current, current_manifest, current_sha) != (runtime, manifest, runtime_sha):
                raise ValueError("evaluation authority changed during execution")

        def before_call() -> None:
            check()
            if time.monotonic() >= deadline:
                raise TimeoutError("allocation deadline reached; retain partial output without retry")

        def factory(model: dict[str, Any]) -> Backend:
            nonlocal backend
            before_call()
            if backend is None:
                verify_environment(root, runtime["environment"], model)
                before_call()
                snapshot = verify_checkpoint(runtime["checkpoint"], model)
                # Keep every library/cache write inside the course namespace.
                from scripts.slurm.pilot import cache_environment

                cache_environment()
                before_call()
                backend = GuardedBackend(builder(snapshot, model), before_call)
            return backend

        receipts = []
        runner = {
            "secondary": run_secondary_shard,
            one_block_pilot.ROUTE: one_block_pilot.run_shard,
            mistral_replication.ROUTE: mistral_replication.run_shard,
            mistral_standby.ROUTE: mistral_replication.run_shard,
        }.get(runtime["route"])
        for shard in runtime["shards"]:
            check()
            result = (
                runner(root, shard=shard, backend_factory=factory)
                if runner is not None
                else run_shard(root, purpose="evaluation", shard=shard, backend_factory=factory)
            )
            receipts.extend(result)
            if any(row["status"] == "infrastructure_error" for row in result):
                break
        report = {
            "version": 1,
            "runtime_sha256": runtime_sha,
            "route": runtime["route"],
            "job": job,
            "charged_gpu_seconds": job["seconds"],
            "expected_cells": len(manifest["requests"]),
            "selected_cells": sum(row["shard"] in runtime["shards"] for row in manifest["requests"]),
            "returned_cells": len(receipts),
            "missing_cells": len(manifest["requests"]) - len(receipts),
            "reused_cells": sum(row["status"] == "reused" for row in receipts),
            "completed_cells": sum(row["status"] == "completed" for row in receipts),
            "infrastructure_errors": sum(row["status"] == "infrastructure_error" for row in receipts),
            "receipts": receipts,
        }
        report["missing_selected_cells"] = report["selected_cells"] - report["returned_cells"]
        prefix = "mistral-standby-result" if standby else "evaluation-result"
        write_once(state / f"{prefix}-{job['id']}.json", canonical(report))
        return report
