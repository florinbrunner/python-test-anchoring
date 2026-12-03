"""Install the reviewed deadline extension on the exact existing pending allocations."""

from __future__ import annotations

import argparse
import base64
import fcntl
import json
import os
import pwd
import shlex
import socket
import time
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from subprocess import SubprocessError
from tempfile import NamedTemporaryFile
from types import ModuleType
from typing import Any

from scripts.evaluation.run_mistral_standby import STAGE, accounting, original_jobs, slurm
from scripts.slurm.pilot import COURSE, check_job, observe_job, ordinary
from src.test_anchoring.inference import mistral_replication as original
from src.test_anchoring.inference import mistral_standby as standby
from src.test_anchoring.inference.adapter import read_record, write_once
from src.test_anchoring.inference.evaluation_runtime import BINDING, reservation_lock
from src.test_anchoring.inference.manifest import canonical, keys, sha

# The operator runs before installing the new modules, using the reviewed original checkout.
STANDBY_ID = "7476758"
JOBS = (*standby.ORIGINAL_JOBS[9:], STANDBY_ID)
EXTENDED_INCLUSION = 1796266800
DEADLINE_EXTENSION = f"{original.GATE}/owner-deadline-extension-20261202.json"
DEADLINE_EXTENSION_SHA256 = (
    "1463b4810168344cc4cbfc5bc3472324c9bc246709be99b212c14c269bf28933"  # pragma: allowlist secret
)
STANDBY_SUBMIT = "2026-12-02T08:48:50"
STANDBY_MIDNIGHT = 1796274000
MIDNIGHT_EXTENSION = f"{original.GATE}/owner-standby-midnight-extension-20261202.json"
MIDNIGHT_SHA256 = (
    "5a60c101b35ee2022be2ebe465ae6117b8962a493179d5278edf6a5760f95afd"  # pragma: allowlist secret
)
PRIOR_STANDBY_INSTALL = "7815f44e7396c8a70b6dc798569e8d2a482492a7"  # pragma: allowlist secret
STANDBY_NEXT_NOON = 1796317200
NOON_EXTENSION = f"{original.GATE}/owner-standby-next-noon-extension-20261202.json"
NOON_SHA256 = "bdd852c54a6476f90a861c71ab74b40a74e769a2bd4e0671c1f4cd17062632e9"  # pragma: allowlist secret
MIDNIGHT_STANDBY_INSTALL = "44b9c70cd63a5448d9cbd91719f416cb202e50fb"  # pragma: allowlist secret
MIDNIGHT_FILES = {
    "src/test_anchoring/inference/mistral_replication.py",
    "src/test_anchoring/inference/mistral_standby.py",
    "scripts/evaluation/run_mistral_standby.py",
}
STANDARD_FILES = {
    "src/test_anchoring/inference/evaluation_runtime.py",
    "src/test_anchoring/inference/mistral_replication.py",
    "src/test_anchoring/inference/mistral_standby.py",
}
STANDBY_FILES = STANDARD_FILES | {
    "scripts/evaluation/mistral_release.py",
    "scripts/evaluation/read_mistral_standby.py",
    "scripts/evaluation/run_mistral_standby.py",
}
TIMEZONE_ENV = {"TZ": "UTC", "LC_ALL": "C", "SLURM_TIME_FORMAT": "standard"}


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def checkout(job_id: str) -> Path:
    suffix = "standby" if job_id == STANDBY_ID else f"{standby.ORIGINAL_JOBS.index(job_id) + 1:02d}"
    return ordinary(COURSE / "checkouts" / f"evaluation-{original.RUN_ID}-{suffix}", COURSE)


def load_plan(
    raw: bytes, reviewed_sha256: str, *, midnight: bool = False, noon: bool = False
) -> tuple[dict[str, Any], bytes]:
    sha(reviewed_sha256)
    if len(raw) > 1024 * 1024 or digest(raw) != reviewed_sha256:
        raise ValueError("migration plan does not match the reviewed package")
    plan = json.loads(raw)
    keys(plan, {"version", "source", "amendment", "original", "standby"}, "deadline migration plan")
    if type(plan["version"]) is not int or plan["version"] != 1 or len(plan["source"]) != 40:
        raise ValueError("unexpected deadline migration plan source")
    int(plan["source"], 16)
    approved = base64.b64decode(plan["amendment"], validate=True)
    expected_sha = NOON_SHA256 if noon else MIDNIGHT_SHA256 if midnight else DEADLINE_EXTENSION_SHA256
    if digest(approved) != expected_sha:
        raise ValueError("owner deadline amendment has changed")
    originals = set() if (midnight or noon) else STANDARD_FILES
    standby_files = MIDNIGHT_FILES if (midnight or noon) else STANDBY_FILES
    for lane, expected in (("original", originals), ("standby", standby_files)):
        if plan[lane].keys() != expected:
            raise ValueError(f"unexpected deployment scope for {lane}")
        for entry in plan[lane].values():
            keys(entry, {"old_sha256", "new_sha256", "bytes"}, "reviewed source replacement")
            if noon:
                keys(entry["old_sha256"], {"2200", "midnight"}, "noon predecessor source pins")
                for pin in entry["old_sha256"].values():
                    sha(pin)
            elif entry["old_sha256"] is not None:
                sha(entry["old_sha256"])
            payload = base64.b64decode(entry["bytes"], validate=True)
            sha(entry["new_sha256"])
            if digest(payload) != entry["new_sha256"]:
                raise ValueError("replacement code bytes differ")
    return plan, approved


def path_bytes(path: Path) -> bytes | None:
    checked = ordinary(path, COURSE)
    if not os.path.lexists(checked):
        return None
    if not checked.is_file() or checked.stat().st_uid != os.getuid() or checked.stat().st_size > 1024 * 1024:
        raise ValueError(f"unexpected existing source file {checked}")
    return checked.read_bytes()


def verify_installation(state: Path, name: str, source: str) -> None:
    journal = ordinary(state / name, COURSE)
    installed, _ = read_record(journal, "installed.json")
    release, _ = read_record(journal, f"{STANDBY_ID}.released.json")
    keys(release, {"job_id", "state", "reason"}, "prior standby release receipt")
    if (
        installed != {"source": source, "jobs": [STANDBY_ID]}
        or release["job_id"] != STANDBY_ID
        or release["state"] != "PENDING"
        or (release["reason"] is not None and not isinstance(release["reason"], str))
        or release["reason"] in {"JobHeldUser", "JobHeldAdmin"}
    ):
        raise ValueError("prior standby installation or release evidence differs")


def ensure_unstarted(
    job_id: str, root: Path, state: Path, *, midnight: bool = False, noon: bool = False
) -> str | None:
    _, manifest_sha = read_record(root, original.MANIFEST, limit=32 * 1024 * 1024)
    if manifest_sha != standby.MANIFEST_SHA256:
        raise ValueError("deployed checkout differs from the frozen manifest")
    markers = [
        root / BINDING,
        root / NOON_EXTENSION,
        root / "records/runs" / original.COLLECTION,
    ]
    predecessor = None
    if midnight or noon:
        if job_id != STANDBY_ID or os.path.lexists(ordinary(root / NOON_EXTENSION, COURSE)):
            raise ValueError("later deadline requires an unmodified standby scope")
        verify_installation(state, "mistral-deadline-migration-20261202", PRIOR_STANDBY_INSTALL)
        prior = original.deadline_amendment(root, job_id, manifest_sha)
        predecessor = "2200"
        midnight_journal = state / "mistral-standby-midnight-20261202"
        has_midnight = os.path.lexists(ordinary(root / MIDNIGHT_EXTENSION, COURSE))
        if noon and has_midnight:
            verify_installation(state, midnight_journal.name, MIDNIGHT_STANDBY_INSTALL)
            predecessor = "midnight"
        elif os.path.lexists(ordinary(midnight_journal, COURSE)):
            raise ValueError("reconcile an incomplete midnight migration before installing another cutoff")
        expected = STANDBY_MIDNIGHT if predecessor == "midnight" else EXTENDED_INCLUSION
        if prior is None or prior["expires_at"] != expected:
            raise ValueError("prior standby deadline marker differs from its verified stage")
    else:
        markers.append(root / DEADLINE_EXTENSION)
    if predecessor != "midnight":
        markers.append(root / MIDNIGHT_EXTENSION)
    if job_id == STANDBY_ID:
        markers.extend(
            [
                root / original.RUNTIME,
                root / standby.CUTOVER,
                root / original.GATE / "generation-authorization.json",
                state / "mistral-standby-takeover",
                state / standby.reservation_name(job_id),
                state / f"mistral-standby-result-{job_id}.json",
            ]
        )
    else:
        runtime, _ = read_record(root, original.RUNTIME)
        if runtime["checkout"] != str(root):
            raise ValueError("original runtime does not bind the job checkout")
        original.authorize(root)
        markers.extend([state / f"evaluation-job-{job_id}.json", state / f"evaluation-result-{job_id}.json"])
    if any(os.path.lexists(ordinary(path, COURSE)) for path in markers):
        raise ValueError(f"existing attempt or activation marker for {job_id}")
    return predecessor


def pending(job: dict[str, Any], root: Path, row: dict[str, str], *, held: bool) -> dict[str, str]:
    job_id = job["id"]
    submitted = STANDBY_SUBMIT if job_id == STANDBY_ID else standby.ORIGINAL_SUBMIT
    batch = "mistral_standby.sbatch" if job_id == STANDBY_ID else "evaluation.sbatch"
    required = {
        "JobIDRaw": job_id,
        "JobName": job["name"],
        "Account": job["account"],
        "Cluster": job["cluster"],
        "User": job["principal"],
        "Partition": job["partition"],
        "TimelimitRaw": str(job["seconds"] // 60),
        "State": "PENDING",
        "Submit": submitted,
        "Start": "Unknown",
        "End": "Unknown",
        "ExitCode": "0:0",
        "ElapsedRaw": "0",
    }
    if any(row.get(key) != value for key, value in required.items()) or row.get("AllocTRES") not in {
        "",
        "(null)",
    }:
        raise ValueError(f"Slurm accounting does not confirm first pending attempt {job_id}")
    raw = observe_job(job)
    pairs = [part.split("=", 1) for part in shlex.split(raw) if "=" in part]
    fields = dict(pairs)
    received = {
        "JobState": "PENDING",
        "RunTime": "00:00:00",
        "SubmitTime": submitted,
        "Command": str(root / "scripts/evaluation" / batch),
    }
    if job_id == STANDBY_ID:
        received["WorkDir"] = str(root)
    if len(fields) != len(pairs) or any(fields.get(k) != v for k, v in received.items()):
        raise ValueError(f"Slurm control does not bind the reviewed pending checkout {job_id}")
    has_hold = fields.get("Priority") == "0" and fields.get("Reason") == "JobHeldUser"
    if has_hold != held or (not held and fields.get("Reason") in {"JobHeldUser", "JobHeldAdmin"}):
        raise ValueError(f"existing hold state differs for {job_id}")
    check_job(job, raw, running=False)
    return {name: fields[name] for name in (*received, "WorkDir", "Reason", "Priority")}


def release_confirmed_hold(job: dict[str, Any], root: Path, journal: Path) -> None:
    job_id = job["id"]
    pending(job, root, accounting((job_id,))[job_id], held=True)
    slurm("scontrol", "release", job_id)
    raw = observe_job(job)
    pairs = [part.split("=", 1) for part in shlex.split(raw) if "=" in part]
    fields = dict(pairs)
    if (
        len(fields) != len(pairs)
        or fields.get("JobId") != job_id
        or fields.get("JobState") is None
        or fields.get("Reason") in {"JobHeldUser", "JobHeldAdmin"}
    ):
        raise ValueError("release readback does not confirm the migration hold is gone")
    write_once(
        journal / f"{job_id}.released.json",
        canonical({"job_id": job_id, "state": fields["JobState"], "reason": fields.get("Reason")}),
    )


def atomic_replace(path: Path, data: bytes) -> None:
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}-", delete=False) as handle:
        temporary = Path(handle.name)
        try:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def reviewed_expiry_witness(
    plan: dict[str, Any],
) -> Callable[[str, Path, dict[str, Any], float], str]:
    """Load the checksum-bound helper without writing to the old checkout."""
    path = "src/test_anchoring/inference/mistral_standby.py"
    entry = plan["standby"][path]
    payload = base64.b64decode(entry["bytes"], validate=True)
    if digest(payload) != entry["new_sha256"]:
        raise ValueError("reviewed expiry helper does not match the deployment plan")
    module = ModuleType(f"{standby.__package__}._standby_reviewed_recovery")
    module.__package__ = standby.__package__
    exec(compile(payload, path, "exec"), module.__dict__)
    witness: Callable[[str, Path, dict[str, Any], float], str] = module.expired_witness
    return witness


def migrate(
    plan: dict[str, Any],
    approved: bytes,
    *,
    apply: bool,
    recover_standby: bool = False,
    midnight: bool = False,
    noon: bool = False,
) -> dict[str, Any]:
    cutoff = STANDBY_NEXT_NOON if noon else STANDBY_MIDNIGHT if midnight else EXTENDED_INCLUSION
    if not original.INCLUSION < time.time() < cutoff:
        raise ValueError("outside the reviewed continuation window")
    state, lock = reservation_lock()
    standby_only = recover_standby or midnight or noon
    selected = (STANDBY_ID,) if standby_only else JOBS
    roots = {job_id: checkout(job_id) for job_id in selected}
    jobs = {} if standby_only else {job_id: job for job_id, job in original_jobs().items() if job_id in JOBS}
    stage, _ = read_record(roots[STANDBY_ID], STAGE)
    jobs[STANDBY_ID] = stage["job"]
    standby.validate_job(jobs[STANDBY_ID])
    standby.verify_owner(roots[STANDBY_ID], stage["approval"])
    standby.verify_launch_accounting(roots[STANDBY_ID], stage["reviewed_accounting"], stage["approved_go_at"])
    if jobs[STANDBY_ID] != standby.job_profile(STANDBY_ID):
        raise ValueError("exact standby job differs")
    with lock.open("rb") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rows = accounting(JOBS)
        expired = {}
        expiry_witness = reviewed_expiry_witness(plan) if standby_only else None
        if expiry_witness is not None:
            expired = {
                job_id: expiry_witness(job_id, state, rows[job_id], time.time()) for job_id in JOBS[:-1]
            }
        replacements = {}
        predecessors = {}
        for job_id, root in roots.items():
            pending(jobs[job_id], root, rows[job_id], held=False)
            predecessor = ensure_unstarted(job_id, root, state, midnight=midnight, noon=noon)
            predecessors[job_id] = predecessor
            for name, entry in plan["standby" if job_id == STANDBY_ID else "original"].items():
                path = root / name
                previous = path_bytes(path)
                expected = entry["old_sha256"][predecessor] if noon else entry["old_sha256"]
                if (None if previous is None else digest(previous)) != expected:
                    raise ValueError(f"unexpected old source for {job_id}: {name}")
                replacements[path] = (previous, base64.b64decode(entry["bytes"], validate=True))
        if not apply:
            return {
                "status": "preflight_pending_first_attempts",
                "source": plan["source"],
                "jobs": list(selected),
            }

        name = (
            "mistral-standby-next-noon-20261202"
            if noon
            else ("mistral-standby-midnight-20261202" if midnight else "mistral-deadline-migration-20261202")
        )
        journal = ordinary(state / name, COURSE)
        journal.mkdir(mode=0o700)
        migration = {
            "rows": rows,
            "source": plan["source"],
            "amendment_sha256": digest(approved),
            "files": {
                str(path.relative_to(COURSE)): {
                    "old_sha256": None if previous is None else digest(previous),
                    "new_sha256": digest(payload),
                }
                for path, (previous, payload) in replacements.items()
            },
        }
        if expired:
            migration["expired_original_log_sha256"] = expired
        write_once(journal / "before.json", canonical(migration))
        held = []
        uncertain_holds = []
        modified: dict[Path, tuple[bytes | None, bytes]] = {}
        installed = False
        try:
            # Prevent a standby start while the temporary original holds are being acquired.
            for job_id in (STANDBY_ID, *(job for job in selected if job != STANDBY_ID)):
                pending(jobs[job_id], roots[job_id], accounting((job_id,))[job_id], held=False)
                write_once(journal / f"{job_id}.hold-intent.json", canonical({"job_id": job_id}))
                try:
                    slurm("scontrol", "hold", job_id)
                    proof = pending(jobs[job_id], roots[job_id], accounting((job_id,))[job_id], held=True)
                except (ValueError, OSError, RuntimeError, SubprocessError) as error:
                    uncertain_holds.append(job_id)
                    write_once(
                        journal / f"{job_id}.hold-uncertain.json",
                        canonical({"job_id": job_id, "error": type(error).__name__}),
                    )
                    raise
                held.append(job_id)
                write_once(journal / f"{job_id}.held.json", canonical(proof))

            rows = accounting(JOBS)
            if expiry_witness is not None:
                for job_id, log_sha256 in expired.items():
                    if expiry_witness(job_id, state, rows[job_id], time.time()) != log_sha256:
                        raise ValueError(f"expired original changed during standby migration: {job_id}")
            for job_id, root in roots.items():
                pending(jobs[job_id], root, rows[job_id], held=True)
                if (
                    ensure_unstarted(job_id, root, state, midnight=midnight, noon=noon)
                    != predecessors[job_id]
                ):
                    raise ValueError("prior standby deadline changed during the migration")
            for path, (previous, payload) in replacements.items():
                if path_bytes(path) != previous:
                    raise ValueError("source changed under the migration hold")
                atomic_replace(path, payload)
                modified[path] = (previous, payload)
            for root in roots.values():
                path = root / (
                    NOON_EXTENSION if noon else MIDNIGHT_EXTENSION if midnight else DEADLINE_EXTENSION
                )
                write_once(path, approved)
                modified[path] = (None, approved)
            if not all(path_bytes(path) == expected for path, (_, expected) in modified.items()):
                raise ValueError("exact installed file readback failed")
            write_once(
                journal / "installed.json", canonical({"source": plan["source"], "jobs": list(selected)})
            )
            installed = True
        finally:
            if not installed:
                for path, (previous, payload) in reversed(list(modified.items())):
                    if path_bytes(path) != payload:
                        raise ValueError("unequal partial apply; confirmed holds remain for reconciliation")
                    if previous is None:
                        path.unlink()
                    else:
                        atomic_replace(path, previous)
            unresolved = list(uncertain_holds)
            for job_id in reversed(held):
                if job_id == STANDBY_ID and unresolved:
                    unresolved.append(job_id)
                    continue
                try:
                    release_confirmed_hold(jobs[job_id], roots[job_id], journal)
                except (ValueError, OSError, RuntimeError, SubprocessError) as error:
                    unresolved.append(job_id)
                    write_once(
                        journal / f"{job_id}.release-uncertain.json",
                        canonical({"job_id": job_id, "error": type(error).__name__}),
                    )
            if unresolved:
                raise ValueError(f"reconcile migration holds before standby can start: {unresolved}")
        return {"status": "deadline_installed", "source": plan["source"], "jobs": list(selected)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("reviewed_plan_sha256")
    parser.add_argument("--apply", action="store_true")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--standby-after-expired-originals", action="store_true")
    scope.add_argument("--standby-midnight", action="store_true")
    scope.add_argument("--standby-next-noon", action="store_true")
    args = parser.parse_args()
    if (
        os.uname().sysname != "Linux"
        or pwd.getpwuid(os.getuid()).pw_name != "fbrunner3"
        or not socket.gethostname().startswith("login-ice-")
        or "SLURM_JOB_ID" in os.environ
    ):
        raise ValueError("migration must run under the ordinary PACE course owner login")
    os.environ.update(TIMEZONE_ENV)
    plan, approved = load_plan(
        args.plan.read_bytes(),
        args.reviewed_plan_sha256,
        midnight=args.standby_midnight,
        noon=args.standby_next_noon,
    )
    print(
        json.dumps(
            migrate(
                plan,
                approved,
                apply=args.apply,
                recover_standby=args.standby_after_expired_originals,
                midnight=args.standby_midnight,
                noon=args.standby_next_noon,
            ),
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
