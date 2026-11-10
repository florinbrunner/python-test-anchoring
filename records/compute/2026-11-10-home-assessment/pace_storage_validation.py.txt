"""Strict offline validation of bounded v4 storage observations; no authority inference."""

from __future__ import annotations

import hashlib
import re
import stat
from datetime import datetime
from pathlib import PurePosixPath
from typing import Any

from scripts.slurm import pace_storage as payload


class CollectionError(ValueError):
    """A fixed local diagnostic, never raw metadata or command output."""


def mapping(value: Any, fields: set[str]) -> dict[str, Any]:
    if type(value) is not dict or set(value) != fields:
        raise CollectionError("Unexpected storage metadata fields")
    return value


def integer(value: Any, maximum: int = 2**64 - 1) -> bool:
    return type(value) is int and 0 <= value <= maximum


def text(value: Any, maximum: int = 4096) -> str:
    if type(value) is not str:
        raise CollectionError("Invalid storage text")
    try:
        if len(value.encode("utf-8")) > maximum:
            raise CollectionError("Storage text exceeds bound")
    except UnicodeError:
        raise CollectionError("Invalid storage encoding") from None
    if any(ord(c) < 32 and c not in "\n\r\t" or ord(c) == 127 for c in value):
        raise CollectionError("Invalid storage control")
    return value


def observed_time(value: Any) -> datetime:
    raw = text(value, 64)
    try:
        result = datetime.fromisoformat(raw)
    except ValueError:
        raise CollectionError("Invalid storage observation time") from None
    offset = result.utcoffset()
    if result.tzinfo is None or offset is None or offset.total_seconds() != 0:
        raise CollectionError("Storage time must have UTC offset")
    return result


def identity(value: Any, *, optional: bool = False) -> dict[str, int] | None:
    if value is None and optional:
        return None
    row = mapping(value, set(payload.IDENTITY))
    for key, value in row.items():
        if key in {"mtime_ns", "ctime_ns"}:
            if type(value) is not int or not -payload.TIMESTAMP_LIMIT <= value < payload.TIMESTAMP_LIMIT:
                raise CollectionError("Invalid storage identity timestamp")
        elif not integer(value):
            raise CollectionError("Invalid storage identity")
    if not integer(row["mode"], 0o177777):
        raise CollectionError("Invalid storage identity")
    if not integer(row["uid"], 2**32 - 1) or not integer(row["gid"], 2**32 - 1):
        raise CollectionError("Invalid storage owner identity")
    return row


def counters(value: dict[str, Any]) -> None:
    for key in ("entries_seen", "unique_inodes_seen"):
        if not integer(value[key], payload.LIMITS["entries"] + 1):
            raise CollectionError("Storage count exceeds bound")
    if value["unique_inodes_seen"] > value["entries_seen"]:
        raise CollectionError("Storage inode count exceeds observations")
    issues = mapping(value["issues"], set(payload.ISSUES))
    if any(not integer(v, 2**32 - 1) for v in issues.values()):
        raise CollectionError("Invalid storage issue count")
    incomplete = any(v for key, v in issues.items() if key not in {"hardlink", "shared_inode", "symlink"})
    for kind in ("allocated", "logical"):
        observed = value[f"observed_{kind}_bytes"]
        complete = value[f"complete_{kind}_bytes"]
        if not integer(observed):
            raise CollectionError("Invalid observed storage size")
        if complete is not None and (not integer(complete) or complete != observed or incomplete):
            raise CollectionError("Incomplete storage cannot have complete totals")
        if complete is None and not incomplete:
            raise CollectionError("Unknown storage total lacks an incomplete observation")
    if (value["complete_allocated_bytes"] is None) != (value["complete_logical_bytes"] is None):
        raise CollectionError("Storage completion totals disagree")
    if not value["unique_inodes_seen"] and (
        value["observed_allocated_bytes"] or value["observed_logical_bytes"]
    ):
        raise CollectionError("Storage bytes without an observed inode")


def group(value: Any) -> dict[str, Any]:
    row = mapping(value, {"name", "identity", *payload.counter()})
    if not payload.safe_name(text(row["name"], payload.LIMITS["name_bytes"])):
        raise CollectionError("Invalid storage grouping name")
    identity(row["identity"])
    counters(row)
    return row


def storage(value: Any) -> dict[str, Any]:
    row = mapping(
        value,
        {
            "root",
            "started_utc",
            "finished_utc",
            "status",
            "root_before",
            "root_after",
            *payload.counter(),
            "groups",
            "tid_lab_groups",
            "tid_lab_groups_omitted",
            "entries_considered",
            "snapshot_atomic",
            "group_totals_additive",
        },
    )
    if (
        row["root"] != str(payload.ROOT)
        or row["snapshot_atomic"] is not False
        or row["group_totals_additive"] is not False
    ):
        raise CollectionError("Invalid storage scope or interpretation")
    if observed_time(row["finished_utc"]) < observed_time(row["started_utc"]):
        raise CollectionError("Storage time is reversed")
    before, after = identity(row["root_before"], optional=True), identity(row["root_after"], optional=True)
    for info in (before, after):
        if info is not None and (info["uid"] != payload.UID or not stat.S_ISDIR(info["mode"])):
            raise CollectionError("Unexpected scratch root identity")
    counters(row)
    if (
        not integer(row["entries_considered"], payload.LIMITS["entries"])
        or row["entries_seen"] > row["entries_considered"] + 1
    ):
        raise CollectionError("Storage enumeration exceeds bound")
    if row["status"] not in {"unavailable", "partial", "complete"}:
        raise CollectionError("Unexpected storage status")
    if row["status"] == "complete":
        if before is None or before != after or row["complete_allocated_bytes"] is None:
            raise CollectionError("Incomplete storage reported complete")
    elif row["complete_allocated_bytes"] is not None:
        raise CollectionError("Unavailable storage has complete totals")
    if row["status"] == "partial" and before is None:
        raise CollectionError("Partial storage lacks root observation")
    if (
        before != after
        and row["status"] != "unavailable"
        and not any(row["issues"][k] for k in ("race", "error"))
    ):
        raise CollectionError("Changed root lacks failure indication")
    for key, maximum in (
        ("groups", payload.LIMITS["groups"]),
        ("tid_lab_groups", payload.LIMITS["emitted_tid_lab_groups"]),
    ):
        values = row[key]
        if type(values) is not list or len(values) > maximum:
            raise CollectionError("Storage groups exceed bound")
        groups = [group(item) for item in values]
        if len({g["name"] for g in groups}) != len(groups):
            raise CollectionError("Duplicate storage grouping")
        for item in groups:
            if any(
                item[k] > row[k]
                for k in (
                    "entries_seen",
                    "unique_inodes_seen",
                    "observed_allocated_bytes",
                    "observed_logical_bytes",
                )
            ):
                raise CollectionError("Group exceeds whole-tree observations")
    if not integer(
        row["tid_lab_groups_omitted"],
        payload.LIMITS["tid_lab_groups"] - payload.LIMITS["emitted_tid_lab_groups"],
    ):
        raise CollectionError("Invalid omitted group count")
    if (
        row["tid_lab_groups_omitted"]
        and len(row["tid_lab_groups"]) != payload.LIMITS["emitted_tid_lab_groups"]
    ):
        raise CollectionError("Omitted groups require full bounded selection")
    if row["tid_lab_groups"]:
        if not any(g["name"] == "tid-lab" and stat.S_ISDIR(g["identity"]["mode"]) for g in row["groups"]):
            raise CollectionError("Unexpected second-level grouping")
        if row["tid_lab_groups"] != sorted(
            row["tid_lab_groups"], key=lambda g: (-g["observed_allocated_bytes"], g["name"])
        ):
            raise CollectionError("Second-level groups are not ranked observations")
    if row["status"] == "unavailable" and (row["groups"] or row["tid_lab_groups"] or row["entries_seen"]):
        raise CollectionError("Unavailable storage contains traversed groups")
    return row


def home(value: Any) -> None:
    row = mapping(
        value,
        {
            "parent_path",
            "candidate_path",
            "status",
            "parent",
            "candidate",
            "candidate_exists",
            "native_quota",
        },
    )
    if (
        row["parent_path"] != str(payload.HOME_PARENT)
        or row["candidate_path"] != str(payload.HOME_CANDIDATE)
        or row["native_quota"] != "unknown"
        or row["status"] not in {"unavailable", "ok", "race"}
    ):
        raise CollectionError("Unexpected home metadata scope")
    parent = identity(row["parent"], optional=True)
    candidate = identity(row["candidate"], optional=True)
    if parent is not None and (parent["uid"] != payload.UID or not stat.S_ISDIR(parent["mode"])):
        raise CollectionError("Unexpected home parent")
    if row["candidate_exists"] is not None and type(row["candidate_exists"]) is not bool:
        raise CollectionError("Invalid home existence flag")
    if (candidate is not None) != (row["candidate_exists"] is True):
        raise CollectionError("Home existence differs from identity")
    if row["status"] in {"ok", "race"} and (parent is None or row["candidate_exists"] is None):
        raise CollectionError("Missing home observation")


def command(value: Any, argv: list[str], seconds: int) -> dict[str, Any]:
    row = mapping(
        value,
        {
            "argv",
            "timeout_seconds",
            "status",
            "exit",
            "stdout",
            "stdout_sha256",
            "retained_bytes",
            "started_utc",
            "finished_utc",
        },
    )
    if row["argv"] != argv or type(row["timeout_seconds"]) is not int or row["timeout_seconds"] != seconds:
        raise CollectionError("Unexpected storage command")
    raw = text(row["stdout"], payload.LIMITS["command_output_bytes"]).encode()
    if (
        not integer(row["retained_bytes"])
        or row["retained_bytes"] != len(raw)
        or row["stdout_sha256"] != hashlib.sha256(raw).hexdigest()
    ):
        raise CollectionError("Storage command count or digest differs")
    if observed_time(row["finished_utc"]) < observed_time(row["started_utc"]):
        raise CollectionError("Storage command time is reversed")
    if row["status"] not in {"unavailable", "ok", "nonzero", "timeout", "output_limit", "error", "invalid"}:
        raise CollectionError("Unexpected storage command status")
    code = row["exit"]
    if code is not None and (type(code) is not int or not -255 <= code <= 255):
        raise CollectionError("Invalid storage command exit")
    if row["status"] == "ok" and code != 0 or row["status"] == "nonzero" and (code is None or code == 0):
        raise CollectionError("Command status differs from exit")
    if row["status"] == "unavailable" and (code is not None or raw):
        raise CollectionError("Unavailable command has output or exit")
    if not argv and row["status"] != "unavailable":
        raise CollectionError("Unselected tool cannot run")
    return row


def quota(value: Any, root: dict[str, Any]) -> None:
    row = mapping(
        value,
        {
            "tools",
            "selected",
            "root_gid",
            "version",
            "user",
            "root_group",
            "project_quota",
            "pool_quota",
            "all_applicable_limits_known",
        },
    )
    if (
        row["project_quota"] != "unknown"
        or row["pool_quota"] != "unknown"
        or row["all_applicable_limits_known"] is not False
    ):
        raise CollectionError("Quota observations cannot establish all limits")
    if type(row["tools"]) is not list or len(row["tools"]) != len(payload.LFS_CANDIDATES):
        raise CollectionError("Unexpected quota tool inventory")
    chosen = None
    for item, expected in zip(row["tools"], payload.LFS_CANDIDATES, strict=True):
        tool = mapping(item, {"path", "resolved", "identity", "trusted"})
        if tool["path"] != expected or type(tool["trusted"]) is not bool:
            raise CollectionError("Unexpected quota tool candidate")
        info = identity(tool["identity"], optional=True)
        if tool["resolved"] is not None:
            resolved = text(tool["resolved"])
            if (
                not PurePosixPath(resolved).is_absolute()
                or ".." in PurePosixPath(resolved).parts
                or info is None
            ):
                raise CollectionError("Invalid resolved quota tool")
        elif info is not None:
            raise CollectionError("Quota identity lacks resolved path")
        if tool["trusted"]:
            if (
                info is None
                or info["uid"] != 0
                or info["mode"] & 0o022
                or not stat.S_ISREG(info["mode"])
                or not info["mode"] & 0o111
            ):
                raise CollectionError("Invalid trusted quota executable")
            if chosen is None:
                chosen = expected
    if row["selected"] != chosen:
        raise CollectionError("Selected quota tool differs from inventory")
    before, after = root["root_before"], root["root_after"]
    gid = before["gid"] if before is not None and before == after else None
    if row["root_gid"] != gid or gid is not None and type(row["root_gid"]) is not int:
        raise CollectionError("Group quota is not bound to observed root")
    command(row["version"], [chosen, "--version"] if chosen else [], 5)
    command(row["user"], [chosen, "quota", "-u", str(payload.UID), str(payload.MOUNT)] if chosen else [], 15)
    command(
        row["root_group"],
        [chosen, "quota", "-g", str(gid), str(payload.MOUNT)] if chosen and gid is not None else [],
        15,
    )


def jobs(value: Any) -> None:
    row = mapping(value, {"command", "rows", "possible_active_consumers", "scope_complete"})
    observed = command(row["command"], [payload.SQUEUE, *payload.JOB_ARGS], 10)
    if (
        row["scope_complete"] is not False
        or type(row["rows"]) is not list
        or len(row["rows"]) > payload.LIMITS["job_rows"]
    ):
        raise CollectionError("Invalid own-job scope")
    parsed = []
    if observed["status"] == "ok":
        for line in observed["stdout"].splitlines():
            parts = line.strip().split("|")
            if (
                len(parts) != 3
                or re.fullmatch(r"[0-9][0-9_+\[\],%-]{0,99}", parts[0]) is None
                or parts[1] != str(payload.UID)
                or re.fullmatch(r"[A-Z_]{1,40}", parts[2]) is None
            ):
                raise CollectionError("Invalid own-job row")
            parsed.append({"job_id": parts[0], "uid": payload.UID, "state": parts[2]})
        expected = any(
            x["state"]
            not in {
                "COMPLETED",
                "CANCELLED",
                "FAILED",
                "TIMEOUT",
                "NODE_FAIL",
                "OUT_OF_MEMORY",
                "PREEMPTED",
                "BOOT_FAIL",
                "DEADLINE",
            }
            for x in parsed
        )
        if type(row["possible_active_consumers"]) is not bool or row["possible_active_consumers"] != expected:
            raise CollectionError("Job activity does not match observations")
    elif observed["stdout"] or row["possible_active_consumers"] is not None:
        raise CollectionError("Incomplete jobs cannot establish activity")
    if row["rows"] != parsed or any(type(x.get("uid")) is not int for x in row["rows"]):
        raise CollectionError("Job rows differ from own-UID output")


def validate_metadata(value: Any) -> None:
    try:
        row = mapping(
            value,
            {
                "schema_version",
                "mode",
                "observed_utc",
                "identity",
                "limits",
                "storage",
                "home",
                "native_quota",
                "own_jobs",
                *payload.FLAGS,
            },
        )
        if (
            type(row["schema_version"]) is not int
            or row["schema_version"] != 4
            or row["mode"] != payload.MODE
        ):
            raise CollectionError("Unexpected storage schema")
        if any(row[key] is not False for key in payload.FLAGS):
            raise CollectionError("Storage metadata cannot grant authority")
        observed_time(row["observed_utc"])
        owner = mapping(row["identity"], {"hostname", "uid", "principal"})
        if (
            not text(owner["hostname"], 255)
            or type(owner["uid"]) is not int
            or owner["uid"] != payload.UID
            or owner["principal"] != "fbrunner3"
        ):
            raise CollectionError("Unexpected storage principal")
        limits = mapping(row["limits"], set(payload.LIMITS))
        if limits != payload.LIMITS or any(type(v) is not int for v in limits.values()):
            raise CollectionError("Storage bounds changed")
        root = storage(row["storage"])
        home(row["home"])
        quota(row["native_quota"], root)
        jobs(row["own_jobs"])
    except CollectionError:
        raise
    except (TypeError, KeyError, AttributeError, ValueError, OverflowError):
        raise CollectionError("Malformed storage observation") from None
