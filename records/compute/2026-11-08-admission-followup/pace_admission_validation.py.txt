"""Validate bounded v2 login observations without granting launch authority."""

from __future__ import annotations

import hashlib
import re
import stat
from datetime import datetime
from pathlib import Path
from typing import Any

from scripts.slurm import pace_admission as admission

QUOTA_SGR = re.compile(r"\x1b\[[0-9;]*m")
OBSERVATION_STATUSES = {"ok", "unavailable", "error", "output_limit", "invalid"}
COMMAND_STATUSES = OBSERVATION_STATUSES | {"nonzero", "timeout"}


class CollectionError(ValueError):
    """Fixed local diagnostics, never copied from external observations."""


def _mapping(value: Any, keys: set[str], message: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise CollectionError(message)
    return value


def _integer(value: Any) -> bool:
    return type(value) is int and value >= 0


def _text(value: Any, *, limit: int = 16_384, quota: bool = False) -> str:
    if type(value) is not str:
        raise CollectionError("Invalid admission text")
    try:
        size = len(value.encode("utf-8"))
    except UnicodeError:
        raise CollectionError("Invalid admission text") from None
    checked = QUOTA_SGR.sub("", value) if quota else value
    if size > limit or any(ord(c) < 32 and c not in "\n\r\t" or ord(c) == 127 for c in checked):
        raise CollectionError("Invalid admission text")
    return value


def _time(value: Any) -> datetime:
    text = _text(value, limit=80)
    try:
        observed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise CollectionError("Invalid admission observation time") from None
    if observed.tzinfo is None or observed.utcoffset() is None:
        raise CollectionError("Invalid admission observation time")
    return observed


def _digest(value: Any) -> None:
    if type(value) is not str or re.fullmatch(r"[a-f0-9]{64}", value) is None:
        raise CollectionError("Invalid admission observation digest")


def _observed(row: dict[str, Any]) -> None:
    if not _integer(row["observed_bytes"]) or row["observed_bytes"] > admission.INPUT_LIMIT:
        raise CollectionError("Admission observation exceeds input bound")
    _digest(row["observed_sha256"])
    if row["observed_bytes"] == 0 and row["observed_sha256"] != hashlib.sha256(b"").hexdigest():
        raise CollectionError("Empty admission observation digest differs")


def _stdout(row: dict[str, Any], *, quota: bool = False) -> str:
    output = _text(row["stdout"], limit=admission.OUTPUT_LIMIT, quota=quota)
    _digest(row["stdout_sha256"])
    if hashlib.sha256(output.encode("utf-8")).hexdigest() != row["stdout_sha256"]:
        raise CollectionError("Admission output digest differs")
    return output


def _path(row: Any, expected: Path) -> dict[str, Any]:
    if type(row) is not dict or row.get("path") != str(expected) or type(row.get("exists")) is not bool:
        raise CollectionError("Unexpected admission course path")
    if row["exists"]:
        _mapping(
            row,
            {"path", "exists", "symlink", "directory", "uid", "gid", "mode", "realpath"},
            "Invalid admission path metadata",
        )
        if (
            type(row["symlink"]) is not bool
            or type(row["directory"]) is not bool
            or not _integer(row["uid"])
            or not _integer(row["gid"])
            or type(row["mode"]) is not str
            or re.fullmatch(r"0o[0-7]{1,4}", row["mode"]) is None
        ):
            raise CollectionError("Invalid admission path metadata")
        _text(row["realpath"])
    elif set(row) not in ({"path", "exists"}, {"path", "exists", "error"}):
        raise CollectionError("Invalid admission path metadata")
    elif "error" in row and (
        type(row["error"]) is not str or re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", row["error"]) is None
    ):
        raise CollectionError("Invalid admission path diagnostic")
    return row


def _course(value: Any, uid: int) -> None:
    course = _mapping(
        value,
        {"components", "fresh_root_candidate", "existing_root_refused"},
        "Unexpected admission course metadata",
    )
    paths = list(reversed((admission.COURSE, *admission.COURSE.parents)))
    components = course["components"]
    if type(components) is not list or len(components) != len(paths):
        raise CollectionError("Unexpected admission course components")
    rows = [_path(row, path) for row, path in zip(components, paths, strict=True)]
    parent, root = rows[-2:]
    safe = all(row["exists"] and not row.get("symlink") and row.get("directory") for row in rows[:-1])
    safe = safe and parent.get("directory") is True and parent.get("uid") == uid
    safe = safe and not root["exists"] and "error" not in root
    if course["fresh_root_candidate"] is not safe or course["existing_root_refused"] is not root["exists"]:
        raise CollectionError("Admission course flags differ from observations")


def _commands(value: Any) -> dict[str, Any]:
    commands = _mapping(value, set(admission.COMMANDS), "Unexpected admission command set")
    for name, argv in admission.COMMANDS.items():
        row = _mapping(
            commands[name],
            {
                "argv",
                "started_utc",
                "finished_utc",
                "status",
                "exit",
                "stdout",
                "stdout_sha256",
                "observed_bytes",
                "observed_sha256",
                "projection",
                "fields",
            },
            "Unexpected admission command fields",
        )
        if row["argv"] != argv or type(row["argv"]) is not list:
            raise CollectionError("Unexpected admission command arguments")
        if _time(row["finished_utc"]) < _time(row["started_utc"]):
            raise CollectionError("Admission command times are reversed")
        status = row["status"]
        if type(status) is not str or status not in COMMAND_STATUSES:
            raise CollectionError("Unexpected admission command status")
        code = row["exit"]
        if code is not None and type(code) is not int:
            raise CollectionError("Invalid admission command exit")
        if status == "ok" and code != 0 or status == "nonzero" and (code is None or code == 0):
            raise CollectionError("Admission command status differs from exit")
        if row["projection"] != admission.PROJECTIONS[name]:
            raise CollectionError("Unexpected admission command projection")
        _observed(row)
        output = _stdout(row, quota=name == "quota")
        if row["projection"] == "complete-stdout":
            size = len(output.encode("utf-8"))
            if not size <= row["observed_bytes"] <= admission.OUTPUT_LIMIT:
                raise CollectionError("Complete stdout byte count differs")
            # Failed commands may retain only completed lines from a longer
            # observed prefix. EOF-complete output must match that prefix fully.
            if status in {"ok", "nonzero"} and row["observed_bytes"] != size:
                raise CollectionError("Complete stdout byte count differs")
            if row["observed_bytes"] == size and row["observed_sha256"] != row["stdout_sha256"]:
                raise CollectionError("Complete stdout observation digest differs")
        if type(row["fields"]) is not dict:
            raise CollectionError("Invalid admission parsed fields")
        try:
            fields = admission.parse_fields(name, output, status)
            projected = admission.project_output(name, output)
        except (TypeError, ValueError, KeyError, AttributeError):
            raise CollectionError("Invalid admission parsed fields") from None
        if row["fields"] != fields or projected != output:
            raise CollectionError("Admission output or parsed fields differ")
    return commands


def _filesystem(value: Any) -> None:
    fs = _mapping(
        value,
        {"path", "status", "observed_utc", "st_dev", "statvfs", "mountinfo"},
        "Unexpected admission filesystem fields",
    )
    _time(fs["observed_utc"])
    if (
        fs["path"] != str(admission.PARENT)
        or type(fs["status"]) is not str
        or fs["status"] not in OBSERVATION_STATUSES
    ):
        raise CollectionError("Unexpected admission filesystem observation")
    if fs["st_dev"] is not None and not _integer(fs["st_dev"]):
        raise CollectionError("Invalid admission filesystem device")
    if fs["statvfs"] is not None:
        raw = _mapping(fs["statvfs"], set(admission.STATVFS_FIELDS), "Unexpected admission statvfs fields")
        if not all(_integer(value) for value in raw.values()):
            raise CollectionError("Invalid admission statvfs value")
    if fs["status"] == "ok" and (fs["st_dev"] is None or fs["statvfs"] is None):
        raise CollectionError("Successful admission filesystem observation is incomplete")
    mount = _mapping(
        fs["mountinfo"],
        {"status", "observed_bytes", "observed_sha256", "selected_line", "mount"},
        "Unexpected admission mount observation",
    )
    if type(mount["status"]) is not str or mount["status"] not in OBSERVATION_STATUSES:
        raise CollectionError("Unexpected admission mount status")
    _observed(mount)
    selected = _text(mount["selected_line"], limit=admission.INPUT_LIMIT)
    if selected and (selected.count("\n") != 1 or not selected.endswith("\n") or "\r" in selected):
        raise CollectionError("Invalid admission selected mount line")
    if mount["mount"] is not None:
        fields = _mapping(mount["mount"], set(admission.MOUNT_FIELDS), "Unexpected admission mount fields")
        for text in fields.values():
            _text(text)
        if re.fullmatch(r"[0-9]+", fields["mount_id"]) is None:
            raise CollectionError("Invalid admission mount identity")
    if mount["status"] == "ok":
        try:
            parsed = admission.parse_mountinfo(selected, admission.PARENT)
        except (TypeError, ValueError, KeyError, AttributeError):
            raise CollectionError("Invalid admission mount observation") from None
        if parsed is None or parsed != mount["mount"]:
            raise CollectionError("Admission mount fields differ from selected line")
    elif mount["mount"] is not None or selected:
        raise CollectionError("Failed admission mount observation contains parsed data")


def _cgroup(value: Any, commands: dict[str, Any]) -> None:
    row = _mapping(
        value,
        {
            "path",
            "observed_utc",
            "status",
            "stdout",
            "stdout_sha256",
            "observed_bytes",
            "observed_sha256",
            "fields",
            "identity",
        },
        "Unexpected admission cgroup observation",
    )
    _time(row["observed_utc"])
    status = row["status"]
    if type(status) is not str or status not in OBSERVATION_STATUSES:
        raise CollectionError("Unexpected admission cgroup status")
    slurm_conf = commands["config"]["fields"].get("SLURM_CONF")
    expected = None
    if type(slurm_conf) is str:
        source = Path(slurm_conf)
        if (
            source.is_absolute()
            and str(source) == slurm_conf
            and ".." not in source.parts
            and source.name == "slurm.conf"
        ):
            expected = str(source.with_name("cgroup.conf"))
    if row["path"] != expected or (status == "ok" and expected is None):
        raise CollectionError("Admission cgroup path is not derived from Slurm config")
    _observed(row)
    output = _stdout(row)
    if type(row["fields"]) is not dict:
        raise CollectionError("Invalid admission cgroup fields")
    try:
        fields = admission.parse_settings(output, admission.CGROUP_FIELDS, status)
        projected = admission.project_settings(output, admission.CGROUP_FIELDS)
    except (TypeError, ValueError, KeyError, AttributeError):
        raise CollectionError("Invalid admission cgroup fields") from None
    if row["fields"] != fields or projected != output:
        raise CollectionError("Admission cgroup output or parsed fields differ")
    identity = row["identity"]
    if identity is not None:
        _mapping(
            identity,
            {"uid", "gid", "mode", "device", "inode", "size"},
            "Invalid admission cgroup file identity",
        )
        if not all(_integer(value) for value in identity.values()):
            raise CollectionError("Invalid admission cgroup file identity")
    if status == "ok" and (
        identity is None
        or identity["uid"] != 0
        or not stat.S_ISREG(identity["mode"])
        or identity["mode"] & 0o022
        or identity["size"] > admission.INPUT_LIMIT
        or row["observed_bytes"] != identity["size"]
    ):
        raise CollectionError("Successful admission cgroup observation lacks a trusted file identity")


def validate_metadata(data: Any) -> None:
    """Check a retained observation's shape, bindings and bounds, never its authority."""
    row = _mapping(
        data,
        {
            "schema_version",
            "mode",
            "observed_utc",
            "identity",
            "course_root",
            "filesystem",
            "commands",
            "cgroup_config",
            "launch_authorized",
            "provisioning_authorized",
            "runtime_verified",
            "allocation_bound_verified",
            "containment_verified",
        },
        "Unexpected admission schema",
    )
    if (
        type(row["schema_version"]) is not int
        or row["schema_version"] != 2
        or row["mode"] != "read-only-admission"
    ):
        raise CollectionError("Unexpected admission schema")
    if any(
        row[key] is not False
        for key in (
            "launch_authorized",
            "provisioning_authorized",
            "runtime_verified",
            "allocation_bound_verified",
            "containment_verified",
        )
    ):
        raise CollectionError("Admission observations cannot grant execution or verification")
    _time(row["observed_utc"])
    identity = _mapping(row["identity"], {"hostname", "uid", "principal"}, "Unexpected admission identity")
    if (
        not _text(identity["hostname"], limit=255)
        or not _integer(identity["uid"])
        or identity["uid"] != admission.EXPECTED_UID
        or identity["principal"] != "fbrunner3"
    ):
        raise CollectionError("Unexpected admission identity")
    _course(row["course_root"], identity["uid"])
    commands = _commands(row["commands"])
    _filesystem(row["filesystem"])
    _cgroup(row["cgroup_config"], commands)
