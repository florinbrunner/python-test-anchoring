"""Fixed reviewed run gates around the reusable isolated request path.

Reviewed repository records are the authorization trust boundary. Hashes bind those
records; names and approval booleans do not authenticate a human. Scheduling and
attempt accounting belong to the pilot/evaluation coordinator, not this adapter.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import PurePosixPath
from typing import Any

from .contract import ExecutionEvidence
from .docker_probe import ROOT
from .implementation_registry import implementation_entry, load_registry, unique_object
from .preparation import ExecutionRequest, prepare
from .restricted_image import verify_inputs
from .restricted_launcher import _run_one, fixed_request, verified_runtime

RECORD_LIMIT = 4 * 1024 * 1024
GATES = {
    "pilot": ("records/pilot", "records/pilot"),
    "evaluation": ("config/freeze", "records/runs"),
    "engineering": ("config/sandbox/engineering-proof", "config/sandbox/engineering-proof"),
}

# Immutable previously reviewed byte identities, independent of caller records,
# mutable fixture files and all future additions to the technical registry.
ENGINEERING_PAIRS = frozenset(
    {
        (
            "f64b41ba6def5b76623e65a7f85603656f20294ca71e6dccd2def3c063fec2b6",
            "5d815d4788c0ba51040544cc21d771ab00cadc3d6fe377f15466f553e6e27ce3",
        ),
        (
            "f64b41ba6def5b76623e65a7f85603656f20294ca71e6dccd2def3c063fec2b6",
            "4ee27a9c75c47a894a1c26d9d810ebe0af873ea2cdac88d79cc9c944eeb1c072",
        ),
    }
)


def record_bytes(relative: str) -> bytes:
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
    return raw


def record(relative: str) -> tuple[Any, str]:
    raw = record_bytes(relative)
    return json.loads(raw, object_pairs_hook=unique_object), hashlib.sha256(raw).hexdigest()


def keys(value: Any, expected: set[str]) -> None:
    if type(value) is not dict or set(value) != expected:
        raise ValueError("execution record schema")


def evidence_record(reference: Any, *, purpose: str) -> Any:
    keys(reference, {"path", "sha256"})
    prefixes = (
        ("config/sandbox/engineering-proof/",) if purpose == "engineering" else ("records/", "config/freeze/")
    )
    if type(reference["path"]) is not str or not reference["path"].startswith(prefixes):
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
    if (
        purpose == "engineering"
        and (prepared.suite_sha256, prepared.implementation_sha256) not in ENGINEERING_PAIRS
    ):
        raise ValueError("not an independently pinned engineering request")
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
        evidence = evidence_record(reference, purpose=purpose)
        if purpose == "engineering" and (
            type(evidence) is not dict
            or evidence.get("evidence_type") != "fixed_engineering_authorization"
            or evidence.get("research_approval") is not False
        ):
            raise ValueError("engineering records cannot claim research approval")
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
        generation = evidence_record(item["generation_receipt"], purpose=purpose)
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


def engineering_proof() -> dict[str, Any]:
    """One fixed two-request proof; no caller input, fake pilot approval or retry.

    The absent directory is exclusively claimed. Raw gate bytes are retained before
    activation, and only unchanged files created by this invocation are removed.
    Production pilot/evaluation paths are never written.
    """
    base = "config/sandbox/engineering-proof"
    directory = ROOT / base
    result: dict[str, Any] = {
        "evidence_type": "fixed engineering API proof; not research approval or generation",
        "complete": False,
        "gate_records": [],
        "runs": [],
        "activation_removed": False,
        "owned_files_removed": False,
    }
    owned: list[tuple[str, bytes, tuple[int, int]]] = []
    owned_directory: tuple[int, int] | None = None
    matched = False

    def write(name: str, raw: bytes) -> str:
        path = directory / name
        result["gate_records"].append(
            {
                "path": f"{base}/{name}",
                "raw_json_utf8": raw.decode("utf-8"),
                "digest": "sha256:" + hashlib.sha256(raw).hexdigest(),
            }
        )
        with path.open("xb") as stream:
            info = path.stat()
            owned.append((name, raw, (info.st_dev, info.st_ino)))
            stream.write(raw)
        return hashlib.sha256(raw).hexdigest()

    def write_json(name: str, value: Any) -> str:
        return write(name, (json.dumps(value, sort_keys=True, indent=2) + "\n").encode())

    try:
        requests = [fixed_request("reference"), fixed_request("bug")]
        if {
            (prepare(r).suite_sha256, prepare(r).implementation_sha256) for r in requests
        } != ENGINEERING_PAIRS:
            raise ValueError("fixed fixture bytes changed")
        image_raw = record_bytes("config/sandbox/reusable-image.json")
        manifest = json.loads(image_raw, object_pairs_hook=unique_object)
        verify_inputs(manifest)
        if not directory.parent.resolve().is_relative_to(ROOT.resolve()):
            raise ValueError("engineering directory escapes repository")
        directory.mkdir(mode=0o700)
        info = directory.stat()
        owned_directory = (info.st_dev, info.st_ino)
        image_digest = write("sandbox-image.json", image_raw)
        evidence_digest = write_json(
            "evidence.json",
            {
                "evidence_type": "fixed_engineering_authorization",
                "research_approval": False,
                "owner": "Florin/T002 lead",
                "scope": "Only the two independently pinned prior toy requests",
                "authority": "Separately reviewed source and explicit lead-authorized engineering command",
            },
        )
        suite_digest = prepare(requests[0]).suite_sha256
        schedule_digest = write_json(
            "execution-schedule.json",
            {
                "version": 1,
                "requests": [
                    {
                        "request_id": "fixed-engineering-suite",
                        "implementation_sha256s": [prepare(r).implementation_sha256 for r in requests],
                    }
                ],
            },
        )
        generation_digest = write_json(
            "fixed-input.json",
            {
                "request_id": "fixed-engineering-suite",
                "suite_sha256": suite_digest,
                "evidence_type": "Previously reviewed authored fixture; no model generation",
            },
        )
        write_json(
            "execution-inputs.json",
            {
                "version": 1,
                "inputs": [
                    {
                        "request_id": "fixed-engineering-suite",
                        "suite_sha256": suite_digest,
                        "generation_receipt": {
                            "path": f"{base}/fixed-input.json",
                            "sha256": generation_digest,
                        },
                    }
                ],
            },
        )
        _, research_digest = record("config/research.json")
        entry = implementation_entry(prepare(requests[0]).implementation_sha256)
        # Publish authority last, after all exact dependencies are written.
        write_json(
            "execution-authorization.json",
            {
                "version": 1,
                "purpose": "engineering",
                "image_manifest_sha256": image_digest,
                "registry_sha256": entry.registry_sha256,
                "research_sha256": research_digest,
                "schedule_sha256": schedule_digest,
                "evidence": [{"path": f"{base}/evidence.json", "sha256": evidence_digest}],
            },
        )
        identities = set()
        for request, expected in zip(requests, (("passed", 3, 3, 0), ("failed", 3, 2, 1)), strict=True):
            receipt = run_request(request, purpose="engineering")
            result["runs"].append(receipt)
            outcome = receipt["outcome"]
            if (
                not receipt["complete"]
                or tuple(outcome[k] for k in ("status", "collected", "passed", "failed")) != expected
            ):
                break
            containers = (receipt["probe"], receipt["request"])
            if any(
                not item["boundary_verified"]
                or not item["cleanup_confirmed"]
                or item["container_id"] in identities
                for item in containers
            ):
                break
            new_ids = {item["container_id"] for item in containers}
            if len(new_ids) != 2:
                break
            identities.update(new_ids)
        else:
            matched = True
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        result["reason"] = "fixed_engineering_proof_unresolved"
    finally:
        cleaned = owned_directory is not None
        for name, raw, identity in reversed(owned):
            path = directory / name
            try:
                info = path.stat()
                if path.is_symlink() or (info.st_dev, info.st_ino) != identity or path.read_bytes() != raw:
                    raise ValueError("owned engineering record changed")
                path.unlink()
            except (OSError, ValueError):
                cleaned = False
        if owned_directory is not None:
            try:
                info = directory.stat()
                if directory.is_symlink() or (info.st_dev, info.st_ino) != owned_directory:
                    raise ValueError("owned engineering directory changed")
                directory.rmdir()
            except (OSError, ValueError):
                cleaned = False
        result["activation_removed"] = (
            owned_directory is not None and not (directory / "execution-authorization.json").exists()
        )
        result["owned_files_removed"] = cleaned
    result["complete"] = matched and result["activation_removed"] and result["owned_files_removed"]
    return result


def main() -> int:
    if sys.argv[1:] != ["--engineering-proof"]:
        raise ValueError("only the fixed --engineering-proof command is accepted")
    result = engineering_proof()
    print(json.dumps(result, indent=2))
    return 0 if result["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
