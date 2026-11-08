"""Course-only CPU installer integration; no SSH, submission or automatic retries.

The lead must separately review/export the exact minimal checkout, prepare the
otherwise empty course root and bind live task authority before invoking this
callable from the approved CPU job. A caller-supplied digest binds reviewed
inputs, not permission. This module has no deployment CLI or implicit launch.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import socket
import stat
import sys
import sysconfig
import time
import uuid
import zipfile
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from scripts.slurm import pace_install as install
from scripts.slurm import pace_layout as layout
from scripts.slurm import pace_metadata as metadata
from scripts.slurm import pace_runtime as runtime
from scripts.slurm import pace_wheels as wheels
from scripts.slurm.pace_trampoline import MAX_LOG_BYTES

COURSE = metadata.COURSE
CHECKOUT = COURSE / "checkouts/pilot"
UID = 3030262
SCONTROL = Path("/opt/slurm/current/bin/scontrol")
QUOTA = Path("/opt/pace-common/bin/pace-quota")
CEILING = 20_000_000_000
RESERVE = 2_000_000_000
MAX_RECEIPT = 10_000_000
FILES = frozenset(
    {
        "scripts/slurm/__init__.py",
        "scripts/slurm/pace_export.py",
        "scripts/slurm/pace_launch.py",
        "scripts/slurm/pace_trampoline.py",
        *{
            f"scripts/slurm/pace_{name}.py"
            for name in ("wheels", "install", "layout", "metadata", "runtime", "provision")
        },
        "requirements/dev.txt",
        "requirements/inference.txt",
        *{
            f"records/compute/2026-11-07-wheel-admission/{name}"
            for name in wheels.ARCHIVE_FILES | {"SHA256SUMS"}
        },
        *{
            f"records/compute/2026-11-07-installer-bootstrap/{name}"
            for name in ("SHA256SUMS", "observation.json", "EXPECTED_SHA256SUMS")
        },
    }
)


@dataclass(frozen=True)
class ReviewedInputs:
    """Exact exported files; its canonical digest must be reviewed separately."""

    files: dict[str, str]
    allocation_unit_upper_bound: int

    def digest(self) -> str:
        return hashlib.sha256(
            json.dumps(asdict(self), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()


@dataclass(frozen=True)
class Admission:
    job_id: str
    node: str
    remaining_seconds: int
    quota_free_bytes_lower_bound: int
    quota_free_entries: int
    allocation_unit: int
    observed_monotonic: float
    job_text: str
    quota_text: str


def quota_headroom(text: str) -> tuple[int, int]:
    """Narrow observed schema; raw text is retained, only SGR is stripped here.

    GB display semantics are not established: use decimal limit less the upper
    binary interpretation of usage plus a full displayed 0.1-unit rounding bin.
    This is a conservative headroom bound, never reserved project quota.
    """
    if len(text.encode()) > 32_768:
        raise ValueError("Quota output too large")
    plain = re.sub(r"\x1b\[[0-9;]*m", "", text)
    if any(ord(c) < 32 and c not in "\n\t\r" for c in plain):
        raise ValueError("Unexpected quota control")
    for expression in (
        r"Gathering storage and job accounting information for user: fbrunner3",
        r"\* UserID\s*:\s*3030262\s*",
        r"\* Username\s*:\s*fbrunner3\s*",
    ):
        if len(re.findall(expression, plain)) != 1:
            raise ValueError("Quota principal mismatch")
    headers = [line.split() for line in plain.splitlines() if line.startswith("Filesystem")]
    if headers != [["Filesystem", "Usage", "(GB)", "Limit", "%", "File", "Count", "Limit", "%"]]:
        raise ValueError("Unexpected quota columns")
    rows = [line.split() for line in plain.splitlines() if line.startswith("Scratch:")]
    if len(rows) != 1:
        raise ValueError("Unexpected scratch quota row")
    row = rows[0]
    # Retained 2026-11-08 output adds exactly this advisory token. It never
    # changes the capacity calculation or supplies admission authority.
    if len(row) == 8 and row[-1] == "WARNING":
        row = row[:-1]
    if len(row) != 7 or row[0] != "Scratch:/storage/ice1/6/2/fbrunner3":
        raise ValueError("Unexpected scratch quota row")
    _, used, limit, percent, count, count_limit, count_percent = row
    if (
        not all(re.fullmatch(r"[0-9]+\.[0-9]", x) for x in (used, limit))
        or not all(re.fullmatch(r"[0-9]+\.[0-9]%", x) for x in (percent, count_percent))
        or not all(re.fullmatch(r"[0-9]+", x) for x in (count, count_limit))
    ):
        raise ValueError("Ambiguous quota values")
    free = int((Decimal(limit) - Decimal("0.1")) * 10**9 - (Decimal(used) + Decimal("0.1")) * 2**30)
    entries = int(count_limit) - int(count)
    if entries < 0:
        raise ValueError("Quota file count exceeds limit")
    if free < 0:
        raise ValueError("Conservative quota headroom is negative; display units remain unverified")
    return free, entries


def _duration(value: str) -> int:
    match = re.fullmatch(r"([0-9]{2}):([0-5][0-9]):([0-5][0-9])", value)
    if match is None:
        raise ValueError("Unsupported job duration")
    return int(match[1]) * 3600 + int(match[2]) * 60 + int(match[3])


def job_admission(text: str, job_id: str, node: str) -> int:
    """Inspect actual scontrol fields, never infer an allocation from env vars."""
    if not re.fullmatch(r"[1-9][0-9]*", job_id) or len(text.encode()) > 32_768:
        raise ValueError("Invalid job observation")
    fields: dict[str, str] = {}
    for key, value in re.findall(r"([A-Za-z][A-Za-z0-9_/]*)=([^\s]*)", text):
        if key in fields:
            raise ValueError("Duplicate job field")
        fields[key] = value
    expected = {
        "JobId": job_id,
        "UserId": f"fbrunner3({UID})",
        "JobState": "RUNNING",
        "Partition": "coc-cpu",
        "Account": "coc",
        "QOS": "coc-ice",
        "NumNodes": "1",
        "NumCPUs": "2",
        "Requeue": "0",
        "Restarts": "0",
        "NodeList": node.split(".")[0],
        "TimeLimit": "00:30:00",
    }
    if any(fields.get(k) != v for k, v in expected.items()):
        raise ValueError("Job differs from reviewed CPU allocation")
    if fields.get("MinMemoryNode") not in ("8G", "8192M"):
        raise ValueError("Unexpected job memory")
    tres: dict[str, str] = {}
    for part in fields.get("AllocTRES", "").split(","):
        key, separator, value = part.partition("=")
        if not separator or key in tres or "gpu" in key.lower():
            raise ValueError("Unsupported allocated TRES")
        tres[key] = value
    if (
        tres.get("cpu") != "2"
        or tres.get("mem") not in ("8G", "8192M")
        or tres.get("node") != "1"
        or set(tres) - {"cpu", "mem", "node", "billing"}
    ):
        raise ValueError("Unexpected allocated resources")
    remaining = 1800 - _duration(fields.get("RunTime", ""))
    if remaining <= 30:
        raise ValueError("Insufficient remaining job time")
    return remaining


def _target() -> None:
    if (
        (platform.system(), platform.machine(), platform.python_version(), os.getuid())
        != ("Linux", "x86_64", "3.11.9", UID)
        or not sys.flags.isolated
        or not sys.flags.no_site
        or not sys.dont_write_bytecode
        or not hasattr(os, "waitid")
    ):
        raise ValueError("Unsupported controller platform or startup")
    libc, version = platform.libc_ver()
    if (
        libc != "glibc"
        or not re.fullmatch(r"[0-9]+\.[0-9]+", version)
        or tuple(map(int, version.split("."))) < (2, 31)
        or sysconfig.get_config_var("SOABI") != "cpython-311-x86_64-linux-gnu"
    ):
        raise ValueError("Unsupported controller ABI")
    if Path(sys.executable).resolve() != metadata.KNOWN_PYTHON.resolve() or not all(
        metadata.trusted_executable(p) for p in (metadata.KNOWN_PYTHON, SCONTROL, QUOTA)
    ):
        raise ValueError("Untrusted controller executable")


def _environment() -> dict[str, str]:
    return {
        "PATH": "/usr/bin:/bin",
        "LC_ALL": "C",
        "HOME": str(COURSE / "home"),
        "TMPDIR": str(COURSE / "tmp"),
        "XDG_CACHE_HOME": str(COURSE / "cache"),
        "HF_HOME": str(COURSE / "cache/huggingface"),
        "TORCHINDUCTOR_CACHE_DIR": str(COURSE / "cache/torch"),
        "TRITON_CACHE_DIR": str(COURSE / "cache/triton"),
        "VLLM_CACHE_ROOT": str(COURSE / "cache/vllm"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        "PIP_CONFIG_FILE": "/dev/null",
    }


def _command(
    argv: list[str], deadline: float, *, limit: int = 1_000_000, receipt: Path | None = None
) -> runtime.CommandResult:
    result = runtime.run_command(
        argv, env=_environment(), cwd=COURSE, deadline=deadline, max_output_bytes=limit
    )
    if receipt is not None:
        _write(receipt, asdict(result) | {"output": result.output.decode("utf-8", errors="replace")})
    if (
        result.status != "ok"
        or result.returncode != 0
        or not result.group_cleanup_signalled
        or not result.direct_child_reaped
    ):
        raise ValueError("Installer command did not complete cleanly")
    return result


def fresh_admission(job_id: str, deadline: float) -> Admission:
    """Verify live job metadata; the launcher separately proves process membership."""
    _target()
    fd = wheels._directory(COURSE, private=True)
    try:
        fs = os.fstatvfs(fd)
        unit = max(4096, fs.f_frsize or fs.f_bsize)
        if (
            not (4096 <= unit <= 65536)
            or unit & (unit - 1)
            or fs.f_bavail * fs.f_frsize < CEILING
            or fs.f_favail < 200_000
        ):
            raise ValueError("Insufficient or unsupported filesystem capacity")
    finally:
        os.close(fd)
    version = (
        _command([str(SCONTROL), "--version"], min(deadline, time.monotonic() + 15), limit=1024)
        .output.decode("ascii")
        .strip()
    )
    if version != "slurm 26.05.4":
        raise ValueError("Slurm version changed")
    job = _command(
        [str(SCONTROL), "show", "job", "-o", job_id], min(deadline, time.monotonic() + 15), limit=32_768
    ).output.decode("utf-8")
    quota = _command([str(QUOTA)], min(deadline, time.monotonic() + 15), limit=32_768).output.decode("utf-8")
    free, entries = quota_headroom(quota)
    if free < CEILING or entries < 200_000:
        raise ValueError("Insufficient conservative user quota")
    remaining = job_admission(job, job_id, socket.gethostname())
    return Admission(
        job_id, socket.gethostname(), remaining, free, entries, unit, time.monotonic(), job, quota
    )


def _charged(snapshot: runtime.AllocationSnapshot, unit: int) -> int:
    """Upper-bound per-entry rounding when the reviewed unit is larger.

    Both units are powers of two; each entry can need at most their difference
    beyond its measured allocation/rounded-size maximum. This also charges dirs
    and the expected link. It never subtracts observed allocated blocks.
    """
    if unit < snapshot.allocation_unit or unit % snapshot.allocation_unit:
        raise ValueError("Observed allocation unit exceeds reviewed bound")
    return snapshot.bytes + (unit - snapshot.allocation_unit) * snapshot.entries


def _bootstrap_reservation(path: Path, bootstrap: wheels.Wheel, unit: int, deadline: float) -> int:
    parent = wheels._directory(path.parent, private=True)
    try:
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as source:
            wheels._verify(source, bootstrap, deadline)
            with zipfile.ZipFile(source) as archive:
                _, reserved = install._extraction_layout(archive.infolist(), unit)
                return reserved + unit
    finally:
        os.close(parent)


def _verify_inputs(
    inputs: ReviewedInputs,
    expected_sha256: str,
    *,
    prepared_only: bool = False,
    job_id: str | None = None,
) -> None:
    unit = inputs.allocation_unit_upper_bound
    if type(unit) is not int or not 4096 <= unit <= 65536 or unit & (unit - 1):
        raise ValueError("Unsupported reviewed allocation unit")
    if set(inputs.files) != FILES or inputs.digest() != wheels._digest(expected_sha256):
        raise ValueError("Reviewed input binding mismatch")
    for name, digest in inputs.files.items():
        if hashlib.sha256(wheels._read(CHECKOUT / name)).hexdigest() != wheels._digest(digest):
            raise ValueError("Exported input changed")
    # Inspect bounded export paths; no .git, hidden import or extra empty trees.
    expected_dirs = {parent for name in FILES for parent in Path(name).parents} - {Path(".")}
    found: set[Path] = set()

    def inspect(directory: Path, parts: Path) -> None:
        with os.scandir(directory) as children:
            for child in children:
                relative = parts / child.name
                if relative not in expected_dirs and relative.as_posix() not in FILES:
                    raise ValueError("Unexplained export content")
                if child.is_symlink():
                    raise ValueError("Export directory link")
                found.add(relative)
                if relative in expected_dirs:
                    if not child.is_dir(follow_symlinks=False):
                        raise ValueError("Expected export directory")
                    inspect(Path(child.path), relative)

    inspect(CHECKOUT, Path("."))
    if found != expected_dirs | {Path(name) for name in FILES}:
        raise ValueError("Incomplete export")
    snapshot = runtime.course_allocation(COURSE, deadline=time.monotonic() + 15)
    if _charged(snapshot, inputs.allocation_unit_upper_bound) > (RESERVE if prepared_only else CEILING):
        raise ValueError("Course allocation exceeds reviewed phase bound")
    if prepared_only:
        expected_root = {"checkouts"} if job_id is None else {"checkouts", "logs"}
        if {p.name for p in COURSE.iterdir()} != expected_root or {
            p.name for p in (COURSE / "checkouts").iterdir()
        } != {"pilot"}:
            raise ValueError("Course root is not the exact reviewed preparation")
        if job_id is not None:
            if not re.fullmatch(r"[1-9][0-9]*", job_id):
                raise ValueError("Invalid launch log job ID")
            log_dir = COURSE / "logs"
            entries = list(log_dir.iterdir())
            if len(entries) != 1 or entries[0].name != f"cpu-{job_id}.log":
                raise ValueError("Course log directory contains unexpected entries")
            log = entries[0].lstat()
            if (
                not stat.S_ISREG(log.st_mode)
                or log.st_uid != os.getuid()
                or log.st_nlink != 1
                or log.st_mode & 0o022
                or log.st_size > MAX_LOG_BYTES
            ):
                raise ValueError("Launch log is unsafe or exceeds its bound")


def _write(path: Path, value: Any, *, limit: int = MAX_RECEIPT) -> None:
    data = (json.dumps(value, sort_keys=True) + "\n").encode()
    if len(data) > limit:
        raise ValueError("Receipt exceeds bound")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
        os.fchmod(stream.fileno(), 0o444)


def _venv_admission(deadline: float, receipt: Path) -> None:
    venv = COURSE / "venvs/inference"
    site = venv / "lib/python3.11/site-packages"
    fd = wheels._directory(site)
    try:
        if os.listdir(fd):
            raise ValueError("New target site-packages is not empty")
    finally:
        os.close(fd)
    config = wheels._read(venv / "pyvenv.cfg", 16_384).decode("utf-8")
    fields = {}
    for line in config.splitlines():
        key, separator, value = line.partition(" = ")
        if not separator or key in fields:
            raise ValueError("Malformed empty venv configuration")
        fields[key] = value
    if (
        fields.get("include-system-site-packages") != "false"
        or fields.get("version") != "3.11.9"
        or fields.get("home") != str(metadata.KNOWN_PYTHON.parent)
    ):
        raise ValueError("Unexpected empty venv configuration")
    code = "import json,sys,sysconfig; print(json.dumps({'prefix':sys.prefix,'version':list(sys.version_info[:3]),'paths':{k:sysconfig.get_path(k) for k in ('purelib','platlib','scripts','data')}}))"
    observed = json.loads(
        _command(
            [str(venv / "bin/python"), "-I", "-B", "-c", code], deadline, limit=8192, receipt=receipt
        ).output
    )
    expected = {
        "prefix": str(venv),
        "version": [3, 11, 9],
        "paths": {
            "purelib": str(site),
            "platlib": str(site),
            "scripts": str(venv / "bin"),
            "data": str(venv),
        },
    }
    if observed != expected:
        raise ValueError("Target venv scheme differs from reviewed layout")


def _worker(arguments: list[str]) -> None:
    """Private phase entry; parent supplies exact spec bytes and hard supervision."""
    _target()
    os.umask(0o077)
    if len(arguments) != 4 or arguments[2] not in {"stage", "extract", "layout", "inventory"}:
        raise ValueError("Unknown installer phase")
    spec_path, spec_hash, phase, attempt_name = arguments
    if (
        not re.fullmatch(r"attempt-[0-9a-f-]{36}", attempt_name)
        or Path(spec_path) != COURSE / attempt_name / "inputs.json"
    ):
        raise ValueError("Unexpected phase inputs")
    raw = wheels._read(Path(spec_path))
    if hashlib.sha256(raw).hexdigest() != wheels._digest(spec_hash):
        raise ValueError("Phase inputs changed")
    spec = json.loads(raw)
    inputs = ReviewedInputs(spec["files"], spec["allocation_unit_upper_bound"])
    _verify_inputs(inputs, spec["reviewed_sha256"])
    deadline = time.monotonic() + max(1, float(spec["phase_seconds"]))
    evidence = CHECKOUT / "records/compute/2026-11-07-wheel-admission"
    admitted = wheels.load_inventory(
        evidence,
        CHECKOUT / "requirements/inference.txt",
        manifest_sha256=inputs.files["records/compute/2026-11-07-wheel-admission/SHA256SUMS"],
    )
    bootstrap = install.load_bootstrap(
        CHECKOUT / "records/compute/2026-11-07-installer-bootstrap",
        CHECKOUT / "requirements/dev.txt",
        manifest_sha256=inputs.files["records/compute/2026-11-07-installer-bootstrap/SHA256SUMS"],
    )
    wheelhouse = COURSE / "staging/wheels"
    venv = COURSE / "venvs/inference"
    if phase == "stage":
        for wheel in (*admitted, bootstrap):
            snapshot = runtime.course_allocation(COURSE, deadline=deadline)
            unit = inputs.allocation_unit_upper_bound
            reserved = ((wheel.size + unit - 1) // unit + 1) * unit
            if _charged(snapshot, unit) + reserved + RESERVE > CEILING:
                raise ValueError("Staged wheel exceeds reviewed allocation bound")
            available = CEILING - RESERVE - snapshot.bytes + wheels.allocated_bytes(wheelhouse)
            wheels.stage_wheel(wheel, wheelhouse, deadline=deadline, max_allocated_bytes=available)
        result: Any = {"staged_wheels": len(admitted) + 1}
    elif phase == "extract":
        snapshot = runtime.course_allocation(COURSE, deadline=deadline)
        unit = inputs.allocation_unit_upper_bound
        reserved = _bootstrap_reservation(wheelhouse / bootstrap.filename, bootstrap, unit, deadline)
        if _charged(snapshot, unit) + reserved + RESERVE > CEILING:
            raise ValueError("Bootstrap exceeds reviewed allocation bound")
        available = CEILING - RESERVE - snapshot.bytes + wheels.allocated_bytes(COURSE / "staging")
        install.extract_bootstrap(
            wheelhouse / bootstrap.filename,
            bootstrap,
            COURSE / "staging/pip",
            deadline=deadline,
            max_allocated_bytes=available,
        )
        result = {"bootstrap": "pip26.3"}
    elif phase == "layout":
        snapshot = runtime.course_allocation(COURSE, deadline=deadline)
        estimate = layout.estimate_installation(
            [(wheelhouse / w.filename, w) for w in admitted],
            venv,
            allocation_unit=inputs.allocation_unit_upper_bound,
            deadline=deadline,
        )
        if (
            _charged(snapshot, inputs.allocation_unit_upper_bound) + estimate.additional_bytes + RESERVE
            > CEILING
            or snapshot.entries + estimate.additional_entries > 200_000
        ):
            raise ValueError("Installed peak exceeds course budget")
        result = {"existing": asdict(snapshot), "layout": asdict(estimate), "reserved_bytes": RESERVE}
    else:
        result = {
            "packages": [
                asdict(x)
                for x in install.installed_inventory(
                    venv / "lib/python3.11/site-packages",
                    CHECKOUT / "requirements/inference.txt",
                    lock_sha256=inputs.files["requirements/inference.txt"],
                    deadline=deadline,
                )
            ],
            "allocation": asdict(runtime.course_allocation(COURSE, deadline=deadline)),
            "base_python": platform.python_version(),
            "base_soabi": sysconfig.get_config_var("SOABI"),
            "base_libc": platform.libc_ver(),
            "runtime_verified": False,
        }
    _write(COURSE / attempt_name / f"{phase}.json", result, limit=26_000_000)
    print(json.dumps({"phase": phase, "recorded": True}))


def _run_prepared(inputs: ReviewedInputs, *, reviewed_sha256: str, job_id: str) -> Path:
    """Execute once only after external lead/transport admission, inside CPU job.

    Requires the exact minimal prepared export and no other course content.
    Writes remain within the course root. Failed attempts/outputs are retained;
    invoking again refuses the existing state. No model or target import follows
    pip, no caches are released for runtime, and no provisioning completion is
    inferred from package metadata alone.
    """
    _target()
    if not re.fullmatch(r"[1-9][0-9]*", job_id):
        raise ValueError("Invalid job ID")
    deadline = time.monotonic() + 1770
    _verify_inputs(inputs, reviewed_sha256, prepared_only=True, job_id=job_id)
    admission = fresh_admission(job_id, deadline)
    if admission.allocation_unit > inputs.allocation_unit_upper_bound:
        raise ValueError("Observed allocation unit exceeds reviewed bound")
    deadline = min(deadline, time.monotonic() + admission.remaining_seconds - 20)
    attempt = COURSE / f"attempt-{uuid.uuid4()}"
    os.mkdir(attempt, 0o700)
    _write(attempt / "admission.json", asdict(admission))
    spec = {
        "files": inputs.files,
        "allocation_unit_upper_bound": inputs.allocation_unit_upper_bound,
        "reviewed_sha256": reviewed_sha256,
        "phase_seconds": max(1, deadline - time.monotonic()),
    }
    _write(attempt / "inputs.json", spec)
    spec_hash = hashlib.sha256(wheels._read(attempt / "inputs.json")).hexdigest()
    try:
        for relative in (
            "home",
            "tmp",
            "cache",
            "cache/huggingface",
            "cache/torch",
            "cache/triton",
            "cache/vllm",
            "staging",
            "staging/wheels",
            "venvs",
        ):
            os.mkdir(COURSE / relative, 0o700)
        code = "import sys; sys.path.insert(0,sys.argv[1]); from scripts.slurm.pace_provision import _worker; _worker(sys.argv[2:])"

        def phase(name: str) -> None:
            # Same checkout/bytes remain exclusively owned throughout this attempt.
            _verify_inputs(inputs, reviewed_sha256)
            _command(
                [
                    str(metadata.KNOWN_PYTHON),
                    "-I",
                    "-S",
                    "-B",
                    "-c",
                    code,
                    str(CHECKOUT),
                    str(attempt / "inputs.json"),
                    spec_hash,
                    name,
                    attempt.name,
                ],
                deadline,
                receipt=attempt / f"{name}-command.json",
            )

        phase("stage")
        phase("extract")
        snapshot = runtime.course_allocation(COURSE, deadline=deadline)
        if (
            _charged(snapshot, inputs.allocation_unit_upper_bound) + 256_000_000 + RESERVE > CEILING
            or metadata.KNOWN_PYTHON.stat().st_size > 20_000_000
        ):
            raise ValueError("Insufficient empty-venv allowance")
        _command(
            [
                str(metadata.KNOWN_PYTHON),
                "-I",
                "-S",
                "-B",
                "-m",
                "venv",
                "--without-pip",
                "--copies",
                str(COURSE / "venvs/inference"),
            ],
            deadline,
            receipt=attempt / "venv-command.json",
        )
        _venv_admission(deadline, attempt / "venv-scheme.json")
        phase("layout")
        refreshed = fresh_admission(job_id, deadline)
        if refreshed.allocation_unit > inputs.allocation_unit_upper_bound:
            raise ValueError("Observed allocation unit exceeds reviewed bound")
        deadline = min(deadline, time.monotonic() + refreshed.remaining_seconds - 20)
        _write(attempt / "pre-pip-admission.json", asdict(refreshed))
        _command(
            [
                str(COURSE / "venvs/inference/bin/python"),
                "-I",
                "-B",
                str(COURSE / "staging/pip/pip/__pip-runner__.py"),
                "--isolated",
                "--disable-pip-version-check",
                "install",
                "--require-hashes",
                "--only-binary=:all:",
                "--no-deps",
                "--no-compile",
                "--no-cache-dir",
                "--no-index",
                "--find-links",
                str(COURSE / "staging/wheels"),
                "-r",
                str(CHECKOUT / "requirements/inference.txt"),
            ],
            deadline,
            receipt=attempt / "pip-command.json",
        )
        phase("inventory")
        _write(
            attempt / "outcome.json",
            {
                "status": "installed_inventory_recorded",
                "runtime_verified": False,
                "automatic_retry": False,
                "staging_retained": True,
            },
        )
    except BaseException as error:
        _write(
            attempt / "failure.json",
            {
                "status": "incomplete",
                "error_type": type(error).__name__,
                "automatic_retry": False,
                "next_action": "Lead reconciles retained course attempt and owned job before any further effects.",
            },
        )
        raise
    return attempt


def run_prepared(inputs: ReviewedInputs, *, reviewed_sha256: str, job_id: str) -> Path:
    """Use a private umask, restoring the caller's value on every exit.

    The reviewed launcher must establish this process's actual CPU-job/cgroup
    membership and whole-job time/resource enforcement. Matching scontrol job
    metadata on the same node does not establish that membership. This callable
    neither submits a job nor grants authority from a digest or environment var.
    The reviewed allocation-unit upper bound requires independent filesystem
    policy evidence; statvfs fragment size alone does not supply that proof.
    """
    previous = os.umask(0o077)
    try:
        return _run_prepared(inputs, reviewed_sha256=reviewed_sha256, job_id=job_id)
    finally:
        os.umask(previous)
