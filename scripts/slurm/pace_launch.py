"""Offline CPU-launch bindings; no SSH client, job submission or automatic retry.

The caller must provide a reviewed export/plan and a documented rounding
estimate. This is not a universal server charging guarantee. Submission callbacks are injected for fixtures or a
separately reviewed transport. An ambiguous submit is reconciled by unique name;
it is never resubmitted. The CPU entry point validates live job and process
membership before calling the existing installer controller.
"""

from __future__ import annotations

import base64
import fcntl
import hashlib
import json
import os
import re
import shlex
import socket
import stat
import struct
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scripts.slurm import pace_export as export
from scripts.slurm import pace_provision as provision
from scripts.slurm import pace_runtime as runtime
from scripts.slurm import pace_wheels as wheels

MAX_RECORD = 65_536
MAX_TRANSPORT_BYTES = 16_200_000
TRANSPORT_MAGIC = b"TEAM18CPU-EXPORT-v1\n"
CPU_JOB_SECONDS = 1800
CPU_CLUSTER: str = "ice-slurm"
CPU_PRINCIPAL: str = "fbrunner3"
LEGACY_AUTHORITY = ("clinder2", "23fad868-9971-4741-bb1c-68301ddf876d", 4)
REVIEW_RESERVATION = ("florinbrunner", "62078662-bb97-46a3-b741-de7d9ae5ee1c", 6, 110)
AUTHORITY_MAX_AGE = 900
MAX_AUTHORITY_SOURCE = 2_000_000
JOB_PROFILE = {
    "cluster": CPU_CLUSTER,
    "principal": CPU_PRINCIPAL,
    "partition": "coc-cpu",
    "account": "coc",
    "qos": "coc-ice",
    "nodes": 1,
    "tasks": 1,
    "cpus": 2,
    "memory_mb": 8192,
    "seconds": CPU_JOB_SECONDS,
    "gpu_count": 0,
    "requeue": False,
}
JOB_NAME = re.compile(r"team18-cpu-[a-f0-9]{12}")
PIDINFO = re.compile(
    r"Slurm JobId=(?P<job>[1-9][0-9]*)(?:\.[A-Za-z0-9_-]+)? ends at [^\r\n]+\r?\n"
    r"Job remaining time is (?P<seconds>[0-9]+) seconds\r?\n?"
)


def sha(value: Any) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError("Invalid SHA256 digest")
    return value


@dataclass(frozen=True)
class CPUAdmission:
    job_id: str
    remaining_seconds: int
    quota_free_bytes: int
    quota_free_entries: int
    allocation_bytes: int
    allocation_entries: int
    allocation_unit: int


def canonical(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field in REVIEW authority source")
        result[key] = value
    return result


@dataclass(frozen=True)
class ReviewAuthority:
    """Retained sources supplied by the future authenticated owner-manual caller.

    Parsing and hashes bind evidence; they cannot authenticate supplied bytes or
    the human decision. The caller must obtain actual CLI status (including its
    HTTP Date server_time), retain it unchanged, and verify the referenced owner
    decision. Fixture bytes are never operational authority.
    """

    status_snapshot: bytes
    reviewed_plan: bytes
    owner_decision_source: str

    def binding(self, intent: dict[str, Any], *, now: datetime | None = None) -> dict[str, Any]:
        validate_intent(intent)
        for raw in (self.status_snapshot, self.reviewed_plan):
            if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_AUTHORITY_SOURCE:
                raise ValueError("REVIEW authority source exceeds its bound")
        status = json.loads(self.status_snapshot, object_pairs_hook=_unique_object)
        plan = json.loads(self.reviewed_plan, object_pairs_hook=_unique_object)
        if type(status) is not dict or type(plan) is not dict:
            raise ValueError("REVIEW authority sources must be objects")
        server_time = status.get("server_time")
        ledger_head = status.get("ledger_head")
        current = now or datetime.now(UTC)
        if (
            type(server_time) is not int
            or server_time > current.timestamp() + 60
            or current.timestamp() - server_time > AUTHORITY_MAX_AGE
            or not isinstance(ledger_head, str)
            or re.fullmatch(r"[0-9a-f]{40}", ledger_head) is None
        ):
            raise ValueError("REVIEW authority server time is stale/future or ledger head is invalid")
        tasks = status.get("tasks")
        if type(tasks) is not list or any(type(row) is not dict for row in tasks):
            raise ValueError("REVIEW authority status task snapshot is invalid")
        matches = [row for row in tasks if row.get("id") == "T030"]
        if len(matches) != 1:
            raise ValueError("REVIEW authority requires exactly one T030 snapshot")
        task = matches[0]
        lease, submission = task.get("lease"), task.get("submission")
        actor, session, epoch, pr = REVIEW_RESERVATION
        if (
            task.get("state") != "review"
            or type(task.get("epoch")) is not int
            or task["epoch"] != epoch
            or type(lease) is not dict
            or lease.get("actor") != actor
            or lease.get("session") != session
            or intent.get("authority_actor") != actor
            or intent["session"] != session
            or intent["epoch"] != epoch
            or type(submission) is not dict
            or type(submission.get("pr")) is not int
            or submission["pr"] != pr
            or submission.get("head") != intent["source_commit"]
            or type(submission.get("submitted_at")) is not int
            or submission["submitted_at"] > server_time
        ):
            raise ValueError("T030 REVIEW authority differs from the reserved task/submission")
        # The retained lease is author identity only. Its expired deadline is
        # neither renewed nor interpreted as a REVIEW reservation deadline.
        proposal = plan.get("home_adoption_proposal")
        if (
            hashlib.sha256(self.reviewed_plan).hexdigest() != intent["reviewed_plan_sha256"]
            or plan.get("version") != 1
            or plan.get("task") != "T030"
            or plan.get("course_root") != intent["course_root"]
            or type(proposal) is not dict
            or proposal.get("root") != intent["course_root"]
            or proposal.get("authorized") is not True
            or not isinstance(self.owner_decision_source, str)
            or re.fullmatch(r"(?:https://|codex://)[^\s]+", self.owner_decision_source) is None
            or proposal.get("owner_decision") != self.owner_decision_source
        ):
            raise ValueError("Owner authorization is absent or differs from the reviewed plan/decision")
        return {
            "version": 1,
            "state": "review",
            "task": "T030",
            "actor": actor,
            "session": session,
            "epoch": epoch,
            "pr": pr,
            "source_commit": intent["source_commit"],
            "attempt_id": intent["attempt_id"],
            "ledger_head": ledger_head,
            "server_time": server_time,
            "snapshot_sha256": hashlib.sha256(self.status_snapshot).hexdigest(),
            "reviewed_plan_sha256": intent["reviewed_plan_sha256"],
            "owner_decision_source": self.owner_decision_source,
        }


def make_review_admission(
    intent: dict[str, Any], quota: dict[str, Any], authority: ReviewAuthority
) -> dict[str, Any]:
    """Bind fresh quota fields to actual REVIEW sources; does not perform effects."""
    admission = dict(quota, version=2, review_authority=authority.binding(intent))
    validate_fresh_admission(intent, admission, review_authority=authority)
    return admission


def _read_record(path: Path) -> dict[str, Any]:
    raw = wheels._read(path, MAX_RECORD)
    value = json.loads(raw)
    if raw != canonical(value) or type(value) is not dict:
        raise ValueError("Noncanonical launch record")
    return value


def _write_once(path: Path, value: dict[str, Any]) -> None:
    raw = canonical(value)
    if len(raw) > MAX_RECORD:
        raise ValueError("Launch record exceeds bound")
    parent = wheels._directory(path.parent, private=True)
    try:
        fd = os.open(
            path.name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=parent,
        )
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), 0o444)
        os.fsync(parent)
    finally:
        os.close(parent)


def validate_intent(intent: dict[str, Any]) -> None:
    required = {
        "version",
        "task",
        "session",
        "epoch",
        "attempt_id",
        "reviewed_plan_sha256",
        "bundle_manifest_sha256",
        "source_commit",
        "inputs_sha256",
        "allocation_evidence_sha256",
        "allocation_unit_upper_bound",
        "initial_requirements",
        "filesystem",
        "course_root",
        "input_files",
        "transport_files",
        "job",
        "job_name",
    }
    if type(intent) is not dict or set(intent) not in (required, required | {"authority_actor"}):
        raise ValueError("Invalid launch intent fields")
    if "authority_actor" in intent:
        if not isinstance(intent["authority_actor"], str) or intent["authority_actor"] not in {
            "clinder2",
            "florinbrunner",
        }:
            raise ValueError("Unsupported T030 authority actor")
    elif ("clinder2", intent["session"], intent["epoch"]) != LEGACY_AUTHORITY:
        raise ValueError("Unbound historical T030 authority")
    unit = intent["allocation_unit_upper_bound"]
    if type(unit) is not int or not 4096 <= unit <= 65536 or unit & (unit - 1):
        raise ValueError("Invalid launch allocation estimate")
    initial = intent["initial_requirements"]
    if (
        type(initial) is not dict
        or set(initial) != {"staging_bytes", "staging_entries", "required_bytes", "required_entries"}
        or any(type(value) is not int or value <= 0 for value in initial.values())
        or initial["required_bytes"] > provision.CEILING
        or initial["required_entries"] > provision.ENTRY_CEILING
        or initial["required_bytes"] < initial["staging_bytes"] + provision.RESERVE
        or initial["required_entries"] <= initial["staging_entries"]
    ):
        raise ValueError("Invalid initial staging requirements")
    files = intent["input_files"]
    if type(files) is not dict or set(files) != provision.FILES:
        raise ValueError("Launch intent input set differs from fixed controller files")
    for digest in files.values():
        sha(digest)
    inputs = provision.ReviewedInputs(files, unit)
    if inputs.digest() != intent["inputs_sha256"]:
        raise ValueError("Launch intent input digest mismatch")
    if intent["transport_files"] != {f"checkouts/pilot/{name}": digest for name, digest in files.items()}:
        raise ValueError("Launch intent transport map mismatch")
    for name in (
        "reviewed_plan_sha256",
        "bundle_manifest_sha256",
        "inputs_sha256",
        "allocation_evidence_sha256",
    ):
        sha(intent[name])
    try:
        valid_attempt = str(uuid.UUID(intent["attempt_id"])) == intent["attempt_id"]
    except (ValueError, TypeError, AttributeError):
        valid_attempt = False
    if (
        type(intent["version"]) is not int
        or intent["version"] != 1
        or intent["task"] != "T030"
        or type(intent["epoch"]) is not int
        or intent["epoch"] < 1
        or not re.fullmatch(r"[A-Za-z0-9-]{16,80}", intent["session"])
        or not valid_attempt
        or not re.fullmatch(r"[0-9a-f]{40}", intent["source_commit"])
        or not isinstance(intent["filesystem"], str)
        or intent["filesystem"] != str(provision.home_quota.PARENT)
        or intent["course_root"] != str(provision.COURSE)
        or intent["job"] != JOB_PROFILE
        or JOB_NAME.fullmatch(intent["job_name"]) is None
        or intent["job_name"] != f"team18-cpu-{intent['attempt_id'].replace('-', '')[:12]}"
    ):
        raise ValueError("Launch intent identity or CPU profile is invalid")


def validate_fresh_admission(
    intent: dict[str, Any],
    admission: dict[str, Any],
    *,
    now: datetime | None = None,
    require_fresh: bool = True,
    review_authority: ReviewAuthority | None = None,
) -> None:
    """Require fresh, hash-bound quota/path/allocation evidence before submit."""
    keys = {
        "version",
        "observed_at",
        "course_root",
        "course_root_absent",
        "parent_uid",
        "quota_free_bytes",
        "quota_free_entries",
        "quota_evidence_sha256",
        "filesystem",
        "allocation_unit_upper_bound",
        "allocation_evidence_sha256",
        "reviewed_plan_sha256",
        "partition",
        "account",
        "qos",
        "cpus",
        "memory_mb",
        "seconds",
        "gpu_count",
        "requeue",
    }
    legacy_keys = {
        "authority_task",
        "authority_actor",
        "authority_session",
        "authority_epoch",
        "authority_expires_at",
        "authority_ledger_sha256",
    }
    if type(admission) is not dict or type(admission.get("version")) is not int:
        raise ValueError("Fresh CPU admission fields are incomplete")
    version = admission["version"]
    if (
        (version == 1 and set(admission) != keys | legacy_keys)
        or (
            version in (2, 3)
            and set(admission)
            != keys
            | {
                "review_authority",
                "filesystem_free_bytes",
                "filesystem_free_entries",
            }
            | ({"prepared_root", "phase_requirements"} if version == 3 else set())
        )
        or version not in (1, 2, 3)
    ):
        raise ValueError("Fresh CPU admission fields are incomplete")
    try:
        observed = datetime.fromisoformat(admission["observed_at"].replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        raise ValueError("Fresh CPU admission time is invalid") from None
    current = now or datetime.now(UTC)
    if (
        observed.tzinfo is None
        or (observed - current).total_seconds() > 60
        or (require_fresh and (current - observed).total_seconds() > 900)
    ):
        raise ValueError("CPU admission evidence is stale or future-dated")
    if version == 1:
        authority_expires = admission["authority_expires_at"]
        if require_fresh or (
            admission["authority_task"] != "T030"
            or admission["authority_actor"] != intent.get("authority_actor", LEGACY_AUTHORITY[0])
            or admission["authority_session"] != intent["session"]
            or type(admission["authority_epoch"]) is not int
            or admission["authority_epoch"] != intent["epoch"]
            or type(authority_expires) is not int
            or observed.timestamp() >= authority_expires
        ):
            raise ValueError("Historical lease authority is lookup-only or differs from launch intent")
        sha(admission["authority_ledger_sha256"])
    else:
        binding = admission["review_authority"]
        actor, session, epoch, pr = REVIEW_RESERVATION
        expected = {
            "version": 1,
            "state": "review",
            "task": "T030",
            "actor": actor,
            "session": session,
            "epoch": epoch,
            "pr": pr,
            "source_commit": intent["source_commit"],
            "attempt_id": intent["attempt_id"],
            "reviewed_plan_sha256": intent["reviewed_plan_sha256"],
        }
        if (
            type(binding) is not dict
            or set(binding)
            != set(expected) | {"ledger_head", "server_time", "snapshot_sha256", "owner_decision_source"}
            or any(binding[key] != value for key, value in expected.items())
            or intent.get("authority_actor") != actor
            or intent["session"] != session
            or intent["epoch"] != epoch
            or type(binding["server_time"]) is not int
            or not isinstance(binding["ledger_head"], str)
            or re.fullmatch(r"[0-9a-f]{40}", binding["ledger_head"]) is None
            or not isinstance(binding["owner_decision_source"], str)
            or re.fullmatch(r"(?:https://|codex://)[^\s]+", binding["owner_decision_source"]) is None
        ):
            raise ValueError("REVIEW authority binding differs from launch intent")
        sha(binding["snapshot_sha256"])
        if require_fresh and (
            review_authority is None or binding != review_authority.binding(intent, now=current)
        ):
            raise ValueError("Fresh REVIEW authority sources are required and must match admission")
    for name in (
        "quota_evidence_sha256",
        "allocation_evidence_sha256",
        "reviewed_plan_sha256",
    ):
        sha(admission[name])
    requirements = intent["initial_requirements"]
    if version == 3:
        requirements = _validate_prepared_admission(intent, admission, require_fresh=require_fresh)
    if version in (2, 3) and (
        type(admission["filesystem_free_bytes"]) is not int
        or admission["filesystem_free_bytes"] < requirements["required_bytes"]
        or type(admission["filesystem_free_entries"]) is not int
        or admission["filesystem_free_entries"] < requirements["required_entries"]
    ):
        raise ValueError("Fresh shared-filesystem capacity does not fit initial staging")
    if (
        admission["course_root"] != intent["course_root"]
        or admission["course_root_absent"] is not (version != 3)
        or type(admission["parent_uid"]) is not int
        or admission["parent_uid"] != provision.UID
        or not isinstance(admission["filesystem"], str)
        or not Path(admission["filesystem"]).is_absolute()
        or admission["filesystem"] != intent["filesystem"]
        or type(admission["quota_free_bytes"]) is not int
        or admission["quota_free_bytes"] < requirements["required_bytes"]
        or type(admission["quota_free_entries"]) is not int
        or admission["quota_free_entries"] < requirements["required_entries"]
        or admission["allocation_unit_upper_bound"] != intent["allocation_unit_upper_bound"]
        or admission["allocation_evidence_sha256"] != intent["allocation_evidence_sha256"]
        or admission["reviewed_plan_sha256"] != intent["reviewed_plan_sha256"]
        or any(
            admission[key] != JOB_PROFILE[key]
            for key in ("partition", "account", "qos", "cpus", "memory_mb", "seconds", "gpu_count", "requeue")
        )
    ):
        raise ValueError("Fresh CPU quota, path, allocation bound, or resource profile is not admitted")


def _prepared_identity() -> dict[str, Any]:
    root = wheels._directory(provision.COURSE, private=True)
    parent = -1
    try:
        parent = wheels._directory(provision.COURSE.parent, private=True)
        info, parent_info = os.fstat(root), os.fstat(parent)
        mount = provision.home_quota.home.mount_for_fd(root)
        parent_mount = provision.home_quota.home.mount_for_fd(parent)
        record = mount.get("record")
        if (
            info.st_uid != provision.UID
            or parent_info.st_uid != provision.UID
            or info.st_dev != parent_info.st_dev
            or mount.get("status") != "ok"
            or parent_mount.get("status") != "ok"
            or record != parent_mount.get("record")
            or not isinstance(record, dict)
            or record.get("mountpoint") != str(provision.home_quota.PARENT)
            or record.get("filesystem_type") != "nfs4"
            or record.get("root") != "/"
            or record.get("source") != provision.home_quota.SOURCE
        ):
            raise ValueError("Prepared course ownership, device or mount changed")
        return {
            "device": info.st_dev,
            "inode": info.st_ino,
            "uid": info.st_uid,
            "mount_id": int(record["mount_id"]),
            "source": record["source"],
        }
    finally:
        os.close(root)
        if parent >= 0:
            os.close(parent)


def _prepared_requirements(intent: dict[str, Any]) -> dict[str, int]:
    inputs = provision.ReviewedInputs(intent["input_files"], intent["allocation_unit_upper_bound"])
    provision._verify_inputs(inputs, inputs.digest(), prepared_only=True, launch_intent=intent)
    if provision.initial_requirements(inputs, provision.CHECKOUT) != intent["initial_requirements"]:
        raise ValueError("Prepared requirements differ from verified export")
    state = provision.COURSE / "logs"
    attempt = state / f"launch-{intent['attempt_id']}"
    present = len(list(state.iterdir())) + (len(list(attempt.iterdir())) if attempt.exists() else 0)
    remaining_records = provision.LAUNCH_RECORD_ENTRIES - present
    if remaining_records < 0:
        raise ValueError("Unexpected prepared launch entries")
    startup_bytes, startup_entries = provision._startup_growth(inputs.allocation_unit_upper_bound)
    initial = intent["initial_requirements"]
    measured = provision._phase_requirements(
        initial["staging_bytes"] + startup_bytes,
        initial["staging_entries"] + startup_entries,
        inputs.allocation_unit_upper_bound,
        time.monotonic() + 15,
        attempt=None,
        remaining_record_entries=len(provision.ATTEMPT_RECORDS) + 2 + remaining_records,
    )
    if not measured["course_budget_fits"]:
        raise ValueError("Prepared phase exceeds course budget")
    return {key: measured[key] for key in ("required_bytes", "required_entries")}


def make_prepared_admission(
    intent: dict[str, Any], *, quota_text: str, review_authority: ReviewAuthority
) -> dict[str, Any]:
    """Admit the actual exported root and remaining launch/staging demand, without writes."""
    validate_intent(intent)
    binding = review_authority.binding(intent)
    identity = _prepared_identity()
    requirements = _prepared_requirements(intent)
    capacity = provision.home_quota.from_text(quota_text, **requirements)
    observation = json.loads(quota_text, object_pairs_hook=_unique_object)
    home = observation["home"]
    candidate = home["candidate_before"]
    if (
        not isinstance(candidate, dict)
        or any(candidate[key] != identity[key] for key in ("device", "inode", "uid"))
        or home["candidate_mount_before"] != identity["mount_id"]
        or home["mount_before"]["record"]["source"] != identity["source"]
    ):
        raise ValueError("Fresh native observation does not bind the prepared root")
    admission = {
        "version": 3,
        "observed_at": home["finished_utc"],
        "course_root": intent["course_root"],
        "course_root_absent": False,
        "parent_uid": provision.UID,
        "quota_free_bytes": capacity.nominal_user_bytes,
        "quota_free_entries": capacity.available_entries,
        "filesystem_free_bytes": capacity.filesystem_free_bytes,
        "filesystem_free_entries": capacity.filesystem_free_entries,
        "quota_evidence_sha256": hashlib.sha256(quota_text.encode()).hexdigest(),
        "filesystem": intent["filesystem"],
        "allocation_unit_upper_bound": intent["allocation_unit_upper_bound"],
        "allocation_evidence_sha256": intent["allocation_evidence_sha256"],
        "reviewed_plan_sha256": intent["reviewed_plan_sha256"],
        "review_authority": binding,
        "prepared_root": identity,
        "phase_requirements": requirements,
        **{
            key: JOB_PROFILE[key]
            for key in ("partition", "account", "qos", "cpus", "memory_mb", "seconds", "gpu_count", "requeue")
        },
    }
    validate_fresh_admission(intent, admission, review_authority=review_authority)
    return admission


def _validate_prepared_admission(
    intent: dict[str, Any], admission: dict[str, Any], *, require_fresh: bool
) -> dict[str, int]:
    identity, requirements = admission["prepared_root"], admission["phase_requirements"]
    if (
        type(identity) is not dict
        or set(identity) != {"device", "inode", "uid", "mount_id", "source"}
        or any(
            type(identity[key]) is not int or identity[key] < 0
            for key in ("device", "inode", "uid", "mount_id")
        )
        or identity["uid"] != provision.UID
        or identity["source"] != provision.home_quota.SOURCE
        or type(requirements) is not dict
        or set(requirements) != {"required_bytes", "required_entries"}
        or any(type(value) is not int or value <= 0 for value in requirements.values())
        or requirements["required_bytes"] > provision.CEILING
        or requirements["required_entries"] > provision.ENTRY_CEILING
    ):
        raise ValueError("Invalid prepared-root admission")
    if require_fresh:
        if identity != _prepared_identity():
            raise ValueError("Prepared root identity changed")
        current = _prepared_requirements(intent)
        if any(current[key] > requirements[key] for key in current):
            raise ValueError("Prepared phase demand grew beyond its admission")
        return current
    return requirements


def _read_private(path: Path, limit: int = MAX_RECORD) -> bytes:
    before = path.lstat()
    if (
        not stat.S_ISREG(before.st_mode)
        or before.st_uid != os.getuid()
        or before.st_nlink != 1
        or before.st_mode & 0o022
        or before.st_size > limit
    ):
        raise ValueError("Unsafe launch journal file")
    raw = wheels._read(path, limit)
    after = path.lstat()
    if (before.st_dev, before.st_ino, before.st_mtime_ns, before.st_ctime_ns) != (
        after.st_dev,
        after.st_ino,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ):
        raise ValueError("Launch journal changed while reading")
    return raw


def _write_source_once(path: Path, raw: bytes) -> None:
    if not 0 < len(raw) <= MAX_AUTHORITY_SOURCE:
        raise ValueError("Release source exceeds its bound")
    parent = wheels._directory(path.parent, private=True)
    try:
        fd = os.open(path.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), 0o444)
        os.fsync(parent)
    finally:
        os.close(parent)


def _check_cpu_log(state: Path, job_id: str) -> None:
    if not re.fullmatch(r"[1-9][0-9]*", job_id):
        raise ValueError("Invalid launch log job ID")
    _read_private(state / f"cpu-{job_id}.log", provision.MAX_LOG_BYTES)


def _journal_names(path: Path, allowed: set[str]) -> set[str]:
    """Bound journal enumeration by the fixed namespace; never follow a link."""
    fd = wheels._directory(path, private=True)
    try:
        names: set[str] = set()
        with os.scandir(fd) as entries:
            for entry in entries:
                if entry.name not in allowed or entry.name in names:
                    raise ValueError("Launch directory contains unexpected entries")
                names.add(entry.name)
        return names
    finally:
        os.close(fd)


def validate_launch_journals(
    state: Path, intent: dict[str, Any], *, job_id: str | None = None, complete: bool = False
) -> dict[str, Any]:
    """Admit only the one attempt's known records and their dependency/hash chain."""
    validate_intent(intent)
    state_fd = wheels._directory(state, private=True)
    os.close(state_fd)
    intent_name = f"launch-intent-{intent['attempt_id']}.json"
    attempt_name = f"launch-{intent['attempt_id']}"
    allowed = {intent_name, attempt_name}
    if job_id is not None:
        allowed.add(f"cpu-{job_id}.log")
    names = _journal_names(state, allowed)
    if not names <= allowed or (complete and names != allowed):
        raise ValueError("Course log directory contains unexpected entries")
    if job_id is not None and f"cpu-{job_id}.log" in names:
        _check_cpu_log(state, job_id)
    if intent_name in names and _read_private(state / intent_name) != canonical(intent):
        raise ValueError("Stored launch intent changed")
    if attempt_name not in names:
        if complete:
            raise ValueError("Launch attempt is incomplete")
        return {}
    if intent_name not in names:
        raise ValueError("Launch attempt has no durable intent")
    attempt = state / attempt_name
    attempt_fd = wheels._directory(attempt, private=True)
    os.close(attempt_fd)
    sources = {"authority-status.json", "authority-plan.json", "authority-source.txt"}
    records = {
        "pre-submit-admission.json",
        "submission-started.json",
        "sbatch-response.json",
        "job.json",
        "release-authority.json",
        "release-started.json",
    }
    found = _journal_names(attempt, records | sources | {"launcher.lock"})
    if not found <= records | sources | {"launcher.lock"} or (
        complete and not ((records - {"sbatch-response.json"}) | sources | {"launcher.lock"}) <= found
    ):
        raise ValueError("Launch attempt contains unexpected or incomplete records")
    if (records | sources) & found and "launcher.lock" not in found:
        raise ValueError("Launch records lack their original lock")
    parsed: dict[str, Any] = {}
    hashes = {}
    for name in found:
        raw = _read_private(attempt / name, MAX_AUTHORITY_SOURCE if name in sources else MAX_RECORD)
        hashes[name] = hashlib.sha256(raw).hexdigest()
        if name == "launcher.lock":
            if raw:
                raise ValueError("Unexpected launch lock content")
        elif name in records:
            value = json.loads(raw, object_pairs_hook=_unique_object)
            if type(value) is not dict or canonical(value) != raw:
                raise ValueError("Noncanonical launch journal")
            parsed[name] = value
    intent_sha = hashlib.sha256(canonical(intent)).hexdigest()
    script_sha = hashlib.sha256(render_cpu_batch(intent).encode()).hexdigest()
    schemas = {
        "pre-submit-admission.json": {"version", "intent_sha256", "admission"},
        "submission-started.json": {"version", "intent_sha256", "script_sha256", "admission_sha256"},
        "sbatch-response.json": {"version", "intent_sha256", "script_sha256", "id"},
        "job.json": {"version", "intent_sha256", "script_sha256", "id", "name", "principal", "cluster"},
        "release-authority.json": {"version", "intent_sha256", "job_sha256", "binding", "sources"},
        "release-started.json": {"version", "intent_sha256", "id", "authority_sha256"},
    }
    for name, value in parsed.items():
        if set(value) != schemas[name]:
            raise ValueError("Unexpected launch record fields")
        if (
            type(value.get("version")) is not int
            or value["version"] != 1
            or value.get("intent_sha256") != intent_sha
        ):
            raise ValueError("Launch record belongs to another intent")
        if (
            name in {"submission-started.json", "sbatch-response.json", "job.json"}
            and value.get("script_sha256") != script_sha
        ):
            raise ValueError("Launch record script changed")
    admitted = parsed.get("pre-submit-admission.json")
    if admitted is not None:
        validate_fresh_admission(intent, admitted.get("admission"), require_fresh=False)
    started = parsed.get("submission-started.json")
    if started is not None and (
        admitted is None or started.get("admission_sha256") != hashes["pre-submit-admission.json"]
    ):
        raise ValueError("Submission admission chain changed")
    response, job = parsed.get("sbatch-response.json"), parsed.get("job.json")
    for value in (response, job):
        if value is not None and (
            started is None
            or not isinstance(value.get("id"), str)
            or re.fullmatch(r"[1-9][0-9]*", value["id"]) is None
        ):
            raise ValueError("Job record lacks a bound submission")
    if job is not None and (
        job.get("name") != intent["job_name"]
        or job.get("principal") != CPU_PRINCIPAL
        or job.get("cluster") != CPU_CLUSTER
        or (job_id is not None and job.get("id") != job_id)
        or (response is not None and response.get("id") != job.get("id"))
    ):
        raise ValueError("Durable job identity differs")
    if sources & found and job is None:
        raise ValueError("Release sources lack a bound job")
    authority = parsed.get("release-authority.json")
    if authority is not None:
        expected_sources = {
            "status": "authority-status.json",
            "plan": "authority-plan.json",
            "owner_source": "authority-source.txt",
        }
        if (
            job is None
            or not sources <= found
            or authority.get("job_sha256") != hashes["job.json"]
            or authority.get("sources") != {key: hashes.get(name) for key, name in expected_sources.items()}
        ):
            raise ValueError("Release authority source chain changed")
    released = parsed.get("release-started.json")
    if released is not None and (
        authority is None
        or job is None
        or released.get("id") != job["id"]
        or released.get("authority_sha256") != hashes["release-authority.json"]
    ):
        raise ValueError("Release marker authority changed")
    return parsed


def read_job_authority(state: Path, intent: dict[str, Any], job_id: str) -> dict[str, str]:
    """Check retained exact sources at actual job entry; stale queued work refuses."""
    if state != provision.COURSE / "logs":
        raise ValueError("Job authority must be inside the bound course logs")
    records = validate_launch_journals(state, intent, job_id=job_id, complete=True)
    admitted = records["pre-submit-admission.json"]["admission"]
    if admitted.get("version") != 3:
        raise ValueError("Job entry requires prepared-root submission authority")
    if admitted["prepared_root"] != _prepared_identity():
        raise ValueError("Prepared root changed before job entry")
    attempt = state / f"launch-{intent['attempt_id']}"
    authority = ReviewAuthority(
        _read_private(attempt / "authority-status.json", MAX_AUTHORITY_SOURCE),
        _read_private(attempt / "authority-plan.json", MAX_AUTHORITY_SOURCE),
        _read_private(attempt / "authority-source.txt", MAX_AUTHORITY_SOURCE).decode("utf-8"),
    )
    binding = authority.binding(intent)
    if records["release-authority.json"]["binding"] != binding:
        raise ValueError("Release authority differs from retained sources")
    refreshed = {"ledger_head", "server_time", "snapshot_sha256"}
    if any(
        binding[key] != value for key, value in admitted["review_authority"].items() if key not in refreshed
    ):
        raise ValueError("Job entry authority differs from submission")
    job = records["job.json"]
    return {key: job[key] for key in ("id", "name", "principal", "cluster", "intent_sha256", "script_sha256")}


def create_course_root(parent: Path) -> Path:
    """Exclusively create the fixed course root and empty checkout parents."""
    if parent != provision.COURSE.parent or not parent.is_absolute() or parent.resolve() != parent:
        raise ValueError("Course parent must be an absolute canonical path")
    parent_fd = wheels._directory(parent, private=True)
    try:
        os.mkdir("python-test-anchoring", 0o700, dir_fd=parent_fd)
        root_fd = os.open(
            "python-test-anchoring", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd
        )
        try:
            info = os.fstat(root_fd)
            if info.st_uid != os.getuid() or info.st_mode & 0o077 or os.listdir(root_fd):
                raise ValueError("New course root is not private and empty")
            os.mkdir("logs", 0o700, dir_fd=root_fd)
            os.fsync(root_fd)
        finally:
            os.close(root_fd)
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)
    return parent / "python-test-anchoring"


def pack_transport(bundle: Path, *, manifest_sha256: str, intent: dict[str, Any]) -> bytes:
    """Frame only the exporter's exact fixed controller files for transport."""
    validate_intent(intent)
    inputs = export.load_binding(bundle, manifest_sha256=manifest_sha256)
    manifest = json.loads(wheels._read(bundle / "manifest.json", export.MAX_MANIFEST_BYTES))
    if (
        intent["bundle_manifest_sha256"] != manifest_sha256
        or intent["inputs_sha256"] != inputs.digest()
        or intent["source_commit"] != manifest["source_commit"]
        or intent["initial_requirements"]
        != provision.initial_requirements(inputs, bundle / "course/checkouts/pilot")
    ):
        raise ValueError("Transport intent differs from the reviewed export")
    evidence = wheels._read(bundle / "allocation-evidence", export.MAX_EVIDENCE_BYTES)
    if hashlib.sha256(evidence).hexdigest() != intent["allocation_evidence_sha256"]:
        raise ValueError("Transport allocation evidence differs from intent")
    files = {
        f"checkouts/pilot/{name}": wheels._read(bundle / "course/checkouts/pilot" / name)
        for name in sorted(inputs.files)
    }
    header = canonical(
        {
            "version": 1,
            "bundle_manifest_sha256": manifest_sha256,
            "inputs_sha256": inputs.digest(),
            "reviewed_plan_sha256": intent["reviewed_plan_sha256"],
            "source_commit": intent["source_commit"],
            "course_root": intent["course_root"],
            "allocation_evidence_sha256": intent["allocation_evidence_sha256"],
            "allocation_evidence_bytes": len(evidence),
            "allocation_unit_upper_bound": inputs.allocation_unit_upper_bound,
            "files": {
                name: {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
                for name, raw in files.items()
            },
        }
    )
    payload_size = (
        len(TRANSPORT_MAGIC)
        + 4
        + len(header)
        + sum(8 + len(raw) for raw in files.values())
        + 8
        + len(evidence)
    )
    if payload_size > MAX_TRANSPORT_BYTES:
        raise ValueError("Transport bundle exceeds byte limit")
    payload = bytearray(TRANSPORT_MAGIC)
    payload.extend(struct.pack(">I", len(header)))
    payload.extend(header)
    for raw in files.values():
        payload.extend(struct.pack(">Q", len(raw)))
        payload.extend(raw)
    payload.extend(struct.pack(">Q", len(evidence)))
    payload.extend(evidence)
    return bytes(payload)


def _write_relative(root: int, name: str, raw: bytes) -> None:
    parts = Path(name).parts
    parent = os.dup(root)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            os.close(parent)
            parent = child
        fd = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), 0o444)
    finally:
        os.close(parent)


def receive_transport(
    payload: bytes,
    parent: Path,
    *,
    intent: dict[str, Any],
    expected_manifest_sha256: str,
    expected_plan_sha256: str,
    fresh_admission: dict[str, Any],
    review_authority: ReviewAuthority | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Check independent export/plan, authority, destination and quota before root creation."""
    validate_intent(intent)
    validate_fresh_admission(intent, fresh_admission, review_authority=review_authority)
    if fresh_admission["version"] != 2 or fresh_admission["course_root_absent"] is not True:
        raise ValueError("Root creation requires absent-root admission")
    expected_root = Path(intent["course_root"])
    if (
        expected_manifest_sha256 != intent["bundle_manifest_sha256"]
        or expected_plan_sha256 != intent["reviewed_plan_sha256"]
        or not parent.is_absolute()
        or parent.resolve() != parent
        or parent != expected_root.parent
    ):
        raise ValueError("Transport destination or reviewed digest differs from launch intent")
    parent_fd = wheels._directory(parent, private=True)
    try:
        parent_info = os.fstat(parent_fd)
        if parent_info.st_uid != fresh_admission["parent_uid"] or parent_info.st_mode & 0o022:
            raise ValueError("Course parent ownership differs from fresh admission")
        try:
            os.stat(expected_root.name, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise ValueError("Course destination already exists; reconcile before transfer")
    finally:
        os.close(parent_fd)
    if len(payload) > MAX_TRANSPORT_BYTES or not payload.startswith(TRANSPORT_MAGIC):
        raise ValueError("Invalid transport frame")
    offset = len(TRANSPORT_MAGIC)
    if len(payload) < offset + 4:
        raise ValueError("Truncated transport header")
    header_size = struct.unpack_from(">I", payload, offset)[0]
    offset += 4
    if not 0 < header_size <= MAX_RECORD or len(payload) < offset + header_size:
        raise ValueError("Invalid transport header size")
    header_bytes = payload[offset : offset + header_size]
    offset += header_size
    header = json.loads(header_bytes)
    if header_bytes != canonical(header) or set(header) != {
        "version",
        "bundle_manifest_sha256",
        "inputs_sha256",
        "reviewed_plan_sha256",
        "source_commit",
        "course_root",
        "allocation_unit_upper_bound",
        "allocation_evidence_sha256",
        "allocation_evidence_bytes",
        "files",
    }:
        raise ValueError("Noncanonical or unsupported transport header")
    sha(header["bundle_manifest_sha256"])
    sha(header["inputs_sha256"])
    unit = header["allocation_unit_upper_bound"]
    if (
        type(header["version"]) is not int
        or header["version"] != 1
        or type(unit) is not int
        or not 4096 <= unit <= 65536
        or unit & (unit - 1)
        or type(header["allocation_evidence_bytes"]) is not int
        or not 1 <= header["allocation_evidence_bytes"] <= export.MAX_EVIDENCE_BYTES
        or header["bundle_manifest_sha256"] != expected_manifest_sha256
        or header["reviewed_plan_sha256"] != expected_plan_sha256
        or header["source_commit"] != intent["source_commit"]
        or header["inputs_sha256"] != intent["inputs_sha256"]
        or header["course_root"] != intent["course_root"]
        or header["allocation_unit_upper_bound"] != intent["allocation_unit_upper_bound"]
        or header["allocation_evidence_sha256"] != intent["allocation_evidence_sha256"]
    ):
        raise ValueError("Invalid transport binding")
    expected_names = {f"checkouts/pilot/{name}" for name in provision.FILES}
    rows = header["files"]
    if type(rows) is not dict or set(rows) != expected_names:
        raise ValueError("Transport file set differs from fixed controller inputs")
    content: dict[str, bytes] = {}
    total = 0
    for name in sorted(expected_names):
        row = rows[name]
        if type(row) is not dict or set(row) != {"sha256", "bytes"}:
            raise ValueError("Invalid transport file row")
        sha(row["sha256"])
        if intent["transport_files"].get(name) != row["sha256"]:
            raise ValueError("Transport file differs from independent intent binding")
        size = row["bytes"]
        if type(size) is not int or size < 0 or len(payload) < offset + 8:
            raise ValueError("Invalid transport file size")
        framed_size = struct.unpack_from(">Q", payload, offset)[0]
        offset += 8
        if framed_size != size or len(payload) < offset + size:
            raise ValueError("Truncated transport file")
        raw = payload[offset : offset + size]
        offset += size
        if hashlib.sha256(raw).hexdigest() != row["sha256"]:
            raise ValueError("Transport file hash mismatch")
        total += size
        if total > MAX_TRANSPORT_BYTES:
            raise ValueError("Transport content exceeds byte limit")
        content[name] = raw
    input_files = {name.removeprefix("checkouts/pilot/"): row["sha256"] for name, row in rows.items()}
    if provision.ReviewedInputs(input_files, unit).digest() != header["inputs_sha256"]:
        raise ValueError("Transport input digest mismatch")
    if len(payload) < offset + 8:
        raise ValueError("Truncated allocation evidence")
    evidence_size = struct.unpack_from(">Q", payload, offset)[0]
    offset += 8
    if evidence_size != header["allocation_evidence_bytes"] or len(payload) < offset + evidence_size:
        raise ValueError("Invalid allocation evidence frame")
    evidence_bytes = payload[offset : offset + evidence_size]
    offset += evidence_size
    if hashlib.sha256(evidence_bytes).hexdigest() != intent["allocation_evidence_sha256"]:
        raise ValueError("Allocation evidence hash differs from independent intent")
    evidence = json.loads(evidence_bytes)
    if (
        type(evidence) is not dict
        or set(evidence) != {"version", "filesystem", "observed_at", "allocation_unit_upper_bound", "source"}
        or type(evidence["version"]) is not int
        or evidence["version"] != 1
        or evidence["filesystem"] != intent["filesystem"]
        or evidence["allocation_unit_upper_bound"] != intent["allocation_unit_upper_bound"]
        or not isinstance(evidence["source"], str)
        or not evidence["source"].strip()
    ):
        raise ValueError("Allocation evidence does not match launch intent")
    if offset != len(payload):
        raise ValueError("Trailing transport bytes")
    validate_fresh_admission(intent, fresh_admission, review_authority=review_authority)
    root = create_course_root(parent)
    root_fd = wheels._directory(root, private=True)
    try:
        directories = {parent for name in content for parent in Path(name).parents} - {Path(".")}
        for directory in sorted(directories, key=lambda path: (len(path.parts), path.as_posix())):
            parent_fd = os.dup(root_fd)
            try:
                for part in directory.parts[:-1]:
                    child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
                    os.close(parent_fd)
                    parent_fd = child
                os.mkdir(directory.name, 0o700, dir_fd=parent_fd)
            finally:
                os.close(parent_fd)
        for name, raw in content.items():
            _write_relative(root_fd, name, raw)
        os.fsync(root_fd)
    finally:
        os.close(root_fd)
    return root, header


def render_cpu_batch(intent: dict[str, Any], *, course_root: Path | None = None) -> str:
    """Render a fixed held, non-GPU CPU job; return bytes for independent review."""
    course_root = provision.COURSE if course_root is None else course_root
    validate_intent(intent)
    if (
        not course_root.is_absolute()
        or course_root != provision.COURSE
        or str(course_root) != intent["course_root"]
        or JOB_NAME.fullmatch(intent.get("job_name", "")) is None
        or intent.get("job") != JOB_PROFILE
        or intent.get("task") != "T030"
    ):
        raise ValueError("Intent does not match the fixed CPU job profile")
    checkout = course_root / "checkouts/pilot"
    python = provision.metadata.KNOWN_PYTHON
    payload = base64.urlsafe_b64encode(canonical(intent)).decode("ascii")
    trampoline = checkout / "scripts/slurm/pace_trampoline.py"
    command = shlex.join([str(python), "-I", "-S", "-B", str(trampoline), payload])
    return "\n".join(
        [
            "#!/bin/bash",
            f"#SBATCH --job-name={intent['job_name']}",
            "#SBATCH --account=coc",
            "#SBATCH --qos=coc-ice",
            "#SBATCH --partition=coc-cpu",
            "#SBATCH --nodes=1",
            "#SBATCH --ntasks=1",
            "#SBATCH --cpus-per-task=2",
            "#SBATCH --mem=8192M",
            "#SBATCH --time=00:30:00",
            "#SBATCH --no-requeue",
            "#SBATCH --hold",
            "#SBATCH --export=NIL",
            "#SBATCH --output=/dev/null",
            "#SBATCH --error=/dev/null",
            "set -euo pipefail",
            "umask 077",
            "unset PYTHONPATH PYTHONHOME LD_PRELOAD",
            "export PATH=/usr/bin:/bin",
            f"cd {shlex.quote(str(checkout))}",
            f"exec {command}",
            "",
        ]
    )


def make_intent(
    bundle: Path,
    *,
    manifest_sha256: str,
    authority_actor: str,
    session: str,
    epoch: int,
    attempt_id: str,
    reviewed_plan_sha256: str,
    course_root: Path | None = None,
) -> dict[str, Any]:
    inputs = export.load_binding(bundle, manifest_sha256=manifest_sha256)
    manifest = json.loads(wheels._read(bundle / "manifest.json", export.MAX_MANIFEST_BYTES))
    evidence = json.loads(wheels._read(bundle / "allocation-evidence", export.MAX_EVIDENCE_BYTES))
    if (
        type(evidence) is not dict
        or set(evidence) != {"version", "filesystem", "observed_at", "allocation_unit_upper_bound", "source"}
        or type(evidence["version"]) is not int
        or evidence["version"] != 1
        or not isinstance(evidence["filesystem"], str)
        or not Path(evidence["filesystem"]).is_absolute()
        or not isinstance(evidence["source"], str)
        or not evidence["source"].strip()
        or evidence["allocation_unit_upper_bound"] != inputs.allocation_unit_upper_bound
        or type(evidence["allocation_unit_upper_bound"]) is not int
    ):
        raise ValueError("Allocation basis is absent or mismatched")
    try:
        observed = datetime.fromisoformat(evidence["observed_at"].replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        raise ValueError("Allocation basis observation time is invalid") from None
    if observed.tzinfo is None:
        raise ValueError("Allocation basis observation must include a timezone")
    if (
        authority_actor not in {"clinder2", "florinbrunner"}
        or not re.fullmatch(r"[A-Za-z0-9-]{16,80}", session)
        or type(epoch) is not int
        or epoch < 1
        or str(uuid.UUID(attempt_id)) != attempt_id
        or not re.fullmatch(r"[0-9a-f]{64}", reviewed_plan_sha256)
    ):
        raise ValueError("Invalid T030 launch identity or reviewed plan binding")
    evidence_sha = hashlib.sha256((bundle / "allocation-evidence").read_bytes()).hexdigest()
    if manifest["allocation_basis"]["evidence_sha256"] != evidence_sha:
        raise ValueError("Allocation evidence no longer matches export manifest")
    files = {f"checkouts/pilot/{name}": digest for name, digest in sorted(inputs.files.items())}
    return {
        "version": 1,
        "task": "T030",
        "authority_actor": authority_actor,
        "session": session,
        "epoch": epoch,
        "attempt_id": attempt_id,
        "reviewed_plan_sha256": reviewed_plan_sha256,
        "bundle_manifest_sha256": manifest_sha256,
        "source_commit": manifest["source_commit"],
        "inputs_sha256": inputs.digest(),
        "allocation_evidence_sha256": evidence_sha,
        "allocation_unit_upper_bound": inputs.allocation_unit_upper_bound,
        "initial_requirements": provision.initial_requirements(inputs, bundle / "course/checkouts/pilot"),
        "course_root": str(course_root or provision.COURSE),
        "filesystem": evidence["filesystem"],
        "input_files": inputs.files,
        "transport_files": files,
        "job": JOB_PROFILE,
        "job_name": f"team18-cpu-{attempt_id.replace('-', '')[:12]}",
    }


def write_intent(state: Path, intent: dict[str, Any]) -> Path:
    """Durably bind intent before any submit callback can run."""
    validate_intent(intent)
    if not state.is_dir() or state.is_symlink():
        raise ValueError("Course state directory is unavailable")
    path = state / f"launch-intent-{intent['attempt_id']}.json"
    try:
        _write_once(path, intent)
    except FileExistsError:
        if _read_record(path) != intent:
            raise ValueError("Existing launch intent requires reconciliation") from None
        parent = wheels._directory(state, private=True)
        try:
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            os.fsync(parent)
        finally:
            os.close(parent)
    return path


def _job_id(output: str) -> str:
    rows = output.splitlines()
    if len(rows) != 1:
        raise ValueError("Ambiguous sbatch response; reconcile by unique job name")
    match = re.fullmatch(r"([1-9][0-9]*)(?:;(ice-slurm))?\s*", rows[0])
    if match is None or match[2] not in (None, JOB_PROFILE["cluster"]):
        raise ValueError("Unrecognized sbatch response; reconcile by unique job name")
    return match[1]


def _candidate(candidates: list[dict[str, str]], intent: dict[str, Any], submitted_id: str | None) -> str:
    matches = [
        row
        for row in candidates
        if row.get("name") == intent["job_name"]
        and row.get("principal") == JOB_PROFILE["principal"]
        and row.get("cluster") == JOB_PROFILE["cluster"]
    ]
    if len(matches) != 1 or not re.fullmatch(r"[1-9][0-9]*", matches[0].get("id", "")):
        raise ValueError("Submission identity unresolved; do not resubmit")
    job_id = matches[0]["id"]
    if submitted_id is not None and job_id != submitted_id:
        raise ValueError("sbatch response differs from unique job lookup")
    return job_id


def submit_once(
    state: Path,
    intent: dict[str, Any],
    *,
    fresh_admission: dict[str, Any] | None,
    submit: Callable[[str], str],
    lookup: Callable[[str, str, str], list[dict[str, str]]],
    review_authority: ReviewAuthority | None = None,
) -> dict[str, str]:
    """Submit once after durable intent; a restart can only reconcile by identity."""
    validate_intent(intent)
    attempt = state / f"launch-{intent['attempt_id']}"
    historical = (attempt / "submission-started.json").exists() or (attempt / "job.json").exists()
    intent_path = state / f"launch-intent-{intent['attempt_id']}.json"
    if historical:
        if _read_record(intent_path) != intent:
            raise ValueError("Existing launch intent requires reconciliation")
    else:
        if fresh_admission is None:
            raise ValueError("Fresh REVIEW authority and quota admission required before first write")
        if (state == provision.COURSE / "logs") != (fresh_admission.get("version") == 3):
            raise ValueError("Course submission requires prepared-root admission and fixed logs")
        validate_fresh_admission(intent, fresh_admission, review_authority=review_authority)
        intent_path = write_intent(state, intent)
    intent_sha = hashlib.sha256(wheels._read(intent_path, MAX_RECORD)).hexdigest()
    script = render_cpu_batch(intent)
    script_sha = hashlib.sha256(script.encode()).hexdigest()
    state_fd = wheels._directory(state, private=True)
    try:
        if not historical:
            try:
                os.mkdir(attempt.name, 0o700, dir_fd=state_fd)
            except FileExistsError:
                pass
        # Lookup-only recovery requires the original namespace; never recreate it.
        attempt_fd = wheels._directory(attempt, private=True)
        try:
            # Retry may see mkdir from an interrupted invocation. Re-establish
            # durability of both the existing namespace and its parent entry.
            os.fsync(attempt_fd)
            os.fsync(state_fd)
        finally:
            os.close(attempt_fd)
    finally:
        os.close(state_fd)
    lock_fd = os.open(
        attempt / "launcher.lock", os.O_RDWR | (0 if historical else os.O_CREAT) | os.O_NOFOLLOW, 0o600
    )
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        receipt_path = attempt / "job.json"
        if receipt_path.exists():
            receipt = _read_record(receipt_path)
            if receipt.get("intent_sha256") != intent_sha or receipt.get("script_sha256") != script_sha:
                raise ValueError("Existing job receipt belongs to another intent")
            return {
                key: receipt[key]
                for key in ("id", "name", "principal", "cluster", "intent_sha256", "script_sha256")
            }
        started = attempt / "submission-started.json"
        response_path = attempt / "sbatch-response.json"
        submitted_id: str | None = None
        admission_path = attempt / "pre-submit-admission.json"
        if started.exists():
            marker = _read_record(started)
            if (
                marker.get("version") != 1
                or marker.get("intent_sha256") != intent_sha
                or marker.get("script_sha256") != script_sha
            ):
                raise ValueError("Submission marker belongs to another intent")
            admission_record = _read_record(admission_path)
            admission = admission_record.get("admission")
            if type(admission) is not dict:
                raise ValueError("Pre-submit admission record is malformed")
            admission_sha = hashlib.sha256(wheels._read(admission_path, MAX_RECORD)).hexdigest()
            if (
                admission_record.get("version") != 1
                or admission_record.get("intent_sha256") != intent_sha
                or marker.get("admission_sha256") != admission_sha
            ):
                raise ValueError("Pre-submit admission record requires reconciliation")
            validate_fresh_admission(intent, admission, require_fresh=False)
            if response_path.exists():
                response = _read_record(response_path)
                if (
                    response.get("version") != 1
                    or response.get("intent_sha256") != intent_sha
                    or response.get("script_sha256") != script_sha
                    or not re.fullmatch(r"[1-9][0-9]*", response.get("id", ""))
                ):
                    raise ValueError("Stored sbatch response requires reconciliation")
                submitted_id = response["id"]
        else:
            if admission_path.exists() or fresh_admission is None:
                raise ValueError("Pre-submit admission is incomplete; reconcile without submitting")
            validate_fresh_admission(intent, fresh_admission, review_authority=review_authority)
            admission_record = {"version": 1, "intent_sha256": intent_sha, "admission": fresh_admission}
            _write_once(admission_path, admission_record)
            admission_sha = hashlib.sha256(wheels._read(admission_path, MAX_RECORD)).hexdigest()
            _write_once(
                started,
                {
                    "version": 1,
                    "intent_sha256": intent_sha,
                    "script_sha256": script_sha,
                    "admission_sha256": admission_sha,
                },
            )
            # Marker is already durable: expiry here makes this attempt lookup-only.
            validate_fresh_admission(intent, fresh_admission, review_authority=review_authority)
            try:
                submitted_id = _job_id(submit(script))
            except Exception:
                submitted_id = None
            else:
                _write_once(
                    response_path,
                    {
                        "version": 1,
                        "intent_sha256": intent_sha,
                        "script_sha256": script_sha,
                        "id": submitted_id,
                    },
                )
        job_name = intent.get("job_name")
        if not isinstance(job_name, str):
            raise ValueError("Launch job name is invalid")
        job_id = _candidate(
            lookup(job_name, CPU_PRINCIPAL, CPU_CLUSTER),
            intent,
            submitted_id,
        )
        receipt = {
            "version": 1,
            "intent_sha256": intent_sha,
            "id": job_id,
            "name": job_name,
            "principal": JOB_PROFILE["principal"],
            "cluster": JOB_PROFILE["cluster"],
            "script_sha256": script_sha,
        }
        _write_once(receipt_path, receipt)
        return {
            key: receipt[key]
            for key in ("id", "name", "principal", "cluster", "intent_sha256", "script_sha256")
        }
    finally:
        os.close(lock_fd)


def pidinfo_job(output: str, expected_job_id: str) -> int:
    match = PIDINFO.fullmatch(output)
    if match is None or match["job"] != expected_job_id:
        raise ValueError("Current process is not a member of the recorded Slurm job")
    remaining = int(match["seconds"])
    if remaining <= 30 or remaining > CPU_JOB_SECONDS:
        raise ValueError("Insufficient or impossible CPU job time remaining")
    return remaining


def cgroup_job(text: str, expected_job_id: str) -> None:
    """Require this process's unified cgroup path to name the same Slurm job."""
    if len(text.encode()) > 16_384:
        raise ValueError("Cgroup membership output exceeds bound")
    unified = [line.partition("::")[2] for line in text.splitlines() if line.startswith("0::")]
    if len(unified) != 1:
        raise ValueError("Unified Slurm cgroup membership is unavailable")
    components = Path(unified[0]).parts
    if f"job_{expected_job_id}" not in components:
        raise ValueError("Current process cgroup differs from the recorded CPU job")


def pending_cpu_job(text: str, job_id: str, intent: dict[str, Any]) -> None:
    rows = text.splitlines()
    if len(rows) != 1:
        raise ValueError("Ambiguous pending CPU job observation")
    fields = dict(part.split("=", 1) for part in shlex.split(rows[0]) if "=" in part)
    expected = {
        "JobId": job_id,
        "JobName": intent["job_name"],
        "UserId": f"{JOB_PROFILE['principal']}({provision.UID})",
        "JobState": "PENDING",
        "Reason": "JobHeldUser",
        "Partition": JOB_PROFILE["partition"],
        "Account": JOB_PROFILE["account"],
        "QOS": JOB_PROFILE["qos"],
        "NumNodes": "1",
        "NumCPUs": "2",
        "Requeue": "0",
        "Restarts": "0",
        "TimeLimit": "00:30:00",
    }
    if any(fields.get(key) != value for key, value in expected.items()):
        raise ValueError("Held CPU job differs from bound intent")
    if fields.get("MinMemoryNode") not in {"8G", "8192M"}:
        raise ValueError("Held CPU job memory differs from the fixed profile")
    tres: dict[str, str] = {}
    for item in fields.get("ReqTRES", "").split(","):
        key, separator, value = item.partition("=")
        if not separator or key in tres or "gpu" in key.lower():
            raise ValueError("Held CPU job has an unsupported resource request")
        tres[key] = value
    if tres.get("cpu") != "2" or tres.get("mem") not in {"8G", "8192M"} or tres.get("node") != "1":
        raise ValueError("Held CPU job requested resources differ from the fixed profile")


def release_once(
    state: Path,
    intent: dict[str, Any],
    receipt: dict[str, str],
    *,
    job_text: str,
    release: Callable[[str], None],
    review_authority: ReviewAuthority | None = None,
) -> None:
    """Release only the single bound user-held job; uncertain release requires reconciliation."""
    validate_intent(intent)
    if review_authority is None:
        raise ValueError("Fresh REVIEW authority required before release")
    attempt = state / f"launch-{intent['attempt_id']}"
    intent_path = state / f"launch-intent-{intent['attempt_id']}.json"
    if _read_record(intent_path) != intent:
        raise ValueError("Release intent differs from the durable launch intent")
    admitted = _read_record(attempt / "pre-submit-admission.json").get("admission")
    if type(admitted) is not dict or admitted.get("version") not in (2, 3):
        raise ValueError("Historical lease authority cannot release a job")
    validate_fresh_admission(intent, admitted, require_fresh=False)

    def authorize_release() -> None:
        current = review_authority.binding(intent)
        if admitted["version"] == 3:
            if state != provision.COURSE / "logs" or admitted["prepared_root"] != _prepared_identity():
                raise ValueError("Prepared root changed before release")
            inputs = provision.ReviewedInputs(intent["input_files"], intent["allocation_unit_upper_bound"])
            provision._verify_inputs(inputs, inputs.digest(), prepared_only=True, launch_intent=intent)
        retained = admitted["review_authority"]
        refreshed = {"ledger_head", "server_time", "snapshot_sha256"}
        if any(current[key] != value for key, value in retained.items() if key not in refreshed):
            raise ValueError("Release authority differs from the approved submission attempt")

    # The root now exists. Revalidate reservation and owner scope, never fabricate
    # a fresh absent-root observation; job entry separately obtains fresh quota.
    authorize_release()
    stored = _read_record(attempt / "job.json")
    marker = attempt / "submission-started.json"
    started = _read_record(marker)
    if (
        stored.get("id") != receipt.get("id")
        or stored.get("name") != intent.get("job_name")
        or stored.get("principal") != JOB_PROFILE["principal"]
        or stored.get("cluster") != JOB_PROFILE["cluster"]
        or stored.get("intent_sha256")
        != hashlib.sha256(
            wheels._read(state / f"launch-intent-{intent['attempt_id']}.json", MAX_RECORD)
        ).hexdigest()
        or stored.get("script_sha256") != started.get("script_sha256")
        or started.get("intent_sha256") != stored.get("intent_sha256")
        or started.get("admission_sha256")
        != hashlib.sha256(wheels._read(attempt / "pre-submit-admission.json", MAX_RECORD)).hexdigest()
        or stored.get("script_sha256") != hashlib.sha256(render_cpu_batch(intent).encode()).hexdigest()
    ):
        raise ValueError("Job receipt does not match the durable launch intent")
    pending_cpu_job(job_text, receipt["id"], intent)
    release_marker = attempt / "release-started.json"
    if release_marker.exists():
        raise ValueError("Release outcome requires scheduler reconciliation; do not repeat")
    authorize_release()
    authority_path = attempt / "release-authority.json"
    source_paths = {
        "status": (attempt / "authority-status.json", review_authority.status_snapshot),
        "plan": (attempt / "authority-plan.json", review_authority.reviewed_plan),
        "owner_source": (
            attempt / "authority-source.txt",
            review_authority.owner_decision_source.encode("utf-8"),
        ),
    }
    if authority_path.exists() or any(path.exists() for path, _ in source_paths.values()):
        raise ValueError("Partial release authority requires reconciliation; do not repeat")
    for path, raw in source_paths.values():
        _write_source_once(path, raw)
    _write_once(
        authority_path,
        {
            "version": 1,
            "intent_sha256": stored["intent_sha256"],
            "job_sha256": hashlib.sha256(wheels._read(attempt / "job.json", MAX_RECORD)).hexdigest(),
            "binding": review_authority.binding(intent),
            "sources": {name: hashlib.sha256(raw).hexdigest() for name, (_, raw) in source_paths.items()},
        },
    )
    _write_once(
        release_marker,
        {
            "version": 1,
            "id": receipt["id"],
            "intent_sha256": stored["intent_sha256"],
            "authority_sha256": hashlib.sha256(wheels._read(authority_path, MAX_RECORD)).hexdigest(),
        },
    )
    authorize_release()
    release(receipt["id"])


def verify_cpu_job(
    intent: dict[str, Any],
    receipt: dict[str, str],
    *,
    job_text: str,
    pidinfo_text: str,
    cgroup_text: str,
    node: str,
    quota_text: str,
    allocation: runtime.AllocationSnapshot,
    environ: Mapping[str, str],
) -> CPUAdmission:
    """Require live CPU job, this process's pidinfo membership, fresh quota and bound tree."""
    validate_intent(intent)
    if (
        intent.get("job") != JOB_PROFILE
        or intent.get("task") != "T030"
        or receipt
        != {
            "id": receipt.get("id"),
            "name": intent["job_name"],
            "principal": JOB_PROFILE["principal"],
            "cluster": JOB_PROFILE["cluster"],
        }
        or not re.fullmatch(r"[1-9][0-9]*", receipt["id"])
    ):
        raise ValueError("CPU job receipt differs from reviewed intent")
    if (
        environ.get("SLURM_JOB_ID") != receipt["id"]
        or environ.get("SLURM_JOB_NAME") != intent["job_name"]
        or environ.get("SLURM_CLUSTER_NAME") != JOB_PROFILE["cluster"]
    ):
        raise ValueError("Launcher environment differs from the recorded CPU job")
    rows = job_text.splitlines()
    if len(rows) != 1:
        raise ValueError("Ambiguous CPU job observation")
    fields = dict(part.split("=", 1) for part in shlex.split(rows[0]) if "=" in part)
    if fields.get("JobName") != intent["job_name"]:
        raise ValueError("CPU job name differs from launch intent")
    remaining = provision.job_admission(job_text, receipt["id"], node)
    pid_remaining = pidinfo_job(pidinfo_text, receipt["id"])
    cgroup_job(cgroup_text, receipt["id"])
    unit = intent["allocation_unit_upper_bound"]
    if allocation.allocation_unit > unit or provision._charged(allocation, unit) > provision.RESERVE:
        raise ValueError("Fresh course allocation exceeds reviewed preparation estimate")
    startup_bytes, startup_entries = provision._startup_growth(unit)
    initial = intent["initial_requirements"]
    requirements = provision._phase_requirements(
        initial["staging_bytes"] + startup_bytes,
        initial["staging_entries"] + startup_entries,
        unit,
        time.monotonic() + 15,
        attempt=None,
    )
    if (
        requirements["existing_charged_bytes"] != provision._charged(allocation, unit)
        or requirements["existing"]["entries"] != allocation.entries
        or not requirements["course_budget_fits"]
    ):
        raise ValueError("Course preparation changed or exceeds phase budget")
    capacity = provision.home_quota.from_text(
        quota_text,
        required_bytes=requirements["required_bytes"],
        required_entries=requirements["required_entries"],
    )
    free, entries = capacity.nominal_user_bytes, capacity.available_entries
    return CPUAdmission(
        receipt["id"],
        min(remaining, pid_remaining),
        free,
        entries,
        allocation.bytes,
        allocation.entries,
        allocation.allocation_unit,
    )


def run_prepared(
    bundle: Path,
    intent: dict[str, Any],
    receipt: dict[str, str],
    *,
    manifest_sha256: str,
    job_text: str,
    pidinfo_text: str,
    cgroup_text: str,
    node: str,
    quota_text: str,
    allocation: runtime.AllocationSnapshot,
    environ: Mapping[str, str],
) -> Path:
    """Connect verified export and current CPU admission to the existing installer."""
    inputs = export.load_binding(bundle, manifest_sha256=manifest_sha256)
    if intent["bundle_manifest_sha256"] != manifest_sha256 or intent["inputs_sha256"] != inputs.digest():
        raise ValueError("Launcher intent does not bind this export")
    verify_cpu_job(
        intent,
        receipt,
        job_text=job_text,
        pidinfo_text=pidinfo_text,
        cgroup_text=cgroup_text,
        node=node,
        quota_text=quota_text,
        allocation=allocation,
        environ=environ,
    )
    return provision.run_prepared(inputs, reviewed_sha256=inputs.digest(), job_id=receipt["id"])


def run_job(payload: str) -> Path:
    """Job-side entry: collect actual membership and admissions before installation."""
    if len(payload) > MAX_RECORD * 2:
        raise ValueError("Launch intent payload exceeds bound")
    try:
        raw = base64.urlsafe_b64decode(payload.encode("ascii"))
        intent = json.loads(raw)
    except (ValueError, UnicodeError, json.JSONDecodeError):
        raise ValueError("Invalid embedded launch intent") from None
    if raw != canonical(intent) or type(intent) is not dict:
        raise ValueError("Job launch intent is noncanonical")
    validate_intent(intent)
    input_files = intent["input_files"]
    allocation_unit = intent["allocation_unit_upper_bound"]
    if not isinstance(input_files, dict) or type(allocation_unit) is not int:
        raise ValueError("Job intent input binding is malformed")
    inputs = provision.ReviewedInputs(input_files, allocation_unit)
    expected_transport = {f"checkouts/pilot/{name}": digest for name, digest in inputs.files.items()}
    if (
        intent.get("task") != "T030"
        or intent.get("job") != JOB_PROFILE
        or JOB_NAME.fullmatch(intent.get("job_name", "")) is None
        or set(inputs.files) != provision.FILES
        or inputs.digest() != intent.get("inputs_sha256")
        or intent.get("transport_files") != expected_transport
        or intent.get("reviewed_plan_sha256") is None
        or not re.fullmatch(r"[0-9a-f]{64}", intent["reviewed_plan_sha256"])
    ):
        raise ValueError("Job intent does not bind the reviewed CPU plan and inputs")
    provision._target()
    job_id = os.environ.get("SLURM_JOB_ID", "")
    if not re.fullmatch(r"[1-9][0-9]*", job_id):
        raise ValueError("Current Slurm job identity is unavailable")
    if os.environ.get("SLURM_JOB_NAME") != intent["job_name"]:
        raise ValueError("Current Slurm job name differs from launch intent")
    durable_receipt = read_job_authority(provision.COURSE / "logs", intent, job_id)
    deadline = time.monotonic() + 90
    job_text = provision._command(
        [str(provision.SCONTROL), "show", "job", "-o", job_id], deadline, limit=32_768
    ).output.decode("utf-8")
    pidinfo_text = provision._command(
        [str(provision.SCONTROL), "pidinfo", str(os.getpid())], deadline, limit=4096
    ).output.decode("utf-8")
    quota_text = provision.home_quota.observe(deadline)
    cgroup_text = Path("/proc/self/cgroup").read_text(encoding="utf-8")
    allocation = runtime.course_allocation(provision.COURSE, deadline=deadline)
    receipt = {key: durable_receipt[key] for key in ("id", "name", "principal", "cluster")}
    verify_cpu_job(
        intent,
        receipt,
        job_text=job_text,
        pidinfo_text=pidinfo_text,
        cgroup_text=cgroup_text,
        node=socket.gethostname(),
        quota_text=quota_text,
        allocation=allocation,
        environ=os.environ,
    )
    provision._verify_inputs(inputs, inputs.digest(), prepared_only=True, job_id=job_id, launch_intent=intent)
    if read_job_authority(provision.COURSE / "logs", intent, job_id) != durable_receipt:
        raise ValueError("Job authority changed during entry admission")
    return provision.run_prepared(inputs, reviewed_sha256=inputs.digest(), job_id=job_id)
