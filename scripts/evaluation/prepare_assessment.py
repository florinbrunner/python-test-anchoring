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
HISTORICAL_IMAGE = "config/sandbox/reusable-image.json"
BINDINGS = "records/freeze/held-out-assessment/registry-bindings-v1.json"


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _bytes(root: Path, path: str, limit: int = REGISTRY_LIMIT) -> bytes:
    with ordinary(root, path).open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"Assessment input too large: {path}")
    return raw


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


def verify_registry(root: Path) -> tuple[bytes, bytes, dict[str, Any]]:
    """Reconcile the complete registry against the exact T076 material inventory."""
    adoption_raw = _bytes(root, ADOPTION)
    adoption = json.loads(adoption_raw, object_pairs_hook=unique_object)
    bindings_raw = _bytes(root, BINDINGS)
    bindings = json.loads(bindings_raw, object_pairs_hook=unique_object)
    historical_raw = _bytes(root, REGISTRY)
    historical_image_raw = _bytes(root, HISTORICAL_IMAGE)
    historical = parse_registry(historical_raw)
    if (
        adoption["task"] != "T076"
        or adoption["version"] != 1
        or bindings["version"] != 1
        or "sha256:" + _sha(adoption_raw) != bindings["ordered_primary_adoption_sha256"]
        or "sha256:" + _sha(historical_raw) != bindings["historical_registry_sha256"]
        or "sha256:" + _sha(historical_image_raw) != bindings["historical_image_manifest_sha256"]
        or len(historical) != 25
    ):
        raise ValueError("Assessment registry or adoption binding differs")
    historical_ids = {entry.implementation_sha256 for entry in historical}
    implementations: dict[str, str] = {}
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
            if identity in historical_ids or identity in implementations:
                raise ValueError("Duplicate assessment implementation identity")
            implementations[identity] = public["entry_point"]
        materials[task_id] = {
            "material_version": version,
            "material_sha256": task.material_sha256,
            "record_sha256": _sha(raw),
            "reference_sha256": reference,
            "designated_bug_sha256": defect,
        }
        versions[str(version)] = versions.get(str(version), 0) + 1
    held = bindings["held"]
    if len(materials) != 100 or not held.keys() <= materials.keys():
        raise ValueError("Assessment material scope or hold differs")
    historical_entries = json.loads(historical_raw, object_pairs_hook=unique_object)["entries"]
    new_entries = [
        {"implementation_sha256": identity, "public_functions": [name]}
        for identity, name in sorted(implementations.items())
    ]
    projected_raw = _json_bytes({"version": 1, "entries": historical_entries + new_entries})
    if len(parse_registry(projected_raw)) != 225:
        raise ValueError("Assessment registry must have 225 finite entries")
    projection_raw = _json_bytes(
        {
            "evaluation_task_versions": versions,
            "historical_image_id": json.loads(historical_image_raw, object_pairs_hook=unique_object)[
                "image_id"
            ],
            "historical_image_manifest_sha256": _sha(historical_image_raw),
            "historical_registry_entries": len(historical),
            "historical_registry_sha256": _sha(historical_raw),
            "ordered_primary_adoption_sha256": _sha(adoption_raw),
            "projected_registry_entries": len(historical_entries) + len(new_entries),
            "projected_registry_sha256": _sha(projected_raw),
            "status": "inactive_offline_projection_no_build_or_execution_authority",
            "tasks": materials,
        }
    )
    if (
        "sha256:" + _sha(projected_raw) != bindings["projected_registry_sha256"]
        or "sha256:" + _sha(projection_raw) != bindings["projection_sha256"]
    ):
        raise ValueError("Assessment registry or projection differs from the reviewed bytes")
    return (
        projected_raw,
        projection_raw,
        {
            "adoption_sha256": _sha(adoption_raw),
            "bindings_sha256": _sha(bindings_raw),
            "projection_sha256": _sha(projection_raw),
            "historical_registry_sha256": _sha(historical_raw),
            "implementation_registry_sha256": _sha(projected_raw),
            "registered_task_count": len(materials),
            "held": {task_id: {"reason": reason, **materials[task_id]} for task_id, reason in held.items()},
        },
    )


def prepare(destination: Path) -> dict[str, Any]:
    """Write an inert context and source receipt into a new owned directory."""
    root = restricted_image.ROOT
    projected, projection, evidence = verify_registry(root)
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
    (destination / "registry-projection.json").write_bytes(projection)
    (destination / "preparation.json").write_bytes(_json_bytes(result))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new directory in this task's owned temporary root")
    args = parser.parse_args()
    prepare(args.destination)


if __name__ == "__main__":
    main()
