"""Strict local validation of private bounded recipe bytes; never execute their content."""

from __future__ import annotations

import base64
import binascii
import hashlib
import stat
from typing import Any

from scripts.slurm import pace_source_snapshot as payload
from scripts.slurm import pace_storage as base
from scripts.slurm import pace_storage_validation as storage

CollectionError = storage.CollectionError


def content(row: dict[str, Any]) -> bytes:
    encoded = row["content_base64"]
    if type(encoded) is not str or len(encoded) > 4 * ((payload.LIMITS["file_bytes"] + 2) // 3):
        raise CollectionError("Invalid source snapshot content size")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise CollectionError("Invalid source snapshot encoding") from None
    if (
        base64.b64encode(data).decode("ascii") != encoded
        or len(data) != row["bytes"]
        or hashlib.sha256(data).hexdigest() != row["sha256"]
    ):
        raise CollectionError("Source snapshot bytes differ from their receipt")
    return data


def validate_metadata(value: Any) -> None:
    data = storage.mapping(
        value,
        {
            "schema_version",
            "mode",
            "observed_utc",
            "uid",
            "limits",
            "directories",
            "snapshot_atomic",
            "recreation_verified",
            "cleanup_authorized",
            *base.FLAGS,
        },
    )
    if (
        type(data["schema_version"]) is not int
        or data["schema_version"] != 1
        or data["mode"] != payload.MODE
        or type(data["uid"]) is not int
        or data["uid"] != base.UID
    ):
        raise CollectionError("Unexpected source snapshot identity")
    storage.observed_time(data["observed_utc"])
    limits = storage.mapping(data["limits"], set(payload.LIMITS))
    if any(type(limits[k]) is not int or limits[k] != v for k, v in payload.LIMITS.items()):
        raise CollectionError("Source snapshot limits differ from reviewed scope")
    if any(
        data[k] is not False
        for k in ("snapshot_atomic", "recreation_verified", "cleanup_authorized", *base.FLAGS)
    ):
        raise CollectionError("Source snapshot cannot authorize cleanup or verify execution")
    roots = data["directories"]
    if type(roots) is not list or len(roots) != len(payload.ROOTS):
        raise CollectionError("Unexpected source snapshot roots")
    counts = {"source_files": 0, "trial_files": 0, "source_bytes": 0, "trial_bytes": 0, "entries": 0}
    for item, expected in zip(roots, payload.ROOTS, strict=True):
        root = storage.mapping(
            item, {"root", "status", "before", "after", "entries", "excluded_entries", "issues", "files"}
        )
        if root["root"] != str(expected):
            raise CollectionError("Unexpected source snapshot root")
        issues = storage.mapping(root["issues"], set(payload.ISSUES))
        if any(not storage.integer(n, payload.LIMITS["entries"] + 1) for n in issues.values()):
            raise CollectionError("Invalid source snapshot issue count")
        if not storage.integer(root["entries"], payload.LIMITS["entries"]) or not storage.integer(
            root["excluded_entries"], root["entries"]
        ):
            raise CollectionError("Invalid source snapshot entry count")
        counts["entries"] += root["entries"]
        before = storage.identity(root["before"], optional=True)
        after = storage.identity(root["after"], optional=True)
        if root["status"] not in {"unavailable", "partial", "complete"}:
            raise CollectionError("Invalid source snapshot root status")
        if root["status"] == "unavailable":
            if (
                before is not None
                or after is not None
                or root["files"]
                or root["entries"]
                or not any(issues.values())
            ):
                raise CollectionError("Unavailable source root contains observations")
        else:
            if (
                before is None
                or after is None
                or not stat.S_ISDIR(before["mode"])
                or before["uid"] != base.UID
                or before["mode"] & 0o022
            ):
                raise CollectionError("Invalid source snapshot root identity")
            if (
                (root["status"] == "partial") != bool(any(issues.values()))
                or before != after
                and not issues["race"]
            ):
                raise CollectionError("Source snapshot status differs from its observations")
        files = root["files"]
        if type(files) is not list or len(files) + root["excluded_entries"] > root["entries"]:
            raise CollectionError("Invalid source snapshot file count")
        seen = set()
        for value in files:
            row = storage.mapping(value, {"path", "kind", "identity", "bytes", "sha256", "content_base64"})
            path = storage.text(row["path"], payload.LIMITS["path_bytes"])
            if (
                path in seen
                or payload.category(expected.name, path) != row["kind"]
                or row["kind"] not in {"source", "trial"}
            ):
                raise CollectionError("Source snapshot file is outside reviewed scope")
            seen.add(path)
            info = storage.identity(row["identity"])
            assert info is not None
            if (
                before is None
                or not stat.S_ISREG(info["mode"])
                or info["uid"] != base.UID
                or info["mode"] & 0o022
                or info["nlink"] != 1
                or info["device"] != before["device"]
            ):
                raise CollectionError("Invalid source snapshot file identity")
            if (
                not storage.integer(row["bytes"], payload.LIMITS["file_bytes"])
                or row["bytes"] != info["size"]
            ):
                raise CollectionError("Invalid source snapshot byte count")
            content(row)
            counts[row["kind"] + "_files"] += 1
            counts[row["kind"] + "_bytes"] += row["bytes"]
        if [r["path"] for r in files] != sorted(seen):
            raise CollectionError("Source snapshot files are not ordered")
    if any(n > payload.LIMITS[k] for k, n in counts.items()):
        raise CollectionError("Source snapshot exceeds aggregate limits")
