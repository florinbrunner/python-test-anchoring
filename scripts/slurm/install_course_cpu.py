"""Ordinary one-shot CPU installation; no SSH, submission, release or retry.

A separately reviewed manifest and owner-authenticated sbatch handoff supply
execution authority. The template is disabled. All package operations reuse the
reviewed wheel, bootstrap, layout and inventory primitives; no installed imports.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shlex
import socket
import time
import uuid
import zipfile
from dataclasses import asdict
from pathlib import Path
from typing import Any

from scripts.slurm import pace_home_quota as quota
from scripts.slurm import pace_install as install
from scripts.slurm import pace_layout as layout
from scripts.slurm import pace_metadata as metadata
from scripts.slurm import pace_provision as provision
from scripts.slurm import pace_runtime as runtime
from scripts.slurm import pace_wheels as wheels

COURSE = Path("/home/hice1/fbrunner3/python-test-anchoring")
ORIGINAL = "c79f0912-ff96-48b9-9d9d-8b9bd02ae9e0"
FAILED_SETUP = "e137eeb0-6d51-4c4e-85ba-e01711f12ac0"
FAILED_JOB = "6968124"
CEILING, RESERVE, ENTRIES = 20_000_000_000, 2_000_000_000, 200_000
MANIFEST = "records/compute/install-manifest.json"


def source_files(root: Path) -> dict[str, str]:
    names = {"requirements/dev.txt", "requirements/inference.txt"}
    names.update(
        f"scripts/slurm/{name}.py"
        for name in (
            "__init__",
            "install_course_cpu",
            "pace_home_quota",
            "pace_home",
            "pace_home_validation",
            "pace_storage_validation",
            "pace_storage",
            "pace_followup",
            "pace_install",
            "pace_wheels",
            "pace_layout",
            "pace_metadata",
            "pace_provision",
            "pace_runtime",
            "pace_trampoline",
        )
    )
    names.add("scripts/slurm/install_course_cpu.sbatch")
    for directory in ("2026-11-07-wheel-admission", "2026-11-07-installer-bootstrap"):
        names.update(str(p.relative_to(root)) for p in (root / "records/compute" / directory).iterdir())
    return {name: hashlib.sha256(wheels._read(root / name)).hexdigest() for name in sorted(names)}


def template(root: Path, attempt: str) -> dict[str, Any]:
    if str(uuid.UUID(attempt)) != attempt:
        raise ValueError("Invalid attempt UUID")
    return {
        "version": 1,
        "attempt": attempt,
        "execution_authorized": False,
        "expires_at": None,
        "files": source_files(root),
    }


def admit_manifest(root: Path, manifest: dict[str, Any]) -> str:
    if set(manifest) != {"version", "attempt", "execution_authorized", "expires_at", "files"} or (
        type(manifest["version"]) is not int or manifest["version"] != 1
    ):
        raise ValueError("Unsupported installation manifest")
    attempt = manifest["attempt"]
    if not isinstance(attempt, str) or str(uuid.UUID(attempt)) != attempt:
        raise ValueError("Invalid attempt UUID")
    if manifest["execution_authorized"] is not True:
        raise ValueError("Installation manifest is not authorized")
    expires = manifest["expires_at"]
    if type(expires) is not int or not time.time() < expires <= 2**63 - 1:
        raise ValueError("Installation authorization is expired or malformed")
    if root != COURSE / "checkouts" / f"install-{attempt}" or root.resolve() != root:
        raise ValueError("Unexpected immutable installation checkout")
    if manifest["files"] != source_files(root):
        raise ValueError("Reviewed source or inputs changed")
    expected = {Path(name) for name in manifest["files"]} | {Path(MANIFEST)}
    directories = {parent for name in expected for parent in name.parents} - {Path(".")}
    seen: set[Path] = set()
    for parent, children, files in os.walk(root, followlinks=False):
        for name in (*children, *files):
            path = Path(parent) / name
            relative = path.relative_to(root)
            if path.is_symlink() or relative not in expected | directories:
                raise ValueError("Unexplained installation source content")
            seen.add(relative)
            if len(seen) > 1000:
                raise ValueError("Installation source exceeds bound")
    if seen != expected | directories:
        raise ValueError("Incomplete installation source")
    return attempt


def admit_tree(root: Path, attempt: str, job_id: str) -> Path:
    """Allow only this checkout, the known original export/journals and this job's logs."""
    if {p.name for p in COURSE.iterdir()} != {"checkouts", "logs"}:
        raise ValueError("Unexplained course content or prior installation targets")
    if {p.name for p in (COURSE / "checkouts").iterdir()} != {"pilot", f"install-{FAILED_SETUP}", root.name}:
        raise ValueError("Unexplained checkout content")
    log = COURSE / "logs" / f"install-{attempt}"
    if {p.name for p in (COURSE / "logs").iterdir()} != {
        f"launch-intent-{ORIGINAL}.json",
        f"launch-{ORIGINAL}",
        f"install-{FAILED_SETUP}",
        log.name,
    } or {p.name for p in log.iterdir()} - {
        f"{job_id}.out",
        f"{job_id}.err",
        "sbatch-response.txt",
        "sbatch.stderr",
    }:
        raise ValueError("Unexplained log content")
    previous = COURSE / "logs" / f"install-{FAILED_SETUP}"
    if {p.name for p in previous.iterdir()} != {
        f"{FAILED_JOB}.out",
        f"{FAILED_JOB}.err",
        "sbatch-response.txt",
        "sbatch.stderr",
    } or wheels._read(previous / "sbatch-response.txt").strip() != f"{FAILED_JOB};ice-slurm".encode():
        raise ValueError("Retained failed setup differs from its observed job")
    runtime.course_allocation(COURSE, deadline=time.monotonic() + 15)
    return COURSE / f"attempt-{attempt}"


class Installer:
    def __init__(self, root: Path, manifest: dict[str, Any]) -> None:
        provision._target()
        self.root = root
        self.manifest = manifest
        self.attempt_id = admit_manifest(root, manifest)
        self.job = os.environ.get("SLURM_JOB_ID", "")
        if not re.fullmatch(r"[1-9][0-9]*", self.job):
            raise ValueError("Installation requires its actual Slurm job")
        self.deadline = time.monotonic() + min(1770, manifest["expires_at"] - time.time())
        self.attempt = admit_tree(root, self.attempt_id, self.job)
        self.command_index = 0
        self.environment = {
            "PATH": "/usr/bin:/bin",
            "LC_ALL": "C",
            "TZ": "UTC",
            "HOME": str(COURSE / "home"),
            "TMPDIR": str(COURSE / "tmp"),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            "PIP_CONFIG_FILE": "/dev/null",
        }
        self.validate_job()

    def write(self, name: str, value: Any) -> None:
        data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
        if len(data) > 10_000_000:
            raise ValueError("Installation record exceeds bound")
        with (self.attempt / name).open("xb") as stream:
            stream.write(data)

    def command(self, argv: list[str], *, limit: int = 1_000_000, seconds: int = 60) -> str:
        result = runtime.run_command(
            argv,
            env=self.environment,
            cwd=COURSE,
            deadline=min(self.deadline, time.monotonic() + seconds),
            max_output_bytes=limit,
        )
        if self.attempt.exists():
            self.command_index += 1
            self.write(
                f"command-{self.command_index:03d}.json",
                asdict(result) | {"argv": argv, "output": result.output.decode("utf-8", "replace")},
            )
        if (
            result.status != "ok"
            or result.returncode != 0
            or not (result.direct_child_reaped and result.group_cleanup_signalled)
        ):
            raise ValueError("Installation command failed; retained output requires reconciliation")
        return result.output.decode("utf-8")

    def validate_job(self) -> None:
        if (
            self.command([str(provision.SCONTROL), "--version"], limit=1024, seconds=10).strip()
            != "slurm 26.05.4"
        ):
            raise ValueError("Slurm version changed")
        text = self.command([str(provision.SCONTROL), "show", "job", "-o", self.job], limit=32768, seconds=15)
        remaining = provision.job_admission(text, self.job, socket.gethostname())
        fields = dict(p.split("=", 1) for p in shlex.split(text) if "=" in p)
        if (
            fields.get("JobName") != f"team18-install-{self.attempt_id[:12]}"
            or os.environ.get("SLURM_CLUSTER_NAME") != "ice-slurm"
        ):
            raise ValueError("Unexpected installation job name or cluster")
        # This is trusted CPU provisioning launched by the reviewed batch script.
        # Actual Slurm identity/resources above are sufficient; Linux cgroup path
        # spelling is site-specific and is not proof of generated-code isolation.
        self.deadline = min(self.deadline, time.monotonic() + remaining - 20)

    def capacity(self, additional: int, entries: int) -> tuple[int, int]:
        """Measure U, additional A and unconsumed R once; no aggregate quota guarantee."""
        if time.time() >= self.manifest["expires_at"]:
            raise ValueError("Installation authorization expired")
        wheels._deadline(self.deadline)
        self.validate_job()
        snapshot = runtime.course_allocation(COURSE, deadline=min(self.deadline, time.monotonic() + 15))
        reserved = sum(
            runtime.course_allocation(p, deadline=min(self.deadline, time.monotonic() + 15)).bytes
            for p in (COURSE / "checkouts", COURSE / "logs", self.attempt)
            if p.exists()
        )
        if reserved > RESERVE:
            raise ValueError("Checkout, logs and records exhausted their reserve")
        reserve = RESERVE - reserved
        required = additional + reserve
        if snapshot.bytes + required > CEILING or snapshot.entries + entries > ENTRIES:
            raise ValueError("Remaining installation exceeds course budget")
        parent_fd = wheels._directory(COURSE.parent, private=True)
        try:
            mount = quota.home.mount_for_fd(parent_fd)
        finally:
            os.close(parent_fd)
        if (
            mount["status"] != "ok"
            or mount["record"]["filesystem_type"] != "nfs4"
            or (
                mount["record"]["source"] != quota.SOURCE
                or mount["record"]["mountpoint"] != str(COURSE.parent)
                or "rw" not in mount["mount_options"]
                or "noexec" in mount["mount_options"]
            )
        ):
            raise ValueError("Home mount changed or disallows the reviewed installation")
        tool = Path("/usr/bin/quota")
        if not metadata.trusted_executable(tool):
            raise ValueError("Untrusted native quota tool")
        version = self.command([str(tool), "--version"], limit=4096, seconds=5)
        raw = self.command(
            [str(tool), "-u", "-v", "-w", "-f", "--", str(COURSE.parent)], limit=4096, seconds=15
        )
        free, files, soft, hard = quota.native_headroom(
            raw, version=version, source=quota.SOURCE, uid=os.getuid()
        )
        fs = os.statvfs(COURSE)
        if required > min(free, fs.f_bavail * fs.f_frsize) or entries > min(soft - files, fs.f_favail):
            raise ValueError("Insufficient fresh native quota or filesystem headroom")
        # Native RPC file maxima are nominal values, not reserved usable capacity.
        if self.attempt.exists():
            self.write(
                f"capacity-{self.command_index:03d}.json",
                {
                    "existing": asdict(snapshot),
                    "additional_bytes": additional,
                    "additional_entries": entries,
                    "unconsumed_reserve_bytes": reserve,
                    "quota_text": raw,
                    "quota_version": version,
                    "native_nominal_bytes": free,
                    "native_file_soft": soft,
                    "native_file_hard": hard,
                    "non_atomic_estimate": True,
                },
            )
        return snapshot.allocation_unit, CEILING - snapshot.bytes - reserve

    def run(self) -> None:
        evidence = self.root / "records/compute"
        inputs = self.manifest["files"]
        admitted = wheels.load_inventory(
            evidence / "2026-11-07-wheel-admission",
            self.root / "requirements/inference.txt",
            manifest_sha256=inputs["records/compute/2026-11-07-wheel-admission/SHA256SUMS"],
        )
        bootstrap = install.load_bootstrap(
            evidence / "2026-11-07-installer-bootstrap",
            self.root / "requirements/dev.txt",
            manifest_sha256=inputs["records/compute/2026-11-07-installer-bootstrap/SHA256SUMS"],
        )
        unit, _ = self.capacity(
            sum(((w.size + 65535) // 65536 + 1) * 65536 for w in (*admitted, bootstrap)) + 256_000_000, 1000
        )
        self.attempt.mkdir(mode=0o700)
        self.write("manifest.json", self.manifest)
        try:
            for name in ("home", "tmp", "staging", "staging/wheels", "venvs"):
                (COURSE / name).mkdir(mode=0o700)
            wheelhouse = COURSE / "staging/wheels"
            stage_bytes = sum(((item.size + unit - 1) // unit + 1) * unit for item in (*admitted, bootstrap))
            self.capacity(stage_bytes, 199)
            for item in (*admitted, bootstrap):
                wheels.stage_wheel(
                    item,
                    wheelhouse,
                    deadline=self.deadline,
                    max_allocated_bytes=wheels.allocated_bytes(wheelhouse)
                    + ((item.size + unit - 1) // unit + 1) * unit,
                )
            with zipfile.ZipFile(wheelhouse / bootstrap.filename) as archive:
                directories, bootstrap_bytes = install._extraction_layout(archive.infolist(), unit)
            bootstrap_bytes += unit
            self.capacity(bootstrap_bytes, bootstrap.entries + len(directories) + 1)
            install.extract_bootstrap(
                wheelhouse / bootstrap.filename,
                bootstrap,
                COURSE / "staging/pip",
                deadline=self.deadline,
                max_allocated_bytes=wheels.allocated_bytes(COURSE / "staging") + bootstrap_bytes,
            )
            self.capacity(256_000_000, 16)
            if metadata.KNOWN_PYTHON.stat().st_size > 20_000_000:
                raise ValueError("Base interpreter exceeds empty-venv estimate")
            venv = COURSE / "venvs/inference"
            self.command(
                [
                    str(metadata.KNOWN_PYTHON),
                    "-I",
                    "-S",
                    "-B",
                    "-m",
                    "venv",
                    "--without-pip",
                    "--copies",
                    str(venv),
                ]
            )
            scheme = self.command(
                [
                    str(venv / "bin/python"),
                    "-I",
                    "-B",
                    "-c",
                    'import json,sys,sysconfig;print(json.dumps({"prefix":sys.prefix,"paths":sysconfig.get_paths(),"version":list(sys.version_info[:3])}))',
                ]
            )
            observed = json.loads(scheme)
            if (
                observed["prefix"] != str(venv)
                or observed["version"] != [3, 11, 9]
                or any(
                    observed["paths"].get(key) != str(path)
                    for key, path in {
                        "purelib": venv / "lib/python3.11/site-packages",
                        "platlib": venv / "lib/python3.11/site-packages",
                        "scripts": venv / "bin",
                        "data": venv,
                    }.items()
                )
            ):
                raise ValueError("Unexpected empty venv scheme")
            estimate = layout.estimate_installation(
                [(wheelhouse / w.filename, w) for w in admitted],
                venv,
                allocation_unit=unit,
                deadline=self.deadline,
            )
            self.write("layout.json", asdict(estimate))
            self.capacity(estimate.additional_bytes, estimate.additional_entries + 100)
            self.command(
                [
                    str(venv / "bin/python"),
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
                    str(wheelhouse),
                    "-r",
                    str(self.root / "requirements/inference.txt"),
                ],
                seconds=1500,
            )
            inventory = install.installed_inventory(
                venv / "lib/python3.11/site-packages",
                self.root / "requirements/inference.txt",
                lock_sha256=inputs["requirements/inference.txt"],
                deadline=self.deadline,
            )
            self.write("inventory.json", [asdict(item) for item in inventory])
            self.capacity(0, 0)
            self.write(
                "outcome.json",
                {
                    "status": "installed_inventory_recorded",
                    "runtime_verified": False,
                    "automatic_retry": False,
                    "job_id": self.job,
                    "node": socket.gethostname(),
                    "python": platform.python_version(),
                    "glibc": platform.libc_ver(),
                },
            )
        except BaseException as error:
            self.write(
                "failure.json",
                {"status": "incomplete", "error_type": type(error).__name__, "automatic_retry": False},
            )
            raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("template", "run"))
    parser.add_argument("--attempt")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--manifest-sha256")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    if args.action == "template":
        print(json.dumps(template(root, args.attempt or str(uuid.uuid4())), indent=2, sort_keys=True))
        return
    if args.manifest != root / MANIFEST or not re.fullmatch("[a-f0-9]{64}", args.manifest_sha256 or ""):
        raise ValueError("Expected reviewed manifest path and SHA256")
    raw = wheels._read(args.manifest)
    if hashlib.sha256(raw).hexdigest() != args.manifest_sha256:
        raise ValueError("Reviewed manifest changed")
    previous = os.umask(0o077)
    try:
        Installer(root, json.loads(raw)).run()
    finally:
        os.umask(previous)


if __name__ == "__main__":
    main()
