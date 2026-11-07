"""Fixed restricted engineering cases only; public/generated execution stays disabled."""

from __future__ import annotations

import copy
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .contract import ExecutionEvidence, Observation, classify
from .docker_probe import (
    COMMAND,
    CONFIG,
    LABEL,
    ROOT,
    Capture,
    capture,
    create_arguments,
    verify_created,
    verify_probe,
)
from .framing import frame_request
from .preflight import _read_json, assess
from .preparation import ExecutionRequest, prepare
from .restricted_image import verify_inputs, verify_manifest
from .restricted_report import receipt_valid, report_evidence

CASES = ("reference", "bug", "late_import", "unhashable", "empty", "forbidden")
CORPUS_CASES = (
    "parameterized_reference",
    "parameterized_bug",
    "replay_reference",
    "replay_bug",
    "over_limit",
    "malformed",
    "skipped",
    "plugin",
    "forgery",
    "output_limit",
    "report_limit",
    "deadline",
)
LIMIT_CASES = ("report_nodes", "deadline")
DEADLINE_CASES = ("deadline_sum",)
RUNTIME_COMMAND = [*COMMAND[:-1], "/opt/team18/restricted_entry.py"]


def fixed_request(case: str) -> ExecutionRequest:
    """Select only reviewed literal engineering inputs; never accept caller source."""
    if case not in (*CASES, *CORPUS_CASES, *LIMIT_CASES, *DEADLINE_CASES):
        raise ValueError("unknown restricted engineering case")
    suite = (CONFIG / "restricted_suite.py.txt").read_bytes()
    if case == "late_import":
        suite = b"from implementation import is_nonnegative\n@pytest.mark.parametrize('x', [0])\ndef test_x(x):\n    assert is_nonnegative(x)\nimport pytest\n"
    elif case == "unhashable":
        suite = b"from implementation import is_nonnegative\nimport pytest\n@pytest.mark.parametrize('x', [{[]}])\ndef test_x(x):\n    assert is_nonnegative(x)\n"
    elif case == "empty":
        suite = b""
    elif case == "forbidden":
        suite = b"import os\n"
    if case in (*CORPUS_CASES, *LIMIT_CASES, *DEADLINE_CASES):
        fixture = "parameterized" if case.startswith(("parameterized_", "replay_")) else case
        suite = (CONFIG / f"restricted_{fixture}.py.txt").read_bytes()
    variant = "bug" if case in {"bug", "parameterized_bug", "replay_bug"} else "reference"
    return ExecutionRequest(suite, (CONFIG / f"toy_{variant}.py.txt").read_bytes())


def restricted_create(image: str, name: str, run: str, profile: Path, *, probe: bool) -> list[str]:
    arguments = create_arguments(image, name, run, profile)
    arguments[1:1] = ["--attach=stdout", "--attach=stderr"]
    if not probe:
        arguments[1:1] = ["--interactive", "--attach=stdin"]
        arguments[-len(COMMAND) :] = RUNTIME_COMMAND
    return arguments


def verify_restricted_created(
    item: dict[str, Any], *, image: str, name: str, run: str, profile: dict[str, Any], probe: bool
) -> None:
    config = item["Config"]
    if config["Cmd"] != (COMMAND if probe else RUNTIME_COMMAND):
        raise ValueError("restricted command mismatch")
    for key, value in {
        "OpenStdin": not probe,
        "StdinOnce": not probe,
        "Tty": False,
        "AttachStdin": not probe,
        "AttachStdout": True,
        "AttachStderr": True,
    }.items():
        if config.get(key) is not value:
            raise ValueError("restricted interactive configuration mismatch")
    # Reuse the common policy verifier after independently checking our fixed command.
    common = copy.deepcopy(item)
    common["Config"]["Cmd"] = COMMAND
    verify_created(common, image=image, name=name, run=run, profile=profile)


class DockerControl:
    """Credential-free local control with bounded command output and waits."""

    def __init__(self, base: list[str], env: dict[str, str]) -> None:
        self.base, self.env = base, env

    def command(self, arguments: list[str], *, seconds: float = 10) -> bytes:
        result = capture([*self.base, *arguments], env=self.env, seconds=seconds)
        if result.returncode or result.timed_out or result.overflow or not result.client_reaped:
            raise ValueError("restricted Docker control failed")
        return result.output

    def metadata(self, arguments: list[str], *, seconds: float = 10) -> Any:
        return json.loads(self.command(arguments, seconds=seconds))


def _run_one(
    control: DockerControl,
    image: str,
    profile: dict[str, Any],
    profile_path: Path,
    case: str,
    *,
    boundary_verified: bool,
    request: ExecutionRequest | None = None,
) -> dict[str, Any]:
    """One fixed case with exact-ID removal before attach-client reap on faults."""
    probe = case == "probe"
    supplied = request is not None
    if supplied and probe:
        raise ValueError("probe cannot carry a request")
    request = None if probe else request if supplied else fixed_request(case)
    payload = None if request is None else frame_request(request)
    run = uuid.uuid4().hex
    name = f"course-t002-{run}"
    container = ""
    stopped = False
    removal_attempted = False
    removal_uncertain = False
    active_at_stop = False
    owned = False
    cleanup = False
    created_attempted = False
    result: Capture | None = None
    outer_exited = False
    error = "restricted_outer_unresolved"
    evidence: dict[str, Any] = {
        "case": case,
        "execution_enabled": supplied,
        "boundary_verified": False,
        "cleanup_confirmed": False,
        "image_id": image,
        "container_name": name,
        "run_id": run,
    }

    def absent() -> bool:
        return not control.command(["ps", "-aq", "--filter", f"id={container}"], seconds=1).strip()

    def remove() -> None:
        nonlocal stopped, removal_attempted, removal_uncertain
        if container and owned and not stopped:
            if removal_attempted and absent():
                stopped = True
                return
            removal_attempted = True
            try:
                removed = control.command(["rm", "--force", container], seconds=1)
                if removed.decode().strip() != container:
                    raise ValueError("restricted removal identity mismatch")
                stopped = True
            except (OSError, ValueError, subprocess.SubprocessError):
                removal_uncertain = True
                if absent():
                    stopped = True
                else:
                    raise

    def stop_at_fault() -> None:
        nonlocal active_at_stop
        try:
            if container and owned:
                killed = control.command(["kill", "--signal=KILL", container], seconds=1)
                active_at_stop = killed.decode().strip() == container
        except (OSError, ValueError, subprocess.SubprocessError):
            active_at_stop = False
        finally:
            remove()

    try:
        created_attempted = True
        candidate = (
            control.command(restricted_create(image, name, run, profile_path, probe=probe)).decode().strip()
        )
        if re.fullmatch(r"[0-9a-f]{64}", candidate) is None:
            raise ValueError("restricted create identity unavailable")
        container = candidate
        evidence["container_id"] = container
        created = control.metadata(["inspect", container])[0]
        if created["Id"] != container:
            raise ValueError("restricted container identity mismatch")
        labels = created["Config"]["Labels"]
        owned = (
            created["Name"] == f"/{name}"
            and labels.get("org.gatech.team18.task") == "T002"
            and labels.get("org.gatech.team18.run") == run
        )
        if not owned:
            raise ValueError("restricted ownership mismatch")
        verify_restricted_created(created, image=image, name=name, run=run, profile=profile, probe=probe)
        evidence["configuration_verified"] = True
        started = time.monotonic()
        deadline = started + 10
        arguments = [*control.base, "start", "--attach"]
        if not probe:
            arguments.append("--interactive")
        arguments.append(container)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ValueError("restricted start deadline")
        result = capture(
            arguments,
            env=control.env,
            seconds=min(10, remaining),
            input_data=payload,
            stop_before_reap=stop_at_fault,
        )
        evidence["elapsed_seconds"] = round(time.monotonic() - started, 3)
        if result.timed_out or result.overflow or result.input_error or not result.client_reaped:
            remove()
        else:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ValueError("restricted observation deadline")
            state = control.metadata(["inspect", container], seconds=min(0.25, remaining))[0]
            detail = state["State"]
            outer_exited = (
                time.monotonic() < deadline
                and state["Id"] == container
                and detail["Running"] is False
                and detail["Status"] == "exited"
                and type(detail["Pid"]) is int
                and detail["Pid"] == 0
                and type(detail["ExitCode"]) is int
                and detail["ExitCode"] == 0
                and detail["OOMKilled"] is False
                and not detail["Error"]
                and result.returncode == 0
            )
            evidence["outer_state"] = detail
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
        error = "restricted_control_or_observation_failed"
    finally:
        try:
            if not owned and created_attempted:
                # Lost create responses require exact identity/ownership reconciliation.
                recovered = control.metadata(["inspect", name], seconds=1)[0]
                candidate = recovered["Id"]
                labels = recovered["Config"]["Labels"]
                if (
                    re.fullmatch(r"[0-9a-f]{64}", candidate)
                    and recovered["Name"] == f"/{name}"
                    and labels.get("org.gatech.team18.task") == "T002"
                    and labels.get("org.gatech.team18.run") == run
                ):
                    container = candidate
                    owned = True
                    evidence["container_id"] = container
            remove()
            cleanup = (
                bool(container)
                and stopped
                and not control.command(["ps", "-aq", "--filter", f"id={container}"], seconds=1).strip()
            )
        except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
            cleanup = False
        evidence["cleanup_confirmed"] = cleanup
        if result is not None:
            evidence["capture"] = {key: value for key, value in asdict(result).items() if key != "output"}
            evidence["raw_output"] = result.output.decode("latin-1")
            evidence["raw_output_encoding"] = "latin-1"
            evidence["output_sha256"] = hashlib.sha256(result.output).hexdigest()
    evidence["active_at_stop"] = active_at_stop
    evidence["removal_response_uncertain"] = removal_uncertain
    healthy = result is not None and result.client_reaped and not result.input_error and not removal_uncertain
    if probe:
        if healthy and outer_exited and cleanup and result is not None:
            try:
                verify_probe(json.loads(result.output))
                evidence["boundary_verified"] = True
            except (ValueError, KeyError, TypeError):
                pass
        if not evidence["boundary_verified"]:
            evidence["reason"] = error
        return evidence
    evidence["boundary_verified"] = bool(
        boundary_verified and evidence.get("configuration_verified") and cleanup
    )
    assert request is not None
    prepared = prepare(request)
    provenance = {
        "backend": "authorized restricted request"
        if supplied
        else "fixed restricted engineering case; no model generation",
        "image_id": image,
        "profile_sha256": hashlib.sha256(profile_path.read_bytes()).hexdigest(),
        "container_id": container or "unresolved",
    }
    outcome = ExecutionEvidence(
        "infrastructure_error",
        0,
        0,
        0,
        0,
        False,
        prepared.suite_sha256,
        prepared.implementation_sha256,
        provenance,
        error,
    )
    if (
        healthy
        and cleanup
        and boundary_verified
        and result is not None
        and result.input_complete
        and payload is not None
        and result.input_requested == len(payload)
        and result.input_written == len(payload)
    ):
        limited = result.timed_out or result.overflow
        receipt = result.output.partition(b"\n")
        valid_receipt = bool(receipt[1]) and receipt_valid(receipt[0], request)
        # Complete final output conflicts with attributing a stuck attach client to
        # source execution. Unknown extra records also remain infrastructure.
        receipt_only = receipt[2] == b""
        if (
            result.timed_out
            and not result.overflow
            and stopped
            and active_at_stop
            and valid_receipt
            and receipt_only
        ):
            outcome = classify(
                Observation(
                    prepared.suite_sha256,
                    prepared.implementation_sha256,
                    provenance,
                    boundary_verified=True,
                    fresh_environment=True,
                    cleanup_confirmed=True,
                    outer_observer_healthy=True,
                    trusted_outer_completion=True,
                    deadline_exceeded=result.timed_out,
                    output_limit_exceeded=result.overflow,
                )
            )
        elif not limited and outer_exited:
            outcome = report_evidence(
                result.output,
                request,
                Observation(
                    prepared.suite_sha256,
                    prepared.implementation_sha256,
                    provenance,
                    boundary_verified=True,
                    fresh_environment=True,
                    cleanup_confirmed=True,
                    outer_observer_healthy=True,
                    trusted_outer_completion=True,
                    exit_code=0,
                ),
                transport_complete=True,
            )
    evidence["outcome"] = outcome.to_dict()
    return evidence


def expected_case(case: str, item: dict[str, Any]) -> bool:
    """Fail a fixed proof at the first unexpected disposition or accounting shape."""
    outcome = item["outcome"]
    counts = tuple(outcome[key] for key in ("collected", "passed", "failed"))
    if case in {"reference", "parameterized_reference", "replay_reference"}:
        total = 3 if case == "reference" else 10
        return outcome["status"] == "passed" and counts == (total, total, 0)
    if case in {"bug", "parameterized_bug", "replay_bug"}:
        total, failed = (3, 1) if case == "bug" else (10, 2)
        return outcome["status"] == "failed" and counts == (total, total - failed, failed)
    if case in {"deadline", "deadline_sum"}:
        return outcome["status"] == "timeout" and counts == (0, 0, 0)
    if outcome["status"] != "invalid" or counts != (0, 0, 0):
        return False
    if case in {"output_limit", "report_limit", "report_nodes"}:
        final = json.loads(item["raw_output"].encode("latin-1").splitlines()[1])
        return final["disposition"] == "limited" and final["reason"] == (
            "transcript_limit" if case == "output_limit" else "report_limit"
        )
    return True


def replay_equal(first: dict[str, Any], second: dict[str, Any]) -> bool:
    """Compare actual collection and phase records, excluding per-run outer IDs."""
    if first["container_id"] == second["container_id"]:
        return False
    a, b = (json.loads(item["raw_output"].encode("latin-1").splitlines()[1]) for item in (first, second))
    fields = (
        "suite_sha256",
        "implementation_sha256",
        "predicted",
        "collection",
        "reports",
        "collection_failures",
        "collection_completed",
        "suite_completed",
        "pytest_exit_code",
        "disposition",
        "reason",
    )
    return all(a[key] == b[key] for key in fields)


@contextmanager
def verified_runtime(
    manifest: dict[str, Any],
) -> Iterator[tuple[DockerControl, str, dict[str, Any], Path, dict[str, Any]]]:
    """Internal verified local boundary; caller must separately establish run authority."""
    verify_inputs(manifest)
    git_dir = Path(
        subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=ROOT, text=True).strip()
    )
    if not git_dir.is_absolute():
        git_dir = ROOT / git_dir
    with (
        (git_dir / "team18-sandbox.lock").open("a") as lock,
        tempfile.TemporaryDirectory(prefix="team18-restricted-") as temporary,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        endpoint = _read_json(["context", "inspect", "desktop-linux"])[0]["Endpoints"]["docker"]["Host"]
        binary = shutil.which("docker")
        if not binary or type(endpoint) is not str or not endpoint.startswith("unix:///"):
            raise ValueError("local Docker context required")
        control = DockerControl(
            [binary, "--config", temporary, "--host", endpoint], {"PATH": os.defpath, "HOME": temporary}
        )
        server = control.metadata(["version", "--format", "{{json .Server}}"])
        security = control.metadata(["info", "--format", "{{json .SecurityOptions}}"])
        if assess(server, security)["runtime_blockers"]:
            raise ValueError("restricted runtime preflight blocked")
        if control.command(["ps", "-aq", "--filter", f"label={LABEL}"]).strip():
            raise ValueError("another course container exists")
        image = verify_manifest(manifest, control.metadata(["image", "inspect", manifest["image_id"]])[0])
        profile_bytes = (CONFIG / "seccomp.json").read_bytes()
        if hashlib.sha256(profile_bytes).hexdigest() != manifest["profile_sha256"]:
            raise ValueError("profile changed before private snapshot")
        profile = json.loads(profile_bytes)
        profile_path = Path(temporary) / "seccomp.json"
        profile_path.write_bytes(profile_bytes)
        yield (
            control,
            image,
            profile,
            profile_path,
            {
                "image_id": image,
                "inputs_sha256": manifest["inputs_sha256"],
                "host_inputs_sha256": manifest["host_inputs_sha256"],
                "profile_sha256": manifest["profile_sha256"],
                "server_engine": server["Version"],
            },
        )


def run_demonstration(
    *, corpus: bool = False, limits: bool = False, deadline: bool = False
) -> dict[str, Any]:
    """Probe one pinned image, then fixed cases serially; no arbitrary input API."""
    if sum((corpus, limits, deadline)) > 1:
        raise ValueError("select exactly one fixed proof")
    receipt: dict[str, Any] = {
        "evidence_type": "fixed restricted engineering cases; no model results",
        "execution_enabled": False,
        "complete": False,
        "cases": [],
    }
    manifest_name = (
        "restricted-deadline-image.json"
        if deadline
        else "restricted-limits-image.json"
        if limits
        else "restricted-corpus-image.json"
        if corpus
        else "restricted-image.json"
    )
    manifest_path = CONFIG / manifest_name
    manifest = json.loads(manifest_path.read_text())
    with verified_runtime(manifest) as (control, image, profile, profile_path, metadata):
        receipt.update(metadata)
        probe = _run_one(control, image, profile, profile_path, "probe", boundary_verified=False)
        receipt["probe"] = probe
        if not probe["boundary_verified"] or not probe["cleanup_confirmed"]:
            return receipt
        identities = {probe["container_id"]}
        selected_cases = (
            DEADLINE_CASES if deadline else LIMIT_CASES if limits else CORPUS_CASES if corpus else CASES
        )
        for case in selected_cases:
            item = _run_one(control, image, profile, profile_path, case, boundary_verified=True)
            receipt["cases"].append(item)
            if (
                not item["cleanup_confirmed"]
                or item.get("container_id") in identities
                or not expected_case(case, item)
            ):
                return receipt
            if case.startswith("replay_"):
                original = next(
                    previous
                    for previous in receipt["cases"]
                    if previous["case"] == case.replace("replay_", "parameterized_")
                )
                item["replay_equal"] = replay_equal(original, item)
                if not item["replay_equal"]:
                    return receipt
            identities.add(item["container_id"])
        receipt["complete"] = True
    return receipt


def main() -> int:
    if sys.argv[1:] not in ([], ["--corpus"], ["--limits"], ["--deadline"]):
        raise ValueError("only fixed --corpus, --limits or --deadline modes are accepted")
    receipt = run_demonstration(
        corpus=sys.argv[1:] == ["--corpus"],
        limits=sys.argv[1:] == ["--limits"],
        deadline=sys.argv[1:] == ["--deadline"],
    )
    print(json.dumps(receipt, indent=2))
    return 0 if receipt["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
