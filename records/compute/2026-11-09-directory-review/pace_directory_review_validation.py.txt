"""Strict offline validation of the four-root v5 metadata review."""

from __future__ import annotations

from typing import Any

from scripts.slurm import pace_directory_review as payload
from scripts.slurm import pace_storage as base
from scripts.slurm import pace_storage_validation as storage

CollectionError = storage.CollectionError


def types(value: Any, entries: int) -> dict[str, int]:
    row = storage.mapping(value, set(payload.TYPES))
    if any(not storage.integer(count, payload.LIMITS["entries_total"] + 1) for count in row.values()):
        raise CollectionError("Invalid directory type count")
    if sum(row.values()) != entries:
        raise CollectionError("Directory type counts differ from observations")
    return row


def files(value: Any, maximum: int, root: dict[str, Any]) -> list[dict[str, Any]]:
    if type(value) is not list or len(value) > maximum or len(value) > root["types"]["regular"]:
        raise CollectionError("Directory filename selection exceeds bound")
    groups = {group["name"]: group for group in root["groups"]}
    rows = []
    for item in value:
        row = storage.mapping(item, {"path", "type", "logical_bytes", "allocated_bytes"})
        path = storage.text(row["path"], payload.LIMITS["path_bytes"])
        if (
            not payload.relative_path(path)
            or len(path.split("/")) > payload.LIMITS["depth"]
            or row["type"] != "regular"
            or not storage.integer(row["logical_bytes"])
            or not storage.integer(row["allocated_bytes"])
            or row["allocated_bytes"] % 512
        ):
            raise CollectionError("Invalid regular-file metadata selection")
        group = groups.get(path.split("/", 1)[0])
        if group is None and not root["groups_omitted"]:
            raise CollectionError("Filename selection lacks an observed group")
        if group is not None and (
            not group["types"]["regular"]
            or payload.kind(group["identity"]) != ("directory" if "/" in path else "regular")
        ):
            raise CollectionError("Filename selection differs from its observed group")
        rows.append(row)
    if len({row["path"] for row in rows}) != len(rows):
        raise CollectionError("Duplicate selected filename")
    return rows


def directory(value: Any, expected_root: str) -> dict[str, Any]:
    row = storage.mapping(
        value,
        {
            "root",
            "started_utc",
            "finished_utc",
            "status",
            "root_before",
            "root_after",
            *base.counter(),
            "types",
            "entries_considered",
            "groups",
            "groups_omitted",
            "largest_regular_files",
            "examples",
            "git_entry_type",
            "git_cleanliness",
            "verified_backup",
            "snapshot_atomic",
            "group_totals_additive",
        },
    )
    if row["root"] != expected_root or expected_root not in tuple(map(str, payload.ROOTS)):
        raise CollectionError("Unexpected directory review root")
    if row["git_cleanliness"] != "unknown" or row["verified_backup"] != "unknown":
        raise CollectionError("Directory metadata cannot prove cleanliness or backup")
    if not storage.integer(row["entries_considered"], payload.LIMITS["entries_total"]):
        raise CollectionError("Directory enumeration exceeds bound")
    if type(row["groups"]) is not list or len(row["groups"]) > payload.LIMITS["emitted_groups_per_root"]:
        raise CollectionError("Directory grouping exceeds bound")
    if (
        not storage.integer(
            row["groups_omitted"],
            max(0, payload.LIMITS["groups_per_root"] - payload.LIMITS["emitted_groups_per_root"]),
        )
        or row["groups_omitted"]
        and len(row["groups"]) != payload.LIMITS["emitted_groups_per_root"]
    ):
        raise CollectionError("Invalid omitted directory grouping count")
    if len(row["groups"]) + row["groups_omitted"] > payload.LIMITS["groups_per_root"]:
        raise CollectionError("Observed directory grouping exceeds its collection bound")

    # Reuse the reviewed root/identity/counter consistency checks on a new view.
    # The actual v5 root is checked above; no caller data is edited or traversed.
    legacy = {
        key: row[key]
        for key in (
            "started_utc",
            "finished_utc",
            "status",
            "root_before",
            "root_after",
            *base.counter(),
            "entries_considered",
            "snapshot_atomic",
            "group_totals_additive",
        )
    }
    legacy.update(root=str(base.ROOT), groups=[], tid_lab_groups=[], tid_lab_groups_omitted=0)
    for item in row["groups"]:
        group = storage.mapping(item, {"name", "identity", *base.counter(), "types"})
        legacy["groups"].append({key: val for key, val in group.items() if key != "types"})
    storage.storage(legacy)
    if row["groups"] != sorted(
        row["groups"], key=lambda group: (-group["observed_allocated_bytes"], group["name"])
    ):
        raise CollectionError("Directory groups are not ranked observations")
    types(row["types"], row["entries_seen"])
    if row["entries_seen"] and not row["types"]["directory"]:
        raise CollectionError("Directory root lacks an observed directory")
    for group in row["groups"]:
        counts = types(group["types"], group["entries_seen"])
        if any(counts[key] > row["types"][key] for key in payload.TYPES):
            raise CollectionError("Group type count exceeds root observations")
        if group["entries_seen"] and not counts[payload.kind(group["identity"])]:
            raise CollectionError("Group type differs from its identity")

    largest = files(row["largest_regular_files"], payload.LIMITS["largest_per_root"], row)
    if largest != sorted(
        largest, key=lambda item: (-item["allocated_bytes"], -item["logical_bytes"], item["path"])
    ):
        raise CollectionError("Largest observed files are not ranked")
    examples = storage.mapping(row["examples"], set(payload.CATEGORIES))
    selected = {item["path"]: item for item in largest}
    for label, items in examples.items():
        observed = files(items, payload.LIMITS["examples_per_category"], row)
        if observed != sorted(observed, key=lambda item: item["path"]):
            raise CollectionError("Representative filenames are not ordered")
        for item in observed:
            if payload.category(item["path"]) != label:
                raise CollectionError("Filename category differs from its hint")
            if item["path"] in selected and selected[item["path"]] != item:
                raise CollectionError("Repeated selected filename has inconsistent metadata")
            selected[item["path"]] = item

    git = row["git_entry_type"]
    if git not in {"unknown", "absent", *payload.TYPES}:
        raise CollectionError("Unexpected Git presence metadata")
    git_group = next((group for group in row["groups"] if group["name"] == ".git"), None)
    if git == "absent" and (row["status"] != "complete" or git_group is not None):
        raise CollectionError("Git absence lacks a complete root observation")
    if git in payload.TYPES and (not row["types"][git] or git_group is None and not row["groups_omitted"]):
        raise CollectionError("Git type lacks a matching observed entry")
    if (
        git in payload.TYPES
        and git_group is not None
        and (not git_group["entries_seen"] or git != payload.kind(git_group["identity"]))
    ):
        raise CollectionError("Git type differs from its observed group")
    if row["status"] == "unavailable" and (selected or git != "unknown" or row["groups_omitted"]):
        raise CollectionError("Unavailable directory has content metadata")
    return row


def path_field(value: Any) -> None:
    row = storage.mapping(value, {"path", "root", "classification"})
    if row["path"] is None:
        if row != {"path": None, "root": None, "classification": "unknown"}:
            raise CollectionError("Unknown job path has a claimed linkage")
        return
    path = storage.text(row["path"], payload.LIMITS["path_bytes"])
    if row != payload.selected_path(path) or row["classification"] == "unknown":
        raise CollectionError("Job path classification differs from the authorized roots")


def jobs(value: Any) -> None:
    row = storage.mapping(
        value, {"queue", "links", "scope_complete", "sole_consumers_verified", "path_basis"}
    )
    if (
        row["scope_complete"] is not False
        or row["sole_consumers_verified"] is not False
        or row["path_basis"] != "lexical_only_no_resolution"
    ):
        raise CollectionError("Current jobs cannot establish all consumers")
    storage.jobs(row["queue"])
    queued = row["queue"]["rows"]
    if type(row["links"]) is not list or len(row["links"]) != len(queued):
        raise CollectionError("Job links differ from the own-UID queue")
    count = 0
    queried = set()
    for item, job in zip(row["links"], queued, strict=True):
        link = storage.mapping(item, {"job_id", "status", "fields"})
        if link["job_id"] != job["job_id"]:
            raise CollectionError("Job linkage identity differs from the own-UID queue")
        queryable = (
            bool(payload.JOB_ID.fullmatch(job["job_id"]))
            and job["job_id"] not in queried
            and count < payload.LIMITS["job_queries"]
        )
        if queryable:
            count += 1
            queried.add(job["job_id"])
            if link["status"] not in {
                "unavailable",
                "ok",
                "nonzero",
                "timeout",
                "output_limit",
                "error",
                "invalid",
            }:
                raise CollectionError("Unexpected selected job command status")
        elif link["status"] != "unqueried":
            raise CollectionError("Job query exceeded the fixed ID or count boundary")
        if link["status"] == "ok":
            fields = storage.mapping(link["fields"], set(payload.FIELDS))
            for field in fields.values():
                path_field(field)
        elif link["fields"] is not None:
            raise CollectionError("Incomplete job query cannot establish path linkage")


def validate_metadata(value: Any) -> None:
    try:
        row = storage.mapping(
            value,
            {
                "schema_version",
                "mode",
                "observed_utc",
                "identity",
                "limits",
                "directories",
                "own_jobs",
                *base.FLAGS,
            },
        )
        if (
            type(row["schema_version"]) is not int
            or row["schema_version"] != 5
            or row["mode"] != payload.MODE
        ):
            raise CollectionError("Unexpected directory review schema")
        if any(row[key] is not False for key in base.FLAGS):
            raise CollectionError("Directory metadata cannot grant authority")
        storage.observed_time(row["observed_utc"])
        owner = storage.mapping(row["identity"], {"hostname", "uid", "principal"})
        if (
            not storage.text(owner["hostname"], 255)
            or type(owner["uid"]) is not int
            or owner["uid"] != base.UID
            or owner["principal"] != "fbrunner3"
        ):
            raise CollectionError("Unexpected directory review principal")
        limits = storage.mapping(row["limits"], set(payload.LIMITS))
        if limits != payload.LIMITS or any(type(value) is not int for value in limits.values()):
            raise CollectionError("Directory review bounds changed")
        roots = row["directories"]
        if type(roots) is not list or len(roots) != len(payload.ROOTS):
            raise CollectionError("Directory review must cover exactly four roots")
        for item, root in zip(roots, payload.ROOTS, strict=True):
            directory(item, str(root))
        if sum(item["entries_considered"] for item in roots) > payload.LIMITS["entries_total"]:
            raise CollectionError("Aggregate directory enumeration exceeds bound")
        jobs(row["own_jobs"])
    except CollectionError:
        raise
    except (TypeError, KeyError, AttributeError, ValueError, OverflowError):
        raise CollectionError("Malformed directory review observation") from None
