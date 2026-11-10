"""Read-only diagnostic core for one immutable original CPU launch package.

There is deliberately no CLI, loader, transport, packaging or receipt writer.
A future owner operation requires separate preparation and exact-source review.
Uploaded modules are checked as bytes and are never imported or executed here.
"""

from __future__ import annotations

import base64
import math
import os
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from scripts.slurm import pace_cpu_scheduler as scheduler
from scripts.slurm import pace_launch as launch
from scripts.slurm import pace_provision as provision
from scripts.slurm import pace_provision_runner as runner
from scripts.slurm import pace_wheels as wheels

JOURNALS = (
    "launcher.lock",
    "pre-submit-admission.json",
    "submission-started.json",
    "sbatch-response.json",
    "job.json",
    "authority-status.json",
    "authority-plan.json",
    "authority-source.txt",
    "release-authority.json",
    "release-started.json",
)


def _identity(info: os.stat_result) -> dict[str, int]:
    return {
        key: getattr(info, "st_" + key)
        for key in ("dev", "ino", "mode", "uid", "nlink", "size", "mtime_ns", "ctime_ns")
    }


def _category(error: Exception) -> str:
    if isinstance(error, FileNotFoundError):
        return "absent"
    if isinstance(error, PermissionError):
        return "permission_denied"
    if isinstance(error, TimeoutError):
        return "timeout"
    return (
        "invalid" if isinstance(error, (ValueError, KeyError, TypeError, AttributeError)) else "unavailable"
    )


def _file(path: Path, *, private: bool) -> dict[str, Any]:
    """Keep numeric identity/hash only; no contents or externally supplied names."""
    try:
        before = _identity(path.lstat())
        raw = launch._read_private(path, launch.MAX_AUTHORITY_SOURCE) if private else wheels._read(path)
        if _identity(path.lstat()) != before:
            raise ValueError("Observation changed")
        return {"state": "present", "identity": before, "sha256": runner.digest(raw)}
    except (OSError, ValueError) as error:
        return {"state": _category(error)}


def _token(value: Any) -> str:
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", value) else "other"


def _platform() -> dict[str, Any]:
    libc, version = provision.platform.libc_ver()
    return {
        "system": _token(provision.platform.system()),
        "machine": _token(provision.platform.machine()),
        "python": _token(provision.platform.python_version()),
        "uid": os.getuid(),
        "isolated": bool(sys.flags.isolated),
        "no_site": bool(sys.flags.no_site),
        "no_bytecode": sys.dont_write_bytecode,
        "waitid": hasattr(os, "waitid"),
        "libc": _token(libc),
        "libc_version": _token(version),
        "soabi": _token(provision.sysconfig.get_config_var("SOABI")),
    }


def _evidence(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {key: item[key] for key in ("tool", "args", "status", "exit")}
        | {
            "stdout_bytes": len(item["stdout"].encode()),
            "stdout_sha256": runner.digest(item["stdout"].encode()),
        }
        for item in items
    ]


def _original(request_raw: bytes, manifest_raw: bytes, expected: str) -> dict[str, Any]:
    if (
        len(request_raw) > runner.MAX_REQUEST
        or len(manifest_raw) > runner.MAX_RESULT
        or runner.digest(manifest_raw) != wheels._digest(expected)
    ):
        raise ValueError("Original package binding differs")
    request, manifest = runner.decode(request_raw), runner.decode(manifest_raw)
    if set(request) != {"version", "mode", "operation", "intent", "plan", "transport", "modules"}:
        raise ValueError("Original request fields differ")
    intent = request["intent"]
    launch.validate_intent(intent)
    if (
        request["version"] != 1
        or request["mode"] != "launch"
        or str(uuid.UUID(request["operation"])) != request["operation"]
        or manifest.get("version") != 1
        or manifest.get("task") != "T030"
        or manifest.get("source_commit") != intent["source_commit"]
        or manifest.get("intent_sha256") != runner.digest(runner.canonical(intent))
        or manifest.get("plan_sha256") != intent["reviewed_plan_sha256"]
        or manifest.get("requests", {}).get("launch") != runner.digest(request_raw)
    ):
        raise ValueError("Original intent binding differs")
    plan = base64.b64decode(request["plan"], validate=True)
    runner._plan_source(plan, approved=True)
    if runner.digest(plan) != intent["reviewed_plan_sha256"]:
        raise ValueError("Original plan binding differs")
    modules = request["modules"]
    expected_modules = {name for name in intent["input_files"] if name.endswith(".py")}
    if type(modules) is not dict or set(modules) != expected_modules:
        raise ValueError("Original module set differs")
    for name in expected_modules:
        if runner.digest(base64.b64decode(modules[name], validate=True)) != intent["input_files"][name]:
            raise ValueError("Original module binding differs")
    return request


def observe_original_attempt(
    request_raw: bytes,
    manifest_raw: bytes,
    *,
    manifest_sha256: str,
    deadline: float,
    run: scheduler.Run | None = None,
) -> dict[str, Any]:
    """Observe fixed paths and read-only scheduler queries; never repair journals.

    The manifest digest must come from the separately reviewed original package.
    An absent/invalid record or empty lookup cannot prove that no job exists.
    ``run`` is an inert-test command boundary; production uses trusted Slurm tools.
    """
    result: dict[str, Any] = {
        "version": 1,
        "purpose": "original-attempt-observation",
        "status": "unknown",
        "termination": "unverified",
        "stages": [],
    }
    stage = "original_binding"
    try:
        if not math.isfinite(deadline) or not time.monotonic() < deadline <= time.monotonic() + 180:
            raise ValueError("Invalid observation deadline")
        request = _original(request_raw, manifest_raw, manifest_sha256)
        intent = request["intent"]
        result.update(
            attempt_id=intent["attempt_id"],
            original_operation=request["operation"],
            manifest_sha256=manifest_sha256,
            request_sha256=runner.digest(request_raw),
        )
        result["stages"].append({"stage": stage, "state": "ok"})
        stage = "target_platform"
        result["platform"] = _platform()
        provision._target()
        result["stages"].append({"stage": stage, "state": "ok"})
        stage = "export_identity"
        exports: dict[str, Any] = {}
        result["exports"] = exports
        for name, expected in sorted(intent["input_files"].items()):
            if time.monotonic() >= deadline:
                raise TimeoutError("Observation deadline")
            fact = _file(provision.CHECKOUT / name, private=False)
            exports[name] = fact
            if fact["state"] != "present" or fact["sha256"] != expected:
                result["stages"].append(
                    {"stage": stage, "state": fact["state"] if fact["state"] != "present" else "invalid"}
                )
                return result
        result["stages"].append({"stage": stage, "state": "ok"})
        stage = "journal_identity"
        state = provision.COURSE / "logs"
        attempt = state / f"launch-{intent['attempt_id']}"
        paths = {
            f"launch-intent-{intent['attempt_id']}.json": state / f"launch-intent-{intent['attempt_id']}.json"
        }
        paths.update({name: attempt / name for name in JOURNALS})
        facts = {name: _file(path, private=True) for name, path in paths.items()}
        result["journals"] = facts
        if any(fact["state"] not in {"present", "absent"} for fact in facts.values()):
            raise ValueError("Unsafe journal observation")
        job_id = None
        if facts["job.json"]["state"] == "present":
            job = runner.decode(launch._read_private(attempt / "job.json"))
            if not isinstance(job.get("id"), str) or re.fullmatch(r"[1-9][0-9]*", job["id"]) is None:
                raise ValueError("Invalid journal job ID")
            job_id = job["id"]
        result["stages"].append({"stage": stage, "state": "ok"})
        stage = "submission_chain"
        records = launch.validate_launch_journals(state, intent, job_id=job_id)
        if {name: _file(path, private=True) for name, path in paths.items()} != facts:
            raise ValueError("Journal identity changed")
        result["stages"].append({"stage": stage, "state": "ok"})
        if time.monotonic() >= deadline:
            raise TimeoutError("Observation deadline")

        def read_only_run(
            argv: list[str], data: bytes | None, end: float, limit: int
        ) -> provision.runtime.CommandResult:
            if (
                argv[0] not in {str(scheduler.BIN / "squeue"), str(scheduler.BIN / "sacct")}
                or data is not None
            ):
                raise ValueError("Observer refuses a mutating scheduler command")
            return (run or scheduler._native_run)(argv, data, end, limit)

        adapter = scheduler.Scheduler(intent, deadline=deadline, run=read_only_run)
        stored_job = records.get("job.json")
        if stored_job is None:
            stage = "scheduler_lookup"
            try:
                result["scheduler_match"] = adapter.lookup(
                    intent["job_name"], launch.CPU_PRINCIPAL, launch.CPU_CLUSTER
                )
                result["stages"].append({"stage": stage, "state": "ok"})
            finally:
                result["scheduler_evidence"] = _evidence(adapter.evidence)
        else:
            stage = "receipt_identity"
            receipt = {key: value for key, value in stored_job.items() if key != "version"}
            adapter._receipt(receipt)
            result["stages"].append({"stage": stage, "state": "ok"})
            stage = "scheduler_reconciliation"
            observation = adapter.reconcile(receipt)
            observation["evidence"] = _evidence(observation["evidence"])
            result["scheduler_observation"] = observation
            result["stages"].append({"stage": stage, "state": "ok"})
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        result["stages"].append({"stage": stage, "state": _category(error)})
    return result
