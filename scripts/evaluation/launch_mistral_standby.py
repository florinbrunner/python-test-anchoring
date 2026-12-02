"""Submit one reviewed standby from the authenticated PACE login node."""

from __future__ import annotations

import argparse
import os
import pwd
import re
import socket
import time
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from scripts.evaluation.run_mistral_standby import FIELDS, STAGE, accounting, flags, parse_rows, slurm
from scripts.slurm.pilot import COURSE, ordinary
from src.test_anchoring.inference import mistral_replication as original
from src.test_anchoring.inference import mistral_standby as standby
from src.test_anchoring.inference.adapter import MANIFEST_LIMIT, read_record, write_once
from src.test_anchoring.inference.manifest import canonical, keys

BUDGET = "records/freeze/mistral-standby-budget.json"
LAUNCH = "mistral-standby-submission-intent.json"
BATCH = "scripts/evaluation/mistral_standby.sbatch"


def live_budget() -> dict[str, Any]:
    raw = slurm(
        "sacct",
        "--user=fbrunner3",
        "--accounts=coc",
        "--partition=coc-gpu",
        "--starttime=2026-11-26T00:00:00",
        "--allocations",
        "--noheader",
        "--parsable2",
        "--format=" + ",".join(FIELDS),
    )
    rows = {job: row for job, row in parse_rows(raw).items() if row["JobName"].startswith("team18-")}
    # Dependent jobs can lack EligibleTime and be omitted by the broad accounting query.
    # Query any missing original IDs directly, retaining every row from the broad query.
    missing_originals = tuple(job for job in standby.ORIGINAL_JOBS if job not in rows)
    if missing_originals:
        rows.update(accounting(missing_originals))
    raw_queue = slurm("squeue", "--user=fbrunner3", "--account=coc", "--noheader", "--format=%i|%j|%P|%b")
    active = []
    for line in raw_queue.splitlines():
        if not line.strip() or line.lstrip().startswith("CLUSTER:"):
            continue
        job, name, partition, gres = (item.strip() for item in line.split("|"))
        if name.startswith("team18-") and (partition == "coc-gpu" or "gpu" in gres.lower()):
            active.append(job)
    return {
        "version": 1,
        "evidence_type": "mistral_standby_submit_accounting",
        "observed_utc": datetime.now(UTC).isoformat(),
        "baseline_sha256": standby.ORIGINAL_ACCOUNTING_SHA256,
        "original_journal_sha256": standby.ORIGINAL_JOURNAL_SHA256,
        "inclusive_gpu_seconds": standby.CAP,
        "rows": rows,
        "active": sorted(active),
    }


def verify_reservations(root: Path, runtime: dict[str, Any], snapshot: dict[str, Any]) -> None:
    """Check the immutable reservation roster before charging the extra job."""
    from src.test_anchoring.inference.evaluation_runtime import predecessor_accounting
    from src.test_anchoring.inference.response_envelope import pinned

    budget = pinned(root, runtime["budget"])
    prior = predecessor_accounting(root, budget["predecessor_accounting"])
    rows = snapshot["rows"]
    state = ordinary(COURSE / "state", COURSE)
    if list(state.glob("mistral-standby-job-*.json")) or (state / LAUNCH).exists():
        raise ValueError("a standby is already reserved or its submission remains unresolved")
    require = set(prior) | {job for job in standby.ORIGINAL_JOBS if rows[job]["State"] == "COMPLETED"}
    may_exist = require | {job for job in standby.ORIGINAL_JOBS if rows[job]["State"] != "PENDING"}
    actual = {}
    for path in state.glob("evaluation-job-*.json"):
        value, identity = read_record(state, path.name)
        job = value["job"]
        if path.name != f"evaluation-job-{job['id']}.json" or job["id"] not in may_exist:
            raise ValueError("unreconciled course GPU reservation")
        if job["id"] in prior and identity != prior[job["id"]]["reservation_sha256"]:
            raise ValueError("prior course GPU reservation changed")
        if (job["gpus"], job["gpu_type"], job["seconds"]) != (1, "a100", 3600):
            raise ValueError("course GPU reservation changed from the approved profile")
        actual[job["id"]] = identity
    if not require <= actual.keys():
        raise ValueError("expected completed or prior GPU reservation is missing")


def prepare(root: Path) -> tuple[dict[str, Any], dict[str, Any], Path]:
    """Reuse only the checksum-matched, protected originals' common run inputs."""
    old = COURSE / "checkouts" / f"evaluation-{original.RUN_ID}-01"
    manifest, authority = original.authorize(old)
    original_runtime, _ = read_record(old, original.RUNTIME)
    old_budget_ref = original_runtime["budget"]
    budget, budget_sha = read_record(old, old_budget_ref["path"])
    if budget_sha != old_budget_ref["sha256"] or authority["manifest_file_sha256"] != standby.MANIFEST_SHA256:
        raise ValueError("original immutable Mistral runtime or launch budget changed")
    common = [
        ref
        for ref in authority["evidence"]
        if ref["path"]
        not in {
            original.RUNTIME,
            original.PREFLIGHT,
            old_budget_ref["path"],
        }
    ]
    original_auth, _ = read_record(old, f"{original.GATE}/generation-authorization.json")
    keys(
        original_auth,
        {"version", "purpose", "manifest_sha256", "research_sha256", "evidence"},
        "original gate",
    )
    for ref in common:
        _, accepted = read_record(root, ref["path"], limit=MANIFEST_LIMIT)
        if accepted != ref["sha256"]:
            raise ValueError(f"standby checkout common input differs: {ref['path']}")
    for path in (original.MANIFEST, "config/research.json", "config/models.json"):
        _, actual = read_record(root, path, limit=MANIFEST_LIMIT)
        _, expected = read_record(old, path, limit=MANIFEST_LIMIT)
        if actual != expected:
            raise ValueError(f"standby checkout differs at {path}")
    budget["total_gpu_seconds"] = standby.CAP
    encoded_budget = canonical(budget)
    if not ordinary(root / BUDGET, COURSE).exists():
        write_once(root / BUDGET, encoded_budget)
    _, standby_budget_sha = read_record(root, BUDGET)
    if standby_budget_sha != sha256(encoded_budget).hexdigest():
        raise ValueError("staged standby budget differs from the approved exact envelope")
    budget_ref = {"path": BUDGET, "sha256": standby_budget_sha}
    runtime = original_runtime | {
        "version": 1,
        "route": standby.ROUTE,
        "checkout": str(root),
        "budget": budget_ref,
    }
    environment, environment_sha = read_record(root, runtime["environment"]["path"])
    prefix = ordinary(Path(environment["prefix"]), COURSE)
    interpreter = prefix / "bin/python"
    if environment_sha != manifest["model"]["environment_sha256"] or not interpreter.is_file():
        raise ValueError("standby needs the exact original qualified inference environment")
    return runtime, original_auth | {"evidence": common + [budget_ref]}, interpreter


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    root = ordinary(parser.parse_args().root, COURSE)
    if (
        os.uname().sysname != "Linux"
        or pwd.getpwuid(os.getuid()).pw_name != "fbrunner3"
        or not socket.gethostname().startswith("login-ice-")
        or os.environ.get("SLURM_JOB_ID") is not None
        or root != COURSE / "checkouts" / f"evaluation-{original.RUN_ID}-standby"
    ):
        raise ValueError("standby launch requires the exact authenticated course login and reviewed checkout")
    approval = {"path": standby.OWNER, "sha256": standby.OWNER_SHA256}
    standby.verify_owner(root, approval)
    runtime, common, interpreter = prepare(root)
    snapshot = live_budget()
    go = int(time.time())
    if not original.GO_NO_GO < go < original.INCLUSION:
        raise ValueError("standby opportunity expired before submission")
    standby.verify_launch_snapshot(root, snapshot, go)
    verify_reservations(root, runtime, snapshot)
    raw_snapshot = canonical(snapshot)
    evidence = {"path": standby.LAUNCH_ACCOUNTING, "sha256": sha256(raw_snapshot).hexdigest()}
    state = ordinary(COURSE / "state", COURSE)
    write_once(state / LAUNCH, canonical({"approved_go_at": go, "owner": approval, "accounting": evidence}))
    write_once(root / standby.LAUNCH_ACCOUNTING, raw_snapshot)
    if not 0 <= time.time() - go <= 300 or time.time() >= original.INCLUSION:
        raise ValueError("standby submit-time check expired")
    raw = slurm(
        "sbatch", "--hold", "--parsable", str(ordinary(root / BATCH, COURSE)), str(interpreter), str(root)
    )
    match = re.fullmatch(r"([1-9][0-9]*);ice-slurm", raw.strip())
    if not match:
        raise ValueError("uncertain standby submission; reconcile the one recorded attempt")
    job = standby.job_profile(match[1])
    standby.validate_job(job)
    stage = {
        "version": 1,
        "evidence_type": "accepted_mistral_standby_launch",
        "approved_go_at": go,
        "approval": approval,
        "job": job,
        "runtime": runtime,
        "common_authorization": common,
        "reviewed_accounting": evidence,
    }
    write_once(root / STAGE, canonical(stage))
    if flags(job) != {"JobState": "PENDING", "Priority": "0", "Reason": "JobHeldUser"}:
        raise ValueError("new standby lacks its exact initial owner hold; reconcile before proceeding")
    slurm("scontrol", "release", job["id"])
    print(f"PACE accepted one Mistral standby job {job['id']};ice-slurm. Original jobs remain eligible.")


if __name__ == "__main__":
    main()
