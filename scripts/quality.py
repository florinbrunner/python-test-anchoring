"""Run pinned tools on tracked and non-ignored new files, locally and in CI."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.repository_policy import ROOT

# Official release independently downloaded and verified during PR #65 review.
MBPP_ASSET_URL = "https://github.com/evalplus/mbppplus_release/releases/download/v0.2.0/MbppPlus.jsonl.gz"
MBPP_ASSET_VERSION = "v0.2.0 at commit 64fc4195b858a17cdfdb3324f0baf37939144e14"
MBPP_ASSET_SHA256 = (
    "af43697e8791c4c149bdfd6b489d8b5412507551ac20e28a439f650b8225db63"  # pragma: allowlist secret
)
MBPP226_SOURCE = "records/curation/development-v1/candidates/mbpp-226-upstream.json"
# PR #98: every field independently matched the checksum-verified official v0.2.0 asset.
# Identity is SHA256 of sorted compact JSON plus a newline, not a submitted manifest.
MBPP226_IDENTITY = "sha256:ead61931e7e0cec18e52184277b794d6d2465cb3267ade4fa9c396d8ffb8eecd"
HISTORICAL_SANDBOX_SOURCES = "records/curation/validation-mbpp4/supplement-01/historical-sources.json"
HISTORICAL_SANDBOX_IDENTITY = "sha256:0f18e831e96c3d00dd31a028a2153beff1ba7b2a463185bca421804613695459"
ADMISSION_ARCHIVE = "records/compute/2026-11-08-admission-report"
# Exact owner report and reviewed source revision independently verified for T030.
ADMISSION_REPORT_IDENTITY = "sha256:7d155785228a1846964a908939a7042f76d96e5241acedcaf96c6750892491e7"
ADMISSION_HELPER_COMMIT = "9cfd760670355db8d37bb7ebed934f023a8b1101"  # pragma: allowlist secret
FOLLOWUP_ARCHIVE = "records/compute/2026-11-08-admission-followup"
# Exact owner report, helper revision and corroborating transcript verified for T030.
FOLLOWUP_REPORT_IDENTITY = "sha256:1d11f21137a86fb731a80bbcd963145918eafaa57723f780a26ef300817ded01"
FOLLOWUP_HELPER_COMMIT = "58c92e28dfd437e8bc6fb34e6dca802fb472bccd"  # pragma: allowlist secret
FOLLOWUP_TRANSCRIPT_IDENTITY = "sha256:3746b40af48c24437a17c9741d5548d36160d5f2c76b4bda1cba4e1be24df074"
STORAGE_ARCHIVE = "records/compute/2026-11-09-storage-inventory"
# Exact owner-run report and all nine reviewed source snapshots independently verified for T030.
STORAGE_REPORT_IDENTITY = "sha256:5cbb89b2dd421e2ad887338547ff615ba572c59b72004d59c219d8e27af60173"
STORAGE_HELPER_COMMIT = "672ed645fae57c6aaccbb40ad03208d8b07a6939"  # pragma: allowlist secret
DIRECTORY_ARCHIVE = "records/compute/2026-11-09-directory-review"
# Exact owner report and all eleven source snapshots independently verified for T030.
DIRECTORY_REPORT_IDENTITY = "sha256:7485c82265789ab444fcf667d7922b8b50bf7579a1d7ba36151adf7dda2c6a4b"
DIRECTORY_HELPER_COMMIT = "b52fee0efb352e326880e151626c7d63f0647d9b"  # pragma: allowlist secret


def historical_sandbox_digests(root: Path = ROOT) -> set[str]:
    """Recompute only independently verified historical source bytes, never manifest hashes."""
    path = root / HISTORICAL_SANDBOX_SOURCES
    # Small synthetic repositories in scanner tests need not contain this archive.
    if not path.exists():
        return set()
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("historical source archive must be an in-checkout regular file")
    with path.open("rb") as stream:
        raw = stream.read(100_001)
    if len(raw) > 100_000 or "sha256:" + hashlib.sha256(raw).hexdigest() != HISTORICAL_SANDBOX_IDENTITY:
        raise ValueError("historical source archive differs from independently verified bytes")
    sources = json.loads(raw)["sources"]
    expected = {
        "src/test_anchoring/execution/restricted_image.py",
        "src/test_anchoring/execution/restricted_report.py",
        "src/test_anchoring/execution/restricted_runtime.py",
    }
    if (
        type(sources) is not dict
        or set(sources) != expected
        or any(type(v) is not str for v in sources.values())
    ):
        raise ValueError("historical source archive schema differs")
    return {hashlib.sha256(source.encode()).hexdigest() for source in sources.values()}


def verified_dataset_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Recognize one verified public checksum at its exact provenance field and line."""
    if (
        name != "records/curation/mbpp-4-development.json"
        or entry["type"] != "Hex High Entropy String"
        or entry["hashed_secret"] != hashlib.sha1(MBPP_ASSET_SHA256.encode()).hexdigest()
    ):
        return False
    try:
        text = (root / name).read_text()
        provenance = json.loads(text)["evaluator"]["provenance"]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    if not isinstance(provenance, dict) or any(
        provenance.get(key) != value
        for key, value in {
            "source_url": MBPP_ASSET_URL,
            "version": MBPP_ASSET_VERSION,
            "asset_sha256": MBPP_ASSET_SHA256,
        }.items()
    ):
        return False
    lines = text.splitlines()
    line_number = entry["line_number"]
    # Ambiguous/repeated occurrences fail closed, including a second field on one line.
    return (
        text.count(MBPP_ASSET_SHA256) == 1
        and isinstance(line_number, int)
        and 1 <= line_number <= len(lines)
        and re.fullmatch(rf'\s*"asset_sha256"\s*:\s*"{MBPP_ASSET_SHA256}"\s*,?\s*', lines[line_number - 1])
        is not None
    )


def unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject duplicate keys instead of allowing a later value to hide an earlier field."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def verified_admission_archive_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Recognize only bound checksum fields in the exact retained admission archive.

    The raw report is independently pinned. Source snapshots and current derivation
    inputs are read only as bytes; neither helper code nor reported commands run.
    """
    if (
        name
        not in {
            f"{ADMISSION_ARCHIVE}/{leaf}" for leaf in ("report.json", "observation.json", "derivation.json")
        }
        or entry.get("type") != "Hex High Entropy String"
    ):
        return False

    def read(relative: str) -> bytes:
        path = root / relative
        if (
            any((root / part).is_symlink() for part in (Path(relative), *Path(relative).parents))
            or not path.is_file()
            or not path.resolve().is_relative_to(root.resolve())
        ):
            raise ValueError("Archive input is not an in-checkout regular file")
        with path.open("rb") as source:
            raw = source.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError("Archive input exceeds bound")
        return raw

    try:
        raw_report = read(f"{ADMISSION_ARCHIVE}/report.json")
        report_digest = hashlib.sha256(raw_report).hexdigest()
        if "sha256:" + report_digest != ADMISSION_REPORT_IDENTITY:
            return False
        report = json.loads(raw_report, object_pairs_hook=unique_json_object)
        snapshots = {
            "payload_sha256": "pace_admission.py",
            "validator_sha256": "pace_admission_validation.py",
            "transport_sha256": "pace_preflight.py",
        }
        snapshot_bytes = {key: read(f"{ADMISSION_ARCHIVE}/{leaf}.txt") for key, leaf in snapshots.items()}
        if any(hashlib.sha256(raw).hexdigest() != report[key] for key, raw in snapshot_bytes.items()):
            return False
        text = read(name).decode("utf-8")
        record = json.loads(text, object_pairs_hook=unique_json_object)
        canonical = json.dumps(record, indent=2, allow_nan=False)
        if text != canonical + "\n":
            return False
        bindings: list[tuple[tuple[str, ...], str]] = []

        def bind(path: tuple[str, ...], expected: str) -> None:
            node = record
            for part in path[:-1]:
                node = node[part]
            if (
                type(expected) is not str
                or re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", expected) is None
                or node[path[-1]] != expected
            ):
                raise ValueError("Archive digest field differs from bound bytes")
            bindings.append((path, expected))

        if name.endswith("/report.json"):
            for key in snapshots:
                bind((key,), report[key])
            for command in ("quota", "association", "qos", "partition", "config"):
                row = report["metadata"]["commands"][command]
                bind(
                    ("metadata", "commands", command, "stdout_sha256"),
                    hashlib.sha256(row["stdout"].encode()).hexdigest(),
                )
                bind(("metadata", "commands", command, "observed_sha256"), row["observed_sha256"])
            mount = report["metadata"]["filesystem"]["mountinfo"]
            bind(("metadata", "filesystem", "mountinfo", "observed_sha256"), mount["observed_sha256"])
            cgroup = report["metadata"]["cgroup_config"]
            bind(
                ("metadata", "cgroup_config", "stdout_sha256"),
                hashlib.sha256(cgroup["stdout"].encode()).hexdigest(),
            )
            bind(("metadata", "cgroup_config", "observed_sha256"), cgroup["observed_sha256"])
        elif name.endswith("/observation.json"):
            provenance = record["provenance"]
            if (
                provenance["report_file"] != "report.json"
                or provenance["report_bytes"] != len(raw_report)
                or set(provenance["helper_snapshots"]) != set(snapshots)
            ):
                return False
            bind(("provenance", "report_sha256"), report_digest)
            bind(("provenance", "helper_commit"), ADMISSION_HELPER_COMMIT)
            for key, leaf in snapshots.items():
                source = provenance["helper_snapshots"][key]
                if (
                    source["git_path"] != f"scripts/slurm/{leaf}"
                    or source["snapshot"] != leaf + ".txt"
                    or source["bytes"] != len(snapshot_bytes[key])
                ):
                    return False
                bind(("provenance", "helper_snapshots", key, "sha256"), report[key])
        else:
            if record["source"]["file"] != "report.json" or record["source"]["bytes"] != len(raw_report):
                return False
            bind(("source", "sha256"), report_digest)
            for key, source in (
                ("parser", "scripts/slurm/pace_admission.py"),
                ("validator", "scripts/slurm/pace_admission_validation.py"),
            ):
                if record[key]["path"] != source:
                    return False
                bind((key, "sha256"), hashlib.sha256(read(source)).hexdigest())
            for command in ("association", "qos"):
                output = report["metadata"]["commands"][command]["stdout"]
                bind(("commands", command, "stdout_sha256"), hashlib.sha256(output.encode()).hexdigest())
        values = [value for _, value in bindings]
        if any(text.count(value) != values.count(value) for value in set(values)):
            return False
        for path, _ in bindings:
            node = record
            for part in path[:-1]:
                node = node[part]
            node[path[-1]] = None
        marked = json.dumps(record, indent=2, allow_nan=False).splitlines()
        lines = canonical.splitlines()
        permitted = {
            i for i, (before, after) in enumerate(zip(lines, marked, strict=True), 1) if before != after
        }
        line_number = entry.get("line_number")
        if type(line_number) is not int or line_number not in permitted:
            return False
        field = json.loads("{" + lines[line_number - 1].strip().rstrip(",") + "}")
        value = next(iter(field.values()))
        return entry.get("hashed_secret") == hashlib.sha1(value.encode()).hexdigest()
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return False


def verified_followup_archive_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Bind only exact follow-up checksum fields, without executing archived helpers.

    Full mount/config stream hashes are producer observations pinned by the exact
    report; retained selected output cannot independently reproduce those streams.
    """
    if (
        name not in {f"{FOLLOWUP_ARCHIVE}/{leaf}" for leaf in ("report.json", "observation.json")}
        or entry.get("type") != "Hex High Entropy String"
    ):
        return False

    def read(leaf: str) -> bytes:
        relative = Path(FOLLOWUP_ARCHIVE) / leaf
        path = root / relative
        if (
            any((root / part).is_symlink() for part in (relative, *relative.parents))
            or not path.is_file()
            or not path.resolve().is_relative_to(root.resolve())
        ):
            raise ValueError("Follow-up input is not an in-checkout regular file")
        with path.open("rb") as source:
            raw = source.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError("Follow-up input exceeds bound")
        return raw

    try:
        raw_report = read("report.json")
        report_digest = hashlib.sha256(raw_report).hexdigest()
        if "sha256:" + report_digest != FOLLOWUP_REPORT_IDENTITY:
            return False
        report = json.loads(raw_report, object_pairs_hook=unique_json_object)
        helpers = {
            "__init__.py",
            "pace_metadata.py",
            "pace_admission.py",
            "pace_admission_validation.py",
            "pace_followup.py",
            "pace_followup_validation.py",
            "pace_preflight.py",
        }
        if set(report["helper_sha256"]) != helpers:
            return False
        snapshots = {leaf: read(leaf + ".txt") for leaf in helpers}
        digests = {leaf: hashlib.sha256(raw).hexdigest() for leaf, raw in snapshots.items()}
        if digests != report["helper_sha256"]:
            return False
        text = read(Path(name).name).decode("utf-8")
        record = json.loads(text, object_pairs_hook=unique_json_object)
        canonical = json.dumps(record, indent=2, allow_nan=False)
        if text != canonical + "\n":
            return False
        bindings: list[tuple[tuple[str, ...], str]] = []

        def bind(path: tuple[str, ...], expected: str) -> None:
            node = record
            for part in path[:-1]:
                node = node[part]
            digest = expected.removeprefix("sha256:")
            if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", digest) is None or node[path[-1]] != expected:
                raise ValueError("Follow-up checksum field differs from its bound bytes")
            bindings.append((path, digest))

        if name.endswith("/report.json"):
            for field, leaf in {
                "payload_sha256": "pace_followup.py",
                "validator_sha256": "pace_followup_validation.py",
                "transport_sha256": "pace_preflight.py",
            }.items():
                bind((field,), digests[leaf])
            for leaf, digest in digests.items():
                bind(("helper_sha256", leaf), digest)
            for section in ("quota", "cgroup_config"):
                row = report["metadata"][section]
                bind(
                    ("metadata", section, "stdout_sha256"), hashlib.sha256(row["stdout"].encode()).hexdigest()
                )
                bind(("metadata", section, "observed_sha256"), row["observed_sha256"])
            bind(
                ("metadata", "parent_mount", "observed_sha256"),
                report["metadata"]["parent_mount"]["observed_sha256"],
            )
            bind(("metadata", "cgroup_config", "basis"), ADMISSION_REPORT_IDENTITY)
        else:
            provenance = record["provenance"]
            if (
                provenance["report_file"] != "report.json"
                or type(provenance["report_bytes"]) is not int
                or provenance["report_bytes"] != len(raw_report)
                or type(provenance["terminal_transcript_bytes"]) is not int
                or provenance["terminal_transcript_bytes"] != 10828
                or set(provenance["helper_snapshots"]) != helpers
            ):
                return False
            bind(("provenance", "report_sha256"), report_digest)
            bind(("provenance", "helper_commit"), FOLLOWUP_HELPER_COMMIT)
            bind(
                ("provenance", "terminal_transcript_sha256"),
                FOLLOWUP_TRANSCRIPT_IDENTITY.removeprefix("sha256:"),
            )
            for leaf, raw in snapshots.items():
                source = provenance["helper_snapshots"][leaf]
                if (
                    source["git_path"] != f"scripts/slurm/{leaf}"
                    or source["snapshot"] != leaf + ".txt"
                    or type(source["bytes"]) is not int
                    or source["bytes"] != len(raw)
                ):
                    return False
                bind(("provenance", "helper_snapshots", leaf, "sha256"), digests[leaf])
        values = [digest for _, digest in bindings]
        if any(text.count(value) != values.count(value) for value in set(values)):
            return False
        for path, _ in bindings:
            node = record
            for part in path[:-1]:
                node = node[part]
            node[path[-1]] = None
        marked = json.dumps(record, indent=2, allow_nan=False).splitlines()
        lines = canonical.splitlines()
        permitted = {
            i for i, (before, after) in enumerate(zip(lines, marked, strict=True), 1) if before != after
        }
        line_number = entry.get("line_number")
        if type(line_number) is not int or line_number not in permitted:
            return False
        field = json.loads("{" + lines[line_number - 1].strip().rstrip(",") + "}")
        value = next(iter(field.values())).removeprefix("sha256:")
        return entry.get("hashed_secret") == hashlib.sha1(value.encode()).hexdigest()
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return False


def verified_storage_archive_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Bind exact storage report and helper hashes to their fields without executing code."""
    if (
        name not in {f"{STORAGE_ARCHIVE}/{leaf}" for leaf in ("report.json", "observation.json")}
        or entry.get("type") != "Hex High Entropy String"
    ):
        return False

    def read(leaf: str) -> bytes:
        relative = Path(STORAGE_ARCHIVE) / leaf
        path = root / relative
        if (
            any((root / part).is_symlink() for part in (relative, *relative.parents))
            or not path.is_file()
            or not path.resolve().is_relative_to(root.resolve())
        ):
            raise ValueError("Storage inventory input is not an in-checkout regular file")
        with path.open("rb") as source:
            raw = source.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError("Storage inventory input exceeds bound")
        return raw

    try:
        raw_report = read("report.json")
        report_digest = hashlib.sha256(raw_report).hexdigest()
        if "sha256:" + report_digest != STORAGE_REPORT_IDENTITY:
            return False
        report = json.loads(raw_report, object_pairs_hook=unique_json_object)
        helpers = {
            "__init__.py",
            "pace_metadata.py",
            "pace_admission.py",
            "pace_admission_validation.py",
            "pace_followup.py",
            "pace_followup_validation.py",
            "pace_preflight.py",
            "pace_storage.py",
            "pace_storage_validation.py",
        }
        if set(report["helper_sha256"]) != helpers:
            return False
        snapshots = {leaf: read(leaf + ".txt") for leaf in helpers}
        digests = {leaf: hashlib.sha256(raw).hexdigest() for leaf, raw in snapshots.items()}
        if digests != report["helper_sha256"]:
            return False
        text = read(Path(name).name).decode("utf-8")
        record = json.loads(text, object_pairs_hook=unique_json_object)
        canonical = json.dumps(record, indent=2, allow_nan=False)
        if text != canonical + "\n":
            return False
        bindings: list[tuple[tuple[str, ...], str]] = []

        def bind(path: tuple[str, ...], expected: str) -> None:
            node = record
            for part in path[:-1]:
                node = node[part]
            digest = expected.removeprefix("sha256:")
            if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", digest) is None or node[path[-1]] != expected:
                raise ValueError("Storage inventory checksum field differs from its bound bytes")
            bindings.append((path, digest))

        if name.endswith("/report.json"):
            for field, leaf in {
                "payload_sha256": "pace_storage.py",
                "validator_sha256": "pace_storage_validation.py",
                "transport_sha256": "pace_preflight.py",
            }.items():
                bind((field,), digests[leaf])
            for leaf, digest in digests.items():
                bind(("helper_sha256", leaf), digest)
            for command_path in (
                ("metadata", "native_quota", "version"),
                ("metadata", "native_quota", "user"),
                ("metadata", "native_quota", "root_group"),
                ("metadata", "own_jobs", "command"),
            ):
                row = report
                for part in command_path:
                    row = row[part]
                bind((*command_path, "stdout_sha256"), hashlib.sha256(row["stdout"].encode()).hexdigest())
        else:
            provenance = record["provenance"]
            if (
                provenance["report_file"] != "report.json"
                or type(provenance["report_bytes"]) is not int
                or provenance["report_bytes"] != len(raw_report)
                or set(provenance["helper_snapshots"]) != helpers
            ):
                return False
            bind(("provenance", "report_sha256"), report_digest)
            bind(("provenance", "helper_commit"), STORAGE_HELPER_COMMIT)
            for leaf, raw in snapshots.items():
                source = provenance["helper_snapshots"][leaf]
                if (
                    source["git_path"] != f"scripts/slurm/{leaf}"
                    or source["snapshot"] != leaf + ".txt"
                    or type(source["bytes"]) is not int
                    or source["bytes"] != len(raw)
                ):
                    return False
                bind(("provenance", "helper_snapshots", leaf, "sha256"), digests[leaf])
        values = [digest for _, digest in bindings]
        if any(text.count(value) != values.count(value) for value in set(values)):
            return False
        for path, _ in bindings:
            node = record
            for part in path[:-1]:
                node = node[part]
            node[path[-1]] = None
        marked = json.dumps(record, indent=2, allow_nan=False).splitlines()
        lines = canonical.splitlines()
        permitted = {
            i for i, (before, after) in enumerate(zip(lines, marked, strict=True), 1) if before != after
        }
        line_number = entry.get("line_number")
        if type(line_number) is not int or line_number not in permitted:
            return False
        field = json.loads("{" + lines[line_number - 1].strip().rstrip(",") + "}")
        value = next(iter(field.values())).removeprefix("sha256:")
        return entry.get("hashed_secret") == hashlib.sha1(value.encode()).hexdigest()
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return False


def verified_directory_archive_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Bind only reviewed checksum and six filename fields in the exact v5 archive."""
    if name not in {
        f"{DIRECTORY_ARCHIVE}/{leaf}" for leaf in ("report.json", "observation.json")
    } or entry.get("type") not in {"Hex High Entropy String", "Base64 High Entropy String"}:
        return False

    def read(leaf: str) -> bytes:
        relative = Path(DIRECTORY_ARCHIVE) / leaf
        path = root / relative
        if (
            any((root / part).is_symlink() for part in (relative, *relative.parents))
            or not path.is_file()
            or not path.resolve().is_relative_to(root.resolve())
        ):
            raise ValueError("Directory review input is not an in-checkout regular file")
        with path.open("rb") as source:
            raw = source.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError("Directory review input exceeds bound")
        return raw

    try:
        raw_report = read("report.json")
        report_digest = hashlib.sha256(raw_report).hexdigest()
        if "sha256:" + report_digest != DIRECTORY_REPORT_IDENTITY:
            return False
        report = json.loads(raw_report, object_pairs_hook=unique_json_object)
        helpers = {
            "__init__.py",
            "pace_metadata.py",
            "pace_admission.py",
            "pace_admission_validation.py",
            "pace_followup.py",
            "pace_followup_validation.py",
            "pace_preflight.py",
            "pace_storage.py",
            "pace_storage_validation.py",
            "pace_directory_review.py",
            "pace_directory_review_validation.py",
        }
        if set(report["helper_sha256"]) != helpers:
            return False
        snapshots = {leaf: read(leaf + ".txt") for leaf in helpers}
        digests = {leaf: hashlib.sha256(raw).hexdigest() for leaf, raw in snapshots.items()}
        if digests != report["helper_sha256"]:
            return False
        components = {leaf: digests[leaf] for leaf in ("pace_storage.py", "pace_directory_review.py")}
        # Reproduce the reviewed transport's fixed wrapper as data; never import or
        # execute snapshots, the composed payload, or anything in the report.
        payload = (
            "import base64,hashlib,sys,types\n"
            "b=base64.b64decode("
            + repr(base64.b64encode(snapshots["pace_storage.py"]).decode("ascii"))
            + ")\n"
            "e=base64.b64decode("
            + repr(base64.b64encode(snapshots["pace_directory_review.py"]).decode("ascii"))
            + ")\n"
            "assert hashlib.sha256(b).hexdigest()==" + repr(components["pace_storage.py"]) + "\n"
            "assert hashlib.sha256(e).hexdigest()==" + repr(components["pace_directory_review.py"]) + "\n"
            "m=types.ModuleType('_team18_storage_base')\n"
            "exec(compile(b,'pace_storage.py','exec'),m.__dict__)\n"
            "sys.modules[m.__name__]=m\n"
            "exec(compile(e,'pace_directory_review.py','exec'),{'__name__':'__main__'})\n"
        )
        payload_digest = hashlib.sha256(payload.encode()).hexdigest()
        if (
            report["payload_sha256"] != payload_digest
            or report["payload_components_sha256"] != components
            or report["transport_sha256"] != digests["pace_preflight.py"]
            or report["validator_sha256"] != digests["pace_directory_review_validation.py"]
        ):
            return False
        command = report["metadata"]["own_jobs"]["queue"]["command"]
        stdout = command["stdout"].encode()
        stdout_digest = hashlib.sha256(stdout).hexdigest()
        if (
            type(command["retained_bytes"]) is not int
            or command["retained_bytes"] != len(stdout)
            or command["stdout_sha256"] != stdout_digest
        ):
            return False
        text = read(Path(name).name).decode("utf-8")
        record = json.loads(text, object_pairs_hook=unique_json_object)
        canonical = json.dumps(record, indent=2, allow_nan=False)
        if text != canonical + "\n":
            return False
        bindings: list[tuple[tuple[str | int, ...], str, str]] = []

        def bind(path: tuple[str | int, ...], expected: str, kind: str = "Hex High Entropy String") -> None:
            node = record
            for part in path[:-1]:
                node = node[part]
            if node[path[-1]] != expected or (
                kind == "Hex High Entropy String"
                and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", expected) is None
            ):
                raise ValueError("Directory review field differs from its verified value")
            bindings.append((path, expected, kind))

        if name.endswith("/report.json"):
            bind(("payload_sha256",), payload_digest)
            bind(("transport_sha256",), digests["pace_preflight.py"])
            bind(("validator_sha256",), digests["pace_directory_review_validation.py"])
            for leaf, digest in components.items():
                bind(("payload_components_sha256", leaf), digest)
            for leaf, digest in digests.items():
                bind(("helper_sha256", leaf), digest)
            bind(("metadata", "own_jobs", "queue", "command", "stdout_sha256"), stdout_digest)
            # These six reviewed checkpoint filename fields produced actual Base64
            # findings. The exact report pin supplies their values, not arbitrary text
            # or a general exemption for paths, filenames or metadata.
            filename_fields: tuple[tuple[str | int, ...], ...] = (
                (1, "examples", "checkpoint", 1, "path"),
                (2, "examples", "checkpoint", 1, "path"),
                (3, "largest_regular_files", 5, "path"),
                (3, "largest_regular_files", 6, "path"),
                (3, "largest_regular_files", 7, "path"),
                (3, "examples", "checkpoint", 1, "path"),
            )
            for suffix in filename_fields:
                path = ("metadata", "directories", *suffix)
                value = report
                for part in path:
                    value = value[part]
                bind(path, value, "Base64 High Entropy String")
        else:
            provenance = record["provenance"]
            if (
                provenance["report_file"] != "report.json"
                or type(provenance["report_bytes"]) is not int
                or provenance["report_bytes"] != len(raw_report)
                or set(provenance["helper_snapshots"]) != helpers
            ):
                return False
            bind(("provenance", "report_sha256"), report_digest)
            bind(("provenance", "helper_commit"), DIRECTORY_HELPER_COMMIT)
            for leaf, raw in snapshots.items():
                source = provenance["helper_snapshots"][leaf]
                if (
                    source["git_path"] != f"scripts/slurm/{leaf}"
                    or source["snapshot"] != leaf + ".txt"
                    or type(source["bytes"]) is not int
                    or source["bytes"] != len(raw)
                ):
                    return False
                bind(("provenance", "helper_snapshots", leaf, "sha256"), digests[leaf])
        values = [value for _, value, _ in bindings]
        if any(text.count(value) != values.count(value) for value in set(values)):
            return False
        kinds = {value: kind for _, value, kind in bindings}
        if any(kinds[value] != kind for _, value, kind in bindings):
            return False
        lines = canonical.splitlines()
        for path, _, _ in bindings:
            node = record
            for part in path[:-1]:
                node = node[part]
            node[path[-1]] = None
        marked = json.dumps(record, indent=2, allow_nan=False).splitlines()
        permitted = {
            i for i, (before, after) in enumerate(zip(lines, marked, strict=True), 1) if before != after
        }
        line_number = entry.get("line_number")
        if type(line_number) is not int or line_number not in permitted:
            return False
        field = json.loads("{" + lines[line_number - 1].strip().rstrip(",") + "}")
        value = next(iter(field.values()))
        return (
            entry.get("type") == kinds[value]
            and entry.get("hashed_secret") == hashlib.sha1(value.encode()).hexdigest()
        )
    except (
        OSError,
        UnicodeError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        RecursionError,
    ):
        return False


def verified_source_input_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Recognize an unchanged public Mbpp/226 input at its actual serialized field.

    Parse source only as data. Neither the submitted finding manifest nor a declared
    digest supplies authority; the complete record must match independent verification.
    """
    if name != MBPP226_SOURCE or entry.get("type") != "Base64 High Entropy String":
        return False
    try:
        documents = []
        for source in (name, "records/curation/mbpp-4-development.json"):
            path = root / source
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
                return False
            with path.open("rb") as stream:
                raw = stream.read(1_000_001)
            if len(raw) > 1_000_000:
                return False
            text = raw.decode("utf-8")
            documents.append((text, json.loads(text, object_pairs_hook=unique_json_object)))
        (text, record), (_, provenance_record) = documents
        if (
            type(record) is not dict
            or set(record)
            != {
                "task_id",
                "prompt",
                "entry_point",
                "canonical_solution",
                "base_input",
                "atol",
                "plus_input",
                "contract",
                "assertion",
            }
            or record["task_id"] != "Mbpp/226"
            or type(record["plus_input"]) is not list
            or any(
                type(inputs) is not list or len(inputs) != 1 or type(inputs[0]) is not str
                for inputs in record["plus_input"]
            )
        ):
            return False
        identity = hashlib.sha256(
            (json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
        ).hexdigest()
        provenance = provenance_record["evaluator"]["provenance"]
        if (
            "sha256:" + identity != MBPP226_IDENTITY
            or type(provenance) is not dict
            or any(
                provenance.get(key) != value
                for key, value in {
                    "source_url": MBPP_ASSET_URL,
                    "version": MBPP_ASSET_VERSION,
                    "asset_sha256": MBPP_ASSET_SHA256,
                }.items()
            )
        ):
            return False
        canonical = json.dumps(record, indent=2, allow_nan=False)
        if text != canonical + "\n":
            return False
        # Mark only /plus_input/<index>/0. JSON escaping keeps every string on one
        # serialized line, so differences identify the actual fields, not similar text.
        for inputs in record["plus_input"]:
            inputs[0] = None
        marked = json.dumps(record, indent=2, allow_nan=False).splitlines()
        lines = canonical.splitlines()
        line_number = entry.get("line_number")
        permitted_lines = {
            i for i, (before, after) in enumerate(zip(lines, marked, strict=True), 1) if before != after
        }
        if type(line_number) is not int or line_number not in permitted_lines:
            return False
        value = json.loads(lines[line_number - 1])
        return entry.get("hashed_secret") == hashlib.sha1(value.encode()).hexdigest()
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, RecursionError):
        return False


def verified_review_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Recognize recomputed material hashes only on actual candidate review-field lines.

    This checks an inert checksum representation, not human approval or task validity.
    The narrow exception requires the candidate's existing two-space JSON formatting.
    """
    if name != "records/curation/mbpp-4-development.json" or entry.get("type") != "Hex High Entropy String":
        return False
    path = root / name
    if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
        return False
    try:
        with path.open("rb") as stream:
            raw = stream.read(1_000_001)
        if len(raw) > 1_000_000:
            return False
        text = raw.decode("utf-8")
        record = json.loads(text, object_pairs_hook=unique_json_object)
        if (
            type(record) is not dict
            or set(record) != {"version", "public", "evaluator", "reviews"}
            or type(record["version"]) is not int
            or record["version"] != 1
            or type(record["public"]) is not dict
            or record["public"].get("task_id") != "Mbpp/4"
            or record["public"].get("split") != "development"
            or type(record["evaluator"]) is not dict
            or type(record["reviews"]) is not list
            or not record["reviews"]
        ):
            return False
        # Same canonical material definition as the data contract, without importing
        # candidate code, compiling its stored Python, or trusting a declared hash.
        material = {key: value for key, value in record.items() if key != "reviews"}
        digest = hashlib.sha256(
            json.dumps(
                material, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
            ).encode()
        ).hexdigest()
        reviews = record["reviews"]
        if any(
            type(review) is not dict
            or set(review) != {"human", "material_sha256", "specification", "witness", "evidence_url"}
            or review["material_sha256"] != digest
            for review in reviews
        ):
            return False
        canonical = json.dumps(record, indent=2, allow_nan=False)
        if text not in {canonical, canonical + "\n"} or text.count(digest) != len(reviews):
            return False
        # Replace only structurally located review fields. Comparing the canonical
        # serialization gives exact lines without accepting an identical nested key.
        for review in reviews:
            review["material_sha256"] = None
        marked = json.dumps(record, indent=2, allow_nan=False).splitlines()
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, RecursionError):
        return False
    lines = canonical.splitlines()
    permitted_lines = {
        i for i, (before, after) in enumerate(zip(lines, marked, strict=True), 1) if before != after
    }
    line_number = entry.get("line_number")
    return (
        entry.get("hashed_secret") == hashlib.sha1(digest.encode()).hexdigest()
        and type(line_number) is int
        and line_number in permitted_lines
        and re.fullmatch(rf'\s*"material_sha256": "{digest}",?\s*', lines[line_number - 1]) is not None
    )


CURATION_OUTPUT_RECEIPTS = frozenset(
    f"records/curation/development-reference-validation/attempt-01/{stem}.json"
    for stem in ("probe", *(f"request-{index:02}" for index in range(49)))
)


def verified_curation_output_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Recompute the retained output checksum at its exact field, without trusting it."""
    if name not in CURATION_OUTPUT_RECEIPTS or entry.get("type") != "Hex High Entropy String":
        return False
    path = root / name
    if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
        return False
    try:
        with path.open("rb") as stream:
            raw = stream.read(1_000_001)
        if len(raw) > 1_000_000:
            return False
        text = raw.decode("utf-8")
        record = json.loads(text, object_pairs_hook=unique_json_object)
        if (
            type(record) is not dict
            or type(record.get("raw_output")) is not str
            or record.get("raw_output_encoding") != "latin-1"
        ):
            return False
        digest = hashlib.sha256(record["raw_output"].encode("latin-1")).hexdigest()
        if record.get("output_sha256") != digest:
            return False
        canonical = json.dumps(record, indent=2, allow_nan=False)
        if text not in {canonical, canonical + "\n"} or text.count(digest) != 1:
            return False
    except (OSError, UnicodeError, ValueError, TypeError, RecursionError):
        return False
    lines = canonical.splitlines()
    line_number = entry.get("line_number")
    return (
        entry.get("hashed_secret") == hashlib.sha1(digest.encode()).hexdigest()
        and type(line_number) is int
        and 1 <= line_number <= len(lines)
        and re.fullmatch(rf'  "output_sha256": "{digest}",?', lines[line_number - 1]) is not None
    )


def quality_paths(root: Path = ROOT) -> list[str]:
    """Include unstaged additions without scanning ignored caches or outside links."""
    root = root.resolve()
    output = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=root
    )
    paths = []
    for name in sorted({os.fsdecode(path) for path in output.split(b"\0") if path}):
        path = root / name
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError(f"Quality checks require an in-checkout regular file: {name}")
        if path.is_file():
            paths.append(name)
    return paths


CURATION_TYPE_FIXTURES = frozenset(
    f"tests/execution/curation_type_inputs/curation-development-mbpp{task}-{suffix}.py.txt"
    for task in (555, 100)
    for suffix in ("reference", *(f"suite-{index:02}" for index in range(12)))
) | frozenset(
    f"tests/execution/curation_type_inputs/pr102-{module}.py.txt"
    for module in ("permitted", "restricted_runtime", "restricted_report", "restricted_image")
)


def sandbox_fixture_digests(paths: list[str], root: Path = ROOT) -> set[str]:
    """Hash direct inert fixture files from the already checked quality inventory."""
    return {
        hashlib.sha256((root / name).read_bytes()).hexdigest()
        for name in paths
        if (Path(name).parent == Path("config/sandbox") and name.endswith(".py.txt"))
        or name in CURATION_TYPE_FIXTURES
    }


def target_lock_pins(text: str) -> dict[str, str]:
    """Reject host markers/options so auditing a target lock cannot omit any pin."""
    pins: dict[str, str] = {}
    current: str | None = None
    hashed = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.endswith("\\"):
            line = line[:-1].rstrip()
        pin = re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9][A-Za-z0-9._+-]*)", line)
        if pin:
            if current is not None and not hashed:
                raise ValueError("Target dependency lacks an integrity hash")
            current = re.sub(r"[-_.]+", "-", pin[1]).lower()
            if current in pins:
                raise ValueError("Duplicate target dependency")
            pins[current] = pin[2]
            hashed = False
        elif re.fullmatch(r"--hash=sha256:[0-9a-f]{64}", line) and current is not None:
            hashed = True
        else:
            raise ValueError("Target lock requires marker-free exact pins and SHA256 hashes only")
    if not pins or not hashed:
        raise ValueError("Target lock is empty or lacks an integrity hash")
    return pins


def run(args: list[str]) -> None:
    subprocess.run(args, cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "format", "audit"])
    mode = parser.parse_args().mode
    bins = Path(sys.executable).parent
    paths = quality_paths()
    # Prefix paths so a new filename beginning with '-' cannot become a tool option.
    python = [f"./{p}" for p in paths if p.endswith(".py")]
    markdown = [f"./{p}" for p in paths if p.endswith(".md")]
    yaml = [f"./{p}" for p in paths if p.endswith((".yml", ".yaml"))]
    if mode == "audit":
        environments = json.loads((ROOT / "config/dependencies.json").read_text())["environments"]
        for item in environments:
            if "target" in item:
                if item.get("audit") != "all-resolved-pins":
                    raise SystemExit("Target environment requires all-resolved-pins audit")
                pins = target_lock_pins((ROOT / item["lock"]).read_text())
                print(
                    f"Auditing all {len(pins)} resolved pins for {item['target']}; "
                    "no host markers, installation or runtime validation",
                    flush=True,
                )
            if (
                "target" not in item
                and item["python"] != f"{sys.version_info.major}.{sys.version_info.minor}"
            ):
                raise SystemExit(
                    f"Audit {item['lock']} with Python {item['python']}; extend the CI environment matrix before adding it"
                )
            run(
                [
                    str(bins / "pip-audit"),
                    "--require-hashes",
                    "--disable-pip",
                    "--strict",
                    "--cache-dir",
                    str(ROOT / ".cache/pip-audit"),
                    "-r",
                    item["lock"],
                ]
            )
        return
    if mode == "format":
        run([str(bins / "ruff"), "format", *python])
        run([str(bins / "ruff"), "check", "--fix", *python])
        run([str(bins / "ruff"), "format", *python])
        run([str(bins / "pymarkdown"), "--config", ".pymarkdown.json", "fix", *markdown])
        return
    run([str(bins / "ruff"), "check", *python])
    run([str(bins / "ruff"), "format", "--check", *python])
    run([str(bins / "mypy"), "--cache-dir", ".cache/mypy", *python])
    run([str(bins / "pymarkdown"), "--config", ".pymarkdown.json", "scan", *markdown])
    run([str(bins / "yamllint"), "--strict", *yaml])
    # Scanner output contains locations/types, never raw secrets. No blanket baseline.
    result = subprocess.check_output(
        [
            str(bins / "detect-secrets"),
            "scan",
            "--no-verify",
            "--exclude-files",
            r"(^requirements/.*\.txt$|\.(pdf|rtf)$)",
            *[f"./{path}" for path in paths],
        ],
        cwd=ROOT,
    )
    findings = json.loads(result)["results"]
    # Only exact public model revisions and recomputed source/build digests are allowed;
    # never ignore an entire config file or unknown high-entropy value.
    source_hashes = json.loads((ROOT / "records/source-hashes.json").read_text())
    public = {hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in source_hashes}
    public.update(sandbox_fixture_digests(paths, ROOT))
    public.update(historical_sandbox_digests(ROOT))
    # Recompute these tracked build inputs; never trust a digest supplied by a manifest.
    for name in (
        "config/sandbox/Dockerfile",
        "config/sandbox/boundary.Dockerfile",
        "config/sandbox/boundary_runner.py",
        "config/sandbox/implementation-registry.json",
        "config/sandbox/probe.py",
        "config/sandbox/restricted.Dockerfile",
        "config/sandbox/restricted_entry.py",
        "config/sandbox/seccomp.json",
        "config/sandbox/toy_runner.py",
        "requirements/sandbox.txt",
        "src/test_anchoring/execution/__init__.py",
        "src/test_anchoring/execution/contract.py",
        "src/test_anchoring/execution/curation_diagnostics.py",
        "src/test_anchoring/execution/curation_types.py",
        "src/test_anchoring/execution/docker_probe.py",
        "src/test_anchoring/execution/framing.py",
        "src/test_anchoring/execution/implementation_registry.py",
        "src/test_anchoring/execution/permitted.py",
        "src/test_anchoring/execution/preflight.py",
        "src/test_anchoring/execution/preparation.py",
        "src/test_anchoring/execution/request_backend.py",
        "src/test_anchoring/execution/restricted_image.py",
        "src/test_anchoring/execution/restricted_launcher.py",
        "src/test_anchoring/execution/restricted_report.py",
        "src/test_anchoring/execution/restricted_runtime.py",
        "scripts/curation/prepare_development_references.py",
        "scripts/curation/validate_development_references.py",
        "scripts/curation/build_supplement.py",
        "records/curation/development-reference-validation/registry-before.json",
        "records/curation/development-reference-validation/build-supplement-before.py.txt",
        "records/curation/development-reference-validation/proposed-registry.json",
        "records/curation/development-reference-validation/sources/mbpp-555-reference-review.json",
        "records/curation/development-reference-validation/sources/mbpp-555-upstream.json",
        "records/curation/development-reference-validation/sources/mbpp-77-reference-review.json",
        "records/curation/development-reference-validation/sources/mbpp-77-upstream.json",
        "records/curation/development-reference-validation/sources/mbpp-100-reference-review.json",
        "records/curation/development-reference-validation/sources/mbpp-100-upstream.json",
        "records/curation/development-reference-validation/sources/mbpp-567-reference-review.json",
        "records/curation/development-reference-validation/sources/mbpp-567-upstream.json",
    ):
        if name in paths:
            public.add(hashlib.sha256((ROOT / name).read_bytes()).hexdigest())
    public.update(json.loads((ROOT / "config/models.json").read_text())["approved_models"].values())
    public_fingerprints = {hashlib.sha1(value.encode()).hexdigest() for value in public}
    findings = {
        name: [
            entry
            for entry in entries
            if not (
                entry["type"] == "Hex High Entropy String" and entry["hashed_secret"] in public_fingerprints
            )
            and not verified_dataset_finding(name, entry, ROOT)
            and not verified_source_input_finding(name, entry, ROOT)
            and not verified_admission_archive_finding(name, entry, ROOT)
            and not verified_followup_archive_finding(name, entry, ROOT)
            and not verified_storage_archive_finding(name, entry, ROOT)
            and not verified_directory_archive_finding(name, entry, ROOT)
            and not verified_review_finding(name, entry, ROOT)
            and not verified_curation_output_finding(name, entry, ROOT)
        ]
        for name, entries in findings.items()
    }
    findings = {name: entries for name, entries in findings.items() if entries}
    if findings:
        print("Secret scanner findings (review, never blindly baseline):", file=sys.stderr)
        for name, entries in findings.items():
            for entry in entries:
                print(f"{name}:{entry['line_number']}: {entry['type']}", file=sys.stderr)
        raise SystemExit(1)
    run([sys.executable, "scripts/check_repo.py"])
    run([sys.executable, "scripts/repository_policy.py"])


if __name__ == "__main__":
    main()
