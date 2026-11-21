"""Prepare T069's disabled exact-pair context without starting any sandbox."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from config.sandbox import mbpp429_witness_entry as entry
from src.test_anchoring.execution import implementation_registry, restricted_image
from src.test_anchoring.execution.preparation import ExecutionRequest

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "records/curation/development-materials-mbpp429"
MATERIAL = f"{RECORDS}/mbpp-429-development.json"
HANDOFF = f"{RECORDS}/qualification-handoff.json"
PROJECTION = f"{RECORDS}/{entry.PROJECTION_NAME}"
ENTRYPOINT = "config/sandbox/mbpp429_witness_entry.py"
DRIVER = "scripts/curation/prepare_mbpp429_witness.py"
_BASE_SOURCE_MAP = dict(restricted_image.SOURCE_MAP)
_CACHED_DEPENDENCY = restricted_image.DEPENDENCY_BASE.copy()
_COPY_ONLY_RECIPE = "sha256:152199ba6ec1b3f26909e5e8b222223a5edf5e5c474785c91264fca2a259a286"


def verified_records(root: Path = ROOT) -> tuple[bytes, dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Verify pinned inert records and exact inherited T011 provenance."""
    raw = entry.read(root, PROJECTION)
    projection = entry.verified_projection(raw)
    records = {}
    for item in projection["inputs"]:
        data = entry.read(root, item["path"])
        if entry.digest(data) != item["sha256"]:
            raise ValueError("Mbpp/429 adopted artifact differs")
        records[item["path"]] = json.loads(data, object_pairs_hook=implementation_registry.unique_object)
    if set(records) != {MATERIAL, HANDOFF}:
        raise ValueError("Mbpp/429 adopted record set differs")
    material, handoff = records[MATERIAL], records[HANDOFF]
    for source in handoff["source_records"]:
        if entry.digest(entry.read(root, source["path"])) != source["sha256"]:
            raise ValueError("Mbpp/429 retained source differs")
    if material["reviews"] or any(row["observation"] is not None for row in handoff["requests"]):
        raise ValueError("Mbpp/429 preparation contains provenance outside the reviewed scope")
    return raw, projection, material, handoff


def requests() -> tuple[ExecutionRequest, ExecutionRequest]:
    _, projection, material, handoff = verified_records()
    evaluator = material["evaluator"]
    suite = handoff["witness_suite"].encode()
    reference = ExecutionRequest(suite, evaluator["reference"].encode())
    bug = ExecutionRequest(suite, evaluator["designated_bug"]["source"].encode())
    for request in (reference, bug):
        entry.require_pair(request, projection)
    return reference, bug


@contextmanager
def report_scope() -> Iterator[None]:
    """Match report identifiers only, without a launch or candidate-source check."""
    raw, _, _, _ = verified_records()
    with entry.scoped_report(raw):
        yield


def projection_context() -> tuple[dict[str, Any], dict[str, bytes]]:
    """Return the complete fixed COPY-only context and disabled binding plan."""
    raw, projection, _, _ = verified_records()
    for precedent in projection["policy_precedents"]:
        if entry.digest(entry.read(ROOT, precedent["path"])) != precedent["sha256"]:
            raise ValueError("Mbpp/429 locked route precedent differs")
    if (
        restricted_image.SOURCE_MAP != _BASE_SOURCE_MAP
        or restricted_image.DEPENDENCY_BASE != _CACHED_DEPENDENCY
    ):
        raise ValueError("unexpected ambient image projection")
    scope = {
        source: destination
        for source, destination in _BASE_SOURCE_MAP.items()
        if source not in {"config/sandbox/implementation-registry.json", "config/sandbox/restricted_entry.py"}
        and not source.startswith("records/curation/development-small-batch-01/")
    }
    (schema,) = projection["image_schema"]["payload"]["materials"]
    scope[ENTRYPOINT] = "restricted_entry.py"
    scope[PROJECTION] = f"{entry.IMAGE_CONFIG}/{entry.PROJECTION_NAME}"
    scope[MATERIAL] = schema["image_path"]
    files = {destination: entry.read(ROOT, source) for source, destination in scope.items()}
    if entry.digest(files["Dockerfile"]) != _COPY_ONLY_RECIPE:
        raise ValueError("Mbpp/429 COPY-only recipe differs")
    if files[scope[PROJECTION]] != raw or entry.digest(files[scope[MATERIAL]]) != schema["record_sha256"]:
        raise ValueError("Mbpp/429 projected material changed during read")
    for key in ("registry", "image_schema"):
        files[projection[key]["image_path"]] = entry.projected_bytes(projection, key)
    plan = {
        "task": "T069",
        "build_authorized": False,
        "execution_authorized": False,
        "generation_authorized": False,
        "projection_sha256": entry.digest(raw),
        "driver_sha256": entry.digest(entry.read(ROOT, DRIVER)),
        "qualification_handoff_sha256": entry.digest(entry.read(ROOT, HANDOFF)),
        "source_map": scope,
        "context_sha256": {destination: entry.digest(content) for destination, content in files.items()},
        "context_modes": {"private_root": "0700", "copied_file": "0644", "copied_child_directory": "0755"},
        "base_image": restricted_image.BASE_IMAGE,
        "cached_dependency": _CACHED_DEPENDENCY.copy(),
    }
    return plan, files
