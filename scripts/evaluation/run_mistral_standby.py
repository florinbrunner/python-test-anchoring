"""Cut over to one already accepted Mistral standby allocation on PACE."""

from __future__ import annotations

import argparse
import os
import pwd
import shlex
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scripts.slurm.pilot import COURSE, check_job, observe_job, ordinary
from src.test_anchoring.inference import mistral_replication as original
from src.test_anchoring.inference import mistral_standby as standby
from src.test_anchoring.inference.adapter import MANIFEST_LIMIT, read_record, write_once
from src.test_anchoring.inference.evaluation_runtime import execute, validate_job
from src.test_anchoring.inference.manifest import canonical, digest, keys

STAGE = f"{original.GATE}/standby-launch.json"
FIELDS = (
    "Account",
    "AllocTRES%180",
    "Cluster",
    "ElapsedRaw",
    "End",
    "ExitCode",
    "JobIDRaw",
    "JobName",
    "Partition",
    "Start",
    "State%50",
    "Submit",
    "TimelimitRaw",
    "User",
)
TERMINAL = {"COMPLETED", "TIMEOUT", "FAILED", "CANCELLED", "NODE_FAIL", "BOOT_FAIL", "PREEMPTED"}
ACTIVE = {"RUNNING", "CONFIGURING", "COMPLETING", "STAGE_OUT", "SUSPENDED"}


def slurm(command: str, *arguments: str) -> str:
    """Invoke only the pinned scheduler CLI on the already authorized course route."""
    return subprocess.run(
        [f"/opt/slurm/current/bin/{command}", "--clusters=ice-slurm", *arguments],
        check=True,
        text=True,
        capture_output=True,
        timeout=25,
        env=dict(os.environ, TZ="UTC", LC_ALL="C", SLURM_TIME_FORMAT="standard"),
    ).stdout


def parse_rows(raw: str) -> dict[str, dict[str, str]]:
    names = [field.split("%")[0] for field in FIELDS]
    rows = {}
    for line in raw.splitlines():
        if not line.strip() or line.lstrip().startswith("CLUSTER:"):
            continue
        row = dict(zip(names, (field.strip() for field in line.split("|")), strict=True))
        job = row["JobIDRaw"]
        if job in rows:
            raise ValueError("ambiguous scheduler allocation accounting row")
        rows[job] = row
    return rows


def accounting(jobs: tuple[str, ...]) -> dict[str, dict[str, str]]:
    raw = slurm(
        "sacct",
        "--allocations",
        "--noheader",
        "--parsable2",
        "--jobs=" + ",".join(jobs),
        "--format=" + ",".join(FIELDS),
    )
    rows = parse_rows(raw)
    if set(rows) != set(jobs):
        raise ValueError("scheduler accounting does not match the requested allocations")
    return rows


def flags(job: dict[str, Any], *, running: bool = False) -> dict[str, str]:
    raw = observe_job(job)
    check_job(job, raw, running=running)
    fields = dict(part.split("=", 1) for part in shlex.split(raw) if "=" in part)
    return {name: fields.get(name, "") for name in ("JobState", "Priority", "Reason")}


def original_jobs() -> dict[str, dict[str, Any]]:
    jobs = {}
    for index, job_id in enumerate(standby.ORIGINAL_JOBS, 1):
        checkout = COURSE / "checkouts" / f"evaluation-{original.RUN_ID}-{index:02d}"
        value, _ = read_record(checkout, original.RUNTIME)
        job = value["job"] | {"id": job_id}
        validate_job(job)
        if value["route"] != original.ROUTE or value["shards"] != original.ALLOCATIONS[index - 1]:
            raise ValueError("original checkout no longer identifies its exact job group")
        jobs[job_id] = job
    return jobs


def confirm_launch(root: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    stage, _ = read_record(root, STAGE)
    keys(
        stage,
        {
            "version",
            "evidence_type",
            "approved_go_at",
            "approval",
            "job",
            "runtime",
            "common_authorization",
            "reviewed_accounting",
        },
        "accepted one-shot standby launch",
    )
    standby.verify_owner(root, stage["approval"])
    job = stage["job"]
    standby.validate_job(job)
    if (
        stage["version"] != 1
        or stage["evidence_type"] != "accepted_mistral_standby_launch"
        or pwd.getpwuid(os.getuid()).pw_name != job["principal"]
        or os.environ.get("SLURM_JOB_ID") != job["id"]
        or os.environ.get("SLURM_JOB_NAME") != job["name"]
        or os.environ.get("SLURM_CLUSTER_NAME") != job["cluster"]
        or os.environ.get("SLURM_JOB_USER") != job["principal"]
        or root != COURSE / "checkouts" / f"evaluation-{original.RUN_ID}-standby"
        or not original.GO_NO_GO < stage["approved_go_at"] < original.INCLUSION
    ):
        raise ValueError("standby startup does not match the exact accepted allocation and approval")
    standby.verify_launch_accounting(root, stage["reviewed_accounting"], stage["approved_go_at"])
    flags(job, running=True)
    row = accounting((job["id"],))[job["id"]]
    submit = datetime.strptime(row["Submit"], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)
    if (
        row["State"] != "RUNNING"
        or row["JobName"] != job["name"]
        or row["User"] != job["principal"]
        or row["Account"] != job["account"]
        or row["Cluster"] != job["cluster"]
        or row["Partition"] != job["partition"]
        or row["TimelimitRaw"] != "240"
        or not 0 <= submit.timestamp() - stage["approved_go_at"] <= 300
    ):
        raise ValueError("standby accounting does not match the approved one-shot submission")
    manifest, file_sha = read_record(root, original.MANIFEST, limit=MANIFEST_LIMIT)
    original.verify_manifest(manifest)
    if file_sha != standby.MANIFEST_SHA256:
        raise ValueError("standby checkout has another generation manifest")
    amendment = original.deadline_amendment(root, job["id"], file_sha)
    expires_at = original.INCLUSION if amendment is None else amendment["expires_at"]
    if time.time() >= expires_at:
        raise ValueError("Mistral standby deadline reached before startup admission")
    return stage, manifest, row


def cutover(
    stage: dict[str, Any],
    manifest: dict[str, Any],
    standby_row: dict[str, str],
    journal: Path,
    owned: list[str],
    *,
    expires_at: int = original.INCLUSION,
) -> dict[str, Any]:
    jobs = original_jobs()
    start = datetime.strptime(standby_row["Start"], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)
    deadline = min(start.timestamp() + standby.SECONDS - 60, expires_at)
    while time.time() < deadline:
        rows = accounting(standby.ORIGINAL_JOBS)
        expired: dict[str, str] = {}
        if (
            stage["job"]["id"] == standby.RECOVERY_JOB
            and expires_at
            in {original.EXTENDED_INCLUSION, original.STANDBY_MIDNIGHT, original.STANDBY_NEXT_NOON}
            and tuple(job_id for job_id in standby.ORIGINAL_JOBS if rows[job_id]["State"] == "FAILED")
            == standby.EXPIRED_ORIGINALS
            and all(rows[job_id]["State"] == "COMPLETED" for job_id in standby.ORIGINAL_JOBS[:9])
            and not owned
        ):
            expired = {
                job_id: standby.expired_witness(job_id, journal.parent, rows[job_id], start.timestamp())
                for job_id in standby.EXPIRED_ORIGINALS
            }
        if not expired and any(
            row["State"] not in ACTIVE | {"PENDING", "COMPLETED"} for row in rows.values()
        ):
            raise ValueError("an original allocation failed or is no longer safely held")
        pending = [key for key, row in rows.items() if row["State"] == "PENDING"]
        for job_id in pending:
            if job_id in owned:
                continue
            current = flags(jobs[job_id])
            if current["JobState"] != "PENDING":
                continue
            if current["Priority"] == "0" or current["Reason"] in {"JobHeldUser", "JobHeldAdmin"}:
                raise ValueError("cannot acquire or release a preexisting original hold")
            write_once(journal / f"{job_id}.hold-intent.json", canonical(current))
            slurm("scontrol", "hold", job_id)
            held = flags(jobs[job_id])
            if held == {"JobState": "PENDING", "Priority": "0", "Reason": "JobHeldUser"}:
                write_once(journal / f"{job_id}.hold-confirmed.json", canonical(held))
                owned.append(job_id)
            elif held["JobState"] not in ACTIVE | TERMINAL:
                raise ValueError("uncertain hold result requires reconciliation")
        rows = accounting(standby.ORIGINAL_JOBS)
        if any(row["State"] in ACTIVE for row in rows.values()):
            time.sleep(10)
            continue
        completed = {job for job, row in rows.items() if row["State"] == "COMPLETED"}
        candidate = {
            "version": 1,
            "evidence_type": "mistral_standby_cutover",
            "manifest_sha256": standby.MANIFEST_SHA256,
            "original_journal_sha256": standby.ORIGINAL_JOURNAL_SHA256,
            "standby_job_id": stage["job"]["id"],
            "standby_started_utc": standby_row["Start"] + "+00:00",
            "observed_utc": datetime.now(UTC).isoformat(),
            "original_rows": rows,
            "released": {
                job: [r["request_id"] for r in manifest["requests"] if r["shard"] in shards]
                for job, shards in zip(standby.ORIGINAL_JOBS, original.ALLOCATIONS, strict=True)
                if job in completed
            },
            "held": {job: {"priority": 0, "reason": "JobHeldUser", "original_attempts": []} for job in owned},
        }
        if expired:
            candidate["expired"] = expired
        standby.verify_cutover(
            candidate, manifest, stage["job"]["id"], stage["approved_go_at"], expires_at=expires_at
        )
        return candidate
    raise TimeoutError("standby stopped before the original writer drained")


def publish_activation(
    root: Path, stage: dict[str, Any], manifest: dict[str, Any], proof: dict[str, Any]
) -> None:
    amendment = original.deadline_amendment(root, stage["job"]["id"], standby.MANIFEST_SHA256)
    expires_at = original.INCLUSION if amendment is None else amendment["expires_at"]
    shards = standby.verify_cutover(
        proof, manifest, stage["job"]["id"], stage["approved_go_at"], expires_at=expires_at
    )
    runtime = stage["runtime"] | {"job": stage["job"], "shards": shards}
    for name, value in ((standby.CUTOVER, proof), (original.RUNTIME, runtime)):
        write_once(root / name, canonical(value))
    _, cutover_sha = read_record(root, standby.CUTOVER)
    _, runtime_sha = read_record(root, original.RUNTIME)
    proof_ref = {"path": standby.CUTOVER, "sha256": cutover_sha}
    preflight = {
        "evidence_type": "compute_preflight",
        "task": "T100",
        "launch_authorized": True,
        "readiness_verified": True,
        "manifest": {"path": original.MANIFEST, "sha256": standby.MANIFEST_SHA256},
        "standby_owner": stage["approval"],
        "standby_cutover": proof_ref,
        "budget": runtime["budget"],
        "attempts_per_allocation": 1,
        "scope_complete_by": original.INCLUSION,
        "approved_go_at": stage["approved_go_at"],
        "shards": shards,
    }
    write_once(root / original.PREFLIGHT, canonical(preflight))
    _, preflight_sha = read_record(root, original.PREFLIGHT)
    _, stage_sha = read_record(root, STAGE)
    common = stage["common_authorization"]
    write_once(
        root / original.GATE / "generation-authorization.json",
        canonical(
            common
            | {
                "evidence": common["evidence"]
                + [
                    stage["approval"],
                    proof_ref,
                    stage["reviewed_accounting"],
                    {"path": STAGE, "sha256": stage_sha},
                    {"path": original.RUNTIME, "sha256": runtime_sha},
                    {"path": original.PREFLIGHT, "sha256": preflight_sha},
                ],
            }
        ),
    )


def started_attempt(output: Path) -> bool:
    """Only an absent output root or its empty writer lock proves no attempt."""
    if not os.path.lexists(output):
        return False
    if not output.is_dir() or output.is_symlink():
        return True
    return any(
        entry.name != ".writer.lock" or not entry.is_file() or entry.is_symlink()
        for entry in output.iterdir()
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    root = ordinary(parser.parse_args().root, COURSE)
    stage, manifest, row = confirm_launch(root)
    journal = ordinary(COURSE / "state" / "mistral-standby-takeover", COURSE)
    journal.mkdir(mode=0o700, exist_ok=False)
    write_once(journal / "accepted-allocation.json", canonical(row))
    owned: list[str] = []
    try:
        amendment = original.deadline_amendment(root, stage["job"]["id"], standby.MANIFEST_SHA256)
        expires_at = original.INCLUSION if amendment is None else amendment["expires_at"]
        proof = cutover(stage, manifest, row, journal, owned, expires_at=expires_at)
        publish_activation(root, stage, manifest, proof)
        result = execute(root)
        if result["missing_selected_cells"] or result["infrastructure_errors"]:
            raise ValueError("standby ended with unresolved requests; retain all original holds")
    finally:
        attempt_root = ordinary(root / "records/runs" / original.COLLECTION / digest(manifest), COURSE)
        if not started_attempt(attempt_root):
            jobs = original_jobs()
            disputed = []
            for job_id in owned:
                try:
                    current = flags(jobs[job_id])
                    if current != {"JobState": "PENDING", "Priority": "0", "Reason": "JobHeldUser"}:
                        raise ValueError("original no longer has the confirmed user hold")
                    slurm("scontrol", "release", job_id)
                    write_once(journal / f"{job_id}.released.json", canonical(current))
                except (ValueError, OSError, subprocess.SubprocessError) as exc:
                    disputed.append(job_id)
                    write_once(
                        journal / f"{job_id}.release-uncertain.json", canonical({"error": type(exc).__name__})
                    )
            if disputed:
                raise ValueError(f"reconcile disputed original holds: {disputed}")


if __name__ == "__main__":
    main()
