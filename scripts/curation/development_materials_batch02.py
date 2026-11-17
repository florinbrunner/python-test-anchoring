"""Exact fifteen-task bytes and fixed image profile; never parse stored Python."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from scripts.curation import development_small_batch01 as previous
from scripts.curation import validate_mbpp4 as common
from src.test_anchoring.data.contracts import digest as material_digest
from src.test_anchoring.execution import restricted_image
from src.test_anchoring.execution.preparation import ExecutionRequest

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "records/curation/development-materials-batch-02"
TARGET = "development-materials-batch02"
MATERIALS_SHA256 = "sha256:0dfdb82cffb2fffd00cff409ce4e5b37f9cf7baa63eaadb4983550ba78b29f83"
REGISTRY_BEFORE_SHA256 = "sha256:18db2ec3234160235ef57bbd501ba53a3a87152c98660ad7f560a3c928e72b95"
SCHEMA_SHA256 = "sha256:fb2856828ce6f1958d3ef56e41eb5f6cdc3e0ee5140f79f99e2a47d7417ae9de"
HANDOFF_SHA256 = "sha256:6c17e683f3f7f4ee71853f14eedfde42a193a0b03258b3be83de2bd82c35b984"
DOCKERFILE = "config/sandbox/development-materials-batch02.Dockerfile"
ENTRYPOINT = "config/sandbox/development-materials-batch02_entry.py"
TASKS = (
    "Mbpp/567",
    "Mbpp/57",
    "Mbpp/226",
    "Mbpp/308",
    "Mbpp/554",
    "Mbpp/11",
    "Mbpp/608",
    "Mbpp/282",
    "Mbpp/389",
    "Mbpp/239",
    "Mbpp/797",
    "Mbpp/732",
    "Mbpp/284",
    "Mbpp/751",
    "Mbpp/807",
)
DEPENDENCY_BASE = {
    "image_id": "sha256:beddd96a366cef615aff2eca9c3397ad28257cee925a88cad9a6279a24add77f",
    "local_tag": "team18-development-materials-batch02-dependencies:beddd96a366cef61",
    "qualification_manifest_sha256": "sha256:225a794f615d85a6c1e758d28fd8a0e8755789612c803ad6193929e1e5c88630",
}
_BASE_SOURCE_MAP = dict(restricted_image.SOURCE_MAP)
_BASE_HOST_INPUTS = set(restricted_image.HOST_INPUTS)
_ACTIVE = False


@contextmanager
def historical_builder_verification() -> Iterator[None]:
    """QA only: replay T063's old operator identity without authorizing execution.

    The actual builder still reads its own current bytes and refuses the old
    operator hash. This changes only the historical plan's inert byte reader.
    """
    from unittest.mock import patch

    raw = read(f"{RECORDS}/prior-build-supplement.py.txt")
    if common.digest(raw) != "sha256:41d8c2904e104164683bba309bf4d3608621ec672a60c2fb04cb1dfb78f916de":
        raise ValueError("historical T063 builder differs")
    ordinary = previous.read
    with patch.object(
        previous,
        "read",
        side_effect=lambda name, root=ROOT: (
            raw if name == "scripts/curation/build_supplement.py" else ordinary(name, root)
        ),
    ):
        yield


def read(name: str) -> bytes:
    return previous.read(name, ROOT)


def materials() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    handoff_raw = read(f"{RECORDS}/qualification-handoff.json")
    if (
        common.digest(handoff_raw) != HANDOFF_SHA256
        or common.digest(read(f"{RECORDS}/schema-materials.json")) != SCHEMA_SHA256
    ):
        raise ValueError("authored handoff or fixed schema manifest differs")
    for row in common.json_value(handoff_raw)["inherited_reference_evidence"]:
        if common.digest(read(row["path"])) != row["sha256"]:
            raise ValueError("inherited original reference evidence differs")
    raw = read(f"{RECORDS}/materials.json")
    if common.digest(raw) != MATERIALS_SHA256:
        raise ValueError("fixed fifteen-material manifest differs")
    manifest = common.json_value(raw)
    if tuple(row["task_id"] for row in manifest["materials"]) != TASKS:
        raise ValueError("fixed fifteen-task order differs")
    selection = manifest["selection_freeze"]
    if common.digest(read(selection["path"])) != selection["sha256"]:
        raise ValueError("selection record differs")
    records = []
    for row in manifest["materials"]:
        path = row["material_record"]["path"]
        raw = read(path)
        record = common.json_value(raw)
        if (
            common.digest(raw) != row["material_record"]["sha256"]
            or raw != read(f"{RECORDS}/image-materials/" + Path(path).name)
            or record["reviews"] != []
            or record["public"]["task_id"] != row["task_id"]
            or "sha256:" + material_digest({k: v for k, v in record.items() if k != "reviews"})
            != row["material_sha256"]
        ):
            raise ValueError("fixed material or readonly copy differs")
        for key in ("source_record", "reference_proposal"):
            if common.digest(read(row[key]["path"])) != row[key]["sha256"]:
                raise ValueError("retained source or proposal differs")
        original = common.json_value(read(row["source_record"]["path"]))
        if original["canonical_solution"] != record["evaluator"]["reference"]:
            raise ValueError("original reference changed")
        records.append(record)
    return manifest, records


def enrolled_registry() -> bytes:
    raw = read(f"{RECORDS}/registry-before.json")
    if common.digest(raw) != REGISTRY_BEFORE_SHA256:
        raise ValueError("prior registry differs")
    registry = common.json_value(raw)
    _, records = materials()
    for record in records:
        public, evaluator = record["public"], record["evaluator"]
        interface = [public["entry_point"]]
        reference = hashlib.sha256(evaluator["reference"].encode()).hexdigest()
        if {"implementation_sha256": reference, "public_functions": interface} not in registry["entries"]:
            raise ValueError("original reference enrollment differs")
        registry["entries"].append(
            {
                "implementation_sha256": hashlib.sha256(
                    evaluator["designated_bug"]["source"].encode()
                ).hexdigest(),
                "public_functions": interface,
            }
        )
    return common.encoded(registry)


def schedule() -> tuple[list[dict[str, Any]], list[ExecutionRequest]]:
    manifest, records = materials()
    rows: list[dict[str, Any]] = []
    requests: list[ExecutionRequest] = []
    for material, record in zip(manifest["materials"], records, strict=True):
        public, evaluator = record["public"], record["evaluator"]
        witness = evaluator["witness"]
        operator = "is" if type(witness["expected"]) is bool else "=="
        arguments = ", ".join(repr(value) for value in witness["args"])
        suite = (
            f"from implementation import {public['entry_point']}\n\ndef test_witness():\n"
            f"    assert {public['entry_point']}({arguments}) {operator} {witness['expected']!r}\n"
        ).encode()
        if (
            common.digest(suite) != material["witness_suite_sha256"]
            or suite.decode() != material["witness_suite"]
        ):
            raise ValueError("authored witness suite differs")
        for role, source, expected in (
            ("reference_witness", evaluator["reference"], ["passed", 1, 1, 0]),
            ("designated_bug_witness", evaluator["designated_bug"]["source"], ["failed", 1, 0, 1]),
        ):
            request = ExecutionRequest(suite, source.encode())
            rows.append(
                {
                    "request_index": len(rows),
                    "task_id": public["task_id"],
                    "role": role,
                    "material_sha256": material["material_sha256"],
                    "record_sha256": material["material_record"]["sha256"],
                    "suite_sha256": common.digest(suite),
                    "implementation_sha256": common.digest(request.implementation),
                    "case_count": 1,
                    "expected_outcome": expected,
                }
            )
            requests.append(request)
    return rows, requests


def source_map() -> dict[str, str]:
    """One fixed additional profile; the existing T063 defaults stay unchanged."""
    mapping = dict(_BASE_SOURCE_MAP)
    mapping.pop("config/sandbox/development-small-batch01.Dockerfile")
    mapping.pop("config/sandbox/restricted_entry.py")
    mapping.pop("config/sandbox/implementation-registry.json")
    mapping.update(
        {
            DOCKERFILE: "Dockerfile",
            ENTRYPOINT: "restricted_entry.py",
            f"{RECORDS}/implementation-registry.json": "config/sandbox/implementation-registry.json",
            f"{RECORDS}/schema-materials.json": "config/development-materials-batch-02/schema-materials.json",
        }
    )
    for task in TASKS:
        name = f"{RECORDS}/image-materials/mbpp-{task.split('/')[1]}-development.json"
        mapping[name] = name.replace("records/curation/", "config/")
    return mapping


@contextmanager
def image_profile() -> Iterator[None]:
    """Select only exact T065 configuration around the existing serial tooling.

    No caller parameters or verifier replacement. Tracked defaults and historical
    manifests stay unchanged. The existing sandbox lock still serializes effects;
    nested or ambient profiles are refused and values are restored on failure.
    """
    global _ACTIVE
    from scripts.curation import build_supplement as builder

    if (
        _ACTIVE
        or restricted_image.SOURCE_MAP != _BASE_SOURCE_MAP
        or restricted_image.HOST_INPUTS != _BASE_HOST_INPUTS
    ):
        raise ValueError("another image profile is active")
    materials()
    previous.materials()
    if read(f"{RECORDS}/implementation-registry.json") != enrolled_registry():
        raise ValueError("fixed fifteen-bug registry differs")
    saved = (
        restricted_image.SOURCE_MAP,
        restricted_image.HOST_INPUTS,
        restricted_image.CACHED_DOCKERFILE,
        restricted_image.DEPENDENCY_BASE,
        builder.DEPENDENCY_BASE,
        builder.SMALL_BATCH_TAG_COMMAND,
    )
    restricted_image.SOURCE_MAP = source_map()
    restricted_image.HOST_INPUTS = _BASE_HOST_INPUTS | {
        "scripts/curation/development_materials_batch02.py",
        "scripts/curation/development_small_batch01.py",
        "scripts/curation/validate_development_materials_batch02.py",
        "scripts/curation/build_supplement.py",
    }
    restricted_image.CACHED_DOCKERFILE = DOCKERFILE
    restricted_image.DEPENDENCY_BASE = DEPENDENCY_BASE
    builder.DEPENDENCY_BASE = DEPENDENCY_BASE
    builder.SMALL_BATCH_TAG_COMMAND = [
        *builder.BUILD_COMMAND[:5],
        "image",
        "tag",
        DEPENDENCY_BASE["image_id"],
        DEPENDENCY_BASE["local_tag"],
    ]
    _ACTIVE = True
    try:
        yield
    finally:
        (
            restricted_image.SOURCE_MAP,
            restricted_image.HOST_INPUTS,
            restricted_image.CACHED_DOCKERFILE,
            restricted_image.DEPENDENCY_BASE,
            builder.DEPENDENCY_BASE,
            builder.SMALL_BATCH_TAG_COMMAND,
        ) = saved
        _ACTIVE = False
