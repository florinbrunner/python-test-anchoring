"""Bounded Docker lifecycle for one immutable trusted probe; never accepts source.

This establishes engineering evidence, not permission to execute generated suites.
Docker exit and cleanup observations cannot authenticate arbitrary pytest reports.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import math
import os
import re
import selectors
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .framing import MAX_FRAME_BYTES
from .preflight import _read_json, assess

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / "config/sandbox"
COMMON_INPUTS = {
    "config/sandbox/Dockerfile",
    "config/sandbox/probe.py",
    "requirements/sandbox.txt",
    "config/sandbox/toy_runner.py",
    "config/sandbox/toy_suite.py.txt",
}
BUILD_INPUTS = COMMON_INPUTS | {"config/sandbox/toy_reference.py.txt"}
LABEL = "org.gatech.team18.task=T002"
MEMORY = 268_435_456
TMPFS = "rw,noexec,nosuid,nodev,size=16777216,mode=1777"
OUTPUT_LIMIT = 65_536
PROBE_ENV = {
    "PATH": "/usr/local/bin:/usr/bin:/bin",
    "LANG": "C.UTF-8",
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
}
IMAGE_ENV = {
    "PATH": PROBE_ENV["PATH"],
    "LANG": "C.UTF-8",
    "GPG_KEY": "",
    "PYTHON_SHA256": "",
    "PYTHON_VERSION": "3.12.16",
}
COMMAND = [
    "-i",
    *(f"{k}={v}" for k, v in PROBE_ENV.items()),
    "/usr/local/bin/python",
    "-I",
    "-B",
    "/opt/team18/probe.py",
]
BOUNDARY_CASES = (
    "collection_timeout",
    "output_limit",
    "memory_limit",
    "tmpfs_limit",
    "network_denied",
    "process_denied",
    "state_write",
    "state_fresh",
    "abnormal_zero",
    "plugin_report_spoof",
)
BOUNDARY_INPUTS = {
    "config/sandbox/boundary.Dockerfile",
    "config/sandbox/boundary_runner.py",
    "config/sandbox/probe.py",
    "requirements/sandbox.txt",
}
FIXED_MODES = {"probe", "bug-probe", "toy-reference", "toy-bug", "boundary-probe"} | {
    f"boundary-{case}" for case in BOUNDARY_CASES
}


def fixed_command(mode: str) -> list[str]:
    """Resolve only reviewed built-in entrypoints; never accept a caller command."""
    if mode not in FIXED_MODES:
        raise ValueError("unsupported_fixed_mode")
    if mode.startswith("boundary-") and mode != "boundary-probe":
        return [*COMMAND[:-1], "/opt/team18/boundary_runner.py", mode.removeprefix("boundary-")]
    return [*COMMAND[:-1], "/opt/team18/toy_runner.py"] if mode.startswith("toy-") else COMMAND


@dataclass(frozen=True)
class Capture:
    """Bounded client I/O; pipe delivery and exit do not prove container receipt."""

    output: bytes
    returncode: int
    timed_out: bool
    overflow: bool
    input_requested: int = 0
    input_written: int = 0
    input_complete: bool = True
    input_error: str | None = None
    client_reaped: bool = True


def capture(
    arguments: list[str],
    *,
    env: dict[str, str],
    seconds: float = 10,
    input_data: bytes | None = None,
    stop_before_reap: Callable[[], None] | None = None,
) -> Capture:
    """Concurrently send bounded inert bytes and capture at most 64 KiB.

    ``arguments`` and ``env`` must remain trusted caller constants, never model
    output. Existing fixed launcher modes supply no input. A successful pipe write
    is not a consumption acknowledgement. Incomplete delivery is infrastructure
    evidence, not a model failure. Production input requires separate runtime review.
    """
    if input_data is not None and (type(input_data) is not bytes or len(input_data) > MAX_FRAME_BYTES):
        raise ValueError("bounded immutable input bytes required")
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds):
        raise ValueError("finite positive wall limit required")
    if seconds <= 0 or seconds > 10:
        raise ValueError("wall limit must be in (0, 10] seconds")
    deadline = time.monotonic() + seconds
    output = bytearray()
    requested = len(input_data) if input_data is not None else 0
    written = 0
    input_error: str | None = None
    timed_out = overflow = False
    process = subprocess.Popen(
        arguments,
        stdin=subprocess.PIPE if input_data is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
        bufsize=0,
    )
    assert process.stdout is not None
    try:
        with selectors.DefaultSelector() as selector:
            os.set_blocking(process.stdout.fileno(), False)
            selector.register(process.stdout, selectors.EVENT_READ)
            if process.stdin is not None:
                if requested:
                    os.set_blocking(process.stdin.fileno(), False)
                    selector.register(process.stdin, selectors.EVENT_WRITE)
                else:
                    process.stdin.close()
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    timed_out = True
                    break
                for key, events in selector.select(remaining):
                    if time.monotonic() >= deadline:
                        timed_out = True
                        break
                    if events & selectors.EVENT_READ:
                        try:
                            chunk = os.read(key.fd, min(4096, OUTPUT_LIMIT + 1 - len(output)))
                        except (BlockingIOError, InterruptedError):
                            continue
                        if not chunk:
                            selector.unregister(key.fileobj)
                        else:
                            output.extend(chunk)
                            if len(output) > OUTPUT_LIMIT:
                                overflow = True
                                break
                    if events & selectors.EVENT_WRITE:
                        assert input_data is not None and process.stdin is not None
                        try:
                            amount = os.write(key.fd, input_data[written : written + 4096])
                        except (BlockingIOError, InterruptedError):
                            continue
                        except BrokenPipeError:
                            input_error = "broken_pipe"
                            break
                        except OSError:
                            input_error = "input_write_error"
                            break
                        if amount <= 0:
                            input_error = "zero_byte_write"
                            break
                        written += amount
                        if written == requested:
                            selector.unregister(key.fileobj)
                            process.stdin.close()
                if timed_out or overflow or input_error:
                    break
        if not timed_out and not overflow and input_error is None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
            else:
                try:
                    process.wait(timeout=remaining)
                except subprocess.TimeoutExpired:
                    timed_out = True
    finally:
        # Stop the container before potentially slow/unreliable client reaping.
        # Never enter Popen.__exit__, whose unconditional wait has no deadline.
        try:
            if stop_before_reap is not None and (timed_out or overflow or input_error or sys.exc_info()[0]):
                stop_before_reap()
        finally:
            if process.stdin is not None:
                process.stdin.close()
            if process.poll() is None:
                process.kill()
            client_reaped = True
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                client_reaped = False
            finally:
                if process.stdout is not None:
                    process.stdout.close()
    return Capture(
        bytes(output[:OUTPUT_LIMIT]),
        process.returncode if process.returncode is not None else -1,
        timed_out,
        overflow,
        requested,
        written,
        written == requested,
        input_error,
        client_reaped,
    )


def create_arguments(image: str, name: str, run: str, profile: Path, mode: str = "probe") -> list[str]:
    """Fixed policy; no caller program, environment, mount or runtime override."""
    return [
        "create",
        "--pull=never",
        f"--name={name}",
        f"--label={LABEL}",
        f"--label=org.gatech.team18.run={run}",
        "--cpus=1",
        f"--memory={MEMORY}",
        f"--memory-swap={MEMORY}",
        "--pids-limit=32",
        "--read-only",
        f"--tmpfs=/tmp:{TMPFS}",
        "--ipc=none",
        "--network=none",
        "--user=65532:65532",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        f"--security-opt=seccomp={profile}",
        "--log-driver=none",
        "--restart=no",
        "--ulimit=nofile=64:64",
        "--ulimit=core=0:0",
        "--entrypoint=/usr/bin/env",
        image,
        *fixed_command(mode),
    ]


def verify_created(
    item: dict[str, Any], *, image: str, name: str, run: str, profile: dict[str, Any], mode: str = "probe"
) -> None:
    """Reject Docker defaults or injected configuration before any process starts."""
    host, config = item["HostConfig"], item["Config"]
    expected = {
        "NanoCpus": 1_000_000_000,
        "Memory": MEMORY,
        "MemorySwap": MEMORY,
        "PidsLimit": 32,
        "ReadonlyRootfs": True,
        "NetworkMode": "none",
        "IpcMode": "none",
        "Privileged": False,
        "CapDrop": ["ALL"],
        "Tmpfs": {"/tmp": TMPFS},
        "LogConfig": {"Type": "none", "Config": {}},
    }
    for key, value in expected.items():
        if host.get(key) != value:
            raise ValueError(f"unexpected_container_{key}")
    for key in (
        "Binds",
        "Mounts",
        "Devices",
        "DeviceRequests",
        "CapAdd",
        "PortBindings",
        "Links",
        "VolumesFrom",
        "ExtraHosts",
    ):
        if host.get(key):
            raise ValueError(f"unexpected_container_{key}")
    if host.get("PidMode") or host.get("UsernsMode") or host.get("UTSMode"):
        raise ValueError("unexpected_shared_namespace")
    if host["RestartPolicy"]["Name"] != "no" or item["Mounts"]:
        raise ValueError("unexpected_restart_or_mount")
    if sorted(host["Ulimits"], key=lambda limit: limit["Name"]) != [
        {"Name": "core", "Hard": 0, "Soft": 0},
        {"Name": "nofile", "Hard": 64, "Soft": 64},
    ]:
        raise ValueError("unexpected_ulimits")
    security = host["SecurityOpt"]
    if len(security) != 2 or "no-new-privileges:true" not in security:
        raise ValueError("unexpected_security_options")
    applied = next(option.removeprefix("seccomp=") for option in security if option.startswith("seccomp="))
    if json.loads(applied) != profile:
        raise ValueError("unexpected_seccomp_profile")
    env = dict(pair.split("=", 1) for pair in config["Env"])
    if env != IMAGE_ENV or len(config["Env"]) != len(IMAGE_ENV):
        raise ValueError("unexpected_container_environment")
    if (
        item["Image"] != image
        or item["Name"] != f"/{name}"
        or config["User"] != "65532:65532"
        or config["Entrypoint"] != ["/usr/bin/env"]
        or config["Cmd"] != fixed_command(mode)
        or config["WorkingDir"] != "/tmp"
        or config.get("Volumes")
        or config.get("Healthcheck")
        or config["Labels"].get("org.gatech.team18.task") != "T002"
        or config["Labels"].get("org.gatech.team18.run") != run
        or item["State"]["Status"] != "created"
    ):
        raise ValueError("unexpected_container_identity")


def verify_probe(item: dict[str, Any]) -> None:
    """Validate observations from the fixed trusted image only, never from a suite."""
    expected = {
        "kind": "trusted_boundary_probe_v1",
        "python": "3.12.16",
        "uid": 65532,
        "gid": 65532,
        "cap_effective": "0000000000000000",
        "no_new_privileges": "1",
        "seccomp": "2",
        "limits": {
            "memory.max": str(MEMORY),
            "memory.swap.max": "0",
            "pids.max": "32",
            "cpu.max": "100000 100000",
        },
        "tmp_bytes": 16_777_216,
        "fresh_tmp": True,
        "tmp_roundtrip": True,
        "root_write_denied": True,
        "socket_denied": True,
        "active_nonloopback_interfaces": [],
        "ipv4_routes": [],
        "dev_writable": False,
        "environment": PROBE_ENV,
        "host_paths_absent": True,
    }
    for key, value in expected.items():
        if item.get(key) != value:
            raise ValueError(f"probe_mismatch_{key}")
    mounts = item["mounts"]
    if "ro" not in mounts["/"]["options"].split(",") or "/dev/shm" in mounts:
        raise ValueError("probe_mount_mismatch")
    if mounts["/tmp"]["filesystem"] != "tmpfs" or not {"rw", "noexec", "nosuid", "nodev"}.issubset(
        mounts["/tmp"]["options"].split(",")
    ):
        raise ValueError("probe_tmpfs_mismatch")


def _run_fixed(mode: str) -> dict[str, Any]:
    """Run a reviewed built-in entrypoint, serially across this repository's worktrees."""
    fixed_command(mode)
    is_bug = mode in {"bug-probe", "toy-bug"}
    boundary_image = mode.startswith("boundary-")
    boundary_case = boundary_image and mode != "boundary-probe"
    evidence: dict[str, Any] = {
        "execution_enabled": False,
        "evidence_type": "trusted toy execution" if mode.startswith("toy-") else "trusted boundary probe",
        "boundary_verified": False,
        "cleanup_confirmed": False,
    }
    # Common Git directory makes this lock shared by all isolated worktrees.
    git_dir = Path(
        subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=ROOT, text=True).strip()
    )
    if not git_dir.is_absolute():
        git_dir = ROOT / git_dir
    with (
        (git_dir / "team18-sandbox.lock").open("a") as lock,
        tempfile.TemporaryDirectory(prefix="team18-docker-") as temporary,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        context = _read_json(["context", "inspect", "desktop-linux"])
        endpoint = context[0]["Endpoints"]["docker"]["Host"]
        if not isinstance(endpoint, str) or not endpoint.startswith("unix:///"):
            raise ValueError("local_desktop_context_required")
        binary = shutil.which("docker")
        if binary is None:
            raise ValueError("docker_unavailable")
        env = {"PATH": os.defpath, "HOME": temporary}
        base = [binary, "--config", temporary, "--host", endpoint]

        def command(arguments: list[str]) -> bytes:
            result = capture([*base, *arguments], env=env)
            if result.returncode or result.timed_out or result.overflow:
                raise ValueError("docker_control_failed")
            return result.output

        def metadata(arguments: list[str]) -> Any:
            return json.loads(command(arguments))

        server = metadata(["version", "--format", "{{json .Server}}"])
        security = metadata(["info", "--format", "{{json .SecurityOptions}}"])
        if assess(server, security)["blockers"] != [
            "no implemented and independently verified execution backend"
        ]:
            raise ValueError("runtime_preflight_blocked")
        if command(["ps", "-aq", "--filter", f"label={LABEL}"]).strip():
            raise ValueError("another_course_container_exists")
        manifest_name = (
            "boundary-image.json" if boundary_image else ("toy-bug-image.json" if is_bug else "image.json")
        )
        manifest = json.loads((CONFIG / manifest_name).read_text())
        expected_inputs = (
            BOUNDARY_INPUTS
            if boundary_image
            else COMMON_INPUTS | {f"config/sandbox/toy_{'bug' if is_bug else 'reference'}.py.txt"}
        )
        if set(manifest["inputs_sha256"]) != expected_inputs:
            raise ValueError("image_build_input_set_changed")
        for path, expected_digest in manifest["inputs_sha256"].items():
            if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != expected_digest:
                raise ValueError("image_build_inputs_changed")
        image = manifest["image_id"]
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
            raise ValueError("immutable_image_required")
        image_metadata = metadata(["image", "inspect", image])[0]
        if image_metadata["Id"] != image or image_metadata["Architecture"] != "arm64":
            raise ValueError("image_identity_mismatch")
        profile_bytes = (CONFIG / "seccomp.json").read_bytes()
        profile = json.loads(profile_bytes)
        # Copy reviewed bytes to a private path so create and comparison use the same profile.
        profile_path = Path(temporary) / "seccomp.json"
        profile_path.write_bytes(profile_bytes)
        evidence.update(
            {
                "image_id": image,
                "profile_sha256": hashlib.sha256(profile_bytes).hexdigest(),
                "server_engine": server["Version"],
                "server_platform": server["Platform"]["Name"],
                "build_inputs_sha256": manifest["inputs_sha256"],
            }
        )
        run = uuid.uuid4().hex
        name = f"course-t002-{run}"
        container = ""
        removed = False
        attached_result: Capture | None = None
        try:
            candidate = command(create_arguments(image, name, run, profile_path, mode)).decode().strip()
            if re.fullmatch(r"[0-9a-f]{64}", candidate) is None:
                raise ValueError("invalid_container_identity")
            container = candidate
            evidence["container_id"] = container
            created = metadata(["inspect", container])[0]
            if created["Id"] != container:
                raise ValueError("container_identity_mismatch")
            verify_created(created, image=image, name=name, run=run, profile=profile, mode=mode)
            evidence["configuration_verified"] = True
            started = time.monotonic()
            result = capture([*base, "start", "--attach", container], env=env)
            attached_result = result
            evidence["elapsed_seconds"] = round(time.monotonic() - started, 3)
            evidence["capture"] = {k: v for k, v in asdict(result).items() if k != "output"}
            if boundary_case:
                evidence["evidence_type"] = "fixed adversarial engineering observation; never a model outcome"
                evidence["case"] = mode.removeprefix("boundary-")
                wall_remaining = 10 - (time.monotonic() - started)
                if result.timed_out or result.overflow or wall_remaining <= 0:
                    command(["rm", "--force", container])
                    removed = True
                    evidence["outer_disposition"] = "removed_at_limit"
                    # Removal proves stop, not an exit code or absence of an OOM event.
                    evidence["outer_state"] = {"Status": "removed", "ExitCode": None, "OOMKilled": None}
                else:
                    # Attach completion can also mean connection loss. A small query
                    # inside the remaining budget must prove the exact process exited.
                    inspected = capture(
                        [*base, "inspect", container], env=env, seconds=min(0.25, wall_remaining)
                    )
                    if (
                        inspected.returncode
                        or inspected.timed_out
                        or inspected.overflow
                        or time.monotonic() - started >= 10
                    ):
                        raise ValueError("boundary_exit_inspection_failed")
                    state = json.loads(inspected.output)[0]
                    if (
                        state["Id"] != container
                        or state["State"]["Running"]
                        or state["State"]["Pid"] != 0
                        or state["State"]["Status"] != "exited"
                        or state["State"]["Error"]
                    ):
                        raise ValueError("boundary_outer_exit_unconfirmed")
                    evidence["outer_disposition"] = "observed_exited"
                    evidence["outer_state"] = {
                        key: state["State"][key]
                        for key in ("Status", "ExitCode", "OOMKilled", "StartedAt", "FinishedAt")
                    }
                evidence["outer_observed"] = True
                # The finally block still removes this exact ID and verifies absence.
                return evidence
            if result.timed_out or result.overflow or result.returncode:
                # Kill the owned container immediately, before any slow inspect/list call.
                command(["rm", "--force", container])
                removed = True
                raise ValueError("probe_attach_failed_or_limit")
            evidence["probe_output"] = result.output.decode("utf-8", errors="replace")
            state = metadata(["inspect", container])[0]
            if (
                state["Id"] != container
                or state["State"]["Running"]
                or state["State"]["ExitCode"] != 0
                or state["State"]["OOMKilled"]
                or state["State"]["Error"]
                or result.returncode
                or result.timed_out
                or result.overflow
            ):
                raise ValueError("probe_did_not_complete")
            report = json.loads(result.output)
            probe = report["boundary"] if mode.startswith("toy-") else report
            evidence["probe"] = probe
            verify_probe(probe)
            if mode.startswith("toy-"):
                evidence["trusted_toy_report"] = report
            del evidence["probe_output"]
            evidence["boundary_verified"] = True
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            StopIteration,
            subprocess.SubprocessError,
        ) as error:
            evidence["reason"] = str(error) if isinstance(error, ValueError) else "observer_failure"
        finally:
            # If create failed after daemon acceptance, recover by exact unique name and labels.
            identity_resolved = bool(container)
            try:
                if container:
                    if not removed:
                        command(["rm", "--force", container])
                    remaining = command(["ps", "-aq", "--no-trunc", "--filter", f"id={container}"])
                else:
                    matches = (
                        command(
                            [
                                "ps",
                                "-aq",
                                "--no-trunc",
                                "--filter",
                                f"name=^/{name}$",
                                "--filter",
                                f"label=org.gatech.team18.run={run}",
                                "--filter",
                                f"label={LABEL}",
                            ]
                        )
                        .decode()
                        .split()
                    )
                    for owned in matches:
                        if re.fullmatch(r"[0-9a-f]{64}", owned) is None:
                            raise ValueError("cleanup_identity_mismatch")
                        recovered = metadata(["inspect", owned])[0]
                        if (
                            recovered["Name"] != f"/{name}"
                            or recovered["Config"]["Labels"].get("org.gatech.team18.run") != run
                            or recovered["Config"]["Labels"].get("org.gatech.team18.task") != "T002"
                        ):
                            raise ValueError("cleanup_identity_mismatch")
                        command(["rm", "--force", owned])
                        if command(["ps", "-aq", "--no-trunc", "--filter", f"id={owned}"]).strip():
                            raise ValueError("cleanup_unconfirmed")
                        identity_resolved = True
                    remaining = command(["ps", "-aq", "--no-trunc", "--filter", f"name=^/{name}$"])
                # An empty listing cannot rule out a delayed server-side create.
                evidence["cleanup_confirmed"] = identity_resolved and not remaining.strip()
            except (OSError, ValueError, subprocess.SubprocessError):
                evidence["cleanup_confirmed"] = False
            if not evidence["cleanup_confirmed"]:
                evidence["boundary_verified"] = False
                evidence["outer_observed"] = False
                evidence["reason"] = "cleanup_unconfirmed"
            if boundary_case and attached_result is not None:
                # Preserve bytes reversibly, only after stop/removal was attempted.
                evidence["raw_output"] = attached_result.output.decode("latin-1")
                evidence["raw_output_encoding"] = "latin-1"
                evidence["output_digest"] = "sha256:" + hashlib.sha256(attached_result.output).hexdigest()
                evidence["retained_output_bytes"] = len(attached_result.output)
    return evidence


def run_probe() -> dict[str, Any]:
    """Run the fixed boundary probe in the pinned reference image."""
    return _run_fixed("probe")


def main() -> int:
    """Print compact evidence; no switch enables arbitrary source execution."""
    try:
        result = run_probe()
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
        result = {"execution_enabled": False, "boundary_verified": False, "reason": "probe_preflight_failed"}
    print(json.dumps(result, indent=2))
    return 0 if result.get("boundary_verified") and result.get("cleanup_confirmed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
