"""Bounded callbacks for one reviewed CPU intent; no retries or authority grant.

Field/option semantics follow SchedMD's slurm-26-05-4-1 man1 documentation
for sbatch, scontrol, squeue, sacct and scancel. Accounting termination is
scheduler evidence, not proof that an escaped process has stopped.
"""

from __future__ import annotations

import hashlib
import os
import re
import selectors
import signal
import subprocess
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scripts.slurm import pace_launch as launch
from scripts.slurm import pace_provision as provision
from scripts.slurm import pace_runtime as runtime

BIN = Path("/opt/slurm/current/bin")
TOOLS = frozenset({"sbatch", "scontrol", "squeue", "sacct", "scancel"})
LIMIT = 65_536
VERSION = "slurm 26.05.4"
QUEUE_FORMAT = "JobID:32,Name:64,UserName:32,UserID:16,Cluster:32,State:32"
ACCOUNT_FORMAT = "JobIDRaw%32,JobID%32,JobName%100,User%32,UID,Cluster%32,State%64,ExitCode,End,Submit"
TERMINAL = frozenset(
    {
        "COMPLETED",
        "CANCELLED",
        "FAILED",
        "TIMEOUT",
        "NODE_FAIL",
        "OUT_OF_MEMORY",
        "BOOT_FAIL",
        "DEADLINE",
        "PREEMPTED",
    }
)
Run = Callable[[list[str], bytes | None, float, int], runtime.CommandResult]


def _native_run(argv: list[str], data: bytes | None, deadline: float, limit: int) -> runtime.CommandResult:
    """The one stdin-bearing command is sbatch; all others reuse existing supervision."""
    provision._target()
    if (
        not hasattr(os, "waitid")
        or signal.getsignal(signal.SIGCHLD) != signal.SIG_DFL
        or not argv
        or Path(argv[0]) not in {BIN / tool for tool in TOOLS}
        or not provision.metadata.trusted_executable(Path(argv[0]))
        or not 1 <= limit <= LIMIT
        or deadline <= time.monotonic()
        or (data is not None and (Path(argv[0]) != BIN / "sbatch" or not 0 < len(data) <= LIMIT))
    ):
        raise ValueError("Untrusted or unbounded scheduler command")
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "TZ": "UTC"}
    if data is None:
        return runtime.run_command(
            argv, env=env, cwd=provision.COURSE, deadline=deadline, max_output_bytes=limit
        )
    directory = runtime.wheels._directory(provision.COURSE, private=True)
    process: subprocess.Popen[bytes] | None = None
    output = bytearray()
    offset = 0
    status = "error"
    signalled = reaped = True
    try:
        process = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
            cwd=provision.COURSE,
            close_fds=True,
            start_new_session=True,
        )
        assert process.stdin is not None and process.stdout is not None
        os.set_blocking(process.stdin.fileno(), False)
        os.set_blocking(process.stdout.fileno(), False)
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdin, selectors.EVENT_WRITE)
            selector.register(process.stdout, selectors.EVENT_READ)
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    status = "timeout"
                    break
                for key, _ in selector.select(min(remaining, 0.1)):
                    if key.fileobj is process.stdin:
                        try:
                            offset += os.write(key.fd, data[offset : offset + 4096])
                        except BlockingIOError:
                            continue
                        if offset == len(data):
                            selector.unregister(process.stdin)
                            process.stdin.close()
                    else:
                        chunk = os.read(key.fd, min(4096, limit + 1 - len(output)))
                        if not chunk:
                            selector.unregister(process.stdout)
                        else:
                            output.extend(chunk)
                            if len(output) > limit:
                                status = "output_limit"
                                break
                if len(output) > limit:
                    break
            else:
                status = (
                    "exited"
                    if offset == len(data) and runtime._wait_for_exit(process, deadline)
                    else "timeout"
                )
    except OSError:
        status = "error"
    finally:
        if process is not None:
            signalled, reaped = runtime._stop(process)
            if process.stdin is not None:
                process.stdin.close()
            if process.stdout is not None:
                process.stdout.close()
        os.close(directory)
    code = process.returncode if process is not None else None
    if not (signalled and reaped):
        status = "cleanup_incomplete"
    elif status == "exited":
        status = "ok" if code == 0 else "nonzero"
    return runtime.CommandResult(
        status, code, bytes(output[:limit]), signalled, reaped, process.pid if process else None
    )


def _id(value: str) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[1-9][0-9]{0,19}", value) is None:
        raise ValueError("Expected one whole job ID, not an array or step")
    return value


def _text(raw: bytes) -> str:
    if len(raw) > LIMIT:
        raise ValueError("Scheduler evidence exceeds its bound")
    text = raw.decode("utf-8")
    if any((ord(c) < 32 and c not in "\n\t\r") or ord(c) > 126 for c in text):
        raise ValueError("Unexpected scheduler control characters")
    return text


def queue_rows(text: str, name: str) -> list[dict[str, str]]:
    """The fixed long format includes cluster and UID and never accepts truncated names."""
    rows = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) != 6:
            raise ValueError("Unrecognized queue row")
        job, found_name, user, uid, cluster, state = fields
        _id(job)
        if (found_name, user, uid, cluster) != (
            name,
            launch.CPU_PRINCIPAL,
            str(provision.UID),
            launch.CPU_CLUSTER,
        ):
            raise ValueError("Queue job identity differs from intent")
        if re.fullmatch(r"[A-Z_]+", state) is None:
            raise ValueError("Unrecognized queue state")
        rows.append({"id": job, "name": name, "principal": user, "cluster": cluster, "state": state})
    if len(rows) > 1:
        raise ValueError("Ambiguous unique-name queue lookup")
    return rows


def accounting_row(text: str, job_id: str, name: str) -> dict[str, str] | None:
    """Require one whole allocation row; steps, arrays, duplicate runs and truncation refuse."""
    rows = text.splitlines()
    if not rows:
        return None
    if len(rows) != 1:
        raise ValueError("Ambiguous accounting allocation history")
    fields = rows[0].split("|")
    if len(fields) != 10:
        raise ValueError("Unrecognized accounting fields")
    raw_id, formatted_id, found_name, user, uid, cluster, state, exit_code, end, submitted = (
        f.strip() for f in fields
    )
    if (raw_id, formatted_id, found_name, user, uid, cluster) != (
        _id(job_id),
        job_id,
        name,
        launch.CPU_PRINCIPAL,
        str(provision.UID),
        launch.CPU_CLUSTER,
    ):
        raise ValueError("Accounting allocation identity differs")
    if state.startswith("CANCELLED by ") and re.fullmatch(r"CANCELLED by [0-9]+", state):
        state = "CANCELLED"
    if re.fullmatch(r"[A-Z_]+", state) is None or re.fullmatch(r"[0-9]+:[0-9]+", exit_code) is None:
        raise ValueError("Unrecognized accounting state or exit status")
    if state in TERMINAL:
        try:
            start_time = datetime.strptime(submitted, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)
            end_time = datetime.strptime(end, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)
        except ValueError:
            raise ValueError("Terminal allocation has no exact termination time") from None
        if not start_time <= end_time <= datetime.now(UTC):
            raise ValueError("Inconsistent allocation termination time")
    return {
        "id": job_id,
        "name": name,
        "principal": user,
        "cluster": cluster,
        "state": state,
        "exit_code": exit_code,
        "end": end,
        "submit": submitted,
    }


class Scheduler:
    """Callbacks for one intent; caller owns durable markers and current authority."""

    def __init__(self, intent: dict[str, Any], *, deadline: float, run: Run | None = None) -> None:
        launch.validate_intent(intent)
        if not time.monotonic() < deadline <= time.monotonic() + 240:
            raise ValueError("Scheduler deadline must fit one bounded manual session")
        self.intent = intent
        self.deadline = deadline
        self.run = run or _native_run
        self.evidence: list[dict[str, Any]] = []

    def _execute(self, tool: str, args: list[str], data: bytes | None = None) -> str:
        if tool not in TOOLS or time.monotonic() >= self.deadline:
            raise ValueError("Unsupported scheduler command or elapsed deadline")
        # ASCII evidence uses at most twice its bytes when JSON escapes delimiters.
        remaining = 20_000 - sum(len(item["stdout"].encode()) for item in self.evidence)
        if len(self.evidence) >= 16 or remaining <= 0:
            raise ValueError("Scheduler observation budget exceeded")
        path = str(BIN / tool)
        version = self.run([path, "--version"], None, min(self.deadline, time.monotonic() + 12), 1024)
        if not self._clean(version) or _text(version.output).strip() != VERSION:
            raise ValueError("Scheduler executable version changed")
        result = self.run(
            [path, *args], data, min(self.deadline, time.monotonic() + 12), min(16_384, remaining)
        )
        text = _text(result.output)
        if len(result.output) > remaining:
            raise ValueError("Scheduler observation bytes exceeded")
        self.evidence.append(
            {"tool": tool, "args": args, "status": result.status, "exit": result.returncode, "stdout": text}
        )
        if not self._clean(result):
            raise ValueError("Scheduler command did not complete cleanly")
        return text

    @staticmethod
    def _clean(result: runtime.CommandResult) -> bool:
        return (
            result.status == "ok"
            and result.returncode == 0
            and result.group_cleanup_signalled
            and result.direct_child_reaped
        )

    def _queue(self, job_id: str | None = None) -> list[dict[str, str]]:
        filters = [f"--jobs={_id(job_id)}"] if job_id else [f"--name={self.intent['job_name']}"]
        rows = queue_rows(
            self._execute(
                "squeue",
                [
                    "--noheader",
                    f"--clusters={launch.CPU_CLUSTER}",
                    f"--user={launch.CPU_PRINCIPAL}",
                    "--states=all",
                    f"--Format={QUEUE_FORMAT}",
                    *filters,
                ],
            ),
            self.intent["job_name"],
        )
        if job_id is not None and any(row["id"] != job_id for row in rows):
            raise ValueError("Queue returned another whole job ID")
        return rows

    def submit(self, script: str) -> str:
        if script != launch.render_cpu_batch(self.intent) or len(script.encode()) > LIMIT:
            raise ValueError("Submission script differs from reviewed intent")
        # Exactly one invocation; the durable launch layer reconciles any exception.
        result = self._execute("sbatch", ["--parsable", f"--clusters={launch.CPU_CLUSTER}"], script.encode())
        launch._job_id(result)
        return result

    def lookup(self, name: str, principal: str, cluster: str) -> list[dict[str, str]]:
        if (name, principal, cluster) != (self.intent["job_name"], launch.CPU_PRINCIPAL, launch.CPU_CLUSTER):
            raise ValueError("Lookup differs from bound intent")
        rows = self._queue()
        if len(rows) != 1:
            raise ValueError("Unique job lookup unavailable; retain uncertain submission")
        return [{key: rows[0][key] for key in ("id", "name", "principal", "cluster")}]

    def job_text(self, job_id: str) -> str:
        if not self._queue(_id(job_id)):
            raise ValueError("Exact owned job is not currently observable")
        text = self._execute("scontrol", [f"--clusters={launch.CPU_CLUSTER}", "show", "job", "-o", job_id])
        rows = text.splitlines()
        pairs = re.findall(r"([A-Za-z][A-Za-z0-9_/]*)=([^\s]*)", text)
        fields = dict(pairs)
        if (
            len(rows) != 1
            or len(pairs) != len(fields)
            or any(key in fields for key in ("ArrayJobId", "HetJobId"))
        ):
            raise ValueError("Unrecognized whole-job observation")
        expected = {
            "JobId": job_id,
            "JobName": self.intent["job_name"],
            "UserId": f"{launch.CPU_PRINCIPAL}({provision.UID})",
            "Requeue": "0",
            "Restarts": "0",
        }
        if any(fields.get(key) != value for key, value in expected.items()):
            raise ValueError("Current job identity or restart policy differs")
        return text

    def release(self, job_id: str) -> None:
        launch.pending_cpu_job(self.job_text(job_id), job_id, self.intent)
        self._execute("scontrol", [f"--clusters={launch.CPU_CLUSTER}", "release", _id(job_id)])

    def _receipt(self, receipt: dict[str, str]) -> str:
        job_id = _id(receipt.get("id", ""))
        if any(
            receipt.get(key) != value
            for key, value in {
                "name": self.intent["job_name"],
                "principal": launch.CPU_PRINCIPAL,
                "cluster": launch.CPU_CLUSTER,
                "intent_sha256": hashlib.sha256(launch.canonical(self.intent)).hexdigest(),
                "script_sha256": hashlib.sha256(launch.render_cpu_batch(self.intent).encode()).hexdigest(),
            }.items()
        ):
            raise ValueError("Job receipt differs from bound intent")
        return job_id

    def reconcile(self, receipt: dict[str, str]) -> dict[str, Any]:
        job_id = self._receipt(receipt)
        first = len(self.evidence)
        result: dict[str, Any] = {"job": dict(receipt), "status": "unknown", "scheduler_stopped": False}
        try:
            # A single --jobs ID errors after slurmctld forgets a completed job.
            # Unique name + user + cluster can return an ordinary empty snapshot.
            queued = self._queue()
            if any(row["id"] != job_id for row in queued):
                raise ValueError("Queue returned another whole job ID")
            text = self._execute(
                "sacct",
                [
                    "--noheader",
                    "--parsable2",
                    "--allocations",
                    "--duplicates",
                    f"--clusters={launch.CPU_CLUSTER}",
                    f"--uid={provision.UID}",
                    f"--jobs={job_id}",
                    f"--format={ACCOUNT_FORMAT}",
                ],
            )
            account = accounting_row(text, job_id, self.intent["job_name"])
            if account is not None and account["state"] in TERMINAL:
                if queued and queued[0]["state"] not in TERMINAL:
                    result["reason"] = "controller_accounting_disagree"
                else:
                    result.update(status="terminal", scheduler_stopped=True, allocation=account)
            elif queued and queued[0]["state"] not in TERMINAL:
                result.update(status="active", state=queued[0]["state"])
            else:
                result["reason"] = "no_terminal_allocation_evidence"
        except (ValueError, UnicodeError, OSError):
            result["reason"] = "unavailable_or_mismatched_scheduler_evidence"
        result["evidence"] = self.evidence[first:]
        return result

    def cancel(self, receipt: dict[str, str]) -> dict[str, Any]:
        job_id = self._receipt(receipt)
        first = len(self.evidence)
        # A fresh exact-name/UID/cluster/job check is mandatory even after REVIEW expiry.
        self.job_text(job_id)
        try:
            self._execute(
                "scancel",
                [
                    f"--clusters={launch.CPU_CLUSTER}",
                    f"--user={launch.CPU_PRINCIPAL}",
                    f"--name={self.intent['job_name']}",
                    job_id,
                ],
            )
            outcome = "requested"
        except (ValueError, UnicodeError, OSError):
            outcome = "uncertain"
        result = self.reconcile(receipt)
        result["cancel_request"] = outcome
        result["evidence"] = self.evidence[first:]
        return result
