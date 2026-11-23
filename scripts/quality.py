"""Run pinned tools on tracked and non-ignored new files, locally and in CI."""

from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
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
MBPP247_SOURCE = "records/curation/development-v1/candidates/mbpp-247-upstream.json"
# T011 continuation: complete record independently matched the same verified asset.
# The AWS-shaped substring belongs to public input /plus_input/52/0.
MBPP247_IDENTITY = (
    "sha256:6c515465e4e0a8d76e94510ae4eee76a4a0781550d62bc990938fd5532afa22f"  # pragma: allowlist secret
)
MBPP247_INPUT_FINGERPRINT = "6d851641f94c7650f497e393a4254f969b016a55"  # pragma: allowlist secret
HISTORICAL_SANDBOX_SOURCES = "records/curation/validation-mbpp4/supplement-01/historical-sources.json"
HISTORICAL_SANDBOX_IDENTITY = "sha256:0f18e831e96c3d00dd31a028a2153beff1ba7b2a463185bca421804613695459"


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


SMALL_BATCH_MATERIALS = "records/curation/development-small-batch-01/materials.json"
SMALL_BATCH_MATERIALS_SHA256 = "sha256:3b488c932118faaed0acef049a13541cae2fc37c6f6ae228adfa2e10e630dd7d"


def small_batch_dataset_record(name: str, root: Path) -> bytes | None:
    """Bind all three immutable records together; no general path or checksum exemption."""
    directory = "records/curation/development-small-batch-01"
    names = [f"{directory}/mbpp-{task}-development.json" for task in (555, 77, 100)]
    image_names = [f"{directory}/image-materials/" + Path(path).name for path in names]
    if name not in names + image_names:
        return None
    try:

        def read(relative: str) -> bytes:
            path = root / relative
            if (
                any((root / part).is_symlink() for part in (Path(relative), *Path(relative).parents))
                or not path.is_file()
                or not path.resolve().is_relative_to(root.resolve())
            ):
                raise ValueError("ordinary bounded batch file required")
            with path.open("rb") as stream:
                raw = stream.read(131073)
            if len(raw) > 131072:
                raise ValueError("batch record byte bound")
            return raw

        raw = read(SMALL_BATCH_MATERIALS)
        if "sha256:" + hashlib.sha256(raw).hexdigest() != SMALL_BATCH_MATERIALS_SHA256:
            return None
        materials = json.loads(raw, object_pairs_hook=unique_json_object)["materials"]
        if [row["path"] for row in materials] != names:
            return None
        selected = None
        for row in materials:
            raw = read(row["path"])
            document = json.loads(raw, object_pairs_hook=unique_json_object)
            normalized = (
                json.dumps({**document, "reviews": []}, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
            ).encode()
            image_name = f"{directory}/image-materials/" + Path(row["path"]).name
            image_raw = read(image_name)
            if (
                "sha256:" + hashlib.sha256(normalized).hexdigest() != row["record_sha256"]
                or image_raw != normalized
            ):
                return None
            if row["path"] == name or image_name == name:
                selected = raw if row["path"] == name else image_raw
            if document["public"]["task_id"] != row["task_id"]:
                return None
        return selected
    except (OSError, ValueError, KeyError, TypeError, UnicodeError):
        return None


def remaining_development_dataset_record(name: str, root: Path) -> bytes | None:
    """Bind exactly the fifteen immutable records and copies to the reviewed manifest."""
    from scripts.curation import development_materials_batch02 as batch

    names = [f"{batch.RECORDS}/mbpp-{task.split('/')[1]}-development.json" for task in batch.TASKS]
    image_names = [f"{batch.RECORDS}/image-materials/" + Path(path).name for path in names]
    if name not in names + image_names:
        return None
    try:

        def read(relative: str) -> bytes:
            path = root / relative
            if (
                any((root / part).is_symlink() for part in (Path(relative), *Path(relative).parents))
                or not path.is_file()
                or not path.resolve().is_relative_to(root.resolve())
            ):
                raise ValueError("ordinary finite material required")
            with path.open("rb") as stream:
                raw = stream.read(131073)
            if len(raw) > 131072:
                raise ValueError("material byte bound")
            return raw

        raw = read(f"{batch.RECORDS}/materials.json")
        if "sha256:" + hashlib.sha256(raw).hexdigest() != batch.MATERIALS_SHA256:
            return None
        rows = json.loads(raw, object_pairs_hook=unique_json_object)["materials"]
        if [row["task_id"] for row in rows] != list(batch.TASKS):
            return None
        selected = None
        for row, path, image_path in zip(rows, names, image_names, strict=True):
            if row["material_record"]["path"] != path:
                return None
            raw = read(path)
            record = json.loads(raw, object_pairs_hook=unique_json_object)
            material = json.dumps(
                {k: v for k, v in record.items() if k != "reviews"},
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
                allow_nan=False,
            ).encode()
            if (
                "sha256:" + hashlib.sha256(raw).hexdigest() != row["material_record"]["sha256"]
                or "sha256:" + hashlib.sha256(material).hexdigest() != row["material_sha256"]
                or record["public"]["task_id"] != row["task_id"]
                or record["reviews"] != []
                or read(image_path) != raw
            ):
                return None
            if name in (path, image_path):
                selected = raw
        return selected
    except (OSError, ValueError, KeyError, TypeError, UnicodeError, RecursionError):
        return None


def verified_remaining_development_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Bind finite T065 checksum fields to strict replay or immutable original bytes."""
    from scripts.curation import development_materials_batch02 as batch
    from scripts.curation import validate_development_materials_batch02 as driver

    if root != ROOT or entry.get("type") != "Hex High Entropy String":
        return False
    records = driver.RECORDS
    registry_names = {
        f"{batch.RECORDS}/registry-before.json",
        f"{batch.RECORDS}/implementation-registry.json",
    }
    phase_names = {
        f"{records}/{item}"
        for item in (
            "execution-plan.json",
            "build-plan.json",
            "build-image.json",
            "image.json",
            "runtime-host-binding.json",
            "continuation-plan.json",
            "continuation-image.json",
            "continuation-host-binding.json",
            "adoption-replay.json",
            "attempt-01-custody.json",
        )
    }
    if name not in registry_names | phase_names | {driver.DRIVER} and not name.startswith(
        f"{records}/attempt-01/"
    ):
        return False
    try:
        original = driver.original_attempt()
        original_names = {
            f"{records}/attempt-01/{item}" for item in original["custody"]["files"] if item.endswith(".json")
        }
        if name not in registry_names | phase_names | original_names | {driver.DRIVER}:
            return False
        raw = batch.read(name)
        lines = raw.decode().splitlines()
        line = entry.get("line_number")
        if type(line) is not int or not 1 <= line <= len(lines):
            return False
        text = lines[line - 1]
        if name == driver.DRIVER:
            registry = batch.read(f"{batch.RECORDS}/implementation-registry.json")
            digest = hashlib.sha256(registry).hexdigest()
            source = original["custody"]["source_commit"]
            permitted = {
                f'IMAGE_REGISTRY_SHA256 = "{digest}"': digest,
                f'        or original["custody"]["source_commit"] != "{source}"': source,
            }
            value = permitted.get(text)
            return (
                value is not None and entry.get("hashed_secret") == hashlib.sha1(value.encode()).hexdigest()
            )
        match = re.fullmatch(r' *"([^"\n]+)": "([a-f0-9]{40}|[a-f0-9]{64})",?', text)
        array = re.fullmatch(r'    "([a-f0-9]{64})",?', text)
        if match is None and array is None:
            return False
        if match is not None:
            key, value = match[1], match[2]
        else:
            assert array is not None
            key, value = "original_container_ids", array[1]
        if entry.get("hashed_secret") != hashlib.sha1(value.encode()).hexdigest():
            return False
        if name in registry_names:
            expected = (
                batch.REGISTRY_BEFORE_SHA256
                if name.endswith("/registry-before.json")
                else driver.common.digest(batch.enrolled_registry())
            )
            return driver.common.digest(raw) == expected and key == "implementation_sha256"
        artifact = Path(name).name
        if name in original_names:
            if driver.common.digest(raw) != original["custody"]["files"][artifact]:
                return False
            record = original[artifact]
        elif artifact in {"build-plan.json", "build-image.json"}:
            if driver.common.digest(raw) != driver.BUILD_ARTIFACTS[artifact]:
                return False
            record = driver.common.json_value(raw)
        elif artifact in {"execution-plan.json", "image.json"}:
            original_name = "plan.json" if artifact == "execution-plan.json" else "image.json"
            if driver.common.digest(raw) != original["custody"]["files"][original_name]:
                return False
            record = original[original_name]
        elif artifact == "runtime-host-binding.json":
            if (
                driver.common.digest(raw)
                != "sha256:8bd7522a8494b1fb652b29e8f08c915120f954e98d8a479ea9154016a11e5521"
            ):
                return False
            record = driver.common.json_value(raw)
        elif artifact == "attempt-01-custody.json":
            if driver.common.digest(raw) != driver.ATTEMPT_CUSTODY_SHA256:
                return False
            record = original["custody"]
        else:
            plan, _ = driver.verified_plan()
            with batch.image_profile(), driver.fixed_registry():
                expected_records = {
                    "continuation-plan.json": plan,
                    "continuation-image.json": driver.common.json_value(
                        batch.read(plan["image_manifest_path"])
                    ),
                    "continuation-host-binding.json": driver.runtime_host_binding(plan),
                    "adoption-replay.json": driver.adoption_replay(),
                }
            record = expected_records[artifact]
            if raw != driver.common.encoded(record):
                return False
        # Whole-record verification precedes this finite field/line/fingerprint binding.
        fields = (
            set(record.get("inputs_sha256", {}))
            | set(record.get("host_inputs_sha256", {}))
            | {
                "profile_sha256",
                "build_sha256",
                "runtime_sha256",
                "source_commit",
                "ledger_head",
                "original_source",
                "selected_registry_sha256",
                "suite_sha256",
                "implementation_sha256",
                "container_id",
                "output_sha256",
                "original_container_ids",
            }
        )
        if key == "output_sha256":
            output = record["raw_output"].encode(record["raw_output_encoding"])
            if hashlib.sha256(output).hexdigest() != value:
                return False
        if key == "original_container_ids" and value not in record.get("original_container_ids", []):
            return False
        return key in fields
    except (OSError, ValueError, KeyError, TypeError, UnicodeError, RecursionError):
        return False


def verified_dataset_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Recognize one verified public checksum at its exact provenance field and line."""
    if (
        entry["type"] != "Hex High Entropy String"
        or entry["hashed_secret"] != hashlib.sha1(MBPP_ASSET_SHA256.encode()).hexdigest()
    ):
        return False
    try:
        if name == "records/curation/mbpp-4-development.json":
            text = (root / name).read_text()
        else:
            raw = small_batch_dataset_record(name, root)
            if raw is None:
                raw = remaining_development_dataset_record(name, root)
            if raw is None:
                return False
            text = raw.decode("utf-8")
        provenance = json.loads(text, object_pairs_hook=unique_json_object)["evaluator"]["provenance"]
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


# T056: locally reproduced twice from clean commit 87571db and pinned retained inputs.
# Independent exact-head review must reproduce the archive before trusting these
# frozen public record identities. CI verifies only these fields in these records.
ENVELOPE_RECORDS = {
    "records/pilot/development-envelope-check/package.json": "b04c417821082273ebdb0841f70374b6393d70498bb59d9989d918641a3cf08b",  # pragma: allowlist secret
    "records/pilot/development-envelope-check/approval-template.json": "a29716c2d1afba307e13f708a9e4795c0a9018133688841d3c654695275da63a",  # pragma: allowlist secret
    "records/pilot/development-envelope-check/inputs.json": "5302c498cc8899fb293baa2e926e503e47959bbeb00c280e297443ddc50b7f6d",  # pragma: allowlist secret
}


def verified_small_batch_runtime_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Replay the exact archived T063 operator for historical metadata only."""
    if (
        root == ROOT
        and (root / "records/curation/development-materials-batch-02/prior-build-supplement.py.txt").exists()
    ):
        from scripts.curation.development_materials_batch02 import historical_builder_verification

        with historical_builder_verification():
            return _verified_small_batch_runtime_finding(name, entry, root)
    return _verified_small_batch_runtime_finding(name, entry, root)


def _verified_small_batch_runtime_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Finite recomputed registry/plan/image fields for the one fixed three-task batch."""
    from scripts.curation import development_small_batch01 as batch
    from scripts.curation import validate_development_small_batch01 as driver
    from src.test_anchoring.execution.restricted_image import verify_inputs

    allowed = {
        "config/sandbox/implementation-registry.json",
        "config/sandbox/reusable-image.json",
        f"{driver.RECORDS}/execution-plan.json",
        f"{driver.RECORDS}/image.json",
    }
    if root != ROOT or name not in allowed or entry.get("type") != "Hex High Entropy String":
        return False
    try:
        raw = batch.read(name)
        line = entry.get("line_number")
        lines = raw.decode().splitlines()
        if type(line) is not int or not 1 <= line <= len(lines):
            return False
        match = re.fullmatch(r' *"([^"\n]+)": "([a-f0-9]{64})",?', lines[line - 1])
        if match is None or entry.get("hashed_secret") != hashlib.sha1(match[2].encode()).hexdigest():
            return False
        if name == "config/sandbox/implementation-registry.json":
            return raw == batch.enrolled_registry() and match[1] == "implementation_sha256"
        if name.endswith("execution-plan.json"):
            plan, _ = driver.inputs()
            if raw != driver.common.encoded(plan):
                return False
        else:
            if name == "config/sandbox/reusable-image.json" and raw != batch.read(
                f"{driver.RECORDS}/image.json"
            ):
                return False
            plan = driver.common.json_value(raw)
            if set(plan) != {
                "base_image",
                "inputs_sha256",
                "host_inputs_sha256",
                "profile_sha256",
                "image_id",
                "dependency_base",
            }:
                return False
            verify_inputs(plan)
        allowed_fields = set(plan["inputs_sha256"]) | set(plan["host_inputs_sha256"]) | {"profile_sha256"}
        return match[1] in allowed_fields
    except (OSError, ValueError, KeyError, TypeError, UnicodeError):
        return False


def verified_envelope_package_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Only exact digest fields/lines in three immutable reviewed public records."""
    if name not in ENVELOPE_RECORDS or entry.get("type") != "Hex High Entropy String":
        return False
    try:
        relative = Path(name)
        path = root / relative
        if (
            any((root / part).is_symlink() for part in (relative, *relative.parents))
            or not path.is_file()
            or not path.resolve().is_relative_to(root.resolve())
        ):
            return False
        with path.open("rb") as stream:
            raw = stream.read(100_001)
        if len(raw) > 100_000 or hashlib.sha256(raw).hexdigest() != ENVELOPE_RECORDS[name]:
            return False
        text = raw.decode("utf-8")
        document = json.loads(text, object_pairs_hook=unique_json_object)
        lines = text.splitlines()
        line = entry.get("line_number")
        if type(line) is not int or not 1 <= line <= len(lines):
            return False
        match = re.fullmatch(r' *"([^"\n]+)": "([a-f0-9]{40}|[a-f0-9]{64})",?', lines[line - 1])
        if match is None or entry.get("hashed_secret") != hashlib.sha1(match[2].encode()).hexdigest():
            return False
        fields = {
            "archive_sha256",
            "source_commit",
            "source_inventory_sha256",
            "inputs_sha256",
            "prompt_sha256",
            "proposal_sha256",
            "environment_sha256",
            "material_sha256",
            "revision",
            "upstream_oid",
            "upstream_metadata_sha256",
        }
        # Member keys are source/input paths in this exact independently reproduced
        # inventory, never a caller-supplied file or an arbitrary record elsewhere.
        if name.endswith("/package.json"):
            fields.update(document["members"])
        return match[1] in fields
    except (OSError, ValueError, KeyError, TypeError, UnicodeError):
        return False


def verified_source_input_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Recognize independently verified public inputs at their actual serialized fields.

    Parse source only as data. Neither the submitted finding manifest nor a declared
    digest supplies authority; the complete record must match independent verification.
    """
    if name == MBPP226_SOURCE:
        task_id, expected_identity, detector = "Mbpp/226", MBPP226_IDENTITY, "Base64 High Entropy String"
    elif name == MBPP247_SOURCE:
        task_id, expected_identity, detector = "Mbpp/247", MBPP247_IDENTITY, "AWS Access Key"
    else:
        return False
    if entry.get("type") != detector:
        return False
    try:
        documents = []
        for source in (name, "records/curation/mbpp-4-development.json"):
            relative = Path(source)
            path = root / relative
            if (
                any((root / part).is_symlink() for part in (relative, *relative.parents))
                or not path.is_file()
                or not path.resolve().is_relative_to(root.resolve())
            ):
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
            or record["task_id"] != task_id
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
            "sha256:" + identity != expected_identity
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
        # Mark only verified /plus_input/<index>/0 fields. JSON escaping keeps each string on one
        # serialized line, so differences identify the actual fields, not similar text.
        for index, inputs in enumerate(record["plus_input"]):
            if name == MBPP226_SOURCE or index == 52:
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
        if name == MBPP247_SOURCE:
            # Independent offline detector review identified a 20-character substring.
            # Recompute its fixed fingerprint only within this immutable public field;
            # no detector import or credential verification is needed at runtime.
            return entry.get("hashed_secret") == MBPP247_INPUT_FINGERPRINT and any(
                hashlib.sha1(value[start : start + 20].encode()).hexdigest() == MBPP247_INPUT_FINGERPRINT
                for start in range(len(value) - 19)
            )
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


BATCH02_REQUEST_RECEIPTS = {
    f"records/curation/development-reference-batch-02-validation/attempt-01/request-{index}.json": index
    for index in range(13, 49)
}
BATCH03_REQUEST_RECEIPTS = {
    f"records/curation/development-reference-batch-03-validation/attempt-01/request-{index:02}.json": index
    for index in range(24)
}
CURATION_OUTPUT_RECEIPTS = (
    frozenset(
        f"records/curation/development-reference-validation/attempt-01/{stem}.json"
        for stem in ("probe", *(f"request-{index:02}" for index in range(49)))
    )
    | frozenset(BATCH02_REQUEST_RECEIPTS)
    | frozenset(BATCH03_REQUEST_RECEIPTS)
    | {
        "records/curation/development-reference-batch-02-validation/attempt-01/probe.json",
        "records/curation/development-reference-batch-03-validation/attempt-01/probe.json",
    }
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


BATCH02_HISTORY = "records/curation/development-reference-batch-02/historical-sources.json"
BATCH02_HISTORY_IDENTITY = "sha256:499bdf5b445788893a47a1f55d48fc403632f1c90cc7848743e213ec64bf4040"
BATCH02_HISTORICAL_FILES = {
    "records/curation/development-reference-batch-02-validation/reusable-image-before.json": "sha256:962198899827007d8788e9064b986c5dc59ebe442f31c5a2c17e09840571a07d",
    "records/curation/development-reference-validation/build-01.json": "sha256:8179f233dfc50da98a37bd0396b01bc0bb52e957c2152f9d7220be45f9e21058",
    "records/curation/development-reference-validation/execution-plan.json": "sha256:546fd91a6d410ff0f8924f8d30de2027bdd8241ac3cab4371846068375f4ba69",
    "records/curation/development-reference-validation/image.json": "sha256:e2abc0b0de4aea3cc15b0a18989aa7c901f179ccbe394c2a3763d08f8cc3c7fc",
    "records/curation/development-reference-validation/attempt-01/runtime.json": "sha256:1bc3d9b0cf7bebbb0bacce5b503a040191c5271ca8577f4dd10e245a687b2ccf",
    "records/curation/development-reference-validation/attempt-01/plan.json": "sha256:e420edb245722f08195533893252f111db6098a8d0bfafd6b84131b37a59d0d7",
    "records/curation/development-reference-validation/attempt-01/image.json": "sha256:e2abc0b0de4aea3cc15b0a18989aa7c901f179ccbe394c2a3763d08f8cc3c7fc",
}


def batch02_bytes(root: Path, name: str) -> bytes:
    path = root / name
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("batch02 requires an in-checkout regular file")
    with path.open("rb") as stream:
        raw = stream.read(1_000_001)
    if len(raw) > 1_000_000:
        raise ValueError("batch02 artifact byte bound")
    return raw


def batch02_expected_artifacts(root: Path = ROOT) -> dict[str, bytes]:
    """Verify finite artifacts against the independently reviewed immutable master."""
    from scripts.curation import prepare_reference_batch02 as preparation

    expected: dict[str, bytes] = {}
    # Synthetic policy repositories need not contain this independent evidence subtree.
    if not (root / preparation.RECORDS).exists():
        return expected
    for name, identity in preparation.SOURCE_DIGESTS.items():
        relative = f"{preparation.RECORDS}/sources/{name}"
        raw = batch02_bytes(root, relative)
        if preparation.common.digest(raw) != identity:
            raise ValueError("batch02 pinned source differs")
        expected[relative] = raw
    # The fixed master digest anchors the retained artifact digests independently
    # of registry evolution; altered masters and source/suite bytes fail closed.
    from scripts.curation import reference_batch02_baseline as baseline

    _, artifacts = baseline.verified_master()
    expected.update(artifacts)
    expected["config/sandbox/implementation-registry.json"] = baseline.subset_registry()
    return expected


MBPP429_RECORDS = "records/curation/development-reference-mbpp429-validation"
MBPP429_PREFLIGHT = f"{MBPP429_RECORDS}/preflight.json"
MBPP429_REGISTRY = f"{MBPP429_RECORDS}/prospective-registry.json"
MBPP429_DRIVER = "scripts/curation/validate_mbpp429_reference.py"
MBPP429_REGISTRY_BEFORE = "config/sandbox/implementation-registry.json"
MBPP429_T036_SPLIT = "records/curation/development-reference-batch-02-validation/split.json"


def mbpp429_reference_findings(root: Path = ROOT) -> dict[str, dict[int, str]]:
    """Reconstruct only the independently reviewed T068 scanner bindings."""
    if not (root / MBPP429_PREFLIGHT).exists():
        return {}
    try:
        from scripts.curation import reference_batch02_baseline as baseline
        from src.test_anchoring.execution.restricted_image import HOST_INPUTS, SOURCE_MAP

        def read(name: str) -> bytes:
            if (root / name).resolve() != root.resolve() / name:
                raise ValueError("Mbpp/429 scanner input aliases another path")
            return batch02_bytes(root, name)

        def pinned(name: str, sha256: str) -> bytes:
            raw = read(name)
            if "sha256:" + hashlib.sha256(raw).hexdigest() != sha256:
                raise ValueError("Mbpp/429 scanner input identity differs")
            return raw

        def decode(raw: bytes) -> dict[str, Any]:
            return json.loads(raw, object_pairs_hook=unique_json_object)

        master = decode(pinned(f"{baseline.RECORDS}/plan.json", baseline.MASTER))
        proposal = decode(
            pinned(f"{baseline.RECORDS}/proposed-registry.json", master["proposed_registry_sha256"])
        )
        rows = master["schedule"][:13]
        reference = rows[0]["implementation_sha256"]
        for index, row in enumerate(rows):
            if (
                row["request_index"] != index
                or row["task_id"] != "Mbpp/429"
                or row["implementation_sha256"] != reference
            ):
                return {}
            pinned(row["suite_path"], row["suite_sha256"])
            pinned(row["reference_path"], reference)
        entries = [
            entry
            for entry in proposal["entries"]
            if entry["implementation_sha256"] == reference.removeprefix("sha256:")
        ]
        if len(entries) != 1 or entries[0]["public_functions"] != ["and_tuples"]:
            return {}
        registry = decode(
            pinned(
                MBPP429_REGISTRY_BEFORE,
                "sha256:18db2ec3234160235ef57bbd501ba53a3a87152c98660ad7f560a3c928e72b95",
            )
        )
        registry["entries"].extend(entries)
        registry_raw = (json.dumps(registry, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()
        if read(MBPP429_REGISTRY) != registry_raw:
            return {}

        split = decode(
            pinned(
                MBPP429_T036_SPLIT,
                "sha256:4dd0469b60e6e00d6e266ab8c3ee8c2c700757866bf9974d1873ee786f4b72dd",
            )
        )
        source_commit = split["preparation_commit"].removeprefix("git:")
        preflight_raw = pinned(
            MBPP429_PREFLIGHT,
            "sha256:e6ef446f0b0f845fedb15fd409b68f7e2e2bd81580f97139cc1cf855f38a8458",
        )
        preflight = decode(preflight_raw)
        image = {
            name: hashlib.sha256(registry_raw if name == MBPP429_REGISTRY_BEFORE else read(name)).hexdigest()
            for name in SOURCE_MAP
        }
        host = {name: hashlib.sha256(read(name)).hexdigest() for name in HOST_INPUTS}
        if (
            preflight["source_commit"] != source_commit
            or preflight["master_plan_sha256"] != baseline.MASTER
            or preflight["prospective_image_inputs_sha256"] != image
            or preflight["host_inputs_sha256"] != host
        ):
            return {}

        driver_raw = read(MBPP429_DRIVER)
        driver_line = 51
        if (
            driver_raw.count(source_commit.encode()) != 1
            or driver_raw.decode().splitlines()[driver_line - 1] != f'SOURCE_COMMIT = "{source_commit}"'
        ):
            return {}

        fingerprints: dict[str, dict[int, str]] = {
            MBPP429_PREFLIGHT: {},
            MBPP429_REGISTRY: {},
            MBPP429_DRIVER: {driver_line: hashlib.sha1(source_commit.encode()).hexdigest()},
        }
        expected_fields = image | host
        for line, text in enumerate(preflight_raw.decode().splitlines(), 1):
            match = re.fullmatch(r'    "([^"]+)": "([0-9a-f]{64})",?', text)
            if match and expected_fields.get(match[1]) == match[2]:
                fingerprints[MBPP429_PREFLIGHT][line] = hashlib.sha1(match[2].encode()).hexdigest()
            elif text == f'  "source_commit": "{source_commit}",':
                fingerprints[MBPP429_PREFLIGHT][line] = hashlib.sha1(source_commit.encode()).hexdigest()
        registry_ids = {entry["implementation_sha256"] for entry in registry["entries"]}
        for line, text in enumerate(registry_raw.decode().splitlines(), 1):
            match = re.fullmatch(r'      "implementation_sha256": "([0-9a-f]{64})",?', text)
            if match and match[1] in registry_ids:
                fingerprints[MBPP429_REGISTRY][line] = hashlib.sha1(match[1].encode()).hexdigest()
        return fingerprints
    except (OSError, ValueError, KeyError, IndexError, TypeError, RecursionError):
        return {}


def verified_mbpp429_reference_finding(
    name: str, entry: dict[str, Any], expected: dict[str, dict[int, str]]
) -> bool:
    line = entry.get("line_number")
    fingerprint = entry.get("hashed_secret")
    return (
        entry.get("type") == "Hex High Entropy String"
        and entry.get("filename") == name
        and type(line) is int
        and isinstance(fingerprint, str)
        and expected.get(name, {}).get(line) == fingerprint
    )


def verified_batch02_finding(
    name: str,
    entry: dict[str, Any],
    root: Path = ROOT,
    expected: dict[str, bytes] | None = None,
) -> bool:
    """Bind each exemption to exact source/derived bytes and its actual field/line."""
    from scripts.curation import prepare_reference_batch02 as preparation

    if entry.get("type") not in {"Base64 High Entropy String", "Hex High Entropy String"}:
        return False
    try:
        expected = batch02_expected_artifacts(root) if expected is None else expected
        if not expected:
            return False
        raw = batch02_bytes(root, name)
        text = raw.decode()
        lines = text.splitlines()
        line = entry.get("line_number")
        if type(line) is not int or not 1 <= line <= len(lines):
            return False
        value: str | None = None
        if name == "src/test_anchoring/execution/curation_types.py":
            if entry["type"] != "Hex High Entropy String":
                return False
            tree = ast.parse(text)
            assignments = [
                node
                for node in tree.body
                if isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Name)
                and node.target.id == "BATCH02_AUTHORIZATIONS"
            ]
            if len(assignments) != 1 or assignments[0].value is None:
                return False
            authorization_node = assignments[0].value
            pairs = []
            for task in preparation.TASKS:
                reference = expected[f"{preparation.FIXTURES}/mbpp-{task}-reference.py.txt"]
                suites = [
                    content
                    for path, content in sorted(expected.items())
                    if path.startswith(f"{preparation.FIXTURES}/mbpp-{task}-suite-")
                ]
                pairs.append(
                    (
                        hashlib.sha256(reference).hexdigest(),
                        preparation.PUBLIC[task],
                        tuple(hashlib.sha256(suite).hexdigest() for suite in suites),
                    )
                )
            if ast.literal_eval(authorization_node) != tuple(pairs):
                return False
            values = [
                part.value
                for part in ast.walk(authorization_node)
                if isinstance(part, ast.Constant)
                and type(part.value) is str
                and part.lineno == line
                and re.fullmatch(r"[0-9a-f]{64}", part.value)
            ]
            if len(values) != 1:
                return False
            value = values[0]
        elif name in BATCH02_REQUEST_RECEIPTS:
            if entry["type"] != "Hex High Entropy String":
                return False
            record = json.loads(text, object_pairs_hook=unique_json_object)
            canonical = json.dumps(record, indent=2, allow_nan=False)
            if (
                text not in {canonical, canonical + "\n"}
                or type(record) is not dict
                or type(record.get("outcome")) is not dict
            ):
                return False
            outcome = record["outcome"]
            fragment = '  "outcome": ' + json.dumps(outcome, indent=2).replace("\n", "\n  ")
            start = canonical.find(fragment)
            if start < 0:
                return False
            first_line = canonical[:start].count("\n") + 1
            if not first_line < line < first_line + len(fragment.splitlines()) - 1:
                return False
            master = json.loads(expected[f"{preparation.RECORDS}/plan.json"])
            row = master["schedule"][BATCH02_REQUEST_RECEIPTS[name]]
            for field, path_key in (
                ("suite_sha256", "suite_path"),
                ("implementation_sha256", "reference_path"),
            ):
                material = batch02_bytes(root, row[path_key])
                digest = hashlib.sha256(material).hexdigest()
                if material != expected[row[path_key]] or row[field] != "sha256:" + digest:
                    return False
                if outcome.get(field) != digest:
                    return False
                if re.fullmatch(rf'    "{field}": "{digest}",?', lines[line - 1]):
                    value = digest
        elif name in expected:
            if raw != expected[name]:
                return False
            if entry["type"] == "Hex High Entropy String":
                if name not in {
                    f"{preparation.RECORDS}/proposed-registry.json",
                    "config/sandbox/implementation-registry.json",
                }:
                    return False
                match = re.fullmatch(r'\s*"implementation_sha256": "([0-9a-f]{64})",?', lines[line - 1])
                value = match[1] if match else None
            elif name.endswith(".py.txt"):
                # Only the exact Mbpp/226 argument and derived expected literals.
                if not name.startswith(f"{preparation.FIXTURES}/mbpp-226-suite-"):
                    return False
                for node in ast.walk(ast.parse(text)):
                    if isinstance(node, ast.Assign) and node.lineno == line:
                        if (
                            len(node.targets) == 1
                            and isinstance(node.targets[0], ast.Name)
                            and node.targets[0].id == "argument_0"
                            and isinstance(node.value, ast.Constant)
                            and type(node.value.value) is str
                        ):
                            value = node.value.value
                    if (
                        isinstance(node, ast.Assert)
                        and node.lineno == line
                        and isinstance(node.test, ast.Compare)
                    ):
                        if (
                            len(node.test.comparators) == 1
                            and isinstance(node.test.comparators[0], ast.Constant)
                            and type(node.test.comparators[0].value) is str
                        ):
                            value = node.test.comparators[0].value
            else:
                record = json.loads(text, object_pairs_hook=unique_json_object)
                marked = copy.deepcopy(record)
                if name == f"{preparation.RECORDS}/sources/mbpp-226-upstream.json":
                    for inputs in marked["plus_input"]:
                        inputs[0] = None
                elif name == f"{preparation.RECORDS}/plan.json":
                    for request in marked["schedule"]:
                        if request["task_id"] == "Mbpp/226":
                            for case in request["cases"]:
                                case["original_args"][0] = None
                                case["runtime_arguments"][0]["literal"] = None
                                case["expected"] = None
                                case["expected_literal"] = None
                else:
                    return False
                marked_lines = json.dumps(
                    marked, indent=2, ensure_ascii=name.endswith("upstream.json"), allow_nan=False
                ).splitlines()
                if len(marked_lines) != len(lines) or marked_lines[line - 1] == lines[line - 1]:
                    return False
                fragment = lines[line - 1].strip().removesuffix(",")
                parsed = json.loads("{" + fragment + "}" if ": " in fragment else fragment)
                value = next(iter(parsed.values())) if type(parsed) is dict else parsed
        else:
            return False
        return type(value) is str and entry.get("hashed_secret") == hashlib.sha1(value.encode()).hexdigest()
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, SyntaxError, RecursionError):
        return False


def verified_batch02_history_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Preserve historical source hashes only at exact fields in pinned old records."""
    if name not in BATCH02_HISTORICAL_FILES or entry.get("type") != "Hex High Entropy String":
        return False
    try:
        archive = batch02_bytes(root, BATCH02_HISTORY)
        raw = batch02_bytes(root, name)
        if (
            "sha256:" + hashlib.sha256(archive).hexdigest() != BATCH02_HISTORY_IDENTITY
            or "sha256:" + hashlib.sha256(raw).hexdigest() != BATCH02_HISTORICAL_FILES[name]
        ):
            return False
        sources = json.loads(archive, object_pairs_hook=unique_json_object)["sources"]
        lines = raw.decode().splitlines()
        line = entry.get("line_number")
        if type(line) is not int or not 1 <= line <= len(lines):
            return False
        for module, source in sources.items():
            digest = hashlib.sha256(source.encode()).hexdigest()
            field_matches = (
                re.fullmatch(rf'\s*"{re.escape(module)}": "{digest}",?', lines[line - 1]) is not None
            )
            if name.endswith("/build-01.json") and lines[line - 1].startswith("{"):
                retained = json.loads(lines[line - 1].removesuffix(","), object_pairs_hook=unique_json_object)
                field_matches = (
                    retained.get("kind") == "image_verified"
                    and retained.get("candidate_manifest", {}).get("inputs_sha256", {}).get(module) == digest
                )
            if field_matches and entry.get("hashed_secret") == hashlib.sha1(digest.encode()).hexdigest():
                return True
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, RecursionError):
        return False
    return False


BATCH03_REGISTRY_BEFORE = "records/curation/development-reference-batch-03-validation/registry-before.json"
BATCH03_REUSABLE_BEFORE = (
    "records/curation/development-reference-batch-03-validation/reusable-image-before.json"
)
BATCH03_HISTORY = "records/curation/development-reference-batch-03/historical-sources.json"
BATCH03_HISTORY_IDENTITY = "sha256:c13415be708efe8409ea368a4510c45458e27df5854f9d99783f223018a1513b"
BATCH03_HISTORICAL_FILES = {
    BATCH03_REUSABLE_BEFORE: "sha256:204f74ad790e4c5a62b41f162aa3bc4fb2d1870aef0237a58b3487eb856fedf6",
    "records/curation/development-reference-batch-02-validation/attempt-01/image.json": "sha256:7ea36c8ffd06de661b1d4e63d68a3476ab158b884220711665a8d9a35bc7cef1",
    "records/curation/development-reference-batch-02-validation/attempt-01/plan.json": "sha256:2b784733f5485f3d7ac43857cad8a736325b6b09cb81ee98fc11c78877c688cb",
    "records/curation/development-reference-batch-02-validation/attempt-01/runtime.json": "sha256:1e4bae966c5c85a4571826e7e51f8ac8ead44da38885a08302ff6166e21919bf",
    "records/curation/development-reference-batch-02-validation/build-plan.json": "sha256:21fc76dd01eae970b816c9bf4b9ceb213bfb7c6d75acae9f009276d940320672",
    "records/curation/development-reference-batch-02-validation/execution-plan.json": "sha256:e23de1ec3226a0cc6c48f1a1252156f46555fb4edb16df58041b97e0124107a0",
    "records/curation/development-reference-batch-02-validation/image.json": "sha256:7ea36c8ffd06de661b1d4e63d68a3476ab158b884220711665a8d9a35bc7cef1",
}


def batch04_expected_artifacts(root: Path = ROOT) -> dict[str, bytes]:
    """Recompute only the nine inactive plans from eighteen pinned inert source blobs."""
    from scripts.curation import prepare_reference_batch04 as preparation

    if not (root / preparation.RECORDS).exists():
        return {}
    plan, expected = preparation.prepared(root)
    expected[f"{preparation.RECORDS}/plan.json"] = preparation.encoded(plan)
    return expected


def verified_batch04_finding(
    name: str, entry: dict[str, Any], root: Path = ROOT, expected: dict[str, bytes] | None = None
) -> bool:
    """Bind finite batch04 identities to exact structured fields, never arbitrary hashes."""
    from scripts.curation import prepare_reference_batch04 as preparation

    allowed_plans = {
        f"{preparation.RECORDS}/plan.json",
        *(f"{preparation.RECORDS}/plans/mbpp-{task}.json" for task in preparation.TASKS),
    }
    if entry.get("type") != "Hex High Entropy String" or name not in {preparation.DRIVER, *allowed_plans}:
        return False
    try:
        expected = batch04_expected_artifacts(root) if expected is None else expected
        if not expected:
            return False
        raw = preparation.read(name, root)
        text = raw.decode()
        lines = text.splitlines()
        line = entry.get("line_number")
        if type(line) is not int or not 1 <= line <= len(lines):
            return False
        permitted: dict[int, str] = {}
        if name == preparation.DRIVER:
            # These are authored provenance constants, not research Python. Read the
            # fixed JSON-shaped literal block as data; do not parse Python with AST.
            start = lines.index("SOURCE_IDENTITIES = {")
            end = lines.index("}", start)
            block = "\n".join(["{"] + lines[start + 1 : end + 1])
            identities = json.loads(re.sub(r",(\s*})", r"\1", block), object_pairs_hook=unique_json_object)
            if identities != preparation.SOURCE_IDENTITIES:
                return False
            for task in preparation.TASKS:
                preparation.sources(task, root)
            for index in range(start + 1, end):
                match = re.fullmatch(
                    r'        "(?:sha256|git_blob)": "(?:sha256:)?([0-9a-f]{40}|[0-9a-f]{64})",', lines[index]
                )
                if match:
                    value = match[1]
                    if text.count(value) != 1:
                        return False
                    permitted[index + 1] = value
            commit_line = f'COMMIT = "{preparation.COMMIT}"'
            if text.count(preparation.COMMIT) != 1 or lines.count(commit_line) != 1:
                return False
            permitted[lines.index(commit_line) + 1] = preparation.COMMIT
        else:
            if raw != expected[name]:
                return False
            record = json.loads(raw, object_pairs_hook=unique_json_object)
            # Mark only exact provenance/checksum fields in the deterministic plan.
            marked = copy.deepcopy(record)
            if name.endswith("/plan.json"):
                marked["candidate_commit"] = None
                for row in marked["plans"]:
                    row["plan_sha256"] = None
            else:
                for source in marked["provenance"].values():
                    for key in ("commit", "sha256", "git_blob"):
                        source[key] = None
                for key in ("proposal_sha256", "upstream_cases_sha256", "reference_sha256"):
                    marked[key] = None
                for row in marked["schedule"]:
                    row["suite_sha256"] = None
            marked_lines = preparation.encoded(marked).decode().splitlines()
            for index, (before, after) in enumerate(zip(lines, marked_lines, strict=True), 1):
                if before != after:
                    match = re.fullmatch(
                        r'\s*"[a-z_0-9]+": "(?:sha256:)?([0-9a-f]{40}|[0-9a-f]{64})",?', before
                    )
                    if match:
                        permitted[index] = match[1]
        value = permitted.get(line)
        return value is not None and entry.get("hashed_secret") == hashlib.sha1(value.encode()).hexdigest()
    except (OSError, UnicodeError, ValueError, KeyError, TypeError, RecursionError):
        return False


# Exact outer receipts independently reconciled by reviewer session b245445d.
# These bind the one retained attempt, never caller-provided runtime identities.
BATCH04_QUALIFICATION_RECEIPTS = {
    "probe.json": "2c0c42acb4481acbe075c9bc6eea7dbf4bba1e63717a2b40796a25393a6e5d23",  # pragma: allowlist secret
    "request-45.json": "fef4488c373792ddc911c1c72460cc03f1107df5576f70d33755159c217aa4bc",  # pragma: allowlist secret
    "runtime.json": "cd6515805bded633118b4a0cb2a82a687eb130b78dfee85407857ac417c861f6",  # pragma: allowlist secret
    "summary.json": "a0382d88fb3bbace9c6a43f7851588057ffa4d8aa2a455778785e3bbf3fa9a35",  # pragma: allowlist secret
}


def batch04_qualification_expected(root: Path = ROOT) -> dict[str, bytes]:
    """Keep completed qualification identities bound to their exact archived tooling."""
    from scripts.curation import development_small_batch01 as small

    if (ROOT / small.RECORDS / "prior-tooling.tar.gz").exists():
        with small.historical_verification():
            return _batch04_qualification_expected(root)
    return _batch04_qualification_expected(root)


def _batch04_qualification_expected(root: Path = ROOT) -> dict[str, bytes]:
    """Reconcile fixed archived receipts as inert data, without launching or parsing Python."""
    from datetime import datetime

    from scripts.curation import qualify_reference_batch04 as q
    from src.test_anchoring.execution.contract import Observation
    from src.test_anchoring.execution.docker_probe import verify_probe
    from src.test_anchoring.execution.framing import frame_request
    from src.test_anchoring.execution.preparation import ExecutionRequest
    from src.test_anchoring.execution.restricted_report import report_evidence

    def read(name: str) -> bytes:
        relative = Path(name)
        if any((root / part).is_symlink() for part in (relative, *relative.parents)):
            raise ValueError("qualification archive contains a symlink")
        return batch02_bytes(root, name)

    directory = f"{q.RECORDS}/attempt-01"
    if not (root / directory).exists():
        return {}
    plan, _ = q.verified_plan()
    manifest = json.loads(q.verified_build()[f"{q.RECORDS}/image.json"])
    names = tuple(BATCH04_QUALIFICATION_RECEIPTS)
    files = {f"{directory}/{name}": read(f"{directory}/{name}") for name in names}
    if any(
        hashlib.sha256(files[f"{directory}/{name}"]).hexdigest() != identity
        for name, identity in BATCH04_QUALIFICATION_RECEIPTS.items()
    ):
        raise ValueError("qualification archive differs from independently reviewed receipts")
    probe, receipt, runtime, summary = (
        json.loads(files[f"{directory}/{name}"], object_pairs_hook=unique_json_object) for name in names
    )
    request = ExecutionRequest(
        read(plan["qualification"]["suite_path"]),
        read(plan["qualification"]["reference_path"]),
    )
    keys = {
        "case",
        "execution_enabled",
        "boundary_verified",
        "cleanup_confirmed",
        "image_id",
        "container_name",
        "run_id",
        "container_id",
        "configuration_verified",
        "elapsed_seconds",
        "outer_state",
        "capture",
        "raw_output",
        "raw_output_encoding",
        "output_sha256",
        "active_at_stop",
        "removal_response_uncertain",
    }
    endpoints = []
    for row, is_request in ((probe, False), (receipt, True)):
        if set(row) != keys | ({"outcome"} if is_request else set()):
            raise ValueError("qualification receipt fields differ")
        size = len(frame_request(request)) if is_request else 0
        expected_capture = dict(
            returncode=0,
            timed_out=False,
            overflow=False,
            input_requested=size,
            input_written=size,
            input_complete=True,
            input_error=None,
            client_reaped=True,
        )
        if row["capture"] != expected_capture or any(
            type(row["capture"][k]) is not type(v) for k, v in expected_capture.items()
        ):
            raise ValueError("qualification capture is incomplete")
        if (
            any(
                row[key] is not True
                for key in ("boundary_verified", "cleanup_confirmed", "configuration_verified")
            )
            or row["active_at_stop"] is not False
            or row["removal_response_uncertain"] is not False
        ):
            raise ValueError("qualification containment or cleanup unresolved")
        if (
            row["execution_enabled"] is not is_request
            or row["case"] != ("request" if is_request else "probe")
            or row["image_id"] != manifest["image_id"]
        ):
            raise ValueError("qualification case or image differs")
        if (
            not re.fullmatch(r"[0-9a-f]{64}", row["container_id"])
            or not re.fullmatch(r"[0-9a-f]{32}", row["run_id"])
            or row["container_name"] != "course-t002-" + row["run_id"]
        ):
            raise ValueError("qualification container identity differs")
        elapsed, state = row["elapsed_seconds"], row["outer_state"]
        expected_state = dict(
            Status="exited",
            Running=False,
            Paused=False,
            Restarting=False,
            OOMKilled=False,
            Dead=False,
            Pid=0,
            ExitCode=0,
            Error="",
        )
        if set(state) != set(expected_state) | {"StartedAt", "FinishedAt"} or any(
            type(state[k]) is not type(v) or state[k] != v for k, v in expected_state.items()
        ):
            raise ValueError("qualification daemon completion differs")
        started, finished = (datetime.fromisoformat(state[key]) for key in ("StartedAt", "FinishedAt"))
        if (
            type(elapsed) not in (int, float)
            or not 0 <= elapsed <= 10
            or not 0 <= (finished - started).total_seconds() <= 10
        ):
            raise ValueError("qualification deadline differs")
        endpoints.append((started, finished))
        output = row["raw_output"].encode("latin-1")
        if (
            row["raw_output_encoding"] != "latin-1"
            or len(output) > 65536
            or hashlib.sha256(output).hexdigest() != row["output_sha256"]
        ):
            raise ValueError("qualification raw output differs")
    if (
        probe["container_id"] == receipt["container_id"]
        or probe["run_id"] == receipt["run_id"]
        or endpoints[0][1] > endpoints[1][0]
    ):
        raise ValueError("qualification was not serial and distinct")
    verify_probe(json.loads(probe["raw_output"], object_pairs_hook=unique_json_object))
    provenance = dict(
        backend="authorized restricted request",
        image_id=manifest["image_id"],
        profile_sha256=manifest["profile_sha256"],
        container_id=receipt["container_id"],
    )
    outer = Observation(
        hashlib.sha256(request.suite).hexdigest(),
        hashlib.sha256(request.implementation).hexdigest(),
        provenance,
        boundary_verified=True,
        fresh_environment=True,
        cleanup_confirmed=True,
        outer_observer_healthy=True,
        trusted_outer_completion=True,
        exit_code=0,
    )
    observed = report_evidence(
        receipt["raw_output"].encode("latin-1"), request, outer, transport_complete=True
    )
    if observed.to_dict() != receipt["outcome"] or not q.common.matched(
        receipt, request, ["passed", 1, 1, 0], {probe["container_id"]}
    ):
        raise ValueError("qualification outcome or strict report differs")
    expected_runtime = {
        key: manifest[key] for key in ("image_id", "inputs_sha256", "host_inputs_sha256", "profile_sha256")
    }
    if (
        set(runtime) != set(expected_runtime) | {"server_engine"}
        or any(runtime[key] != value for key, value in expected_runtime.items())
        or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", runtime["server_engine"])
    ):
        raise ValueError("qualification runtime differs")
    expected_summary = dict(
        evidence_type="one engineering resource qualification; full validation unexecuted",
        full_validation_denominators=plan["future_validation_denominators"],
        research_approval=False,
        complete=True,
        planned_original_inputs=0,
        planned_proposed_domain_inputs=0,
        planned_upstream_only_inputs=0,
        planned_separate_controls=1,
        planned_requests=1,
        planned_distinct_cleaned_containers=2,
        confirmed_distinct_cleaned_containers=2,
        probe_started=True,
        probe_retained=True,
        retained_requests=1,
        started_requests=1,
        unstarted_requests=0,
        unretained_requests=0,
        shared_services_unchanged=True,
        prepared_evidence_unchanged=True,
        reason=None,
    )
    if files[f"{directory}/summary.json"] != q.common.encoded(expected_summary):
        raise ValueError("qualification summary or denominators differ")
    for name, value in zip(names, (probe, receipt, runtime, summary), strict=True):
        if files[f"{directory}/{name}"] != q.common.encoded(value):
            raise ValueError("qualification archive is not canonical")
    result = dict(
        version=1,
        task="T057",
        evidence_type="One completed engineering qualification; full 143-request validation unexecuted",
        qualification_plan_sha256=q.common.digest(q.baseline.read(f"{q.RECORDS}/execution-plan.json")),
        image_manifest_sha256=q.common.digest(q.baseline.read(f"{q.RECORDS}/image.json")),
        driver_sha256=plan["driver_sha256"],
        qualification=plan["qualification"],
        raw_receipts_sha256={name: q.common.digest(raw) for name, raw in files.items()},
        complete=True,
        research_approval=False,
        full_validation_authorized=False,
        human_scientific_reviews="pending",
        repeated_exposure_disclosure="A later full validation must disclose this prior execution of the unchanged Mbpp/389 local 45/global 69 control; the 143 original requests remain unexecuted.",
        private_evidence_directory=str(q.PRIVATE_RECORDS / "qualification-attempt-01"),
    )
    files[f"{q.RECORDS}/result.json"] = q.common.encoded(result)
    return files


def batch04_admission_expected(root: Path = ROOT) -> dict[str, bytes]:
    """Keep completed qualification identities bound to their exact archived tooling."""
    from scripts.curation import development_small_batch01 as small

    if root == ROOT and (root / small.RECORDS / "prior-tooling.tar.gz").exists():
        with small.historical_verification():
            return _batch04_admission_expected(root)
    return _batch04_admission_expected(root)


def _batch04_admission_expected(root: Path = ROOT) -> dict[str, bytes]:
    """Recompute T057's fixed byte/data plans and independently bound history."""
    from scripts.curation import qualify_reference_batch04 as qualification
    from scripts.curation import reference_batch04_admission as admission

    if root != ROOT or not (root / admission.RECORDS).exists():
        return {}
    _, expected = admission.verified_master()
    expected[f"{admission.RECORDS}/plan.json"] = admission.preparation.encoded(admission.admission_plan())
    expected["config/sandbox/implementation-registry.json"] = admission.enrolled_registry()
    expected["config/sandbox/reusable-image.json"] = expected[
        f"{admission.RECORDS}/reusable-image-before.json"
    ]
    expected[f"{qualification.RECORDS}/execution-plan.json"] = qualification.common.encoded(
        qualification.inputs()[0]
    )
    expected.update(qualification.verified_build())
    qualified = batch04_qualification_expected(root)
    expected.update(qualified)
    if qualified:
        expected["config/sandbox/reusable-image.json"] = expected[f"{qualification.RECORDS}/image.json"]
    return expected


def verified_batch04_admission_finding(
    name: str, entry: dict[str, Any], root: Path = ROOT, expected: dict[str, bytes] | None = None
) -> bool:
    """Exact recomputed fields and authored constant tables; no path/hash blanket."""
    from scripts.curation import qualify_reference_batch04 as qualification
    from scripts.curation import reference_batch04_admission as admission

    module = "src/test_anchoring/execution/curation_types.py"
    verifier = "scripts/curation/reference_batch04_admission.py"
    allowed = {
        module,
        verifier,
        qualification.DRIVER,
        "config/sandbox/implementation-registry.json",
        "config/sandbox/reusable-image.json",
        "scripts/pilot/assess_amended.py",
        f"{admission.RECORDS}/historical-records.json",
        *(
            f"records/curation/development-reference-batch-03-validation/{path}"
            for path in (
                "attempt-01/image.json",
                "attempt-01/plan.json",
                "attempt-01/runtime.json",
                "build-plan.json",
                "execution-plan.json",
                "image.json",
            )
        ),
        f"{admission.RECORDS}/plan.json",
        f"{qualification.RECORDS}/execution-plan.json",
        f"{qualification.RECORDS}/result.json",
        *(f"{qualification.RECORDS}/attempt-01/{name}" for name in BATCH04_QUALIFICATION_RECEIPTS),
        *(
            f"{qualification.RECORDS}/{path}"
            for path in ("build-plan.json", "build-01.json", "build-output.txt", "image.json")
        ),
        *(f"{admission.RECORDS}/{path}" for path in admission.HISTORY),
    }
    keyword_warning = (
        entry.get("type") == "Secret Keyword" and name == f"{qualification.RECORDS}/build-output.txt"
    )
    if (entry.get("type") != "Hex High Entropy String" and not keyword_warning) or name not in allowed:
        return False
    try:
        expected = batch04_admission_expected(root) if expected is None else expected
        if not expected:
            return False
        relative = Path(name)
        if any((root / part).is_symlink() for part in (relative, *relative.parents)):
            return False
        raw = batch02_bytes(root, name)
        lines = raw.decode().splitlines()
        line = entry.get("line_number")
        if type(line) is not int or not 1 <= line <= len(lines):
            return False
        mutable = {
            "config/sandbox/implementation-registry.json",
            "config/sandbox/reusable-image.json",
            f"{admission.RECORDS}/plan.json",
            f"{qualification.RECORDS}/execution-plan.json",
        }
        for path, material in expected.items():
            if path not in mutable and batch02_bytes(root, path) != material:
                return False
        permitted: dict[int, str] = {}
        if name == "scripts/pilot/assess_amended.py":
            source = "config/sandbox/implementation-registry.json"
            digest = hashlib.sha256(expected[f"{admission.RECORDS}/registry-before.json"]).hexdigest()
            assignments = [
                node
                for node in ast.parse(raw).body
                if isinstance(node, ast.Assign)
                and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id == "RUNTIME"
            ]
            if len(assignments) != 1:
                return False
            runtime = ast.literal_eval(assignments[0].value)
            if type(runtime) is not dict or runtime.get(source) != digest or raw.decode().count(digest) != 1:
                return False
            if (
                not assignments[0].lineno < line <= (assignments[0].end_lineno or 0)
                or lines[line - 1] != f'    "{source}": "{digest}",'
            ):
                return False
            permitted[line] = digest
        elif name in {module, verifier, qualification.DRIVER}:
            # These are authored infrastructure modules, never research Python.
            tree = ast.parse(raw)
            if name == module:
                nodes = [
                    n
                    for n in tree.body
                    if isinstance(n, ast.AnnAssign)
                    and isinstance(n.target, ast.Name)
                    and n.target.id == "BATCH04_AUTHORIZATIONS"
                ]
                master = json.loads(expected[f"{admission.preparation.RECORDS}/plan.json"])
                plans = [json.loads(expected[row["plan_path"]]) for row in master["plans"]]
                pairs = tuple(
                    (
                        plan["reference_sha256"][7:],
                        plan["entry_point"],
                        tuple(row["suite_sha256"][7:] for row in plan["schedule"]),
                    )
                    for plan in plans
                )
                if len(nodes) != 1 or nodes[0].value is None or ast.literal_eval(nodes[0].value) != pairs:
                    return False
                candidates = list(ast.walk(nodes[0].value))
            elif name == verifier:
                identities = {
                    "MASTER": admission.MASTER,
                    "PREPARATION_COMMIT": admission.PREPARATION_COMMIT,
                    "HISTORY": admission.HISTORY,
                    "HISTORICAL_RECORDS_SHA256": admission.HISTORICAL_RECORDS_SHA256,
                }
                assignments = [
                    n
                    for n in tree.body
                    if isinstance(n, ast.Assign)
                    and len(n.targets) == 1
                    and isinstance(n.targets[0], ast.Name)
                    and n.targets[0].id in identities
                ]
                if len(assignments) != len(identities):
                    return False
                for assignment in assignments:
                    assert isinstance(assignment.targets[0], ast.Name)
                    if ast.literal_eval(assignment.value) != identities[assignment.targets[0].id]:
                        return False
                candidates = [child for assignment in assignments for child in ast.walk(assignment.value)]
            else:
                fixed = admission.schedule()[69]
                allowed_values = {fixed["suite_sha256"], fixed["implementation_sha256"]}
                candidates = [
                    n
                    for n in ast.walk(tree)
                    if isinstance(n, ast.Constant) and type(n.value) is str and n.value in allowed_values
                ]
                if len(candidates) != 2:
                    return False
                identities = {
                    "BUILT_PLAN_SHA256": qualification.common.digest(
                        expected[f"{qualification.RECORDS}/build-plan.json"]
                    ),
                    "BUILD_EVIDENCE_SHA256": qualification.common.digest(
                        expected[f"{qualification.RECORDS}/build-01.json"]
                    ),
                }
                assignments = [
                    node
                    for node in tree.body
                    if isinstance(node, ast.Assign)
                    and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Name)
                    and node.targets[0].id in identities
                ]
                if len(assignments) != len(identities):
                    return False
                for assignment in assignments:
                    assert isinstance(assignment.targets[0], ast.Name)
                    if ast.literal_eval(assignment.value) != identities[assignment.targets[0].id]:
                        return False
                    candidates.extend(ast.walk(assignment.value))
            text = raw.decode()
            for node in candidates:
                if isinstance(node, ast.Constant) and type(node.value) is str:
                    value = node.value.removeprefix("sha256:").removeprefix("git:")
                    if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value):
                        if text.count(value) != 1 or node.lineno in permitted:
                            return False
                        permitted[node.lineno] = value
        else:
            if raw != expected[name]:
                return False
            if name == f"{qualification.RECORDS}/build-output.txt":
                if keyword_warning:
                    warning = '\x1b[0m - SecretsUsedInArgOrEnv: Do not use ARG or ENV instructions for sensitive data (ENV "GPG_KEY") (line 8)'
                    detected_fragment = "Do not use ARG or ENV instructions for sensitive data (ENV " + "\\"
                    return (
                        lines[line - 1] == warning
                        and entry.get("hashed_secret") == hashlib.sha1(detected_fragment.encode()).hexdigest()
                    )
                image = json.loads(expected[f"{qualification.RECORDS}/image.json"])
                log_identities = {qualification.BASE_IMAGE.rsplit("sha256:", 1)[1], image["image_id"][7:]}
                for index, text in enumerate(lines, 1):
                    matches = re.findall(r"(?<![a-z0-9])[0-9a-f]{64}(?![a-z0-9])", text)
                    if len(matches) == 1 and matches[0] in log_identities:
                        permitted[index] = matches[0]
            elif name.endswith(".py.txt"):
                # Whole bytes are independently hash-bound. Read only literal
                # digest lines inside the three prior authorization table blocks.
                active = False
                for index, text in enumerate(lines, 1):
                    if text.startswith(
                        ("AUTHORIZATIONS:", "BATCH02_AUTHORIZATIONS:", "BATCH03_AUTHORIZATIONS:")
                    ):
                        active = True
                    elif text == ")":
                        active = False
                    elif active:
                        match = re.fullmatch(r'\s*"([0-9a-f]{64})",', text)
                        if match:
                            permitted[index] = match[1]
            else:
                record = json.loads(raw, object_pairs_hook=unique_json_object)
                marked = copy.deepcopy(record)
                fields = {
                    "preparation_commit",
                    "preparation_master_sha256",
                    "preparation_plan_sha256",
                    "admission_plan_sha256",
                    "baseline_verifier_sha256",
                    "driver_sha256",
                    "build_operator_sha256",
                    "implementation_sha256",
                    "suite_sha256",
                    "image_id",
                    "profile_sha256",
                    "image_manifest_sha256",
                    "candidate_commit",
                    "plan_sha256",
                    "source_commit",
                    "build_plan_sha256",
                    "qualification_plan_sha256",
                    "container_id",
                    "run_id",
                    "output_sha256",
                    "build_output_sha256",
                    "Id",
                }

                def mark(value: Any, parent: str = "") -> None:
                    if type(value) is dict:
                        for key, child in value.items():
                            if key in fields or parent in {
                                "history",
                                "files",
                                "inputs_sha256",
                                "host_inputs_sha256",
                                "raw_receipts_sha256",
                            }:
                                if type(child) is str and re.fullmatch(
                                    r"(?:sha256:|git:)?(?:[0-9a-f]{40}|[0-9a-f]{64})", child
                                ):
                                    value[key] = None
                                    continue
                            mark(child, key)
                    elif type(value) is list:
                        for child in value:
                            mark(child, parent)

                mark(marked)
                if name in {
                    f"{qualification.RECORDS}/execution-plan.json",
                    f"{qualification.RECORDS}/build-plan.json",
                }:
                    marked["build_operator_command"][6] = None
                rendered = admission.preparation.encoded(marked).decode().splitlines()
                for index, (before, after) in enumerate(zip(lines, rendered, strict=True), 1):
                    if before != after:
                        match = re.fullmatch(
                            r'\s*(?:"[^"]+": )?"(?:sha256:|git:)?([0-9a-f]{40}|[0-9a-f]{64})",?', before
                        )
                        if match:
                            permitted[index] = match[1]
        allowed_value = permitted.get(line)
        return (
            allowed_value is not None
            and entry.get("hashed_secret") == hashlib.sha1(allowed_value.encode()).hexdigest()
        )
    except (OSError, UnicodeError, ValueError, KeyError, TypeError, SyntaxError, RecursionError):
        return False


def batch03_expected_artifacts(root: Path = ROOT) -> dict[str, bytes]:
    """Recompute finite batch03 suites and proposed registry from four pinned sources."""
    from scripts.curation import prepare_reference_batch03 as preparation
    from scripts.curation import reference_batch02_baseline as baseline

    if not (root / preparation.RECORDS).exists():
        return {}
    expected: dict[str, bytes] = {}
    for name, identity in preparation.SOURCE_DIGESTS.items():
        path = f"{preparation.RECORDS}/sources/{name}"
        raw = batch02_bytes(root, path)
        if preparation.common.digest(raw) != identity:
            raise ValueError("batch03 pinned source differs")
        expected[path] = raw
    # The completed T036 subset is independently anchored to its immutable T035
    # master. Never accept new registry entries merely because a manifest lists them.
    expected[BATCH03_REGISTRY_BEFORE] = baseline.subset_registry()
    registry = preparation.common.json_value(expected[BATCH03_REGISTRY_BEFORE])
    for task in preparation.TASKS:
        source = preparation.common.json_value(
            expected[f"{preparation.RECORDS}/sources/mbpp-{task}-upstream.json"]
        )
        packet = preparation.common.json_value(
            expected[f"{preparation.RECORDS}/sources/mbpp-{task}-reference-review.json"]
        )
        reference = source["canonical_solution"].encode()
        expected[f"{preparation.FIXTURES}/mbpp-{task}-reference.py.txt"] = reference
        registry["entries"].append(
            {
                "implementation_sha256": hashlib.sha256(reference).hexdigest(),
                "public_functions": [preparation.PUBLIC[task]],
            }
        )
        originals: list[dict[str, Any]] = []
        for origin in ("base", "plus"):
            for index, args in enumerate(source[f"{origin}_input"]):
                originals.append(preparation.case_record(task, args, origin, index, len(originals)))
        controls = [
            preparation.case_record(task, check["args"], "control", index, None)
            for index, check in enumerate(packet["hand_derived_checks"])
        ]
        batches = [originals[start : start + 10] for start in range(0, len(originals), 10)]
        batches.extend(controls[start : start + 10] for start in range(0, len(controls), 10))
        for index, batch in enumerate(batches):
            expected[f"{preparation.FIXTURES}/mbpp-{task}-suite-{index:02d}.py.txt"] = preparation.suite(
                task, batch
            )
    proposal = preparation.common.encoded(registry)
    expected[f"{preparation.RECORDS}/proposed-registry.json"] = proposal
    expected["config/sandbox/implementation-registry.json"] = proposal
    return expected


def verified_batch03_finding(
    name: str, entry: dict[str, Any], root: Path = ROOT, expected: dict[str, bytes] | None = None
) -> bool:
    """Bind finite pair, registry and request-outcome hashes to verified source bytes."""
    from scripts.curation import prepare_reference_batch03 as preparation

    if entry.get("type") != "Hex High Entropy String" or name not in {
        "src/test_anchoring/execution/curation_types.py",
        "config/sandbox/implementation-registry.json",
        BATCH03_REGISTRY_BEFORE,
        f"{preparation.RECORDS}/proposed-registry.json",
        *BATCH03_REQUEST_RECEIPTS,
    }:
        return False
    try:
        expected = batch03_expected_artifacts(root) if expected is None else expected
        if not expected:
            return False
        raw = batch02_bytes(root, name)
        text = raw.decode()
        lines = text.splitlines()
        line = entry.get("line_number")
        if type(line) is not int or not 1 <= line <= len(lines):
            return False
        value: str | None = None
        if name.endswith("curation_types.py"):
            assignments = [
                node
                for node in ast.parse(raw).body
                if isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Name)
                and node.target.id == "BATCH03_AUTHORIZATIONS"
            ]
            if len(assignments) != 1 or assignments[0].value is None:
                return False
            table = assignments[0].value
            pairs = tuple(
                (
                    hashlib.sha256(
                        expected[f"{preparation.FIXTURES}/mbpp-{task}-reference.py.txt"]
                    ).hexdigest(),
                    preparation.PUBLIC[task],
                    tuple(
                        hashlib.sha256(content).hexdigest()
                        for path, content in sorted(expected.items())
                        if path.startswith(f"{preparation.FIXTURES}/mbpp-{task}-suite-")
                    ),
                )
                for task in preparation.TASKS
            )
            if ast.literal_eval(table) != pairs:
                return False
            values = [
                node.value
                for node in ast.walk(table)
                if isinstance(node, ast.Constant)
                and type(node.value) is str
                and node.lineno == line
                and re.fullmatch(r"[0-9a-f]{64}", node.value)
            ]
            if len(values) != 1:
                return False
            value = values[0]
        elif name in BATCH03_REQUEST_RECEIPTS:
            from scripts.curation import reference_batch03_baseline as baseline

            master_raw = batch02_bytes(root, f"{preparation.RECORDS}/plan.json")
            if preparation.common.digest(master_raw) != baseline.MASTER:
                return False
            master = json.loads(master_raw, object_pairs_hook=unique_json_object)
            row = master["schedule"][BATCH03_REQUEST_RECEIPTS[name]]
            record = json.loads(text, object_pairs_hook=unique_json_object)
            canonical = json.dumps(record, indent=2, allow_nan=False)
            if (
                text not in {canonical, canonical + "\n"}
                or type(record) is not dict
                or type(record.get("outcome")) is not dict
            ):
                return False
            outcome = record["outcome"]
            fragment = '  "outcome": ' + json.dumps(outcome, indent=2).replace("\n", "\n  ")
            start = canonical.find(fragment)
            first_line = canonical[:start].count("\n") + 1
            if start < 0 or not first_line < line < first_line + len(fragment.splitlines()) - 1:
                return False
            for field, path_key in (
                ("suite_sha256", "suite_path"),
                ("implementation_sha256", "reference_path"),
            ):
                material = batch02_bytes(root, row[path_key])
                digest = hashlib.sha256(material).hexdigest()
                if material != expected[row[path_key]] or row[field] != "sha256:" + digest:
                    return False
                if outcome.get(field) != digest:
                    return False
                if re.fullmatch(rf'    "{field}": "{digest}",?', lines[line - 1]):
                    value = digest
        else:
            if raw != expected[name]:
                return False
            match = re.fullmatch(r'      "implementation_sha256": "([0-9a-f]{64})",?', lines[line - 1])
            if match is None:
                return False
            value = match[1]
        return type(value) is str and entry.get("hashed_secret") == hashlib.sha1(value.encode()).hexdigest()
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, SyntaxError, RecursionError):
        return False


def verified_batch03_history_finding(name: str, entry: dict[str, Any], root: Path = ROOT) -> bool:
    """Bind old admission and registry hashes to exact fields in pinned old records."""
    if name not in BATCH03_HISTORICAL_FILES or entry.get("type") != "Hex High Entropy String":
        return False
    try:
        raw = batch02_bytes(root, name)
        if "sha256:" + hashlib.sha256(raw).hexdigest() != BATCH03_HISTORICAL_FILES[name]:
            return False
        record = json.loads(raw, object_pairs_hook=unique_json_object)
        lines = raw.decode().splitlines()
        line = entry.get("line_number")
        if type(line) is not int or not 1 <= line <= len(lines):
            return False
        match = re.fullmatch(r'    "([^\"]+)": "([0-9a-f]{64})",?', lines[line - 1])
        if match is None:
            return False
        module = match[1]
        if module == "src/test_anchoring/execution/curation_types.py":
            archive = batch02_bytes(root, BATCH03_HISTORY)
            if "sha256:" + hashlib.sha256(archive).hexdigest() != BATCH03_HISTORY_IDENTITY:
                return False
            sources = json.loads(archive, object_pairs_hook=unique_json_object)["sources"]
            if set(sources) != {module}:
                return False
            material = sources[module].encode()
        elif module == "config/sandbox/implementation-registry.json":
            from scripts.curation import reference_batch02_baseline as baseline

            material = batch02_bytes(root, BATCH03_REGISTRY_BEFORE)
            if material != baseline.subset_registry():
                return False
        else:
            return False
        digest = hashlib.sha256(material).hexdigest()
        return (
            record["inputs_sha256"][module] == digest == match[2]
            and entry.get("hashed_secret") == hashlib.sha1(digest.encode()).hexdigest()
        )
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, RecursionError):
        return False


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


def evaluation_expected_findings(root: Path) -> dict[str, tuple[str, set[str]]]:
    """Bind this fixed 100-record handoff and its explicitly retained draft history."""
    from scripts.curation import evaluation_materials as evaluation

    base = "records/curation/evaluation-v1"
    if not (root / base / "materials-v1.json").exists():
        return {}
    result: dict[str, tuple[str, set[str]]] = {}
    captured: dict[str, bytes] = {}

    def bound_document(name: str, expected: str) -> Any:
        if name not in captured:
            captured[name] = evaluation.read(root, name)
        raw = captured[name]
        if evaluation.sha(raw) != expected:
            raise ValueError("frozen evaluation metadata bytes differ")
        return evaluation.decode(raw)

    try:
        # Independently reviewed ed1cfce packet, not a general inventory exemption.
        fixed = {
            "materials-v1.json": "sha256:b7797c0eb700e811b5669fd572af3c5b2a066144fad6288e91ec9463aa3c2580",
            "preinspection-method.json": "sha256:0b47aba0ed4ba22cbafa086bc88882d9eeee28b9da6bed4a65382197cb2b7bce",
            "exposure.json": "sha256:2cde557e0e5597db1ee28962a581052982ca9b844bc4b3de9b708b2d2d2d1417",
            "scientific-choices.json": "sha256:3a29b9eec9f21355fc4e8c630031792b0d273c6ae846387a62d0d005e5076e55",
            "draft-corrections.json": "sha256:60b954ffc7b89ac823955da9ac63b4bac81c93b0679b1336e8d7862772b2910a",
        }
        documents = {name: bound_document(f"{base}/{name}", expected) for name, expected in fixed.items()}
        actual = documents["materials-v1.json"]
        freeze_name = f"{base}/preinspection-freeze.json"
        bound_document(freeze_name, "sha256:729e73942c5cb165e9c8baa2c000583a7ad5d8f0bfa18e18efce2cde1ba5f0b6")
        metadata_fields = {
            "preinspection-method.json": {
                "upstream_commit",
                "compressed_asset_sha256",
                "id_inventory_canonical_sha256",
                "proposal_pdf_sha256",
                "T011_head",
                "candidate_order_sha256",
                "decisions_sha256",
                "development_selector_sha256",
                "candidate_order_canonical_sha256",
                "config_secondary_sha256",
                "revision",
                "prompt_sha256",
            },
            "exposure.json": {"commit"},
            "scientific-choices.json": {"revision", "prompt_sha256"},
        }
        for name, fields in metadata_fields.items():
            relative = f"{base}/{name}"
            result[relative] = (fixed[name], fields)
        for row in actual["materials"]:
            result[row["record"]["path"]] = (row["record"]["sha256"], {"asset_sha256"})

        def retained_drafts(value: Any) -> None:
            if type(value) is dict:
                name, expected = value.get("path"), value.get("sha256")
                if (
                    type(name) is str
                    and name.startswith(f"{base}/superseded/mbpp-")
                    and type(expected) is str
                    and name.endswith(".json")
                ):
                    record = bound_document(name, expected)
                    if "evaluator" in record:
                        result[name] = (expected, {"asset_sha256"})
                for child in value.values():
                    retained_drafts(child)
            elif type(value) is list:
                for child in value:
                    retained_drafts(child)

        retained_drafts(documents["draft-corrections.json"])
        # This exact independently accepted receipt is historical public metadata,
        # not a general exemption for commit-shaped strings in review documents.
        review_name = f"{base}/resource-eligibility-review.json"
        review_sha = "sha256:53dbe77534c6546c2f21f235f0312257240f4f333b9e47fc8b855d6d8e05539f"
        bound_document(review_name, review_sha)
        result[review_name] = (
            review_sha,
            {
                "head_observed_at_receipt",
                "examined_commits",
                "method_original_commit",
                "affirmative_freeze_commit",
            },
        )
        static_review_name = f"{base}/static-material-review-v1.json"
        static_review_sha = "sha256:f90c162f7c52c685f47a7164b09afacace464cbada4d3a99cb259d01c72c2c6e"
        bound_document(static_review_name, static_review_sha)
        result[static_review_name] = (static_review_sha, {"reviewed_head"})
        history_name = f"{base}/historical-data-sources.json"
        history_sha = "sha256:7636ff65d4ad4252969ec768512906eb93b82167b4ed190e6ee4f6a6ad88585f"
        history = bound_document(history_name, history_sha)
        names = {"src/test_anchoring/data/contracts.py", "src/test_anchoring/data/domains.py"}
        image_binding = history["qualified_image_manifest"]
        if (
            history["source_commit"] != "git:50beed7554aed88050cbee77aa01cd934639ed29"
            or set(history["sources"]) != names
            or set(history["source_sha256"]) != names
            or image_binding["path"] != "records/curation/development-small-batch-01-validation/image.json"
        ):
            return {}
        image = bound_document(image_binding["path"], image_binding["sha256"])
        for name in names:
            value = hashlib.sha256(history["sources"][name].encode()).hexdigest()
            if value != history["source_sha256"][name] or value != image["inputs_sha256"][name]:
                return {}
        result[history_name] = (history_sha, names)

        repair = f"{base}/mbpp-116-repair"
        repair_records = {
            "lineage-v2.json": (
                "sha256:236b8f07ca9ab218255077813e6569af6ac207d32d96830b8838aea3891572a0",
                {"source_head"},
            ),
            "primary-v2.json": (
                "sha256:8212516ffc9e488dd47f6ae4d92bf32e336dfb2ec17b5d792c6693fdc4c85458",
                {"asset_sha256"},
            ),
        }
        for name, (expected, fields) in repair_records.items():
            path = f"{repair}/{name}"
            if (root / path).exists():
                bound_document(path, expected)
                result[path] = (expected, fields)
        return result
    except (OSError, ValueError, KeyError, TypeError, UnicodeError):
        return {}


def verified_evaluation_finding(
    name: str,
    entry: dict[str, Any],
    root: Path,
    expected: dict[str, tuple[str, set[str]]],
) -> bool:
    """Accept only one exact bound public provenance/metadata field and fingerprint."""
    from scripts.curation import evaluation_materials as evaluation

    if name not in expected or entry.get("type") != "Hex High Entropy String":
        return False
    try:
        raw = evaluation.read(root, name)
        record_sha, fields = expected[name]
        if evaluation.sha(raw) != record_sha:
            return False
        record = json.loads(raw, object_pairs_hook=unique_json_object)
        lines = raw.decode().splitlines()
        line = entry.get("line_number")
        if type(line) is not int or not 1 <= line <= len(lines):
            return False
        match = re.fullmatch(r' *"([^"\n]+)": "([a-f0-9]{40}|[a-f0-9]{64})",?', lines[line - 1])
        if match is None:
            if "examined_commits" not in fields:
                return False
            item = re.fullmatch(r' *"([a-f0-9]{40})",?', lines[line - 1])
            if item is None or item[1] not in record["examined_commits"]:
                return False
            value = item[1]
        else:
            key, value = match[1], match[2]
            if key not in fields:
                return False
            if key == "asset_sha256":
                provenance = record["evaluator"]["provenance"]
                if any(
                    provenance.get(k) != v
                    for k, v in {
                        "source_url": MBPP_ASSET_URL,
                        "version": MBPP_ASSET_VERSION,
                        "asset_sha256": MBPP_ASSET_SHA256,
                    }.items()
                ):
                    return False
                if raw.decode().count(MBPP_ASSET_SHA256) != 1:
                    return False
        return entry.get("hashed_secret") == hashlib.sha1(value.encode()).hexdigest()
    except (OSError, ValueError, KeyError, TypeError, UnicodeError):
        return False


# T056: locally reproduced twice from clean commit 87571db and pinned retained inputs.
# Independent exact-head review must reproduce the archive before trusting these
# frozen public record identities. CI verifies only these fields in these records.
ENVELOPE_RECORDS = {
    "records/pilot/development-envelope-check/package.json": "b04c417821082273ebdb0841f70374b6393d70498bb59d9989d918641a3cf08b",  # pragma: allowlist secret
    "records/pilot/development-envelope-check/approval-template.json": "a29716c2d1afba307e13f708a9e4795c0a9018133688841d3c654695275da63a",  # pragma: allowlist secret
    "records/pilot/development-envelope-check/inputs.json": "5302c498cc8899fb293baa2e926e503e47959bbeb00c280e297443ddc50b7f6d",  # pragma: allowlist secret
}


def verified_mbpp429_witness_finding(name: str, finding: dict[str, Any], root: Path = ROOT) -> bool:
    """Recognize only exact Mbpp/429 asset and implementation digest fields."""
    from config.sandbox import mbpp429_witness_entry as witness_entry
    from scripts.curation import prepare_mbpp429_witness as witness

    if name not in {witness.MATERIAL, witness.PROJECTION} or finding.get("type") != "Hex High Entropy String":
        return False
    try:
        _, projection, material, _ = witness.verified_records(root)
        if name == witness.MATERIAL:
            document = material
            marked = copy.deepcopy(document)
            provenance = document["evaluator"]["provenance"]
            if (provenance["asset_sha256"], provenance["source_url"], provenance["version"]) != (
                MBPP_ASSET_SHA256,
                MBPP_ASSET_URL,
                MBPP_ASSET_VERSION,
            ):
                return False
            marked["evaluator"]["provenance"]["asset_sha256"] = None
            markers = [(MBPP_ASSET_SHA256, marked)]
        else:
            document = projection
            evaluator = material["evaluator"]
            candidates = (evaluator["reference"], evaluator["designated_bug"]["source"])
            entries = document["registry"]["payload"]["entries"]
            markers = []
            for index, (candidate, entry) in enumerate(zip(candidates, entries, strict=True)):
                identity = hashlib.sha256(candidate.encode()).hexdigest()
                if entry["implementation_sha256"] != identity:
                    return False
                marked = copy.deepcopy(document)
                marked["registry"]["payload"]["entries"][index]["implementation_sha256"] = None
                markers.append((identity, marked))
        canonical = witness_entry.encoded(document)
        if canonical != witness_entry.read(root, name):
            return False
        lines = canonical.splitlines()
        line = finding.get("line_number")
        if type(line) is not int or not 1 <= line <= len(lines):
            return False
        return any(
            finding.get("hashed_secret") == hashlib.sha1(identity.encode()).hexdigest()
            and lines[line - 1] != witness_entry.encoded(marked).splitlines()[line - 1]
            for identity, marked in markers
        )
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, RecursionError):
        return False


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
    from scripts.curation import development_small_batch01 as small_batch

    if ROOT == small_batch.ROOT and (ROOT / small_batch.RECORDS / "prior-tooling.tar.gz").exists():
        public.update(
            hashlib.sha256(raw).hexdigest()
            for name, raw in small_batch.prior_tooling().items()
            if name.endswith(".py") or name == "config/sandbox/implementation-registry.json"
        )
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
        "requirements/inference.txt",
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
    evaluation_expected = evaluation_expected_findings(ROOT)
    batch02_expected = batch02_expected_artifacts(ROOT)
    batch03_expected = batch03_expected_artifacts(ROOT)
    batch04_expected = batch04_expected_artifacts(ROOT)
    batch04_admission_artifacts = batch04_admission_expected(ROOT)
    mbpp429_expected = mbpp429_reference_findings(ROOT)
    # A T068 finding must satisfy its own exact path/line binding, even when
    # another project's record globally recognizes the same public digest.
    mbpp429_remaining = {
        name: [
            entry
            for entry in entries
            if not verified_mbpp429_reference_finding(name, entry, mbpp429_expected)
        ]
        for name, entries in findings.items()
        if name == MBPP429_DRIVER or name.startswith(f"{MBPP429_RECORDS}/")
    }
    findings = {
        name: [
            entry
            for entry in entries
            if not (
                entry["type"] == "Hex High Entropy String" and entry["hashed_secret"] in public_fingerprints
            )
            and not verified_envelope_package_finding(name, entry, ROOT)
            and not verified_dataset_finding(name, entry, ROOT)
            and not verified_remaining_development_finding(name, entry, ROOT)
            and not verified_small_batch_runtime_finding(name, entry, ROOT)
            and not verified_source_input_finding(name, entry, ROOT)
            and not verified_review_finding(name, entry, ROOT)
            and not verified_curation_output_finding(name, entry, ROOT)
            and not verified_batch02_finding(name, entry, ROOT, batch02_expected)
            and not verified_batch02_history_finding(name, entry, ROOT)
            and not verified_batch03_finding(name, entry, ROOT, batch03_expected)
            and not verified_batch03_history_finding(name, entry, ROOT)
            and not verified_batch04_finding(name, entry, ROOT, batch04_expected)
            and not verified_batch04_admission_finding(name, entry, ROOT, batch04_admission_artifacts)
            and not verified_mbpp429_witness_finding(name, entry, ROOT)
            and not verified_evaluation_finding(name, entry, ROOT, evaluation_expected)
        ]
        for name, entries in findings.items()
        if name not in mbpp429_remaining
    }
    findings.update(mbpp429_remaining)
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
