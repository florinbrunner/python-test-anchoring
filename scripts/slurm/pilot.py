"""Prepared primary-pilot driver. No submission, download or heavy import at import time."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import importlib
import importlib.metadata
import json
import os
import platform
import pwd
import re
import shlex
import signal
import stat
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, BinaryIO

from src.test_anchoring.inference.adapter import (
    Backend,
    BackendOutput,
    GenerationInput,
    authorize,
    read_record,
    run_shard,
    write_once,
)
from src.test_anchoring.inference.manifest import canonical, keys, sha
from src.test_anchoring.inference.vllm_backend import ChatTokenizer, VllmBackend

RUNTIME = "records/pilot/runtime-authorization.json"
COURSE = Path("/home/hice1/fbrunner3/python-test-anchoring")
PRIMARY = "meta-llama/Llama-3.1-8B-Instruct"
FILES = {
    "config.json",
    "generation_config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "model.safetensors.index.json",
}

# Exact paths observed in CPU job 7001290; object names are not content hashes.
SHARED_REVISION = "0e9e39f249a16976918f6564b8830bc894c89659"
SHARED_SHARDS = {
    "model-00001-of-00004.safetensors": (
        "sha256:2b1879f356aed350030bb40eb45ad362c89d9891096f79a3ab323d3ba5607668",
        "37/37e46c41d055c1b298309131cad034dba275c05a3215d27d33af8034753c8087",
    ),
    "model-00002-of-00004.safetensors": (
        "sha256:09d433f650646834a83c580877bd60c6d1f88f7755305c12576b5c7058f9af15",
        "34/34a702f221ae1d749c3b638c6e59e1590c44b7044bfffdcfd3f709633ce53be4",
    ),
    "model-00003-of-00004.safetensors": (
        "sha256:fc1cdddd6bfa91128d6e94ee73d0ce62bfcdb7af29e978ddcab30c66ae9ea7fa",
        "b8/b85fa10bd12d4ea01487c18eae95c3261e97514648772d0b2883b67cb164c9d2",
    ),
    "model-00004-of-00004.safetensors": (
        "sha256:92ecfe1a2414458b4821ac8c13cf8cb70aed66b5eea8dc5ad9eeb4ff309d6d7b",
        "41/41dde9eee68695933ec2df79ba83ba26d296aa922d096f3d6cba7103fab06563",
    ),
}


def ordinary(path: Path, parent: Path) -> Path:
    """No writes through a symlink, including any existing parent component."""
    if not path.is_absolute() or not path.is_relative_to(parent):
        raise ValueError("path outside course namespace")
    cursor = path
    while cursor != parent.parent:
        if cursor.is_symlink():
            raise ValueError("symlinked course path")
        cursor = cursor.parent
    if path.resolve() != path:
        raise ValueError("noncanonical course path")
    return path


def admitted_runtime(root: Path) -> tuple[dict[str, Any], dict[str, Any], str]:
    manifest, authority = authorize(root, "pilot")
    runtime, runtime_sha = read_record(root, RUNTIME)
    expected_fields = {
        "version",
        "approved",
        "course_root",
        "checkout",
        "environment",
        "checkpoint",
        "job",
        "budget",
        "shards",
        "expires_at",
    }
    if runtime.get("version") == 2:
        expected_fields.add("development_run")
    keys(runtime, expected_fields, "runtime authorization")
    if (
        type(runtime["version"]) is not int
        or runtime["version"] not in (1, 2)
        or runtime["approved"] is not True
    ):
        raise ValueError("runtime preparation is not launch approval")
    if {"path": RUNTIME, "sha256": runtime_sha} not in authority["evidence"]:
        raise ValueError("runtime authorization not bound by generation authorization")
    if runtime["course_root"] != str(COURSE) or runtime["checkout"] != str(root.resolve()):
        raise ValueError("unapproved checkout/course namespace")
    ordinary(root.resolve(), COURSE)
    if manifest["model"]["id"] != PRIMARY:
        raise ValueError("driver is primary Llama pilot only")
    if type(runtime["expires_at"]) is not int or time.time() >= runtime["expires_at"]:
        raise ValueError("runtime authorization expired")
    expected_shards = sorted({x["shard"] for x in manifest["requests"]})
    if runtime["shards"] != expected_shards:
        raise ValueError("driver must retain the complete frozen shard schedule")
    job = runtime["job"]
    keys(
        job,
        {
            "id",
            "name",
            "principal",
            "cluster",
            "partition",
            "account",
            "qos",
            "gpu_type",
            "gpus",
            "cpus",
            "memory_mb",
            "seconds",
        },
        "job",
    )
    if (
        not re.fullmatch(r"[1-9][0-9]*", job["id"])
        or not re.fullmatch(r"team18-pilot-[a-f0-9]{12}", job["name"])
        or job["principal"] != "fbrunner3"
        or job["cluster"] != "ice-slurm"
        or job["partition"] != "coc-gpu"
        or job["account"] != "coc"
        or job["qos"] != "coc-ice"
        or any(type(job[k]) is not int for k in ("gpus", "cpus", "memory_mb", "seconds"))
        or job["gpu_type"] != "a100"
        or job["gpus"] != 1
        or job["cpus"] != 8
        or job["memory_mb"] != 32768
        or type(job["seconds"]) is not int
        or not 60 <= job["seconds"] <= 3600
    ):
        raise ValueError("job differs from bounded primary pilot profile")
    if runtime["version"] == 2:
        from scripts.pilot.followup import APPROVAL, approved_scope

        approval = approved_scope(root, root / "public-inputs")
        if runtime["development_run"] != approval["run_id"] or job["name"] != approval["run_id"]:
            raise ValueError("Development runtime differs from approved run")
        _, approval_sha = read_record(root, APPROVAL)
        if {"path": APPROVAL, "sha256": approval_sha} not in authority["evidence"]:
            raise ValueError("Owner approval not bound by generation authorization")
    budget = runtime["budget"]
    keys(budget, {"total_gpu_seconds", "prior_gpu_seconds", "reserved_gpu_seconds"}, "budget")
    if (
        any(type(x) is not int for x in budget.values())
        or budget["total_gpu_seconds"] != 3600
        or budget["prior_gpu_seconds"] < 0
        or budget["reserved_gpu_seconds"] != job["seconds"]
        or budget["prior_gpu_seconds"] + budget["reserved_gpu_seconds"] > 3600
    ):
        raise ValueError("inclusive pilot budget exhausted or malformed")
    return runtime, manifest, runtime_sha


def duration(value: str) -> int:
    if not re.fullmatch(r"[0-9]+:[0-5][0-9]:[0-5][0-9]", value):
        raise ValueError("unexpected scheduler duration")
    h, m, s = map(int, value.split(":"))
    return h * 3600 + m * 60 + s


def check_job(job: dict[str, Any], output: str, *, running: bool = True) -> int:
    rows = output.strip().splitlines()
    if len(rows) != 1:
        raise ValueError("ambiguous scheduler job result")
    pairs = [part.split("=", 1) for part in shlex.split(rows[0]) if "=" in part]
    fields = dict(pairs)
    if (
        not running
        and fields.get("JobState") == "PENDING"
        and fields.get("NumNodes") == "1-1"
        and len(fields) == len(pairs)
        and [entry for entry in fields.get("ReqTRES", "").split(",") if entry.startswith("node=")]
        == ["node=1"]
    ):
        # PACE reports a pending node range separately from the exact TRES request.
        fields["NumNodes"] = "1"
    expected = {
        "JobId": job["id"],
        "JobName": job["name"],
        "Account": job["account"],
        "QOS": job["qos"],
        "Partition": job["partition"],
        "NumNodes": "1",
        "NumCPUs": str(job["cpus"]),
        "NumTasks": "1",
        "Requeue": "0",
        "Restarts": "0",
    }
    if any(fields.get(k) != v for k, v in expected.items()):
        raise ValueError("scheduler job ownership/resources changed")
    if not re.fullmatch(re.escape(job["principal"]) + r"\([0-9]+\)", fields.get("UserId", "")):
        raise ValueError("scheduler job belongs to another principal")
    if running and fields.get("JobState") != "RUNNING":
        raise ValueError("allocation is not running")
    tres_key = "ReqTRES" if not running and fields.get("JobState") == "PENDING" else "AllocTRES"
    tres = dict(x.split("=", 1) for x in fields.get(tres_key, "").split(",") if "=" in x)
    if (
        tres.get("gres/gpu") != "1"
        or tres.get("gres/gpu:a100") != "1"
        or tres.get("mem") not in {"32G", "32768M"}
        or any(k.startswith("gres/gpu:") and k != "gres/gpu:a100" for k in tres)
    ):
        raise ValueError("scheduler allocation is not the exact one-GPU profile")
    if duration(fields.get("TimeLimit", "")) != job["seconds"]:
        raise ValueError("scheduler time limit differs from reserved budget")
    remaining = job["seconds"] - duration(fields.get("RunTime", "")) - 30
    if running and remaining <= 0:
        raise ValueError("no remaining allocation time")
    return max(0, remaining)


def observe_job(job: dict[str, Any]) -> str:
    if pwd.getpwuid(os.getuid()).pw_name != job["principal"]:
        raise ValueError("runtime principal mismatch")
    result = subprocess.run(
        [
            "/opt/slurm/current/bin/scontrol",
            "--clusters",
            job["cluster"],
            "--oneliner",
            "show",
            "job",
            job["id"],
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    return result.stdout


def reserve_allocation(runtime: dict[str, Any], runtime_sha: str) -> None:
    """One fixed course budget record: uncertainty or another job never authorizes a retry."""
    state = ordinary(COURSE / "state", COURSE)
    if runtime.get("version") == 2:
        run_id = runtime["development_run"]
        if not re.fullmatch(r"team18-pilot-[a-f0-9]{12}", run_id) or runtime["job"]["name"] != run_id:
            raise ValueError("Invalid development allocation namespace")
        state = ordinary(state / ("development-" + run_id), COURSE)
    if not state.is_dir():
        raise ValueError("course state directory must be provisioned first")
    path = ordinary(state / "pilot-allocation.json", COURSE)
    lock_path = ordinary(state / "pilot-allocation.lock", COURSE)
    with lock_path.open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        value = {
            "version": 1,
            "runtime_sha256": runtime_sha,
            "job": runtime["job"],
            "budget": runtime["budget"],
        }
        if path.exists():
            previous, _ = read_record(state, path.name)
            if previous != value:
                raise ValueError("existing allocation requires reconciliation; never resubmit")
        else:
            write_once(path, canonical(value))


def checkpoint_target(
    snapshot: Path, blobs: Path, name: str, entry: dict[str, Any], model: dict[str, Any]
) -> Path:
    """Admit model-local blobs or the four observed pinned shared-store targets."""
    path = snapshot / name
    if Path(name).name != name or name in {".", ".."}:
        raise ValueError(f"{name}: checkpoint filename escapes snapshot")
    target = path.resolve(strict=True)
    if not path.is_symlink() or snapshot.resolve() != snapshot or blobs.resolve() != blobs:
        raise ValueError(f"{name}: checkpoint target/size provenance differs (symlink namespace)")
    direct = target.parent == blobs and target.name == entry["upstream_oid"]
    if not direct:
        profile = SHARED_SHARDS.get(name)
        shared = blobs.parent.parent / "blobs"
        expected = shared / profile[1] if profile else None
        if (
            model["id"] != PRIMARY
            or model["revision"] != SHARED_REVISION
            or model["tokenizer_revision"] != SHARED_REVISION
            or snapshot.parent.parent.name != "models--meta-llama--Llama-3.1-8B-Instruct"
            or profile is None
            or entry["kind"] != "lfs"
            or "sha256:" + entry["upstream_oid"] != profile[0]
            or os.readlink(path) != f"../../blobs/{entry['upstream_oid']}"
            or target != expected
            or shared.resolve() != shared
            or target.parent.resolve() != target.parent
        ):
            raise ValueError(f"{name}: checkpoint target/size differs from reviewed upstream provenance")
    observed = target.stat()
    if not stat.S_ISREG(observed.st_mode) or observed.st_size != entry["bytes"]:
        raise ValueError(f"{name}: checkpoint target/size differs from reviewed upstream provenance")
    return target


def checkpoint_identity(path: Path) -> tuple[Any, ...]:
    value = path.lstat()
    return (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
        os.readlink(path) if stat.S_ISLNK(value.st_mode) else None,
    )


def checkpoint_state(
    snapshot: Path, blobs: Path, name: str, entry: dict[str, Any], model: dict[str, Any]
) -> tuple[Path, dict[Path, tuple[Any, ...]]]:
    target = checkpoint_target(snapshot, blobs, name, entry, model)
    paths = {
        snapshot,
        snapshot.parent,
        blobs,
        blobs.parent,
        blobs.parent.parent,
        snapshot / name,
        blobs / entry["upstream_oid"],
        target,
        target.parent,
    }
    return target, {path: checkpoint_identity(path) for path in paths}


def verify_checkpoint(checkpoint: dict[str, Any], model: dict[str, Any]) -> Path:
    keys(checkpoint, {"snapshot", "blob_root", "upstream_revision_url", "files"}, "checkpoint")
    snapshot = Path(checkpoint["snapshot"])
    blobs = Path(checkpoint["blob_root"])
    expected_url = f"https://huggingface.co/{PRIMARY}/tree/{model['revision']}"
    if (
        not snapshot.is_absolute()
        or snapshot.is_symlink()
        or not snapshot.is_dir()
        or snapshot.name != model["revision"]
        or model["revision"] != model["tokenizer_revision"]
        or snapshot.parent.name != "snapshots"
        or blobs != snapshot.parent.parent / "blobs"
        or blobs.is_symlink()
        or not blobs.is_dir()
        or checkpoint["upstream_revision_url"] != expected_url
    ):
        raise ValueError("checkpoint path/revision provenance mismatch")
    files = checkpoint["files"]
    if type(files) is not dict or not FILES <= set(files):
        raise ValueError("incomplete checkpoint manifest")
    if {p.name for p in snapshot.iterdir()} != set(files):
        raise ValueError("unexpected or missing snapshot files")
    index: dict[str, Any] = {}
    verified: dict[str, tuple[Path, dict[Path, tuple[Any, ...]]]] = {}
    for name, entry in files.items():
        if Path(name).name != name or name in {".", ".."}:
            raise ValueError(f"{name}: checkpoint filename escapes snapshot")
        keys(entry, {"sha256", "bytes", "upstream_oid", "kind"}, f"checkpoint file {name}")
        sha(entry["sha256"])
        if type(entry["bytes"]) is not int or entry["bytes"] <= 0:
            raise ValueError(f"{name}: checkpoint file size invalid")
        try:
            target, before = checkpoint_state(snapshot, blobs, name, entry, model)
            digest = hashlib.sha256()
            git_digest = hashlib.sha1(f"blob {entry['bytes']}\0".encode())
            index_bytes = bytearray()
            with os.fdopen(os.open(target, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
                opened = os.fstat(stream.fileno())
                if (
                    not stat.S_ISREG(opened.st_mode)
                    or opened.st_size != entry["bytes"]
                    or checkpoint_identity(target)[:6]
                    != (
                        opened.st_dev,
                        opened.st_ino,
                        opened.st_mode,
                        opened.st_size,
                        opened.st_mtime_ns,
                        opened.st_ctime_ns,
                    )
                ):
                    raise ValueError(f"{name}: checkpoint opened target changed")
                read_bytes = 0
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    read_bytes += len(chunk)
                    if read_bytes > entry["bytes"]:
                        raise ValueError(f"{name}: checkpoint grew while hashing")
                    digest.update(chunk)
                    git_digest.update(chunk)
                    if name == "model.safetensors.index.json":
                        index_bytes.extend(chunk)
                after_open = os.fstat(stream.fileno())
                if (
                    opened.st_dev,
                    opened.st_ino,
                    opened.st_mode,
                    opened.st_size,
                    opened.st_mtime_ns,
                    opened.st_ctime_ns,
                ) != (
                    after_open.st_dev,
                    after_open.st_ino,
                    after_open.st_mode,
                    after_open.st_size,
                    after_open.st_mtime_ns,
                    after_open.st_ctime_ns,
                ) or read_bytes != entry["bytes"]:
                    raise ValueError(f"{name}: checkpoint opened file changed while hashing")
            if checkpoint_state(snapshot, blobs, name, entry, model) != (target, before):
                raise ValueError(f"{name}: checkpoint link or target changed while hashing")
            verified[name] = (target, before)
            if digest.hexdigest() != entry["sha256"]:
                raise ValueError(f"{name}: checkpoint content hash mismatch")
            upstream = digest.hexdigest() if entry["kind"] == "lfs" else git_digest.hexdigest()
            if entry["kind"] not in {"lfs", "git"} or upstream != entry["upstream_oid"]:
                raise ValueError(f"{name}: checkpoint upstream object identity mismatch")
            if name == "model.safetensors.index.json":
                index = json.loads(index_bytes)
        except OSError as exc:
            raise ValueError(f"{name}: checkpoint file/link unavailable: {exc.strerror}") from exc
    shards = set(index["weight_map"].values())
    actual_shards = {n for n in files if n.endswith(".safetensors")}
    if not shards or shards != actual_shards or set(files) != FILES | shards:
        raise ValueError("index shard manifest incomplete or unexpected")
    if {p.name for p in snapshot.iterdir()} != set(files):
        raise ValueError("snapshot membership changed while hashing")
    for name, expected in verified.items():
        if checkpoint_state(snapshot, blobs, name, files[name], model) != expected:
            raise ValueError(f"{name}: checkpoint link or target changed before completion")
    return snapshot


def verify_environment(root: Path, ref: dict[str, Any], model: dict[str, Any]) -> None:
    keys(ref, {"path", "sha256"}, "environment reference")
    environment, raw_sha = read_record(root, ref["path"])
    if raw_sha != ref["sha256"] or raw_sha != model["environment_sha256"]:
        raise ValueError("frozen environment digest mismatch")
    keys(
        environment,
        {"version", "python", "platform", "machine", "prefix", "glibc", "lock_sha256", "packages"},
        "environment freeze",
    )
    if (
        environment["version"] != 1
        or environment["python"] != platform.python_version()
        or environment["platform"] != platform.system()
        or environment["platform"] != "Linux"
        or environment["machine"] != platform.machine()
        or environment["machine"] != "x86_64"
        or environment["prefix"] != sys.prefix
        or sys.version_info[:2] != (3, 11)
    ):
        raise ValueError("actual interpreter/platform differs from frozen environment")
    ordinary(Path(sys.prefix), COURSE)
    libc_name, libc_version = platform.libc_ver()
    if (
        libc_name != "glibc"
        or libc_version != environment["glibc"]
        or tuple(map(int, libc_version.split("."))) < (2, 31)
    ):
        raise ValueError("actual glibc differs from frozen compatible target")
    lock = root / "requirements/inference.txt"
    if lock.is_symlink() or hashlib.sha256(lock.read_bytes()).hexdigest() != environment["lock_sha256"]:
        raise ValueError("inference lock changed")
    lock_text = lock.read_text()
    if ";" in lock_text:
        raise ValueError("runtime lock must be target-resolved without markers")
    pins = {
        re.sub(r"[-_.]+", "-", name).lower(): version
        for name, version in re.findall(
            r"^([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+!-]+)(?:\s|$)", lock_text, re.MULTILINE
        )
    }
    if not pins or pins != environment["packages"]:
        raise ValueError("environment freeze differs from complete target lock")
    packages = {
        re.sub(r"[-_.]+", "-", x.metadata["Name"]).lower(): x.version
        for x in importlib.metadata.distributions()
    }
    if packages != environment["packages"]:
        raise ValueError("installed distributions differ from reviewed freeze")


def cache_environment() -> None:
    cache = ordinary(COURSE / "cache", COURSE)
    if not cache.is_dir():
        raise ValueError("course cache directory must be provisioned first")
    for key, relative in {
        "HF_HOME": "hf",
        "HF_HUB_CACHE": "hf/hub",
        "TRANSFORMERS_CACHE": "hf/transformers",
        "TORCH_HOME": "torch",
        "TRITON_CACHE_DIR": "triton",
        "CUDA_CACHE_PATH": "cuda",
        "TORCHINDUCTOR_CACHE_DIR": "torchinductor",
        "VLLM_CACHE_ROOT": "vllm",
        "VLLM_CONFIG_ROOT": "vllm-config",
        "XDG_CONFIG_HOME": "config",
        "XDG_CACHE_HOME": "xdg",
        "TMPDIR": "tmp",
    }.items():
        target = ordinary(cache / relative, COURSE)
        target.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(target)
    os.environ.update(
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        DO_NOT_TRACK="1",
        VLLM_NO_USAGE_STATS="1",
        TOKENIZERS_PARALLELISM="false",
    )


def construct_backend(snapshot: Path, model: dict[str, Any]) -> Backend:
    """Only called by an admitted lazy factory; imports are intentionally dynamic."""
    torch = importlib.import_module("torch")
    if (
        not torch.cuda.is_available()
        or torch.cuda.device_count() != 1
        or torch.cuda.get_device_properties(0).total_memory < 40_000_000_000
        or "A100" not in torch.cuda.get_device_name(0)
        or not torch.cuda.is_bf16_supported()
    ):
        raise ValueError("actual device differs from A100/BF16/40GB profile")
    transformers = importlib.import_module("transformers")
    vllm = importlib.import_module("vllm")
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
    """Check temporal runtime permission before every request, including a cached engine."""

    def __init__(self, backend: Backend, check: Callable[[], None]) -> None:
        self.backend = backend
        self.check = check

    def generate(self, request: GenerationInput) -> BackendOutput:
        self.check()
        return self.backend.generate(request)


def cancel_recorded() -> None:
    """Revocation must not prevent cleanup; only the immutable owned job is cancellable."""
    state = ordinary(COURSE / "state", COURSE)
    allocation, _ = read_record(state, "pilot-allocation.json")
    keys(allocation, {"version", "runtime_sha256", "job", "budget"}, "allocation")
    sha(allocation["runtime_sha256"])
    job = allocation["job"]
    if (
        allocation["version"] != 1
        or type(job) is not dict
        or not re.fullmatch(r"[1-9][0-9]*", job.get("id", ""))
        or not re.fullmatch(r"team18-pilot-[a-f0-9]{12}", job.get("name", ""))
        or job.get("principal") != "fbrunner3"
        or job.get("cluster") != "ice-slurm"
    ):
        raise ValueError("invalid retained course job identity")
    output = observe_job(job)
    rows = output.strip().splitlines()
    if len(rows) != 1:
        raise ValueError("ambiguous cancellation job identity")
    fields = dict(part.split("=", 1) for part in shlex.split(rows[0]) if "=" in part)
    if (
        fields.get("JobId") != job["id"]
        or fields.get("JobName") != job["name"]
        or not re.fullmatch(re.escape(job["principal"]) + r"\([0-9]+\)", fields.get("UserId", ""))
    ):
        raise ValueError("cancellation target is not the recorded owned job")
    subprocess.run(
        ["/opt/slurm/current/bin/scancel", "--clusters", job["cluster"], job["id"]], check=True, timeout=15
    )


def timeout_handler(signum: int, frame: Any) -> None:
    raise TimeoutError("pilot allocation deadline reached; retain partial receipts")


def execute(
    root: Path,
    *,
    builder: Callable[[Path, dict[str, Any]], Backend] = construct_backend,
    startup_lock: BinaryIO | None = None,
) -> list[Any]:
    runtime, manifest, runtime_sha = admitted_runtime(root)
    if runtime["version"] == 2:
        lock_path = ordinary(COURSE / "state/evaluation.lock", COURSE)
        if startup_lock is None:
            # Direct API/CLI calls use the same lifetime lock as the startup wrapper.
            with lock_path.open("a+b") as owned_lock:
                return execute(root, builder=builder, startup_lock=owned_lock)
        opened = os.fstat(startup_lock.fileno())
        actual = lock_path.stat(follow_symlinks=False)
        if (
            not stat.S_ISREG(actual.st_mode)
            or not stat.S_ISREG(opened.st_mode)
            or (opened.st_dev, opened.st_ino) != (actual.st_dev, actual.st_ino)
        ):
            raise ValueError("Startup descriptor is not the ordinary shared course lock")
        # Re-locking the same open descriptor is idempotent. Its caller retains
        # ownership; execute never closes or unlocks the caller's startup lock.
        fcntl.flock(startup_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    job = runtime["job"]
    if os.environ.get("SLURM_JOB_ID") != job["id"] or os.environ.get("SLURM_CLUSTER_NAME") != job["cluster"]:
        raise ValueError("not in the bound course allocation")
    remaining = check_job(job, observe_job(job))
    reserve_allocation(runtime, runtime_sha)
    deadline_seconds = min(remaining, runtime["expires_at"] - int(time.time()))
    if deadline_seconds <= 0:
        raise ValueError("runtime authorization expired before execution")
    previous = signal.signal(signal.SIGALRM, timeout_handler)
    signal.alarm(deadline_seconds)
    backend: Backend | None = None
    try:

        def factory(model: dict[str, Any]) -> Backend:
            nonlocal backend
            current, current_manifest, current_sha = admitted_runtime(root)
            if current_sha != runtime_sha or current != runtime or current_manifest != manifest:
                raise ValueError("runtime authority changed")
            if backend is None:
                verify_environment(root, runtime["environment"], model)
                snapshot = verify_checkpoint(runtime["checkpoint"], model)
                cache_environment()

                def still_authorized() -> None:
                    latest, latest_manifest, latest_sha = admitted_runtime(root)
                    if latest_sha != runtime_sha or latest != runtime or latest_manifest != manifest:
                        raise ValueError("runtime authority changed")

                backend = GuardedBackend(builder(snapshot, model), still_authorized)
            return backend

        result = []
        for shard in runtime["shards"]:
            admitted_runtime(root)
            receipts = run_shard(root, purpose="pilot", shard=shard, backend_factory=factory)
            result.extend(receipts)
            if any(x["status"] == "infrastructure_error" for x in receipts):
                break
        return result
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["run", "cancel"])
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "run":
        result = execute(args.root.resolve())
        print(json.dumps(result, indent=2))
        if any(receipt["status"] == "infrastructure_error" for receipt in result):
            raise SystemExit(1)
    else:
        cancel_recorded()


if __name__ == "__main__":
    main()
