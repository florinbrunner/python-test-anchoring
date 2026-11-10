"""Independent, read-only Slurm snapshots for an uncertain original attempt.

No observation establishes job absence or authorizes a launch/journal repair.
Name-filtered accounting can omit held jobs without an Eligible timestamp.
"""

from __future__ import annotations

import hashlib
import math
import re
import time
from datetime import UTC, datetime
from typing import Any

from scripts.slurm import pace_cpu_scheduler as scheduler
from scripts.slurm import pace_launch as launch
from scripts.slurm import pace_provision as provision

QUERY_SECONDS = 30
VERSION_SECONDS = 12
OUTPUT_LIMIT = 16_384
FORMAT = "%Y-%m-%dT%H:%M:%S"
COVERAGE = "snapshots_only;empty_history_is_not_absence;held_jobs_may_lack_eligible_time"


def _utc_time(text: str) -> datetime:
    if re.fullmatch(r"[0-9]{4}(-[0-9]{2}){2}T[0-9]{2}(:[0-9]{2}){2}", text) is None:
        raise ValueError("Accounting timestamp must use exact UTC seconds")
    return datetime.strptime(text, FORMAT).replace(tzinfo=UTC)


def window(value: Any) -> dict[str, str]:
    if type(value) is not dict or set(value) != {"start", "end"}:
        raise ValueError("An explicit accounting window is required")
    times = []
    for key in ("start", "end"):
        text = value[key]
        if (
            not isinstance(text, str)
            or re.fullmatch(r"[0-9]{4}(-[0-9]{2}){2}T[0-9]{2}(:[0-9]{2}){2}", text) is None
        ):
            raise ValueError("Accounting window must use exact UTC seconds")
        times.append(datetime.strptime(text, FORMAT).replace(tzinfo=UTC))
    if not 0 < (times[1] - times[0]).total_seconds() <= 7 * 86400:
        raise ValueError("Accounting window must fit seven days")
    return value


def arguments(tool: str, name: str, bounds: dict[str, str]) -> list[str]:
    window(bounds)
    if re.fullmatch(r"team18-cpu-[0-9a-f]{12}", name) is None:
        raise ValueError("Unexpected original job name")
    if tool == "squeue":
        return [
            "--noheader",
            f"--clusters={launch.CPU_CLUSTER}",
            f"--user={launch.CPU_PRINCIPAL}",
            "--states=all",
            f"--Format={scheduler.QUEUE_FORMAT}",
            f"--name={name}",
        ]
    if tool == "sacct":
        return [
            "--noheader",
            "--parsable2",
            "--allocations",
            "--duplicates",
            f"--clusters={launch.CPU_CLUSTER}",
            f"--uid={provision.UID}",
            f"--name={name}",
            f"--starttime={bounds['start']}",
            f"--endtime={bounds['end']}",
            f"--format={scheduler.ACCOUNT_FORMAT}",
        ]
    raise ValueError("Only queue and accounting observations are allowed")


def candidates(tool: str, raw: bytes, name: str, bounds: dict[str, str]) -> list[dict[str, str]]:
    text = scheduler._text(raw)
    if tool == "squeue":
        return scheduler.queue_rows(text, name)
    rows = text.splitlines()
    if len(rows) > 1:
        raise ValueError("Ambiguous allocation history")
    if not rows:
        return []
    job_id = rows[0].split("|", 1)[0].strip()
    row = scheduler.accounting_row(text, job_id, name)
    assert row is not None
    submitted = _utc_time(row["submit"])
    if row["end"] != "Unknown":
        _utc_time(row["end"])
    start, end = (datetime.strptime(bounds[k], FORMAT).replace(tzinfo=UTC) for k in ("start", "end"))
    if not start <= submitted <= end:
        raise ValueError("Allocation submission falls outside reviewed window")
    return [row]


def _command(
    run: scheduler.Run, tool: str, args: list[str], deadline: float, seconds: int
) -> tuple[dict[str, Any], bytes]:
    start = time.monotonic()
    record: dict[str, Any] = {
        "args": args,
        "status": "unavailable",
        "exit": None,
        "cleanup_signalled": False,
        "child_reaped": False,
    }
    raw = b""
    try:
        if start >= deadline:
            raise TimeoutError("Observation deadline expired")
        outcome = run([str(scheduler.BIN / tool), *args], None, min(deadline, start + seconds), OUTPUT_LIMIT)
        raw = outcome.output
        if len(raw) > OUTPUT_LIMIT:
            raise ValueError("Output exceeds bound")
        record.update(
            status=outcome.status,
            exit=outcome.returncode,
            cleanup_signalled=outcome.group_cleanup_signalled,
            child_reaped=outcome.direct_child_reaped,
        )
    except (OSError, ValueError, TimeoutError):
        record["status"] = "unavailable"
        raw = raw[:OUTPUT_LIMIT]
    record.update(
        elapsed_ms=min(240_000, max(0, int((time.monotonic() - start) * 1000))),
        stdout_bytes=len(raw),
        stdout_sha256=hashlib.sha256(raw).hexdigest(),
    )
    return record, raw


def _clean(record: dict[str, Any]) -> bool:
    return (
        record["status"] == "ok"
        and record["exit"] == 0
        and record["cleanup_signalled"]
        and record["child_reaped"]
    )


def collect(
    name: str, bounds: dict[str, str], *, deadline: float, run: scheduler.Run | None = None
) -> dict[str, Any]:
    window(bounds)
    if not math.isfinite(deadline) or not time.monotonic() < deadline <= time.monotonic() + 180:
        raise ValueError("Invalid read-only observation deadline")
    result: dict[str, Any] = {"window_utc": bounds, "coverage": COVERAGE, "queries": []}
    # Each tool has its own version/query budget. A failed first observation
    # never skips the second; no scheduler mutation callback is reachable.
    for tool in ("squeue", "sacct"):
        version, raw = _command(run or scheduler._native_run, tool, ["--version"], deadline, VERSION_SECONDS)
        item: dict[str, Any] = {
            "tool": tool,
            "version": version,
            "query": None,
            "state": "unavailable",
            "candidates": [],
        }
        result["queries"].append(item)
        if not _clean(version) or raw != (scheduler.VERSION + "\n").encode():
            continue
        query, raw = _command(
            run or scheduler._native_run, tool, arguments(tool, name, bounds), deadline, QUERY_SECONDS
        )
        item["query"] = query
        if not _clean(query):
            continue
        try:
            item["candidates"] = candidates(tool, raw, name, bounds)
            item["state"] = "matched" if item["candidates"] else "empty"
        except (ValueError, UnicodeError):
            item["state"] = "invalid"
    ids = {row["id"] for item in result["queries"] for row in item["candidates"]}
    result["identity_consistency"] = "conflict" if len(ids) > 1 else "unresolved"
    return result


def validate(result: Any, name: str, bounds: dict[str, str]) -> None:
    """Validate only the fixed sanitized schema; raw diagnostics never cross it."""
    if (
        type(result) is not dict
        or set(result) != {"window_utc", "coverage", "queries", "identity_consistency"}
        or result["window_utc"] != window(bounds)
        or result["coverage"] != COVERAGE
        or type(result["queries"]) is not list
        or len(result["queries"]) != 2
    ):
        raise ValueError("Invalid independent scheduler observations")
    ids = set()
    for tool, item in zip(("squeue", "sacct"), result["queries"], strict=True):
        if (
            type(item) is not dict
            or set(item) != {"tool", "version", "query", "state", "candidates"}
            or item["tool"] != tool
            or item["state"] not in {"unavailable", "invalid", "matched", "empty"}
            or type(item["candidates"]) is not list
            or len(item["candidates"]) > 1
        ):
            raise ValueError("Invalid observation query")
        for key, args in (("version", ["--version"]), ("query", arguments(tool, name, bounds))):
            record = item[key]
            if record is None and key == "query" and item["state"] == "unavailable":
                continue
            if (
                type(record) is not dict
                or set(record)
                != {
                    "args",
                    "status",
                    "exit",
                    "cleanup_signalled",
                    "child_reaped",
                    "elapsed_ms",
                    "stdout_bytes",
                    "stdout_sha256",
                }
                or record["args"] != args
                or record["status"]
                not in {
                    "ok",
                    "timeout",
                    "nonzero",
                    "error",
                    "cleanup_incomplete",
                    "output_limit",
                    "unavailable",
                }
                or (record["exit"] is not None and type(record["exit"]) is not int)
                or type(record["cleanup_signalled"]) is not bool
                or type(record["child_reaped"]) is not bool
                or type(record["elapsed_ms"]) is not int
                or not 0 <= record["elapsed_ms"] <= 240_000
                or type(record["stdout_bytes"]) is not int
                or not 0 <= record["stdout_bytes"] <= OUTPUT_LIMIT
                or not isinstance(record["stdout_sha256"], str)
                or re.fullmatch(r"[0-9a-f]{64}", record["stdout_sha256"]) is None
            ):
                raise ValueError("Invalid sanitized scheduler evidence")
        if item["state"] in {"matched", "empty", "invalid"} and not (
            _clean(item["version"]) and item["query"] is not None and _clean(item["query"])
        ):
            raise ValueError("Failed command cannot supply candidates")
        version_bytes = (scheduler.VERSION + "\n").encode()
        if item["query"] is not None and not (
            _clean(item["version"])
            and item["version"]["stdout_bytes"] == len(version_bytes)
            and item["version"]["stdout_sha256"] == hashlib.sha256(version_bytes).hexdigest()
        ):
            raise ValueError("Query lacks pinned-version evidence")
        if bool(item["candidates"]) != (item["state"] == "matched"):
            raise ValueError("Candidate state differs")
        for row in item["candidates"]:
            fields = {"id", "name", "principal", "cluster", "state"}
            if tool == "sacct":
                fields |= {"exit_code", "end", "submit"}
            if (
                type(row) is not dict
                or set(row) != fields
                or any(not isinstance(v, str) for v in row.values())
            ):
                raise ValueError("Invalid candidate fields")
            if tool == "squeue":
                raw = f"{row['id']} {row['name']} {row['principal']} {provision.UID} {row['cluster']} {row['state']}\n"
            else:
                raw = f"{row['id']}|{row['id']}|{row['name']}|{row['principal']}|{provision.UID}|{row['cluster']}|{row['state']}|{row['exit_code']}|{row['end']}|{row['submit']}\n"
            if candidates(tool, raw.encode(), name, bounds) != [row]:
                raise ValueError("Candidate identity differs")
            ids.add(row["id"])
    if result["identity_consistency"] != ("conflict" if len(ids) > 1 else "unresolved"):
        raise ValueError("Observation consistency differs")
