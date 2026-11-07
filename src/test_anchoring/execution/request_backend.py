"""Fixed reviewed run gates around the reusable isolated request path.

Reviewed repository records are the authorization trust boundary. Hashes bind those
records; names and approval booleans do not authenticate a human. Scheduling and
attempt accounting belong to the pilot/evaluation coordinator, not this adapter.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import PurePosixPath
from typing import Any

from .contract import ExecutionEvidence
from .docker_probe import ROOT
from .implementation_registry import implementation_entry, load_registry, unique_object
from .preparation import ExecutionRequest, prepare
from .restricted_image import verify_inputs
from .restricted_launcher import _run_one, verified_runtime

RECORD_LIMIT = 4 * 1024 * 1024
GATES = {
    "pilot": ("records/pilot", "records/pilot"),
    "evaluation": ("config/freeze", "records/runs"),
}


def record(relative: str) -> tuple[Any, str]:
    """Read bounded ordinary repository JSON; no caller-selected external paths."""
    name = PurePosixPath(relative)
    if name.is_absolute() or ".." in name.parts or not name.parts:
        raise ValueError("record path escapes repository")
    path = ROOT / relative
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("record is not an ordinary in-repository file")
    with path.open("rb") as stream:
        raw = stream.read(RECORD_LIMIT + 1)
    if len(raw) > RECORD_LIMIT:
        raise ValueError("record byte bound")
    return json.loads(raw, object_pairs_hook=unique_object), hashlib.sha256(raw).hexdigest()


def keys(value: Any, expected: set[str]) -> None:
    if type(value) is not dict or set(value) != expected:
        raise ValueError("execution record schema")


def evidence_record(reference: Any) -> Any:
    keys(reference, {"path", "sha256"})
    if type(reference["path"]) is not str or not reference["path"].startswith(("records/", "config/freeze/")):
        raise ValueError("evidence path outside record scopes")
    value, digest = record(reference["path"])
    if digest != reference["sha256"]:
        raise ValueError("evidence identity mismatch")
    return value


def authorize(request: ExecutionRequest, purpose: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Select a fixed gate and match exact bytes to its frozen request assignments."""
    if purpose not in GATES:
        raise ValueError("unknown execution purpose")
    gate, outputs = GATES[purpose]
    prepared = prepare(request)
    entry = implementation_entry(prepared.implementation_sha256)
    research, research_digest = record("config/research.json")
    if purpose == "evaluation":
        if research.get("evaluation_enabled") is not True:
            raise ValueError("evaluation is not frozen and enabled")
    approval, approval_digest = record(f"{gate}/execution-authorization.json")
    keys(
        approval,
        {
            "version",
            "purpose",
            "image_manifest_sha256",
            "registry_sha256",
            "research_sha256",
            "schedule_sha256",
            "evidence",
        },
    )
    if type(approval["version"]) is not int or approval["version"] != 1 or approval["purpose"] != purpose:
        raise ValueError("authorization purpose/version mismatch")
    if approval["research_sha256"] != research_digest:
        raise ValueError("research configuration differs from authorization")
    if approval["registry_sha256"] != entry.registry_sha256:
        raise ValueError("authorization registry mismatch")
    if type(approval["evidence"]) is not list or not approval["evidence"]:
        raise ValueError("reviewed human/run evidence required")
    for reference in approval["evidence"]:
        evidence_record(reference)
    manifest, image_digest = record(f"{gate}/sandbox-image.json")
    if image_digest != approval["image_manifest_sha256"]:
        raise ValueError("authorized image manifest mismatch")
    verify_inputs(manifest)
    schedule, schedule_digest = record(f"{gate}/execution-schedule.json")
    if schedule_digest != approval["schedule_sha256"]:
        raise ValueError("frozen execution schedule mismatch")
    keys(schedule, {"version", "requests"})
    if (
        type(schedule["version"]) is not int
        or schedule["version"] != 1
        or type(schedule["requests"]) is not list
    ):
        raise ValueError("schedule schema")
    registered = {item.implementation_sha256 for item in load_registry()}
    planned: dict[str, list[str]] = {}
    for item in schedule["requests"]:
        keys(item, {"request_id", "implementation_sha256s"})
        identity = item["request_id"]
        implementations = item["implementation_sha256s"]
        if (
            type(identity) is not str
            or not identity
            or identity in planned
            or type(implementations) is not list
            or not implementations
            or not all(type(value) is str and value in registered for value in implementations)
            or len(implementations) != len(set(implementations))
        ):
            raise ValueError("schedule identity")
        planned[identity] = implementations
    index, index_digest = record(f"{outputs}/execution-inputs.json")
    keys(index, {"version", "inputs"})
    if type(index["version"]) is not int or index["version"] != 1 or type(index["inputs"]) is not list:
        raise ValueError("input index schema")
    seen = set()
    matches = []
    for item in index["inputs"]:
        keys(item, {"request_id", "suite_sha256", "generation_receipt"})
        identity = item["request_id"]
        if type(identity) is not str or identity in seen or identity not in planned:
            raise ValueError("input index assignment mismatch")
        seen.add(identity)
        generation = evidence_record(item["generation_receipt"])
        if (
            type(generation) is not dict
            or generation.get("request_id") != identity
            or generation.get("suite_sha256") != item["suite_sha256"]
        ):
            raise ValueError("generation receipt identity mismatch")
        if (
            item["suite_sha256"] == prepared.suite_sha256
            and prepared.implementation_sha256 in planned[identity]
        ):
            matches.append(identity)
    if not matches:
        raise ValueError("exact request bytes absent from approved schedule and generation index")
    return manifest, {
        "purpose": purpose,
        "authorization_sha256": approval_digest,
        "input_index_sha256": index_digest,
        "authorized_request_ids": matches,
        "registry_sha256": entry.registry_sha256,
    }


def run_request(request: ExecutionRequest, *, purpose: str = "pilot") -> dict[str, Any]:
    """Retain the full outer receipt; missing activation remains inert and fail-closed."""
    prepared = prepare(request)
    outcome = ExecutionEvidence(
        "infrastructure_error",
        0,
        0,
        0,
        0,
        False,
        prepared.suite_sha256,
        prepared.implementation_sha256,
        {"backend": "manifest-gated restricted request"},
        "execution_not_authorized_or_verified",
    )
    receipt: dict[str, Any] = {"complete": False, "execution_authorized": False, "outcome": outcome.to_dict()}
    try:
        manifest, authority = authorize(request, purpose)
        receipt.update(execution_authorized=True, authorization=authority)
        with verified_runtime(manifest) as (control, image, profile, path, metadata):
            receipt.update(metadata)
            probe = _run_one(control, image, profile, path, "probe", boundary_verified=False)
            receipt["probe"] = probe
            if not probe["boundary_verified"] or not probe["cleanup_confirmed"]:
                return receipt
            item = _run_one(control, image, profile, path, "request", boundary_verified=True, request=request)
            receipt["request"] = item
            receipt["outcome"] = item["outcome"]
            receipt["complete"] = item["outcome"]["status"] != "infrastructure_error"
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        RecursionError,
        subprocess.SubprocessError,
    ):
        receipt.update(
            complete=False, outcome=outcome.to_dict(), reason="activation_or_runtime_verification_failed"
        )
    return receipt
