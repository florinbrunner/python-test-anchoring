"""Stdlib-first job trampoline with exclusive bounded diagnostic output."""

from __future__ import annotations

import base64
import importlib
import json
import os
import re
import struct
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

LOG_MAGIC = b"TEAM18-CPU-LAUNCH-v1\n"
MAX_LOG_BYTES = 1_000_000
MAX_METADATA_BYTES = 4096
MAX_INTENT_BYTES = 65_536
JOB_NAME = re.compile(r"team18-cpu-[a-f0-9]{12}")
JOB_ID = re.compile(r"[1-9][0-9]*")
CLUSTER = "ice-slurm"
PRINCIPAL = "fbrunner3"


def _canonical(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        written = os.write(fd, view)
        if written <= 0:
            raise OSError("Short launch-log write")
        view = view[written:]


def _frame(metadata: dict[str, Any], output: bytes = b"") -> bytes:
    header = _canonical(metadata)
    if len(header) > MAX_METADATA_BYTES:
        raise ValueError("Launch-log metadata exceeds bound")
    return struct.pack(">I", len(header)) + header + struct.pack(">Q", len(output)) + output


def _open_log(course: Path, job_id: str) -> int:
    logs = course / "logs"
    info = logs.lstat()
    if not logs.is_dir() or logs.is_symlink() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Unsafe course log directory")
    directory = os.open(logs, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(
            f"cpu-{job_id}.log",
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=directory,
        )
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_nlink != 1 or info.st_mode & 0o077:
            os.close(fd)
            raise ValueError("Unsafe launch log file")
        os.fsync(directory)
        return fd
    finally:
        os.close(directory)


def _append(fd: int, metadata: dict[str, Any], output: bytes = b"") -> None:
    frame = _frame(metadata, output)
    if os.fstat(fd).st_size + len(frame) > MAX_LOG_BYTES:
        raise ValueError("Metadata-inclusive launch log exceeds 1 MB")
    _write_all(fd, frame)
    os.fsync(fd)


def _identity(intent: Any, environment: Mapping[str, str]) -> tuple[str, str, str, str, Path, Path]:
    if type(intent) is not dict or intent.get("version") != 1 or intent.get("task") != "T030":
        raise ValueError("Invalid embedded launch intent")
    attempt_id = intent.get("attempt_id", "")
    job_id = environment.get("SLURM_JOB_ID", "")
    job_name = environment.get("SLURM_JOB_NAME", "")
    cluster = environment.get("SLURM_CLUSTER_NAME", "")
    if (
        not JOB_ID.fullmatch(job_id)
        or JOB_NAME.fullmatch(job_name) is None
        or cluster != CLUSTER
        or intent.get("job_name") != job_name
        or not re.fullmatch(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[4-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", attempt_id
        )
        or job_name != f"team18-cpu-{attempt_id.replace('-', '')[:12]}"
        or intent.get("course_root") != str(Path(__file__).resolve().parents[4])
    ):
        raise ValueError("Required Slurm identity does not match launch intent")
    course = Path(intent["course_root"])
    checkout = course / "checkouts/pilot"
    if checkout != Path(__file__).resolve().parents[2] or course.resolve() != course:
        raise ValueError("Trampoline is outside the bound course checkout")
    return job_id, job_name, cluster, attempt_id, course, checkout


def run_trampoline(
    payload: str,
    *,
    environment: Mapping[str, str],
    runtime_loader: Any = None,
) -> int:
    if len(payload) > (MAX_INTENT_BYTES * 4 // 3) + 4:
        raise ValueError("Embedded launch intent exceeds bound")
    try:
        raw = base64.urlsafe_b64decode(payload.encode("ascii"))
        intent = json.loads(raw)
    except (ValueError, UnicodeError, json.JSONDecodeError):
        raise ValueError("Invalid embedded launch intent") from None
    if raw != _canonical(intent):
        raise ValueError("Embedded launch intent is noncanonical")
    job_id, job_name, cluster, attempt_id, course, checkout = _identity(intent, environment)
    fd = _open_log(course, job_id)
    try:
        _write_all(fd, LOG_MAGIC)
        _append(
            fd,
            {
                "version": 1,
                "event": "started",
                "job_id": job_id,
                "job_name": job_name,
                "cluster": cluster,
                "attempt_id": attempt_id,
            },
        )
        try:
            # -I -S excludes the script directory and checkout. Only admit the
            # checkout independently bound by _identity, never cwd/PYTHONPATH.
            if runtime_loader is None:
                sys.path.insert(0, str(checkout))
            runtime = (runtime_loader or importlib.import_module)("scripts.slurm.pace_runtime")
            command = (
                "import sys; sys.path.insert(0,sys.argv[1]); "
                "from scripts.slurm.pace_launch import run_job; run_job(sys.argv[2])"
            )
            child_env = {
                "PATH": "/usr/bin:/bin",
                "LC_ALL": "C",
                "HOME": str(course / "home"),
                "TMPDIR": str(course / "tmp"),
                "XDG_CACHE_HOME": str(course / "cache"),
                "HF_HOME": str(course / "cache/huggingface"),
                "TORCHINDUCTOR_CACHE_DIR": str(course / "cache/torch"),
                "TRITON_CACHE_DIR": str(course / "cache/triton"),
                "VLLM_CACHE_ROOT": str(course / "cache/vllm"),
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONNOUSERSITE": "1",
                "PIP_CONFIG_FILE": "/dev/null",
                "SLURM_JOB_ID": job_id,
                "SLURM_JOB_NAME": job_name,
                "SLURM_CLUSTER_NAME": cluster,
            }
            child_limit = MAX_LOG_BYTES - os.fstat(fd).st_size - MAX_METADATA_BYTES - 12
            result = runtime.run_command(
                [sys.executable, "-I", "-S", "-B", "-c", command, str(checkout), payload],
                env=child_env,
                cwd=checkout,
                deadline=time.monotonic() + 1770,
                max_output_bytes=child_limit,
            )
            metadata = {
                "version": 1,
                "event": "finished",
                "job_id": job_id,
                "job_name": job_name,
                "cluster": cluster,
                "status": result.status,
                "returncode": result.returncode,
                "group_cleanup_signalled": result.group_cleanup_signalled,
                "direct_child_reaped": result.direct_child_reaped,
                "child_pid": result.pid,
                "output_bytes": len(result.output),
            }
            _append(fd, metadata, result.output)
            return (
                0
                if (
                    result.status == "ok"
                    and result.returncode == 0
                    and result.group_cleanup_signalled
                    and result.direct_child_reaped
                )
                else 1
            )
        except Exception as error:
            _append(
                fd,
                {
                    "version": 1,
                    "event": "failed_before_completion",
                    "job_id": job_id,
                    "job_name": job_name,
                    "cluster": cluster,
                    "error_type": type(error).__name__,
                },
            )
            return 1
    finally:
        os.close(fd)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Expected one bounded launch-intent argument")
    raise SystemExit(run_trampoline(sys.argv[1], environment=os.environ))


if __name__ == "__main__":
    main()
