"""Strict offline home-assessment validation; observations confer no authority."""

from __future__ import annotations

import hashlib
import re
import stat
from pathlib import PurePosixPath
from typing import Any

from scripts.slurm import pace_followup as followup
from scripts.slurm import pace_home as payload
from scripts.slurm import pace_storage as base
from scripts.slurm import pace_storage_validation as storage

CollectionError = storage.CollectionError


def digest(value: Any) -> None:
    if type(value) is not str or re.fullmatch(r"[a-f0-9]{64}", value) is None:
        raise CollectionError("Invalid home observation digest")


def failure(value: Any, stages: set[str]) -> None:
    row = storage.mapping(value, {"stage", "errno"})
    if (
        type(row["stage"]) is not str
        or row["stage"] not in stages
        or (row["errno"] is not None and not storage.integer(row["errno"], 4096))
    ):
        raise CollectionError("Unexpected home failure metadata")


def descriptor(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    row = storage.mapping(value, {"text", "bytes", "sha256", "mount_id"})
    raw = storage.text(row["text"], payload.LIMITS["fdinfo_bytes"]).encode()
    if (
        not storage.integer(row["bytes"], payload.LIMITS["fdinfo_bytes"])
        or row["bytes"] != len(raw)
        or row["sha256"] != base.digest(raw)
        or row["mount_id"] != followup.mount_id(row["text"])
        or row["mount_id"] is None
    ):
        raise CollectionError("Descriptor provenance differs")
    return row


def mount(value: Any, parent: dict[str, int] | None) -> dict[str, Any] | None:
    if value is None:
        return None
    row = storage.mapping(
        value,
        {
            "status",
            "fdinfo_before",
            "fdinfo_after",
            "observed_bytes",
            "observed_lines",
            "observed_sha256",
            "selected_line",
            "record",
            "mount_options",
            "super_options",
            "failure",
        },
    )
    before, after = descriptor(row["fdinfo_before"]), descriptor(row["fdinfo_after"])
    if type(row["status"]) is not str or row["status"] not in {
        "ok",
        "error",
        "invalid",
        "output_limit",
        "race",
    }:
        raise CollectionError("Unexpected home mount status")
    if (
        not storage.integer(row["observed_bytes"], payload.LIMITS["mount_bytes"])
        or not storage.integer(row["observed_lines"], payload.LIMITS["mount_lines"])
        or bool(row["observed_bytes"]) != bool(row["observed_lines"])
    ):
        raise CollectionError("Mount provenance exceeds bounds")
    digest(row["observed_sha256"])
    if not row["observed_bytes"] and row["observed_sha256"] != base.digest(b""):
        raise CollectionError("Empty mount provenance differs")
    line = storage.text(row["selected_line"], payload.LIMITS["mount_line_bytes"])
    if row["status"] != "ok":
        if any(row[key] is not None for key in ("record", "mount_options", "super_options")) or line:
            raise CollectionError("Failed mount cannot have selected metadata")
        failure(row["failure"], {"fdinfo_before", "mountinfo", "fdinfo_after", "match_mount"})
        if row["status"] == "race" and (
            before is None or after is None or before["mount_id"] == after["mount_id"]
        ):
            raise CollectionError("Mount race lacks changed descriptor")
        return row
    if before is None or after is None or parent is None or row["failure"] is not None:
        raise CollectionError("Successful mount lacks provenance")
    record = storage.mapping(row["record"], set(followup.MOUNT_FIELDS))
    parsed = followup.mount_record(line)
    if parsed is None or record != parsed or any(type(v) is not str for v in record.values()):
        raise CollectionError("Selected mount differs from raw record")
    left, _, right = line.partition(" - ")
    if (
        before["mount_id"] != after["mount_id"]
        or before["mount_id"] != record["mount_id"]
        or record["major_minor"] != followup.linux_device(parent["device"])
        or row["mount_options"] != left.split()[5]
        or row["super_options"] != right.split()[2]
        or row["observed_bytes"] < len(line.encode())
        or row["observed_lines"] < 1
        or row["observed_lines"] == 1
        and (
            row["observed_bytes"] != len(line.encode())
            or row["observed_sha256"] != base.digest(line.encode())
        )
    ):
        raise CollectionError("Mount identity or scan provenance differs")
    return row


def tools(value: Any) -> str | None:
    if type(value) is not list or len(value) != len(payload.QUOTA_CANDIDATES):
        raise CollectionError("Unexpected home quota tool inventory")
    selected = None
    for item, expected in zip(value, payload.QUOTA_CANDIDATES, strict=True):
        row = storage.mapping(item, {"path", "resolved", "identity", "trusted"})
        if row["path"] != expected or type(row["trusted"]) is not bool:
            raise CollectionError("Unexpected home quota tool")
        info = storage.identity(row["identity"], optional=True)
        if row["resolved"] is not None:
            resolved = storage.text(row["resolved"])
            if (
                not PurePosixPath(resolved).is_absolute()
                or ".." in PurePosixPath(resolved).parts
                or info is None
            ):
                raise CollectionError("Invalid home quota executable path")
        elif info is not None:
            raise CollectionError("Quota identity lacks resolved path")
        if row["trusted"]:
            if (
                info is None
                or info["uid"] != 0
                or info["mode"] & 0o022
                or not stat.S_ISREG(info["mode"])
                or not info["mode"] & 0o111
            ):
                raise CollectionError("Invalid trusted home quota tool")
            if selected is None:
                selected = expected
    return selected


def quota(value: Any, observed: dict[str, Any]) -> dict[str, Any]:
    row = storage.mapping(
        value,
        {
            "tools_before",
            "tools_after",
            "selected",
            "tool_identity_stable",
            "filesystem",
            "version",
            "native_user",
            "units",
            "user_limits",
            "group_limits",
            "project_limits",
            "pool_limits",
            "all_applicable_limits_known",
            "stderr_capture",
            "network_behavior",
        },
    )
    selected = tools(row["tools_before"])
    tools(row["tools_after"])
    if (
        row["selected"] != selected
        or type(row["tool_identity_stable"]) is not bool
        or row["tool_identity_stable"] != (row["tools_before"] == row["tools_after"])
    ):
        raise CollectionError("Quota executable binding differs")
    point = payload.quota_mount(observed["mount_before"])
    # Opening or descriptor observation may fail before the quota stage.
    if row["filesystem"] is not None and row["filesystem"] != point:
        raise CollectionError("Quota filesystem differs from observed mount")
    if row["filesystem"] is None and point is not None and observed["status"] == "ok":
        raise CollectionError("Successful home observation omitted selected mount")
    for key in ("version", "native_user"):
        if type(row[key]) is not dict or type(row[key].get("status")) is not str:
            raise CollectionError("Invalid home command status")
    version = storage.command(
        row["version"],
        [selected, "--version"] if selected and point and row["filesystem"] else [],
        payload.LIMITS["version_seconds"],
    )
    argv = [selected, "-u", "-v", "-w", "-f", "--", point] if selected and point and row["filesystem"] else []
    native = storage.command(row["native_user"], argv, payload.LIMITS["native_quota_seconds"])
    if storage.observed_time(native["started_utc"]) < storage.observed_time(version["finished_utc"]):
        raise CollectionError("Home quota command order differs")
    if (
        any(
            row[key] != "unknown"
            for key in ("units", "user_limits", "group_limits", "project_limits", "pool_limits")
        )
        or row["all_applicable_limits_known"] is not False
    ):
        raise CollectionError("Raw home quota cannot establish applicable limits")
    if (
        row["stderr_capture"] != "discarded"
        or row["network_behavior"] != "native quota may issue read-only RPC"
    ):
        raise CollectionError("Unexpected quota transport interpretation")
    if observed["status"] == "ok" and not row["tool_identity_stable"]:
        raise CollectionError("Changed quota executable lacks race indication")
    if row["filesystem"] is not None and (
        storage.observed_time(native["started_utc"]) < storage.observed_time(observed["started_utc"])
        or storage.observed_time(native["finished_utc"]) > storage.observed_time(observed["finished_utc"])
    ):
        raise CollectionError("Home quota is outside held observation")
    return row


def home(value: Any) -> dict[str, Any]:
    row = storage.mapping(
        value,
        {
            "parent_path",
            "candidate_path",
            "status",
            "started_utc",
            "finished_utc",
            "failure",
            "parent_before",
            "parent_after",
            "parent_path_after",
            "parent_path_fdinfo_after",
            "candidate_path_after",
            "candidate_path_mount_after",
            "snapshot_atomic",
            "candidate_exists",
            "candidate_before",
            "candidate_after",
            "candidate_mount_before",
            "candidate_mount_after",
            "chain_unchanged",
            "statvfs",
            "mount_before",
            "mount_after",
        },
    )
    if (
        row["parent_path"] != str(payload.PARENT)
        or row["candidate_path"] != str(payload.CANDIDATE)
        or type(row["status"]) is not str
        or row["status"] not in {"unavailable", "ok", "race"}
    ):
        raise CollectionError("Unexpected home observation scope")
    if storage.observed_time(row["finished_utc"]) < storage.observed_time(row["started_utc"]):
        raise CollectionError("Home observation time is reversed")
    before = storage.identity(row["parent_before"], optional=True)
    after = storage.identity(row["parent_after"], optional=True)
    path_after = storage.identity(row["parent_path_after"], optional=True)
    path_fdinfo = descriptor(row["parent_path_fdinfo_after"])
    candidate_path_after = storage.identity(row["candidate_path_after"], optional=True)
    if row["snapshot_atomic"] is not False:
        raise CollectionError("Home observations are not an atomic snapshot")
    for item in (before, after, path_after):
        if item is not None and (item["uid"] != base.UID or not stat.S_ISDIR(item["mode"])):
            raise CollectionError("Unexpected home parent identity")
    candidate_before = storage.identity(row["candidate_before"], optional=True)
    candidate_after = storage.identity(row["candidate_after"], optional=True)
    if row["candidate_exists"] is not None and type(row["candidate_exists"]) is not bool:
        raise CollectionError("Invalid home candidate existence")
    if (candidate_before is not None) != (row["candidate_exists"] is True):
        raise CollectionError("Home candidate existence differs")
    for key in ("candidate_mount_before", "candidate_mount_after", "candidate_path_mount_after"):
        if row[key] is not None and (
            not storage.integer(row[key]) or row[key] == 0 or candidate_before is None
        ):
            raise CollectionError("Unexpected candidate mount identity")
    if row["chain_unchanged"] is not None and type(row["chain_unchanged"]) is not bool:
        raise CollectionError("Invalid home chain observation")
    if row["statvfs"] is not None:
        values = storage.mapping(
            row["statvfs"], {*payload.STATVFS_FIELDS, "available_bytes", "available_inodes"}
        )
        if any(type(values[k]) is not int for k in payload.STATVFS_FIELDS):
            raise CollectionError("Invalid raw filesystem counter")
        expected_inodes = (
            None
            if values["f_files"] in {0, -1, 2**64 - 1} or values["f_favail"] in {-1, 2**64 - 1}
            else values["f_favail"]
        )
        if any(
            not storage.integer(values[k])
            and not (k in {"f_files", "f_ffree", "f_favail"} and type(values[k]) is int and values[k] == -1)
            for k in payload.STATVFS_FIELDS
        ) or (
            values["available_bytes"] != values["f_bavail"] * values["f_frsize"]
            or values["available_inodes"] != expected_inodes
            or not storage.integer(values["available_bytes"], 2**128 - 1)
            or values["available_inodes"] is not None
            and not storage.integer(values["available_inodes"])
        ):
            raise CollectionError("Filesystem counters differ from raw units")
    mount_before, mount_after = mount(row["mount_before"], before), mount(row["mount_after"], after or before)
    if row["status"] == "ok":
        if (
            row["failure"] is not None
            or before is None
            or before != after
            or before != path_after
            or path_fdinfo is None
            or candidate_before != candidate_path_after
            or row["candidate_exists"] is None
            or candidate_before != candidate_after
            or row["chain_unchanged"] is not True
            or row["statvfs"] is None
            or mount_before is None
            or mount_after is None
            or mount_before["status"] != "ok"
            or mount_after["status"] != "ok"
            or mount_before["selected_line"] != mount_after["selected_line"]
            or path_fdinfo["mount_id"] != mount_before["record"]["mount_id"]
            or row["candidate_mount_before"] != row["candidate_mount_after"]
            or row["candidate_mount_before"] != row["candidate_path_mount_after"]
            or candidate_before is not None
            and row["candidate_mount_before"] is None
        ):
            raise CollectionError("Successful home observation lacks stable evidence")
    else:
        failure(
            row["failure"],
            {"open_parent", "candidate_before", "statvfs", "mount_before", "quota", "mount_after", "recheck"},
        )
    return row


def validate_metadata(data: Any) -> None:
    row = storage.mapping(
        data,
        {
            "schema_version",
            "mode",
            "observed_utc",
            "identity",
            "limits",
            "home",
            "quota",
            "access_acl",
            "default_acl",
            "permission_suitability",
            "allocation_charging",
            "installed_peak",
            "verified_user_headroom_bytes",
            "statvfs_is_user_quota",
            *payload.FLAGS,
        },
    )
    if type(row["schema_version"]) is not int or row["schema_version"] != 1 or row["mode"] != payload.MODE:
        raise CollectionError("Unexpected home schema")
    if any(row[key] is not False for key in (*payload.FLAGS, "statvfs_is_user_quota")):
        raise CollectionError("Home observations cannot grant authority")
    if (
        any(
            row[key] != "unknown"
            for key in (
                "access_acl",
                "default_acl",
                "permission_suitability",
                "allocation_charging",
                "installed_peak",
            )
        )
        or row["verified_user_headroom_bytes"] is not None
    ):
        raise CollectionError("Home suitability and capacity remain unknown")
    limits = storage.mapping(row["limits"], set(payload.LIMITS))
    if limits != payload.LIMITS or any(type(v) is not int for v in limits.values()):
        raise CollectionError("Home observation limits differ")
    principal = storage.mapping(row["identity"], {"hostname", "uid", "principal"})
    if (
        principal["principal"] != "fbrunner3"
        or type(principal["uid"]) is not int
        or principal["uid"] != base.UID
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}", storage.text(principal["hostname"], 253))
    ):
        raise CollectionError("Unexpected home principal")
    observed = home(row["home"])
    quota(row["quota"], observed)
    if storage.observed_time(row["observed_utc"]) < storage.observed_time(observed["finished_utc"]):
        raise CollectionError("Home report predates observations")


def validate_report(value: Any) -> None:
    """Bind evidence to the exact local reviewed helper and transport bytes."""
    import json
    from pathlib import Path

    from scripts.slurm import pace_preflight

    row = storage.mapping(
        value,
        {
            "owner",
            "purpose",
            "review_by",
            "retention",
            "payload_sha256",
            "transport_sha256",
            "metadata",
            "validator_sha256",
            "payload_components_sha256",
            "helper_sha256",
            "metadata_sha256",
        },
    )
    if (
        row["owner"] != "Florin lead / T030"
        or row["purpose"] != f"Read-only {payload.MODE} evidence; no provisioning"
        or row["review_by"] != "2026-11-19"
        or row["retention"]
        != "Integrate validated metadata and hashes in T030; remove this local report after exact-byte archival is verified"
    ):
        raise CollectionError("Unexpected home evidence purpose")
    validate_metadata(row["metadata"])
    source, components = pace_preflight.payload_source(payload.MODE)
    helpers = pace_preflight.helper_hashes(payload.MODE)
    if (
        row["payload_components_sha256"] != components
        or row["helper_sha256"] != helpers
        or row["payload_sha256"] != hashlib.sha256(source.encode()).hexdigest()
        or row["transport_sha256"] != helpers["pace_preflight.py"]
        or row["validator_sha256"] != hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        or row["metadata_sha256"]
        != hashlib.sha256(
            json.dumps(row["metadata"], sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    ):
        raise CollectionError("Home evidence or code binding differs")
