"""Exact allocation and frozen original-group checks for the Mistral standby."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from . import mistral_replication as original
from .manifest import keys

ROUTE = "mistral-ab-standby"
NAME = "team18-mistral-standby"
SECONDS = 14_400
CAP = 149_415
MANIFEST_SHA256 = (
    "d216871253e07c8f7f3f75fb4789ce236933f7f01e14a19a046adb9970ad48c5"  # pragma: allowlist secret
)
OWNER = f"{original.GATE}/standby-owner-approval.json"
OWNER_SHA256 = "52f041063930dcb273477f3239ad0a116a5346a69910a250f6e8d5e39ab7f35d"  # pragma: allowlist secret
ORIGINAL_JOURNAL_SHA256 = (
    "5d47dc3cd5060281b9c396c9aed2d3b6a34132c4adfbe2fb433009102f8c01ff"  # pragma: allowlist secret
)
ORIGINAL_JOBS = tuple(str(job) for job in range(7446355, 7446372))
ORIGINAL_SUBMIT = "2026-12-01T02:55:39"
CUTOVER = f"{original.GATE}/standby-cutover.json"
RECOVERY_JOB = "7476758"
EXPIRED_ORIGINALS = ORIGINAL_JOBS[9:]
EXPIRED_TIMES = (
    ("19:34:45", "19:34:49", "4"),
    ("20:27:15", "20:27:18", "3"),
    ("20:27:46", "20:27:48", "2"),
    ("20:28:16", "20:28:19", "3"),
    ("20:28:47", "20:28:49", "2"),
    ("20:29:17", "20:29:20", "3"),
    ("20:29:48", "20:29:51", "3"),
    ("20:30:18", "20:30:21", "3"),
)
EXPIRED_ALLOC_TRES = "billing=8,cpu=8,gres/gpu:a100=1,gres/gpu=1,mem=32G,node=1"
EXPIRED_LOG_SHA256 = {
    "7446364": (
        "c27a87099e31bef3fc3d936a0823c9bb588785680d0546100e441500cd6897c7"  # pragma: allowlist secret
    ),
    "7446365": (
        "42b3c3237861deee4703c355e2169a7b5a76d829bd6b74e26b68455dd2a444ff"  # pragma: allowlist secret
    ),
    "7446366": (
        "6ba6de7f0b5b78f410ec01a17e373cb2d6d70eeb628ab53e28418cf6ad7d3a25"  # pragma: allowlist secret
    ),
    "7446367": (
        "88c090af6657d57a4e94a9ca712fa1aeb3bce73bb0aaa6218c65c1b8880693c9"  # pragma: allowlist secret
    ),
    "7446368": (
        "e80aab57e67d63f3af05ec0cedda707cc3c2f56d39abd50bbbf678860e49113c"  # pragma: allowlist secret
    ),
    "7446369": (
        "8f0ffa2d565eecaff7a01ae5573e4f299161a593a48a8d475587f753c9c5e004"  # pragma: allowlist secret
    ),
    "7446370": (
        "1af7c41e3e034c2babb5795f3705752b459eabf86bd0ff19acc95bbe48275a84"  # pragma: allowlist secret
    ),
    "7446371": (
        "76a1cad4831dde11223373a7c79bc55385f6c9c23e1f74afa236cd34cc880149"  # pragma: allowlist secret
    ),
}


def job_profile(identity: str) -> dict[str, Any]:
    from .evaluation_runtime import HARDWARE

    return {
        "id": identity,
        "cluster": "ice-slurm",
        "principal": "fbrunner3",
        "name": NAME,
        "seconds": SECONDS,
        "partition": "coc-gpu",
        "account": "coc",
        "qos": "coc-ice",
        **HARDWARE,
    }


def validate_job(job: dict[str, Any]) -> None:
    """A separate exact profile keeps a four-hour job out of the original route."""
    identity = job.get("id")
    if type(identity) is not str or not re.fullmatch(r"[1-9][0-9]*", identity) or identity in ORIGINAL_JOBS:
        raise ValueError("standby needs a distinct scheduler job ID")
    expected = job_profile(identity)
    if job != expected or any(type(job[field]) is not type(value) for field, value in expected.items()):
        raise ValueError("job differs from the exact Mistral standby profile")


def _utc(value: str) -> float:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo != UTC:
        raise ValueError("standby evidence requires UTC timestamps")
    return parsed.timestamp()


def verify_owner(root: Path, ref: dict[str, str]) -> dict[str, Any]:
    from .response_envelope import pinned

    if ref != {"path": OWNER, "sha256": OWNER_SHA256}:
        raise ValueError("Mistral standby requires the exact separate owner decision")
    owner = pinned(root, ref)
    if (
        owner["manifest_sha256"] != MANIFEST_SHA256
        or owner["original_job_ids"] != list(ORIGINAL_JOBS)
        or owner["prior_gpu_seconds"] != 73815
        or owner["original_max_gpu_seconds"] != 61200
        or owner["added_max_gpu_seconds"] != SECONDS
        or owner["inclusive_gpu_cap_seconds"] != CAP
        or owner["max_standby_jobs"] != 1
        or owner["standby_gpus"] != 1
        or owner["standby_wall_time_seconds"] != SECONDS
        or owner["standby_gpu_type"] != "a100"
        or _utc(owner["inclusion_cutoff_utc"]) != original.INCLUSION
    ):
        raise ValueError("standby owner decision differs from frozen scope or budget")
    return owner


def verify_expired_row(job_id: str, row: dict[str, Any], before: float) -> None:
    """Recognize only the eight observed original allocations that exited at startup."""
    if job_id not in EXPIRED_ORIGINALS:
        raise ValueError("job is outside the exact expired original suffix")
    start, end, elapsed = EXPIRED_TIMES[EXPIRED_ORIGINALS.index(job_id)]
    expected = {
        "JobIDRaw": job_id,
        "Cluster": "ice-slurm",
        "User": "fbrunner3",
        "Account": "coc",
        "JobName": "team18-evaluation",
        "Partition": "coc-gpu",
        "TimelimitRaw": "60",
        "Submit": ORIGINAL_SUBMIT,
        "State": "FAILED",
        "ExitCode": "1:0",
        "Start": f"2026-12-02T{start}",
        "End": f"2026-12-02T{end}",
        "ElapsedRaw": elapsed,
        "AllocTRES": EXPIRED_ALLOC_TRES,
    }
    if row != expected or not original.INCLUSION < _utc(row["End"] + "+00:00") <= before:
        raise ValueError(f"original job {job_id} does not match its exact startup failure")


def expired_witness(job_id: str, state: Path, row: dict[str, Any], before: float) -> str:
    """Check original runtime, absent generation/reservation evidence and the expiry traceback."""
    import os

    from scripts.slurm.pilot import COURSE, ordinary

    from .adapter import read_record
    from .evaluation_runtime import BINDING

    verify_expired_row(job_id, row, before)
    index = ORIGINAL_JOBS.index(job_id)
    root = ordinary(COURSE / "checkouts" / f"evaluation-{original.RUN_ID}-{index + 1:02d}", COURSE)
    deployment, _ = read_record(root, original.RUNTIME)
    _, authority = original.authorize(root)
    if (
        deployment["checkout"] != str(root)
        or deployment["shards"] != original.ALLOCATIONS[index]
        or deployment["expires_at"] != original.INCLUSION
        or authority["manifest_sha256"] != MANIFEST_SHA256
        or "mistral_deadline_amendment" in authority
    ):
        raise ValueError(f"expired original runtime differs for {job_id}")
    for path in (
        root / BINDING,
        root / "records/runs" / original.COLLECTION,
        state / f"evaluation-job-{job_id}.json",
        state / f"evaluation-result-{job_id}.json",
    ):
        if os.path.lexists(ordinary(path, COURSE)):
            raise ValueError(f"original job {job_id} has generation or reservation evidence")
    log = ordinary(COURSE / "logs" / f"evaluation-{job_id}.err", COURSE)
    if not log.is_file() or log.stat().st_uid != os.getuid() or log.stat().st_size > 16_384:
        raise ValueError(f"missing or unexpected expiry log for {job_id}")
    payload = log.read_bytes()
    exact = sha256(payload).hexdigest()
    if exact != EXPIRED_LOG_SHA256[job_id]:
        raise ValueError(f"original job {job_id} expiry log differs from authenticated evidence")
    lines = payload.decode("utf-8").splitlines()
    expected = (
        f'  File "{root}/src/test_anchoring/inference/evaluation_runtime.py", line 227, in admitted_runtime',
        '    raise ValueError("unapproved, expired or mismatched evaluation runtime")',
        "ValueError: unapproved, expired or mismatched evaluation runtime",
    )
    if not set(expected) <= set(lines):
        raise ValueError(f"original job {job_id} lacks the pinned admission failure")
    return exact


def verify_cutover(
    proof: dict[str, Any],
    manifest: dict[str, Any],
    job_id: str,
    submitted_at: int,
    *,
    expires_at: int = original.INCLUSION,
) -> list[int]:
    """Verify the exact completed prefix and the never-attempted remainder."""
    expiry_recovery = "expired" in proof
    keys(
        proof,
        {
            "version",
            "evidence_type",
            "manifest_sha256",
            "original_journal_sha256",
            "standby_job_id",
            "standby_started_utc",
            "observed_utc",
            "original_rows",
            "released",
            "held",
        }
        | ({"expired"} if expiry_recovery else set()),
        "standby cutover",
    )
    started = _utc(proof["standby_started_utc"])
    observed = _utc(proof["observed_utc"])
    if (
        type(proof["version"]) is not int
        or proof["version"] != 1
        or proof["evidence_type"] != "mistral_standby_cutover"
        or proof["manifest_sha256"] != MANIFEST_SHA256
        or proof["original_journal_sha256"] != ORIGINAL_JOURNAL_SHA256
        or job_id in ORIGINAL_JOBS
        or job_id != proof["standby_job_id"]
        or not re.fullmatch(r"[1-9][0-9]*", job_id)
        or not submitted_at <= started <= observed < expires_at
    ):
        raise ValueError("standby cutover does not bind the running allocation and frozen campaign")
    rows = proof["original_rows"]
    if set(rows) != set(ORIGINAL_JOBS):
        raise ValueError("cutover does not identify all 17 original scheduler rows")
    completed = tuple(job for job in ORIGINAL_JOBS if rows[job]["State"] == "COMPLETED")
    if not 5 <= len(completed) < len(ORIGINAL_JOBS) or completed != ORIGINAL_JOBS[: len(completed)]:
        raise ValueError("cutover requires a nonempty held suffix after the verified original prefix")
    remaining = ORIGINAL_JOBS[len(completed) :]
    if set(proof["released"]) != set(completed):
        raise ValueError("cutover original release coverage differs")
    if expiry_recovery:
        if (
            job_id != RECOVERY_JOB
            or expires_at
            not in {original.EXTENDED_INCLUSION, original.STANDBY_MIDNIGHT, original.STANDBY_NEXT_NOON}
            or remaining != EXPIRED_ORIGINALS
            or proof["held"] != {}
            or set(proof["expired"]) != set(EXPIRED_ORIGINALS)
        ):
            raise ValueError("cutover does not match the exact post-noon standby recovery")
        if proof["expired"] != EXPIRED_LOG_SHA256:
            raise ValueError("cutover expiry logs differ from the authenticated original receipts")
        for expired_id in remaining:
            verify_expired_row(expired_id, rows[expired_id], started)
    elif set(proof["held"]) != set(remaining):
        raise ValueError("cutover does not partition all original jobs into exact release and hold evidence")
    for job, shards in zip(ORIGINAL_JOBS, original.ALLOCATIONS, strict=True):
        if expiry_recovery and job in remaining:
            continue
        row = rows[job]
        expected = {
            "JobIDRaw": job,
            "Cluster": "ice-slurm",
            "User": "fbrunner3",
            "Account": "coc",
            "JobName": "team18-evaluation",
            "Partition": "coc-gpu",
            "TimelimitRaw": "60",
            "Submit": ORIGINAL_SUBMIT,
            "ExitCode": "0:0",
        }
        if any(row[field] != value for field, value in expected.items()):
            raise ValueError(f"original scheduler identity changed for {job}")
        if job in completed:
            exact = [r["request_id"] for r in manifest["requests"] if r["shard"] in shards]
            if proof["released"][job] != exact:
                raise ValueError(f"original release has incomplete or foreign requests for {job}")
        elif (
            row["State"] != "PENDING"
            or row["Start"] != "Unknown"
            or row["End"] != "Unknown"
            or row["ElapsedRaw"] != "0"
            or row["AllocTRES"] != ""
            or proof["held"][job] != {"priority": 0, "reason": "JobHeldUser", "original_attempts": []}
        ):
            raise ValueError(f"original job {job} is not positively held and unattempted")
    return [shard for group in original.ALLOCATIONS[len(completed) :] for shard in group]


def admit(
    root: Path,
    manifest: dict[str, Any],
    manifest_ref: dict[str, str],
    references: dict[str, dict[str, str]],
    runtime: dict[str, Any],
    preflight: dict[str, Any],
) -> dict[str, Any]:
    """Bind the separate authorization and immutable scope proved after startup."""
    from .response_envelope import pinned

    if not {OWNER, CUTOVER, LAUNCH_ACCOUNTING} <= references.keys():
        raise ValueError("standby activation requires owner and cutover records")
    owner = verify_owner(root, references[OWNER])
    job = runtime["job"]
    validate_job(job)
    go = preflight.get("approved_go_at")
    if (
        runtime.get("route") != ROUTE
        or preflight.get("evidence_type") != "compute_preflight"
        or preflight.get("task") != "T100"
        or preflight.get("launch_authorized") is not True
        or preflight.get("readiness_verified") is not True
        or preflight.get("manifest") != manifest_ref
        or manifest_ref["sha256"] != MANIFEST_SHA256
        or preflight.get("standby_owner") != references[OWNER]
        or preflight.get("standby_cutover") != references[CUTOVER]
        or preflight.get("budget") != runtime["budget"]
        or preflight.get("attempts_per_allocation") != 1
        or preflight.get("scope_complete_by") != original.INCLUSION
        or type(go) is not int
        or not original.GO_NO_GO < go < original.INCLUSION
        or go < int(_utc(owner["recorded_utc"]))
        or runtime.get("expires_at") != original.INCLUSION
        or runtime.get("version") != 1
    ):
        raise ValueError("standby preflight does not bind the exact owner, allocation and timing")
    verify_launch_accounting(root, references[LAUNCH_ACCOUNTING], go)
    proof = pinned(root, references[CUTOVER])
    amendment = original.deadline_amendment(root, job["id"], manifest_ref["sha256"])
    expires_at = original.INCLUSION if amendment is None else amendment["expires_at"]
    shards = verify_cutover(proof, manifest, job["id"], go, expires_at=expires_at)
    if runtime.get("shards") != shards or preflight.get("shards") != shards:
        raise ValueError("standby runtime does not match the positively held original request groups")
    return {"cutover": references[CUTOVER], "owner": references[OWNER], "job_id": job["id"]}


def reservation_name(job_id: str) -> str:
    return f"mistral-standby-job-{job_id}.json"


def verify_budget(
    root: Path,
    authority: dict[str, Any],
    budget: dict[str, Any],
    reservations: dict[str, dict[str, Any]],
) -> None:
    from .response_envelope import pinned

    expected_ref = {"path": original.PREDECESSORS, "sha256": original.PREDECESSORS_SHA256}
    if (
        expected_ref not in authority["evidence"]
        or budget["version"] != 2
        or budget["total_gpu_seconds"] != CAP
        or budget["prior_gpu_seconds"] != 5415
    ):
        raise ValueError("standby requires the original prior accounting and separate inclusive cap")
    past = pinned(root, expected_ref)
    expected = past["reservations"] | {"7421713": original.PILOT_RESERVATION_SHA256}
    if set(reservations) != set(expected) or any(
        row["reservation_sha256"] != expected[job] or row["reserved_gpu_seconds"] != 3600
        for job, row in reservations.items()
    ):
        raise ValueError("standby cannot omit or substitute a prior evaluation reservation")
    if budget["prior_gpu_seconds"] + 3600 * len(expected) + 61200 + SECONDS != CAP:
        raise ValueError("standby reservation envelope failed exact project reconciliation")


def verify_originals(
    root: Path,
    state: Path,
    manifest: dict[str, Any],
    runtime: dict[str, Any],
) -> None:
    """Reconcile held and completed originals under the existing course writer lock."""
    import os
    import shlex
    import time

    from scripts.evaluation.mistral_release import _terminal
    from scripts.slurm.pilot import COURSE, check_job, observe_job, ordinary

    from .adapter import completed, read_record
    from .evaluation_runtime import BINDING
    from .manifest import digest

    proof, _ = read_record(root, CUTOVER)
    if not 0 <= time.time() - _utc(proof["observed_utc"]) <= 300:
        raise ValueError("standby requires a fresh post-start cutover before its first attempt")
    budget, _ = read_record(root, runtime["budget"]["path"])
    from .evaluation_runtime import predecessor_accounting

    prior = predecessor_accounting(root, budget["predecessor_accounting"])
    completed_jobs = set(proof["released"])
    expired = proof.get("expired", {})
    if expired:
        from scripts.evaluation.run_mistral_standby import accounting

        fresh_rows = accounting(EXPIRED_ORIGINALS)
        for job_id in EXPIRED_ORIGINALS:
            if (
                fresh_rows[job_id] != proof["original_rows"][job_id]
                or expired_witness(job_id, state, fresh_rows[job_id], _utc(proof["standby_started_utc"]))
                != expired[job_id]
            ):
                raise ValueError(f"expired original {job_id} changed before standby admission")
    paths = list(state.glob("evaluation-job-*.json"))
    expected = {f"evaluation-job-{job}.json" for job in set(prior) | completed_jobs}
    if {path.name for path in paths} != expected or list(state.glob("mistral-standby-job-*.json")):
        raise ValueError("reconcile unaccounted allocation reservations before starting Mistral standby")
    for job, row in prior.items():
        _, saved = read_record(state, f"evaluation-job-{job}.json")
        if saved != row["reservation_sha256"]:
            raise ValueError(f"prior evaluation reservation changed for {job}")
    identity = digest(manifest)
    for index, (job_id, shards) in enumerate(zip(ORIGINAL_JOBS, original.ALLOCATIONS, strict=True), 1):
        path = COURSE / "checkouts" / f"evaluation-{original.RUN_ID}-{index:02d}"
        ordinary(path, COURSE)
        if not path.is_dir():
            raise ValueError(f"original checkout missing for {job_id}")
        original_runtime, original_runtime_sha = read_record(path, original.RUNTIME)
        job = original_runtime["job"] | {"id": job_id}
        records = path / "records/runs" / original.COLLECTION / identity
        ordinary(records, COURSE)
        if job_id in completed_jobs:
            _, old_authority = original.authorize(path)
            binding, _ = read_record(path, BINDING)
            reservation, _ = read_record(state, f"evaluation-job-{job_id}.json")
            report, _ = read_record(state, f"evaluation-result-{job_id}.json")
            if (
                old_authority["manifest_sha256"] != identity
                or original_runtime["shards"] != shards
                or binding["job"] != job
                or binding["runtime_sha256"] != original_runtime_sha
                or reservation
                != {
                    "version": 1,
                    "job": job,
                    "runtime_sha256": original_runtime_sha,
                    "budget_sha256": original_runtime["budget"]["sha256"],
                }
                or binding["generation_authorization_sha256"] != old_authority["authorization_sha256"]
                or binding["manifest_sha256"] != identity
            ):
                raise ValueError(f"original startup or reservation differs for {job_id}")
            old_preflight, _ = read_record(path, original.PREFLIGHT)
            amendment = old_authority.get("mistral_deadline_amendment")
            expires_at = original.INCLUSION if amendment is None else amendment["expires_at"]
            started, ended = _terminal(
                proof["original_rows"][job_id], job, old_preflight["approved_go_at"], expires_at=expires_at
            )
            receipts = []
            for request in manifest["requests"]:
                if request["shard"] not in shards:
                    continue
                attempt_path = records / f"{request['ordinal']:08d}"
                ordinary(attempt_path, COURSE)
                attempt, _ = read_record(attempt_path, "attempt.json")
                if (
                    attempt["authority"] != old_authority
                    or not started <= attempt["started_at_unix"] < ended + 1
                ):
                    raise ValueError(f"original generation attempt has changed for {job_id}")
                receipt = completed(attempt_path, request, identity)
                if receipt["status"] != "completed":
                    raise ValueError(f"original generation is unresolved for {job_id}")
                receipts.append(receipt)
            if (
                report["job"] != job
                or report["runtime_sha256"] != original_runtime_sha
                or report["receipts"] != receipts
                or report["missing_selected_cells"] != 0
                or report["infrastructure_errors"] != 0
                or report["reused_cells"] != 0
            ):
                raise ValueError(f"original allocation report differs for {job_id}")
        elif job_id not in expired:
            output = observe_job(job)
            check_job(job, output, running=False)
            fields = dict(part.split("=", 1) for part in shlex.split(output) if "=" in part)
            if (
                fields.get("JobState") != "PENDING"
                or fields.get("Priority") != "0"
                or fields.get("Reason") != "JobHeldUser"
                or os.path.lexists(path / BINDING)
                or os.path.lexists(state / f"evaluation-result-{job_id}.json")
                or os.path.lexists(records)
            ):
                raise ValueError(f"held original {job_id} is eligible or has attempted output")


LAUNCH_ACCOUNTING = f"{original.GATE}/standby-launch-accounting.json"
ORIGINAL_ACCOUNTING_SHA256 = (
    "5b9e37fbbb254ee0a915b17cfe1b0c3e5fc536a003f1b0a51042f22f3e548774"  # pragma: allowlist secret
)


def verify_launch_accounting(root: Path, reference: dict[str, str], go: int) -> None:
    """Check fresh submit-time accounting before relying on a sealed standby intent."""
    from .response_envelope import pinned

    if reference["path"] != LAUNCH_ACCOUNTING or type(go) is not int:
        raise ValueError("standby must bind its own submit-time accounting")
    verify_launch_snapshot(root, pinned(root, reference), go)


def verify_launch_snapshot(root: Path, live: dict[str, Any], go: int) -> None:
    from .response_envelope import pinned

    original_capture = pinned(root, {"path": original.PACE_ACCOUNTING, "sha256": ORIGINAL_ACCOUNTING_SHA256})
    keys(
        live,
        {
            "version",
            "evidence_type",
            "observed_utc",
            "baseline_sha256",
            "original_journal_sha256",
            "rows",
            "active",
            "inclusive_gpu_seconds",
        },
        "standby submit-time accounting",
    )
    observed = _utc(live["observed_utc"])
    if (
        type(live["version"]) is not int
        or live["version"] != 1
        or live["evidence_type"] != "mistral_standby_submit_accounting"
        or live["baseline_sha256"] != ORIGINAL_ACCOUNTING_SHA256
        or live["original_journal_sha256"] != ORIGINAL_JOURNAL_SHA256
        or live["inclusive_gpu_seconds"] != CAP
        or not 0 <= go - int(observed) <= 300
    ):
        raise ValueError("standby submit-time accounting does not match the approved budget and timing")
    history = original_capture["snapshot"]["course_jobs"]
    rows = live["rows"]
    if set(rows) != set(history) | set(ORIGINAL_JOBS):
        raise ValueError("standby live course allocation roster differs from the approved predecessor scope")
    for job, row in rows.items():
        if (
            (row["JobIDRaw"], row["User"], row["Account"], row["Partition"], row["Cluster"])
            != (
                job,
                "fbrunner3",
                "coc",
                "coc-gpu",
                "ice-slurm",
            )
            or not row["ElapsedRaw"].isdigit()
            or not row["TimelimitRaw"].isdigit()
        ):
            raise ValueError(f"foreign scheduler identity {job}")
        observed_job = {
            "state": row["State"],
            "name": row["JobName"],
            "submit_utc": row["Submit"],
            "elapsed_seconds": int(row["ElapsedRaw"]),
            "wall_limit_seconds": 60 * int(row["TimelimitRaw"]),
        }
        if job in history:
            if observed_job != history[job]:
                raise ValueError(f"prior scheduler evidence changed for {job}")
        elif (
            row["JobName"] != "team18-evaluation"
            or row["Submit"] != ORIGINAL_SUBMIT
            or row["TimelimitRaw"] != "60"
            or row["State"] not in {"PENDING", "RUNNING", "CONFIGURING", "COMPLETING", "COMPLETED"}
        ):
            raise ValueError(f"original job {job} is not eligible for standby reconciliation")
    if (
        not set(live["active"]) <= set(ORIGINAL_JOBS)
        or not live["active"]
        or set(live["active"]) != {job for job in ORIGINAL_JOBS if rows[job]["State"] != "COMPLETED"}
    ):
        raise ValueError("standby requires a reconciled active original queue and unfinished requests")
