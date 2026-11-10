"""Strict validation of targeted follow-up observations; no authority inference."""

from __future__ import annotations

import hashlib
import re
import stat
from datetime import datetime
from pathlib import Path
from typing import Any

from scripts.slurm import pace_followup as payload


class CollectionError(ValueError):
    """A fixed local diagnostic, never external exception text."""


def mapping(value: Any, keys: set[str]) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise CollectionError("Unexpected follow-up fields")
    return value


def integer(value: Any, maximum: int = 2**64 - 1) -> bool:
    return type(value) is int and 0 <= value <= maximum


def text(value: Any, limit: int = payload.OUTPUT_LIMIT, *, quota: bool = False) -> str:
    if type(value) is not str:
        raise CollectionError("Invalid follow-up text")
    try:
        size = len(value.encode())
    except UnicodeError:
        raise CollectionError("Invalid follow-up text") from None
    checked = re.sub(r"\x1b\[[0-9;]*m", "", value) if quota else value
    if size > limit or any(ord(char) < 32 and char not in "\n\r\t" or ord(char) == 127 for char in checked):
        raise CollectionError("Invalid follow-up text")
    return value


def observed_time(value: Any) -> datetime:
    try:
        result = datetime.fromisoformat(text(value, 80).replace("Z", "+00:00"))
    except ValueError:
        raise CollectionError("Invalid follow-up timestamp") from None
    if result.tzinfo is None:
        raise CollectionError("Missing follow-up timezone")
    return result


def identity(value: Any) -> dict[str, int]:
    row = mapping(value, set(payload.IDENTITY_FIELDS))
    if not all(integer(item) for item in row.values()):
        raise CollectionError("Invalid follow-up file identity")
    return row


def digest(value: Any) -> None:
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise CollectionError("Invalid follow-up digest")


def output(row: dict[str, Any], maximum: int, *, quota: bool = False) -> str:
    content = text(row["stdout"], quota=quota)
    if not integer(row["observed_bytes"], maximum):
        raise CollectionError("Follow-up input exceeds bound")
    digest(row["observed_sha256"])
    if row["stdout_sha256"] != hashlib.sha256(content.encode()).hexdigest():
        raise CollectionError("Follow-up output digest differs")
    if row["observed_bytes"] < len(content.encode()):
        raise CollectionError("Follow-up observed prefix is shorter than output")
    if row["observed_bytes"] == 0 and row["observed_sha256"] != payload.digest(b""):
        raise CollectionError("Empty follow-up prefix digest differs")
    return content


def diagnostic(row: dict[str, Any], stages: set[str]) -> None:
    item = row["failure"]
    if row["status"] == "ok":
        if item is not None:
            raise CollectionError("Successful follow-up has a failure diagnostic")
        return
    item = mapping(item, {"stage", "component", "errno", "metadata"})
    if item["stage"] not in stages or not text(item["component"], 4096).startswith("/"):
        raise CollectionError("Invalid follow-up failure location")
    if item["errno"] is not None and (not integer(item["errno"], 4095) or item["errno"] == 0):
        raise CollectionError("Invalid follow-up errno")
    if item["metadata"] is not None:
        identity(item["metadata"])


def validate_quota(value: Any) -> None:
    row = mapping(
        value,
        {
            "argv",
            "timeout_seconds",
            "started_utc",
            "finished_utc",
            "status",
            "exit",
            "stdout",
            "stdout_sha256",
            "observed_bytes",
            "observed_sha256",
        },
    )
    if (
        row["argv"] != payload.QUOTA
        or type(row["timeout_seconds"]) is not int
        or row["timeout_seconds"] != 45
    ):
        raise CollectionError("Unexpected follow-up quota command")
    if observed_time(row["finished_utc"]) < observed_time(row["started_utc"]):
        raise CollectionError("Follow-up quota time is reversed")
    status, code = row["status"], row["exit"]
    if type(status) is not str or status not in {
        "ok",
        "nonzero",
        "timeout",
        "output_limit",
        "invalid",
        "error",
        "unavailable",
    }:
        raise CollectionError("Invalid follow-up quota status")
    if code is not None and type(code) is not int:
        raise CollectionError("Invalid follow-up quota exit")
    if status == "ok" and code != 0 or status == "nonzero" and code in (None, 0):
        raise CollectionError("Follow-up quota status differs from exit")
    content = output(row, payload.OUTPUT_LIMIT, quota=True)
    if (
        status == "unavailable"
        and (code is not None or row["observed_bytes"] != 0)
        or status == "output_limit"
        and row["observed_bytes"] != payload.OUTPUT_LIMIT
        or status == "invalid"
        and content
    ):
        raise CollectionError("Impossible follow-up quota observation")
    if status != "invalid" and (
        row["observed_bytes"] != len(content.encode()) or row["observed_sha256"] != row["stdout_sha256"]
    ):
        raise CollectionError("Follow-up quota count or digest differs")


def validate_mount(value: Any) -> None:
    row = mapping(
        value,
        {
            "path",
            "observed_utc",
            "status",
            "identity_before",
            "identity_after",
            "fdinfo",
            "mount_id",
            "observed_bytes",
            "observed_lines",
            "observed_sha256",
            "selected_line",
            "mount",
            "failure",
        },
    )
    observed_time(row["observed_utc"])
    if row["path"] != str(payload.PARENT) or row["status"] not in {"ok", "error", "invalid", "output_limit"}:
        raise CollectionError("Unexpected follow-up mount target or status")
    if not integer(row["observed_bytes"], payload.MOUNT_LIMIT) or not integer(
        row["observed_lines"], payload.MOUNT_LINES
    ):
        raise CollectionError("Follow-up mount stream exceeds bound")
    digest(row["observed_sha256"])
    if row["observed_bytes"] == 0 and (
        row["observed_lines"] != 0 or row["observed_sha256"] != payload.digest(b"")
    ):
        raise CollectionError("Empty follow-up mount prefix differs")
    info = text(row["fdinfo"], 4096)
    selected = text(row["selected_line"], payload.LINE_LIMIT)
    for key in ("identity_before", "identity_after"):
        if row[key] is not None:
            identity(row[key])
    if row["status"] == "ok":
        before = identity(row["identity_before"])
        parsed = payload.mount_record(selected)
        if (
            before != row["identity_after"]
            or before["uid"] != payload.EXPECTED_UID
            or not stat.S_ISDIR(before["mode"])
            or stat.S_IMODE(before["mode"]) != 0o700
            or parsed is None
            or parsed != row["mount"]
            or row["mount_id"] != payload.mount_id(info)
            or parsed["mount_id"] != row["mount_id"]
            or parsed["major_minor"] != payload.linux_device(before["device"])
            or row["observed_bytes"] < len(selected.encode())
            or row["observed_lines"] < 1
        ):
            raise CollectionError("Follow-up mount identity differs")
    elif selected or row["mount"] is not None:
        raise CollectionError("Failed follow-up mount contains a selected mount")
    diagnostic(row, {"open_parent", "read_fdinfo", "read_mountinfo", "match_mount"})


def validate_cgroup(value: Any) -> None:
    row = mapping(
        value,
        {
            "path",
            "basis",
            "observed_utc",
            "status",
            "components",
            "resolved_path",
            "failure",
            "stdout",
            "stdout_sha256",
            "observed_bytes",
            "observed_sha256",
            "fields",
        },
    )
    observed_time(row["observed_utc"])
    if (
        row["path"] != str(payload.CGROUP)
        or row["basis"] != payload.BASIS
        or row["status"] not in {"ok", "error", "invalid", "output_limit"}
    ):
        raise CollectionError("Unexpected follow-up cgroup target or basis")
    content = output(row, payload.FILE_LIMIT)
    if payload.projected_settings(content) != content or row["fields"] != payload.parsed_settings(
        content, row["status"]
    ):
        raise CollectionError("Follow-up cgroup projection differs")
    components = row["components"]
    if type(components) is not list or len(components) > payload.COMPONENT_LIMIT:
        raise CollectionError("Follow-up component count exceeds bound")
    pending, resolved = list(payload.CGROUP.parts[1:]), Path("/")
    links: set[tuple[int, int]] = set()
    final = None
    for item in components:
        item = mapping(item, {"path", "before", "after", "link_target"})
        text(item["path"], 4096)
        before = identity(item["before"])
        if item["after"] is not None:
            identity(item["after"])
        if item["link_target"] is not None:
            text(item["link_target"], 1024)
        if row["status"] != "ok":
            continue
        if (
            not pending
            or item["path"] != str(resolved / pending.pop(0))
            or before != item["after"]
            or before["uid"] != 0
        ):
            raise CollectionError("Follow-up configured chain differs")
        if stat.S_ISLNK(before["mode"]):
            if type(item["link_target"]) is not str:
                raise CollectionError("Follow-up link target is absent")
            marker = (before["device"], before["inode"])
            if marker in links or len(links) >= payload.LINK_LIMIT:
                raise CollectionError("Follow-up link chain is cyclic or excessive")
            links.add(marker)
            destination = payload.link_destination(resolved, item["link_target"])
            pending, resolved = list(destination.parts[1:]) + pending, Path("/")
        else:
            if (
                item["link_target"] is not None
                or before["mode"] & 0o022
                or (pending and not stat.S_ISDIR(before["mode"]))
            ):
                raise CollectionError("Follow-up component is not trusted")
            resolved = Path(item["path"])
            if not pending:
                final = before
    if row["status"] == "ok":
        if (
            pending
            or final is None
            or not stat.S_ISREG(final["mode"])
            or row["resolved_path"] != str(resolved)
            or row["observed_bytes"] != final["size"]
        ):
            raise CollectionError("Follow-up final file is not bound")
    elif row["resolved_path"] is not None or content:
        raise CollectionError("Failed follow-up cgroup read contains successful output")
    diagnostic(
        row,
        {
            "open_root",
            "lstat_component",
            "trust_component",
            "readlink_component",
            "open_directory",
            "open_file",
            "read_file",
            "verify_components",
        },
    )


def validate_metadata(value: Any) -> None:
    try:
        row = mapping(
            value,
            {
                "schema_version",
                "mode",
                "observed_utc",
                "identity",
                "quota",
                "parent_mount",
                "cgroup_config",
                *payload.FLAGS,
            },
        )
        if (
            type(row["schema_version"]) is not int
            or row["schema_version"] != 3
            or row["mode"] != payload.MODE
        ):
            raise CollectionError("Unexpected follow-up schema")
        if any(row[key] is not False for key in payload.FLAGS):
            raise CollectionError("Follow-up cannot grant authorization or verification")
        observed_time(row["observed_utc"])
        owner = mapping(row["identity"], {"hostname", "uid", "principal"})
        if (
            not text(owner["hostname"], 255)
            or type(owner["uid"]) is not int
            or owner["uid"] != payload.EXPECTED_UID
            or owner["principal"] != "fbrunner3"
        ):
            raise CollectionError("Unexpected follow-up identity")
        validate_quota(row["quota"])
        validate_mount(row["parent_mount"])
        validate_cgroup(row["cgroup_config"])
    except CollectionError:
        raise
    except (TypeError, KeyError, AttributeError, ValueError):
        raise CollectionError("Malformed follow-up observation") from None
