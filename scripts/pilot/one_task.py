"""Prepare approved public inputs locally; verify and run one six-request GPU pilot."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from scripts.slurm import pilot
from src.test_anchoring.inference.adapter import read_record, write_once
from src.test_anchoring.inference.manifest import canonical, make_manifest, sha_text
from src.test_anchoring.inference.vllm_backend import ChatTokenizer

MODEL = "meta-llama/Llama-3.1-8B-Instruct"
CACHE = Path(
    "/storage/ice1/6/2/fbrunner3/tid-lab/cache/huggingface/hub/models--meta-llama--Llama-3.1-8B-Instruct"
)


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


def prepare(root: Path, upstream: Path, environment: Path, output: Path) -> dict[str, Any]:
    """The evaluator is read on the Mac; only allowlisted bundles leave this step."""
    from src.test_anchoring.data.contracts import load_task

    task = load_task(root / "records/curation/mbpp-4-development.json")
    bundles = [
        {"condition": c, "material_sha256": task.material_sha256, "bundle": task.generation_bundle(c)}
        for c in ("A", "B")
    ]
    revision = json.loads((root / "config/models.json").read_text())["approved_models"][MODEL]
    metadata = json.loads(upstream.read_text())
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
        "run_id": "team18-pilot-" + uuid.uuid4().hex[:12],
        "model": MODEL,
        "revision": revision,
        "snapshot": str(CACHE / "snapshots" / revision),
        "upstream_revision_url": f"https://huggingface.co/{MODEL}/tree/{revision}",
        "upstream_files": upstream_files(metadata, revision),
        "upstream_metadata_sha256": sha_file(upstream),
        "environment_sha256": sha_file(environment),
        "environment_source": str(Path(env["prefix"]).parent / "environment.json"),
        "bundles": bundles,
        "data_approval": {
            "task_id": "Mbpp/4",
            "material_sha256": task.material_sha256,
            "reviews": [
                {"human": r["human"], "evidence_url": r["evidence_url"]}
                for r in task.evaluator_bundle()["reviews"]
            ],
        },
        "instructions": json.loads((root / "config/inference/prompt-contract.json").read_text()),
        "expected_requests": 6,
        "gpu_budget_seconds": 3600,
        "approval": "Lead-authorized deterministic development freeze before the first model output; no evaluation activation",
    }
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
    for name, row in inputs["upstream_files"].items():
        path = snapshot / name
        target = path.resolve(strict=True)
        if not path.is_symlink() or target.parent != blobs.resolve() or target.name != row["upstream_oid"]:
            raise ValueError("Checkpoint link differs from independent upstream identity")
        files[name] = dict(row, sha256=row["upstream_oid"] if row["kind"] == "lfs" else sha_file(path))
    value = {
        "snapshot": str(snapshot),
        "blob_root": str(blobs),
        "upstream_revision_url": inputs["upstream_revision_url"],
        "files": files,
    }
    pilot.verify_checkpoint(value, {"revision": inputs["revision"], "tokenizer_revision": inputs["revision"]})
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
    if [(row["condition"], row["bundle"]["task_id"]) for row in inputs["bundles"]] != [
        ("A", "Mbpp/4"),
        ("B", "Mbpp/4"),
    ]:
        raise ValueError("Only the approved Mbpp/4 A/B bundles are permitted")
    template = tokenizer.chat_template
    if type(template) is not str:
        raise ValueError("Expected the pinned tokenizer's concrete chat template")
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
        shard_size=6,
    )
    if len(value["requests"]) != 6 or {r["task_id"] for r in value["requests"]} != {"Mbpp/4"}:
        raise ValueError("Pilot must retain exactly six approved Mbpp/4 requests")
    return value


def launch_intent(root: Path, input_dir: Path, inputs: dict[str, Any]) -> dict[str, Any]:
    commit = (root / "SOURCE_COMMIT").read_text().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Expected the reviewed source commit identity")
    return {
        "version": 1,
        "run_id": inputs["run_id"],
        "checkout": str(root),
        "source_commit": commit,
        "inputs_sha256": sha_file(input_dir / "inputs.json"),
        "environment_sha256": inputs["environment_sha256"],
        "reserved_gpu_seconds": 3600,
        "resources": {
            "cluster": "ice-slurm",
            "account": "coc",
            "qos": "coc-ice",
            "partition": "coc-gpu",
            "gpu_type": "a100",
            "gpus": 1,
            "cpus": 8,
            "memory_mb": 32768,
            "seconds": 3600,
        },
    }


def reserve_launch(root: Path, input_dir: Path) -> dict[str, Any]:
    """Write once before sbatch; an uncertain/failed submission retains its budget intent."""
    root = pilot.ordinary(root.resolve(), pilot.COURSE)
    inputs, _ = read_record(input_dir, "inputs.json")
    state = pilot.ordinary(pilot.COURSE / "state", pilot.COURSE)
    state.mkdir(exist_ok=True)
    if (state / "pilot-allocation.json").exists():
        raise ValueError("Previous pilot allocation needs accounting reconciliation")
    intent = launch_intent(root, input_dir, inputs)
    write_once(state / "pilot-launch-intent.json", canonical(intent))
    return intent


def run(root: Path, input_dir: Path) -> dict[str, Any]:
    root = pilot.ordinary(root.resolve(), pilot.COURSE)
    gate = pilot.ordinary(root / "records/pilot", pilot.COURSE)
    gate.mkdir(parents=True, exist_ok=True)
    outcome: dict[str, Any] = {"status": "incomplete", "expected_requests": 6, "automatic_retry": False}
    try:
        inputs, _ = read_record(input_dir, "inputs.json")
        write_once(
            gate / "job-start.json",
            canonical(
                {
                    "job_id": os.environ.get("SLURM_JOB_ID"),
                    "cluster": os.environ.get("SLURM_CLUSTER_NAME"),
                    "started_at_unix": time.time(),
                    "expected_requests": 6,
                    "gpu_budget_seconds": 3600,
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
            "seconds": 3600,
        }
        observed = pilot.observe_job(job)
        remaining = pilot.check_job(job, observed)
        deadline = int(time.time()) + remaining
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
        intent, _ = read_record(pilot.COURSE / "state", "pilot-launch-intent.json")
        if intent != launch_intent(root, input_dir, inputs):
            raise ValueError("Pre-submission launch/budget intent differs")
        for directory in (pilot.COURSE / "state", pilot.COURSE / "cache"):
            pilot.ordinary(directory, pilot.COURSE).mkdir(exist_ok=True)
        if (pilot.COURSE / "state/pilot-allocation.json").exists():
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
            "budget": {"total_gpu_seconds": 3600, "prior_gpu_seconds": 0, "reserved_gpu_seconds": 3600},
            "shards": [0],
            "expires_at": deadline,
        }
        preflight = {
            "evidence_type": "compute_preflight",
            "launch_authorized": True,
            "purpose": "single-task development pilot only",
            "capability": capability,
            "scheduler": job,
            "environment_sha256": inputs["environment_sha256"],
            "checkpoint_revision": inputs["revision"],
            "upstream_metadata_sha256": inputs["upstream_metadata_sha256"],
        }
        approval = dict(
            inputs["data_approval"],
            gpu_budget_seconds=3600,
            expected_requests=6,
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
        authority = {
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
        write_once(gate / "generation-authorization.json", canonical(authority))
        pilot.reserve_allocation(runtime, sha_file(gate / "runtime-authorization.json"))
        receipts = pilot.execute(root)
        outcome.update(
            status="completed"
            if len(receipts) == 6 and all(r["status"] == "completed" for r in receipts)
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
    args = p.parse_args()
    if args.action == "prepare":
        result = prepare(args.root, args.upstream, args.environment, args.output)
        print(json.dumps({"run_id": result["run_id"], "output": str(args.output), "expected_requests": 6}))
    elif args.action == "intent":
        print(json.dumps(reserve_launch(args.root, args.inputs), indent=2))
    else:
        result = run(args.root, args.inputs)
        print(json.dumps(result, indent=2))
        if result["status"] != "completed":
            raise SystemExit(1)


if __name__ == "__main__":
    main()
