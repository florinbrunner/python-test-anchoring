"""Prepare approved public inputs locally; verify and run one six-request GPU pilot."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import importlib
import json
import os
import re
import signal
import sys
import time
import uuid
from pathlib import Path
from typing import Any, BinaryIO

from scripts.slurm import pilot
from src.test_anchoring.inference.adapter import read_record, write_once
from src.test_anchoring.inference.manifest import canonical, make_manifest, sha_text
from src.test_anchoring.inference.vllm_backend import ChatTokenizer

MODEL = "meta-llama/Llama-3.1-8B-Instruct"
CACHE = Path(
    "/storage/ice1/6/2/fbrunner3/tid-lab/cache/huggingface/hub/models--meta-llama--Llama-3.1-8B-Instruct"
)
PRIOR_ATTEMPT = "records/pilot/prior-attempt-6996949.json"


def scope_layout(inputs: dict[str, Any]) -> tuple[list[str], list[tuple[str, str]], int]:
    """Explicit finite opt-in; legacy six-request Mbpp/4 scope remains the default."""
    marker = inputs.get("material_batch")
    if marker is None:
        tasks = ["Mbpp/4"]
    elif marker == "development-small-batch-01" and inputs.get("review_route") == "default_two_humans":
        tasks = ["Mbpp/100", "Mbpp/555", "Mbpp/77"]
    else:
        raise ValueError("Unknown or unapproved fixed development scope")
    return tasks, [(condition, task) for task in tasks for condition in ("A", "B")], 6 * len(tasks)


def require_small_batch_reviews(inputs: dict[str, Any]) -> None:
    """Content-bound attestations still need the lead's authentic human intake check."""
    tasks, pairs, count = scope_layout(inputs)
    if tasks == ["Mbpp/4"]:
        return
    approvals = inputs["data_approval"]["materials"]
    if [row["task_id"] for row in approvals] != tasks:
        raise ValueError("Fixed small batch requires all three material review records")
    for row in approvals:
        reviews = row["reviews"]
        if type(reviews) is not list or len(reviews) < 2:
            raise ValueError("Two authentic human material verdicts required for each of three tasks")
        seen = set()
        for review in reviews:
            if (
                set(review) != {"human", "material_sha256", "specification", "witness", "evidence_url"}
                or review["human"] not in {"AarnavSawant", "clinder2", "florinbrunner"}
                or review["human"] in seen
                or review["material_sha256"] != row["material_sha256"]
                or review["specification"] is not True
                or review["witness"] is not True
                or not isinstance(review["evidence_url"], str)
                or not review["evidence_url"].startswith(
                    "https://github.com/florinbrunner/python-test-anchoring/"
                )
            ):
                raise ValueError("Missing distinct content-bound authentic human material verdicts")
            seen.add(review["human"])
        bundles = [b for b in inputs["bundles"] if b["bundle"]["task_id"] == row["task_id"]]
        if len(bundles) != 2 or any(b["material_sha256"] != row["material_sha256"] for b in bundles):
            raise ValueError("Reviewed material differs from fixed public bundles")
    if (
        inputs["expected_requests"] != count
        or [(b["condition"], b["bundle"]["task_id"]) for b in inputs["bundles"]] != pairs
    ):
        raise ValueError("Fixed review/request schedule differs")


def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def upstream_files(value: dict[str, Any], revision: str) -> dict[str, Any]:
    if value.get("id") != MODEL or value.get("sha") != revision:
        raise ValueError("Upstream model/revision mismatch")
    names = pilot.FILES | {f"model-{i:05d}-of-00004.safetensors" for i in range(1, 5)}
    result = {}
    for row in value["siblings"]:
        name = row["rfilename"]
        if name not in names:
            continue
        if name in result or type(row["size"]) is not int or row["size"] <= 0:
            raise ValueError("Duplicate or invalid upstream file")
        kind = "lfs" if "lfs" in row else "git"
        oid = row["lfs"]["sha256"] if kind == "lfs" else row["blobId"]
        if not re.fullmatch(r"[0-9a-f]{64}" if kind == "lfs" else r"[0-9a-f]{40}", oid):
            raise ValueError("Invalid upstream object identity")
        if kind == "lfs" and row["lfs"]["size"] != row["size"]:
            raise ValueError("Upstream size mismatch")
        result[name] = {"bytes": row["size"], "upstream_oid": oid, "kind": kind}
    if set(result) != names:
        raise ValueError("Incomplete upstream checkpoint metadata")
    return result


def prepare(
    root: Path,
    upstream: Path,
    environment: Path,
    output: Path,
    *,
    response_envelope: bool = False,
    run_id: str | None = None,
    fixed_small_batch: bool = False,
) -> dict[str, Any]:
    """The evaluator is read on the Mac; only allowlisted bundles leave this step."""
    bundles: list[dict[str, Any]]
    data_approval: dict[str, Any]
    if fixed_small_batch:
        if not response_envelope:
            raise ValueError("Fixed small batch requires the frozen prospective response policy")
        from scripts.curation.development_small_batch01 import materials

        _, selected = materials()
        bundles = []
        rows: list[dict[str, Any]] = []
        from src.test_anchoring.data.contracts import digest as material_digest
        from src.test_anchoring.inference.manifest import public_bundle

        for record in sorted(selected, key=lambda item: item["public"]["task_id"]):
            material = material_digest({key: value for key, value in record.items() if key != "reviews"})
            rows.append(
                {
                    "task_id": record["public"]["task_id"],
                    "material_sha256": material,
                    "reviews": record["reviews"],
                }
            )
            for condition in ("A", "B"):
                bundle = dict(record["public"])
                if condition == "B":
                    bundle["implementation"] = record["evaluator"]["designated_bug"]["source"]
                bundles.append(
                    {
                        "condition": condition,
                        "material_sha256": material,
                        "bundle": public_bundle(bundle, condition, "pilot"),
                    }
                )
        data_approval = {"task_ids": [row["task_id"] for row in rows], "materials": rows}
    else:
        from src.test_anchoring.data.contracts import load_task

        task = load_task(root / "records/curation/mbpp-4-development.json")
        bundles = [
            {"condition": c, "material_sha256": task.material_sha256, "bundle": task.generation_bundle(c)}
            for c in ("A", "B")
        ]
        data_approval = {
            "task_id": "Mbpp/4",
            "material_sha256": task.material_sha256,
            "reviews": [
                {"human": r["human"], "evidence_url": r["evidence_url"]}
                for r in task.evaluator_bundle()["reviews"]
            ],
        }
    revision = json.loads((root / "config/models.json").read_text())["approved_models"][MODEL]
    metadata = json.loads(upstream.read_text())
    retained_metadata = fixed_small_batch and metadata.get("evidence_type") == "retained_checkpoint_metadata"
    if retained_metadata:
        if metadata["model"] != MODEL or metadata["revision"] != revision:
            raise ValueError("Retained checkpoint model/revision differs")
        siblings = []
        for filename, item in metadata["upstream_files"].items():
            row: dict[str, Any] = {"rfilename": filename, "size": item["bytes"]}
            oid = item["upstream_oid"].removeprefix("sha256:").removeprefix("git-blob:")
            if item["kind"] == "lfs":
                row["lfs"] = {"sha256": oid, "size": item["bytes"]}
            else:
                row["blobId"] = oid
            siblings.append(row)
        upstream_map = upstream_files({"id": MODEL, "sha": revision, "siblings": siblings}, revision)
        upstream_sha = metadata["upstream_metadata_sha256"].removeprefix("sha256:")
    else:
        upstream_map = upstream_files(metadata, revision)
        upstream_sha = sha_file(upstream)
    env = json.loads(environment.read_text())
    if env["platform"] != "Linux" or env["machine"] != "x86_64" or env["python"] != "3.11.9":
        raise ValueError("Unexpected installed target environment")
    if env["lock_sha256"] != sha_file(root / "requirements/inference.txt"):
        raise ValueError("Installed environment lock differs")
    pins = dict(
        re.findall(r"^([A-Za-z0-9_.-]+)==([^\s]+)", (root / "requirements/inference.txt").read_text(), re.M)
    )
    pins = {re.sub(r"[-_.]+", "-", k).lower(): v for k, v in pins.items()}
    if pins != env["packages"]:
        raise ValueError("Installed package map differs from lock")
    inputs = {
        "version": 1,
        "run_id": run_id if run_id is not None else "team18-pilot-" + uuid.uuid4().hex[:12],
        "model": MODEL,
        "revision": revision,
        "snapshot": str(CACHE / "snapshots" / revision),
        "upstream_revision_url": f"https://huggingface.co/{MODEL}/tree/{revision}",
        "upstream_files": upstream_map,
        "upstream_metadata_sha256": upstream_sha,
        "environment_sha256": sha_file(environment),
        "environment_source": str(Path(env["prefix"]).parent / "environment.json"),
        "bundles": bundles,
        "data_approval": data_approval,
        "instructions": json.loads((root / "prompts/standard-v1.json").read_text()),
        "expected_requests": 6,
        "gpu_budget_seconds": 3600,
        "approval": "Future preparation under the November 14, 2026 shared-prompt amendment after observed development outputs; no new run or evaluation authorization",
    }
    if fixed_small_batch:
        inputs.update(
            material_batch="development-small-batch-01",
            review_route="default_two_humans",
            expected_requests=18,
            approval="Inactive fixed three-task development preparation; six authentic material verdicts and an explicit additional owner run/budget decision remain required. No launch authority.",
        )
    if fixed_small_batch:
        if not retained_metadata or not re.fullmatch(
            r"[a-f0-9]{64}", metadata["chat_template_sha256"].removeprefix("sha256:")
        ):
            raise ValueError("Fixed batch requires retained pinned tokenizer template evidence")
        inputs["chat_template_sha256"] = metadata["chat_template_sha256"].removeprefix("sha256:")
        inputs["upstream_evidence_sha256"] = sha_file(upstream)
        from src.test_anchoring.inference.manifest import SEEDS, request_identity

        inputs["request_schedule"] = [
            {
                "ordinal": index,
                "request_id": request_identity(inputs["run_id"], task_id, condition, seed),
                "task_id": task_id,
                "condition": condition,
                "seed": seed,
            }
            for index, (task_id, condition, seed) in enumerate(
                (task_id, condition, seed)
                for task_id in ("Mbpp/100", "Mbpp/555", "Mbpp/77")
                for condition in ("A", "B")
                for seed in SEEDS
            )
        ]
    if not re.fullmatch(r"team18-pilot-[a-f0-9]{12}", inputs["run_id"]):
        raise ValueError("Invalid fresh run identity")
    if response_envelope:
        from .followup import response_policy

        inputs["response_policy"] = response_policy()
    output.mkdir()
    write_once(output / "inputs.json", canonical(inputs))
    write_once(output / "environment.json", environment.read_bytes())
    return inputs


def checkpoint(inputs: dict[str, Any]) -> dict[str, Any]:
    snapshot = Path(inputs["snapshot"])
    if snapshot != CACHE / "snapshots" / inputs["revision"]:
        raise ValueError("Checkpoint is outside the approved read-only snapshot")
    blobs = snapshot.parent.parent / "blobs"
    files = {}
    model = {"id": MODEL, "revision": inputs["revision"], "tokenizer_revision": inputs["revision"]}
    for name, row in inputs["upstream_files"].items():
        path = snapshot / name
        pilot.checkpoint_target(snapshot, blobs, name, row, model)
        files[name] = dict(row, sha256=row["upstream_oid"] if row["kind"] == "lfs" else sha_file(path))
    value = {
        "snapshot": str(snapshot),
        "blob_root": str(blobs),
        "upstream_revision_url": inputs["upstream_revision_url"],
        "files": files,
    }
    pilot.verify_checkpoint(value, model)
    return value


def device_check() -> dict[str, Any]:
    torch = importlib.import_module("torch")
    if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
        raise ValueError("Exactly one available CUDA GPU is required")
    name = torch.cuda.get_device_name(0)
    memory = torch.cuda.get_device_properties(0).total_memory
    if "A100" not in name or memory < 40_000_000_000 or not torch.cuda.is_bf16_supported():
        raise ValueError("Actual GPU differs from the approved A100/BF16/40GB profile")
    torch.ones(1, device="cuda", dtype=torch.bfloat16).add_(1)
    torch.cuda.synchronize()
    return {
        "torch": torch.__version__,
        "cuda_runtime": torch.version.cuda,
        "gpu_name": name,
        "gpu_memory_bytes": memory,
        "bf16_kernel_completed": True,
    }


def freeze_requests(inputs: dict[str, Any], tokenizer: Any) -> dict[str, Any]:
    task_ids, pairs, expected_requests = scope_layout(inputs)
    if [(row["condition"], row["bundle"]["task_id"]) for row in inputs["bundles"]] != pairs:
        raise ValueError("Only the exact approved fixed task/condition scope is permitted")
    template = tokenizer.chat_template
    if type(template) is not str:
        raise ValueError("Expected the pinned tokenizer's concrete chat template")
    if (
        inputs.get("material_batch") == "development-small-batch-01"
        and sha_text(template) != inputs["chat_template_sha256"]
    ):
        raise ValueError("Pinned small-batch tokenizer template differs")
    model = {
        "id": MODEL,
        "revision": inputs["revision"],
        "tokenizer_revision": inputs["revision"],
        "chat_template_sha256": sha_text(template),
        "environment_sha256": inputs["environment_sha256"],
    }
    value = make_manifest(
        run_id=inputs["run_id"],
        purpose="pilot",
        model=model,
        bundles=inputs["bundles"],
        instructions=inputs["instructions"],
        tokenizer=ChatTokenizer(tokenizer, model["chat_template_sha256"]),
        shard_size=expected_requests,
    )
    if len(value["requests"]) != expected_requests or {r["task_id"] for r in value["requests"]} != set(
        task_ids
    ):
        raise ValueError("Pilot must retain the complete exact fixed request schedule")
    if inputs.get("material_batch") == "development-small-batch-01":
        actual = [
            {key: row[key] for key in ("ordinal", "request_id", "task_id", "condition", "seed")}
            for row in value["requests"]
        ]
        if actual != inputs["request_schedule"]:
            raise ValueError("Rendered manifest differs from the frozen eighteen-request schedule")
    return value


def continuation_evidence(root: Path, input_dir: Path, inputs: dict[str, Any]) -> dict[str, Any]:
    """Admit only this failed pre-generation attempt after actual CPU content proof."""
    prior, prior_sha = read_record(root, PRIOR_ATTEMPT)
    if (
        prior["version"] != 1
        or prior["evidence_type"] != "pilot_prior_attempt"
        or prior["job_id"] != "6996949"
        or prior["cluster"] != "ice-slurm"
        or prior["state"] != "FAILED"
        or prior["exit_code"] != "1:0"
        or type(prior["prior_gpu_seconds"]) is not int
        or prior["prior_gpu_seconds"] != 2
        or prior["expected_requests"] != 6
        or prior["attempted_requests"] != 0
        or type(prior["reserved_gpu_seconds"]) is not int
        or prior["reserved_gpu_seconds"] != 3540
    ):
        raise ValueError("Continuation is not the reconciled zero-request failure")
    old, old_sha = read_record(pilot.COURSE / "state", "pilot-launch-intent.json")
    if (
        "sha256:" + old_sha != prior["original_launch_intent_identity"]
        or prior["original_source"]
        != {
            "checkout": old["checkout"],
            "run_id": old["run_id"],
            "commit_identity": "git:" + old["source_commit"],
            "inputs_identity": "sha256:" + old["inputs_sha256"],
            "environment_identity": "sha256:" + old["environment_sha256"],
        }
        or old["checkout"] == str(root)
        or old["run_id"] != inputs["run_id"]
        or old["inputs_sha256"] != sha_file(input_dir / "inputs.json")
        or old["environment_sha256"] != inputs["environment_sha256"]
        or old["reserved_gpu_seconds"] != 3600
    ):
        raise ValueError("Original launch intent or unchanged public inputs differ")
    old_root = pilot.ordinary(Path(old["checkout"]), pilot.COURSE)
    old_outcome, _ = read_record(old_root, "records/pilot/pilot-outcome.json")
    if old_outcome != prior["outcome"] or any(
        (old_root / "records/pilot" / name).exists()
        for name in ("generation-manifest.json", "runtime-authorization.json", "generations")
    ):
        raise ValueError("Prior attempt has changed or contains generation evidence")
    accounting = prior["accounting"]
    path = pilot.ordinary(pilot.COURSE / accounting["path"], pilot.COURSE)
    if "sha256:" + sha_file(path) != accounting["identity"]:
        raise ValueError("Final prior-job accounting changed")
    report_ref = prior["cpu_checkpoint_report"]
    if type(report_ref) is not dict:
        raise ValueError("Actual successful CPU checkpoint content report is required")
    report, report_sha = read_record(pilot.COURSE, report_ref["path"])
    if (
        "sha256:" + report_sha != report_ref["identity"]
        or report["evidence_type"] != "read_only_cpu_checkpoint_content_verification"
        or report["failed_job"] != "6996949;ice-slurm"
        or report["run_id"] != inputs["run_id"]
        or report["snapshot"] != inputs["snapshot"]
        or report["inputs_sha256"] != old["inputs_sha256"]
        or report["upstream_metadata_sha256"] != inputs["upstream_metadata_sha256"]
        or report["snapshot_entries"] != {"names": sorted(inputs["upstream_files"])}
        or report["prior_gpu_seconds"] != 2
        or report["total_gpu_budget_seconds"] != 3600
        or report["unallocated_gpu_budget_seconds"] != 3598
        or report["pilot_retry_submitted"] is not False
    ):
        raise ValueError("CPU checkpoint proof differs from the unchanged pilot")
    rows = report["files"]
    if type(rows) is not list or len(rows) != len(inputs["upstream_files"]):
        raise ValueError("CPU checkpoint proof has an incomplete file denominator")
    seen = set()
    for row in rows:
        name = row["name"]
        expected = inputs["upstream_files"].get(name)
        if (
            name in seen
            or expected is None
            or row["expected"] != expected
            or row.get("error") is not None
            or row.get("hash_status") != "complete"
            or any(
                row.get(k) is not True
                for k in ("is_symlink", "regular_file", "size_matches", "stable", "content_oid_matches")
            )
            or row.get("bytes_hashed") != expected["bytes"]
            or row.get("sha256" if expected["kind"] == "lfs" else "git_blob_sha1") != expected["upstream_oid"]
        ):
            raise ValueError(f"CPU checkpoint content verification failed: {name}")
        seen.add(name)
    return {"path": PRIOR_ATTEMPT, "sha256": prior_sha}


def launch_intent(
    root: Path,
    input_dir: Path,
    inputs: dict[str, Any],
    *,
    continuation: bool = False,
    development: bool = False,
) -> dict[str, Any]:
    commit = (root / "SOURCE_COMMIT").read_text().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Expected the reviewed source commit identity")
    if continuation and development:
        raise ValueError("Development follow-up is not a historical continuation")
    if "response_policy" in inputs and not development:
        raise ValueError("Prospective envelope requires a separately approved fresh development run")
    if development:
        from .followup import approved_scope

        approved_scope(root, input_dir)
    evidence = continuation_evidence(root, input_dir, inputs) if continuation else None
    seconds = 3540 if continuation else 3600
    value = {
        "version": 1,
        "run_id": inputs["run_id"],
        "checkout": str(root),
        "source_commit": commit,
        "inputs_sha256": sha_file(input_dir / "inputs.json"),
        "environment_sha256": inputs["environment_sha256"],
        "reserved_gpu_seconds": seconds,
        "resources": {
            "cluster": "ice-slurm",
            "account": "coc",
            "qos": "coc-ice",
            "partition": "coc-gpu",
            "gpu_type": "a100",
            "gpus": 1,
            "cpus": 8,
            "memory_mb": 32768,
            "seconds": seconds,
        },
    }
    if evidence is not None:
        value["prior_attempt"] = evidence
        value["prior_gpu_seconds"] = 2
    return value


def reserve_launch(
    root: Path, input_dir: Path, *, continuation: bool = False, development: bool = False
) -> dict[str, Any]:
    """Write once before sbatch; an uncertain/failed submission retains its budget intent."""
    root = pilot.ordinary(root.resolve(), pilot.COURSE)
    inputs, _ = read_record(input_dir, "inputs.json")
    if development:
        from .followup import state_directory

        state = state_directory(root, input_dir)
    else:
        state = pilot.ordinary(pilot.COURSE / "state", pilot.COURSE)
    state.mkdir(exist_ok=True)
    if (state / "pilot-allocation.json").exists():
        raise ValueError("Previous pilot allocation needs accounting reconciliation")
    intent = launch_intent(root, input_dir, inputs, continuation=continuation, development=development)
    name = "pilot-continuation-intent.json" if continuation else "pilot-launch-intent.json"
    write_once(state / name, canonical(intent))
    return intent


def run(
    root: Path, input_dir: Path, *, continuation: bool = False, development: bool = False
) -> dict[str, Any]:
    if not development:
        return _run(root, input_dir, continuation=continuation)
    # Share the existing one-GPU evaluation lock for the entire follow-up runtime.
    state = pilot.ordinary(pilot.COURSE / "state", pilot.COURSE)
    with pilot.ordinary(state / "evaluation.lock", pilot.COURSE).open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _run(root, input_dir, continuation=continuation, development=True, startup_lock=lock)


def _run(
    root: Path,
    input_dir: Path,
    *,
    continuation: bool = False,
    development: bool = False,
    startup_lock: BinaryIO | None = None,
) -> dict[str, Any]:
    root = pilot.ordinary(root.resolve(), pilot.COURSE)
    gate = pilot.ordinary(root / "records/pilot", pilot.COURSE)
    gate.mkdir(parents=True, exist_ok=True)
    outcome: dict[str, Any] = {"status": "incomplete", "expected_requests": 6, "automatic_retry": False}
    previous_alarm = None
    try:
        inputs, _ = read_record(input_dir, "inputs.json")
        _, _, expected_requests = scope_layout(inputs)
        outcome["expected_requests"] = expected_requests
        expected_intent = launch_intent(
            root, input_dir, inputs, continuation=continuation, development=development
        )
        if development:
            from .followup import state_directory

            state = state_directory(root, input_dir)
        else:
            state = pilot.COURSE / "state"
        intent_name = "pilot-continuation-intent.json" if continuation else "pilot-launch-intent.json"
        intent, _ = read_record(state, intent_name)
        if intent != expected_intent:
            raise ValueError("Pre-submission launch/budget intent differs")
        write_once(
            gate / "job-start.json",
            canonical(
                {
                    "job_id": os.environ.get("SLURM_JOB_ID"),
                    "cluster": os.environ.get("SLURM_CLUSTER_NAME"),
                    "started_at_unix": time.time(),
                    "expected_requests": expected_requests,
                    "gpu_budget_seconds": 3600,
                    "prior_gpu_seconds": intent.get("prior_gpu_seconds", 0),
                    "reserved_gpu_seconds": intent["reserved_gpu_seconds"],
                }
            ),
        )
        if inputs["version"] != 1 or inputs["model"] != MODEL or inputs["gpu_budget_seconds"] != 3600:
            raise ValueError("Unexpected approved pilot inputs")
        if (
            inputs["revision"]
            != json.loads((root / "config/models.json").read_text())["approved_models"][MODEL]
        ):
            raise ValueError("Unapproved model revision")
        if os.environ.get("SLURM_CLUSTER_NAME") != "ice-slurm" or not re.fullmatch(
            r"team18-pilot-[a-f0-9]{12}", inputs["run_id"]
        ):
            raise ValueError("Pilot is not in its approved cluster/run identity")
        job = {
            "id": os.environ["SLURM_JOB_ID"],
            "name": inputs["run_id"],
            "principal": "fbrunner3",
            "cluster": "ice-slurm",
            "partition": "coc-gpu",
            "account": "coc",
            "qos": "coc-ice",
            "gpu_type": "a100",
            "gpus": 1,
            "cpus": 8,
            "memory_mb": 32768,
            "seconds": intent["reserved_gpu_seconds"],
        }
        observed = pilot.observe_job(job)
        remaining = pilot.check_job(job, observed)
        deadline = int(time.time()) + remaining
        if development:
            previous_alarm = signal.signal(signal.SIGALRM, pilot.timeout_handler)
            signal.alarm(remaining)
        write_once(gate / "scheduler.txt", observed.encode())
        environment = (input_dir / "environment.json").read_bytes()
        if hashlib.sha256(environment).hexdigest() != inputs["environment_sha256"]:
            raise ValueError("Transferred environment record changed")
        if Path(inputs["environment_source"]).read_bytes() != environment:
            raise ValueError("Actual installed environment record changed")
        if json.loads(environment)["prefix"] != sys.prefix:
            raise ValueError("Not using the installed course interpreter")
        write_once(gate / "environment.json", environment)
        pilot.verify_environment(
            root,
            {"path": "records/pilot/environment.json", "sha256": inputs["environment_sha256"]},
            {"environment_sha256": inputs["environment_sha256"]},
        )
        for directory in (pilot.COURSE / "state", pilot.COURSE / "cache"):
            pilot.ordinary(directory, pilot.COURSE).mkdir(exist_ok=True)
        if (state / "pilot-allocation.json").exists():
            raise ValueError("An existing pilot allocation needs reconciliation; no automatic retry")
        pilot.cache_environment()
        verified_checkpoint = checkpoint(inputs)
        capability = device_check()
        transformers = importlib.import_module("transformers")
        tokenizer = transformers.AutoTokenizer.from_pretrained(
            inputs["snapshot"], local_files_only=True, trust_remote_code=False
        )
        manifest = freeze_requests(inputs, tokenizer)
        runtime = {
            "version": 1,
            "approved": True,
            "course_root": str(pilot.COURSE),
            "checkout": str(root),
            "environment": {"path": "records/pilot/environment.json", "sha256": inputs["environment_sha256"]},
            "checkpoint": verified_checkpoint,
            "job": job,
            "budget": {
                "total_gpu_seconds": 3600,
                "prior_gpu_seconds": intent.get("prior_gpu_seconds", 0),
                "reserved_gpu_seconds": intent["reserved_gpu_seconds"],
            },
            "shards": [0],
            "expires_at": deadline,
        }
        if development:
            runtime.update(version=2, development_run=inputs["run_id"])
        preflight = {
            "evidence_type": "compute_preflight",
            "launch_authorized": True,
            "purpose": "exact fixed development pilot scope",
            "capability": capability,
            "scheduler": job,
            "environment_sha256": inputs["environment_sha256"],
            "checkpoint_revision": inputs["revision"],
            "upstream_metadata_sha256": inputs["upstream_metadata_sha256"],
        }
        approval = dict(
            inputs["data_approval"],
            gpu_budget_seconds=3600,
            expected_requests=expected_requests,
            instructions=inputs["instructions"],
            freeze_approval=inputs["approval"],
        )
        records = {
            "generation-manifest.json": manifest,
            "runtime-authorization.json": runtime,
            "compute-preflight.json": preflight,
            "human-run-approval.json": approval,
        }
        for name, value in records.items():
            write_once(gate / name, canonical(value))
        if "response_policy" in inputs:
            # The exact tokenizer/rendered manifest has now been published, but no
            # backend has been constructed. This write-once record enters the
            # ORIGINAL authorization and hence every original attempt authority.
            from .followup import response_policy

            if inputs["response_policy"] != response_policy():
                raise ValueError("Unapproved prospective response policy")
            write_once(
                gate / "response-policy.json",
                canonical(
                    {
                        "version": 1,
                        "evidence_type": "response_policy_freeze",
                        **response_policy(),
                        "manifest": {
                            "path": "records/pilot/generation-manifest.json",
                            "sha256": sha_file(gate / "generation-manifest.json"),
                        },
                        "scope": "all_requests_conditions_seeds_models",
                    }
                ),
            )
        authority: dict[str, Any] = {
            "version": 1,
            "purpose": "pilot",
            "manifest_sha256": sha_file(gate / "generation-manifest.json"),
            "research_sha256": sha_file(root / "config/research.json"),
            "evidence": [
                {"path": "records/pilot/" + name, "sha256": sha_file(gate / name)}
                for name in (
                    "compute-preflight.json",
                    "human-run-approval.json",
                    "runtime-authorization.json",
                )
            ],
        }
        if continuation:
            authority["evidence"].append(intent["prior_attempt"])
        if development:
            from .followup import APPROVAL

            authority["evidence"].append({"path": APPROVAL, "sha256": sha_file(root / APPROVAL)})
        if "response_policy" in inputs:
            authority["evidence"].append(
                {
                    "path": "records/pilot/response-policy.json",
                    "sha256": sha_file(gate / "response-policy.json"),
                }
            )
        write_once(gate / "generation-authorization.json", canonical(authority))
        pilot.reserve_allocation(runtime, sha_file(gate / "runtime-authorization.json"))
        receipts = pilot.execute(root, startup_lock=startup_lock) if development else pilot.execute(root)
        outcome.update(
            status="completed"
            if len(receipts) == expected_requests and all(r["status"] == "completed" for r in receipts)
            else "incomplete",
            completed_requests=sum(r["status"] == "completed" for r in receipts),
            receipts=receipts,
            run_id=inputs["run_id"],
            manifest_sha256=sha_file(gate / "generation-manifest.json"),
        )
        return outcome
    except Exception as exc:
        outcome.update(error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        if previous_alarm is not None:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous_alarm)
        write_once(gate / "pilot-outcome.json", canonical(outcome))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    local = sub.add_parser("prepare")
    for name in ("root", "upstream", "environment", "output"):
        local.add_argument("--" + name, type=Path, required=True)
    for action in ("intent", "run"):
        gpu = sub.add_parser(action)
        gpu.add_argument("--root", type=Path, required=True)
        gpu.add_argument("--inputs", type=Path, required=True)
        mode = gpu.add_mutually_exclusive_group()
        mode.add_argument("--development", action="store_true", help="Separately approved amended-prompt run")
        mode.add_argument(
            "--continuation", action="store_true", help="One reviewed continuation after job 6996949"
        )
    args = p.parse_args()
    if args.action == "prepare":
        result = prepare(args.root, args.upstream, args.environment, args.output)
        print(json.dumps({"run_id": result["run_id"], "output": str(args.output), "expected_requests": 6}))
    elif args.action == "intent":
        print(
            json.dumps(
                reserve_launch(
                    args.root, args.inputs, continuation=args.continuation, development=args.development
                ),
                indent=2,
            )
        )
    else:
        result = run(args.root, args.inputs, continuation=args.continuation, development=args.development)
        print(json.dumps(result, indent=2))
        if result["status"] != "completed":
            raise SystemExit(1)


if __name__ == "__main__":
    main()
