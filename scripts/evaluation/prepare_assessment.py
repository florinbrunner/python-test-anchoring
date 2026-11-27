"""Prepare the inactive T083 assessment context from reviewed, retained bytes."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from src.test_anchoring.data.evaluation_contracts import EvaluationDataTask
from src.test_anchoring.execution import restricted_image
from src.test_anchoring.execution.docker_probe import MEMORY, OUTPUT_LIMIT, TMPFS
from src.test_anchoring.execution.implementation_registry import REGISTRY_LIMIT, parse_registry, unique_object
from src.test_anchoring.execution.preparation import MAX_INPUT_BYTES
from src.test_anchoring.scoring.artifacts import ordinary

ADOPTION = "records/curation/evaluation-v1/primary-adoption-v1.json"
REGISTRY = "config/sandbox/implementation-registry.json"
PROJECTED_REGISTRY = "config/sandbox/evaluation-assessment/implementation-registry-v1.json"
PROJECTION = "records/freeze/held-out-assessment/registry-projection-v1.json"
HELD = {"Mbpp/56": "unresolved evaluator decimal digit-limit concern"}


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _bytes(root: Path, path: str, limit: int = REGISTRY_LIMIT) -> bytes:
    with ordinary(root, path).open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"Assessment input too large: {path}")
    return raw


def verify_registry(root: Path) -> tuple[bytes, dict[str, Any]]:
    """Reconcile the complete registry against the exact T076 material inventory."""
    adoption_raw = _bytes(root, ADOPTION)
    adoption = json.loads(adoption_raw, object_pairs_hook=unique_object)
    projection_raw = _bytes(root, PROJECTION)
    projection = json.loads(projection_raw, object_pairs_hook=unique_object)
    historical_raw = _bytes(root, REGISTRY)
    projected_raw = _bytes(root, PROJECTED_REGISTRY)
    historical = parse_registry(historical_raw)
    projected = parse_registry(projected_raw)
    if (
        adoption["task"] != "T076"
        or adoption["version"] != 1
        or _sha(adoption_raw) != projection["ordered_primary_adoption_sha256"]
        or _sha(historical_raw) != projection["historical_registry_sha256"]
        or _sha(projected_raw) != projection["projected_registry_sha256"]
        or len(historical) != 25
        or len(projected) != 225
        or projection["historical_registry_entries"] != len(historical)
        or projection["projected_registry_entries"] != len(projected)
    ):
        raise ValueError("Assessment registry or adoption binding differs")
    expected = {entry.implementation_sha256: entry.public_functions for entry in historical}
    materials: dict[str, Any] = {}
    versions: dict[str, int] = {}
    for item in adoption["materials"]:
        task_id, version = item["task_id"], item["material_version"]
        source = item["record"]
        raw = _bytes(root, source["path"])
        if task_id in materials or source["sha256"] != "sha256:" + _sha(raw):
            raise ValueError("Duplicate or altered adopted assessment material")
        record = json.loads(raw, object_pairs_hook=unique_object)
        task = EvaluationDataTask(record)
        public, evaluator = record["public"], record["evaluator"]
        if public["task_id"] != task_id or item["review_material_sha256"] != "sha256:" + task.material_sha256:
            raise ValueError("Assessment task or material identity differs")
        reference = _sha(evaluator["reference"].encode("utf-8"))
        defect = _sha(evaluator["designated_bug"]["source"].encode("utf-8"))
        for identity in (reference, defect):
            if identity in expected:
                raise ValueError("Duplicate assessment implementation identity")
            expected[identity] = (public["entry_point"],)
        materials[task_id] = {
            "material_version": version,
            "material_sha256": task.material_sha256,
            "record_sha256": _sha(raw),
            "reference_sha256": reference,
            "designated_bug_sha256": defect,
        }
        versions[str(version)] = versions.get(str(version), 0) + 1
    if (
        len(materials) != 100
        or materials != projection["tasks"]
        or versions != projection["evaluation_task_versions"]
        or {entry.implementation_sha256: entry.public_functions for entry in projected} != expected
        or not HELD.keys() <= materials.keys()
    ):
        raise ValueError("Assessment projection does not match the 100 registered material pairs")
    return projected_raw, {
        "adoption_sha256": _sha(adoption_raw),
        "projection_sha256": _sha(projection_raw),
        "historical_registry_sha256": _sha(historical_raw),
        "implementation_registry_sha256": _sha(projected_raw),
        "registered_task_count": len(materials),
        "held": {task_id: {"reason": reason, **materials[task_id]} for task_id, reason in HELD.items()},
    }


def prepare(destination: Path) -> dict[str, Any]:
    """Write an inert context and source receipt into a new owned directory."""
    root = restricted_image.ROOT
    projected, evidence = verify_registry(root)
    destination.mkdir(mode=0o700)
    context = destination / "context"
    context.mkdir(mode=0o700)
    source_hashes = restricted_image.prepare_context(context)
    if source_hashes[REGISTRY] != evidence["historical_registry_sha256"]:
        raise ValueError("Historical registry changed while preparing assessment inputs")
    context_registry = context / restricted_image.SOURCE_MAP[REGISTRY]
    context_registry.write_bytes(projected)
    source_hashes[REGISTRY] = _sha(projected)
    result = {
        "version": 1,
        "evidence_type": "inactive-held-out-assessment-preparation",
        "build_plan": {
            "attempts": 1,
            "platform": "linux/arm64",
            "timeout_seconds": 300,
            "network": "none",
            "pull": False,
        },
        "qualification_plan": {
            "probe": "fixed restricted boundary probe",
            "requests": ["reference", "bug"],
            "concurrency": 1,
            "memory_bytes": MEMORY,
            "tmpfs": TMPFS,
            "input_bytes_per_part": MAX_INPUT_BYTES,
            "output_bytes": OUTPUT_LIMIT,
        },
        "execution": {"authorization": None, "schedule": None, "inputs": None, "admitted_task_ids": []},
        "image_id": None,
        "base_image": restricted_image.BASE_IMAGE,
        "dependency_base": restricted_image.DEPENDENCY_BASE,
        "image_inputs_sha256": source_hashes,
        "host_inputs_sha256": restricted_image.host_hashes(),
        "profile_sha256": _sha(_bytes(root, "config/sandbox/seccomp.json")),
        "materials": evidence,
    }
    (destination / "preparation.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new directory in this task's owned temporary root")
    args = parser.parse_args()
    prepare(args.destination)


if __name__ == "__main__":
    main()
