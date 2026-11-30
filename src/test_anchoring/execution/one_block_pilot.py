"""Isolated assessment and metadata replay for the separately released pilot."""

from __future__ import annotations

import hashlib
import re
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from ..inference import one_block_pilot as pilot
from ..inference import response_envelope as envelope
from ..inference.adapter import completed, write_once
from ..inference.evaluation_runtime import BINDING, TERMINAL_STATES, validate_job
from ..inference.manifest import canonical, keys, sha
from ..scoring.artifacts import _execution
from ..scoring.records import EvaluationRecord, score_suite
from . import request_backend
from .contract import ExecutionEvidence
from .preparation import MAX_INPUT_BYTES, ExecutionRequest, prepare
from .restricted_launcher import _run_one, verified_runtime

REFERENCE = "5804f9c8b4d68fc54f01f035afd9ff0c77692bc6649847ef320f00777aead860"  # pragma: allowlist secret
DEFECT = "ad9dde7143943bbe08bdc0057825efdda24bd37485ad9ec6b22774baeb38c1c4"  # pragma: allowlist secret
IMAGE_ID = (
    "sha256:7fbcffe7357643e60974ac9a9b8b32a5e1868b6ccc30b8e213b1824dc53a3f96"  # pragma: allowlist secret
)
REGISTRY_SHA256 = (
    "3a9f7773f8861a344baa423db16fe6b8b72c170545da787bcb288affe3dc6b8b"  # pragma: allowlist secret
)
ARMS = ("A", "B1", "U1", "N1")
IMPLEMENTATIONS = {"reference": REFERENCE, "defect": DEFECT}
OUTPUT = f"records/runs/{pilot.ROUTE}-assessment"
APPROVAL = "config/freeze/execution-authorization.json"
IMAGE = "config/freeze/sandbox-image.json"
INPUTS = "records/runs/execution-inputs.json"
SCHEDULE = "config/freeze/execution-schedule.json"


def _attribution(
    root: Path, ref: dict[str, str] | None, request_id: str, suite: str
) -> tuple[str | None, str | None]:
    if ref is None:
        return None, None
    evidence = envelope.pinned(root, ref)
    keys(
        evidence, {"request_id", "suite_sha256", "implementation_sha256", "verdict", "reason"}, "attribution"
    )
    if (
        evidence["request_id"] != request_id
        or evidence["suite_sha256"] != suite
        or evidence["implementation_sha256"] != DEFECT
        or type(evidence["reason"]) is not str
        or not evidence["reason"].strip()
    ):
        raise ValueError("Attribution belongs to a different pilot request or implementation")
    return evidence["verdict"], ref["path"]


def _score(
    root: Path,
    context: dict[str, Any],
    authority: dict[str, Any],
    request: dict[str, Any],
    record: dict[str, Any],
    execution: dict[str, str] | None,
) -> tuple[int | None, str]:
    keys(record, {"generation", "admission", "reference", "defect", "attribution"}, "pilot receipt cell")
    generation = record["generation"]
    if generation is None:
        if any(value is not None for value in record.values()):
            raise ValueError("Missing generation cannot supply assessment evidence")
        return None, "generation_missing"
    keys(generation, {"directory", "attempt_sha256", "receipt_sha256"}, "pilot generation")
    request_id = request["request_id"]
    relative = f"records/runs/{pilot.ROUTE}/{pilot.MANIFEST_SHA256}/{request['ordinal']:08d}"
    if generation["directory"] != relative:
        raise ValueError("Pilot generation is outside its immutable request directory")
    directory = envelope.ordinary(root, relative, directory=True)
    attempt = envelope.pinned(
        root, {"path": f"{relative}/attempt.json", "sha256": generation["attempt_sha256"]}
    )
    if attempt.get("authority") != authority:
        raise ValueError("Pilot attempt authority differs")
    receipt = completed(
        directory, request, pilot.MANIFEST_SHA256, receipt_sha256=generation["receipt_sha256"]
    )
    if receipt["status"] == "infrastructure_error":
        if any(record[name] is not None for name in ("admission", "reference", "defect", "attribution")):
            raise ValueError("Infrastructure failure cannot supply a suite disposition")
        return None, "generation_infrastructure_error"
    if record["admission"] is None:
        if any(record[name] is not None for name in ("reference", "defect", "attribution")):
            raise ValueError("Assessment requires verified response admission")
        return None, "response_admission_pending"
    admission = envelope.verify(root, context, request_id, generation, record["admission"])
    if admission["disposition"] == "rejected":
        if any(record[name] is not None for name in ("reference", "defect", "attribution")):
            raise ValueError("Rejected response cannot supply assessment evidence")
        return 0, admission["reason"]
    if execution is None:
        if any(record[name] is not None for name in ("reference", "defect", "attribution")):
            raise ValueError("Execution requires independently pinned isolated authority")
        return None, "isolated_assessment_pending"
    binding = execution | {"purpose": "evaluation", "request_id": request_id}
    suite = admission["suite_sha256"]
    attribution, reason_path = _attribution(root, record["attribution"], request_id, suite)
    scored = score_suite(
        EvaluationRecord(
            pilot.RUN_ID,
            request["task_id"],
            request["condition"],
            request["seed"],
            suite,
            f"{relative}/receipt.json",
            permitted=True,
            reference=_execution(root, record["reference"], suite, REFERENCE, binding),
            defect=_execution(root, record["defect"], suite, DEFECT, binding),
            attribution=attribution,
            attribution_evidence=reason_path,
        )
    )
    return scored.value, scored.reason


def _released(
    root: Path, reviewed_snapshot: dict[str, str]
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    snapshot = envelope.pinned(root, reviewed_snapshot)
    keys(snapshot, {"version", "context", "release", "execution", "cells"}, "pilot assessment snapshot")
    if type(snapshot["version"]) is not int or snapshot["version"] != 1:
        raise ValueError("Unknown pilot assessment snapshot version")
    context = snapshot["context"]
    manifest, authority = envelope._context(root, context)
    pilot.manifest_digest(manifest)
    release = envelope.pinned(root, snapshot["release"])
    keys(
        release,
        {
            "version",
            "kind",
            "manifest",
            "authorization",
            "material_review_sha256",
            "startup",
            "reservation",
            "terminal_accounting",
            "submission",
            "result",
            "generations",
        },
        "independently reviewed pilot release",
    )
    if (
        type(release["version"]) is not int
        or release["version"] != 1
        or release["kind"] != "reviewed_mbpp135_generation_release"
        or release["manifest"] != context["manifest"]
        or release["authorization"] != context["authorization"]
        or release["material_review_sha256"] != pilot.MATERIAL_SHA256
        or release["startup"]["path"] != BINDING
    ):
        raise ValueError("Exact independent pilot release is required")
    runtime = envelope.pinned(root, authority["pilot_runtime"])
    startup = envelope.pinned(root, release["startup"])
    reservation = envelope.pinned(root, release["reservation"])
    terminal = envelope.pinned(root, release["terminal_accounting"])
    keys(
        startup,
        {"version", "runtime_sha256", "generation_authorization_sha256", "manifest_sha256", "job"},
        "pilot startup binding",
    )
    keys(
        terminal,
        {"job", "state", "exit_code", "elapsed_seconds", "submit_time"},
        "authenticated pilot terminal row",
    )
    job = startup["job"]
    validate_job(job)
    if (
        startup["version"] != 1
        or startup["runtime_sha256"] != authority["pilot_runtime"]["sha256"]
        or startup["generation_authorization_sha256"] != context["authorization"]["sha256"]
        or startup["manifest_sha256"] != pilot.MANIFEST_SHA256
        or job != runtime["job"] | {"id": job["id"]}
        or reservation
        != {
            "version": 1,
            "runtime_sha256": startup["runtime_sha256"],
            "budget_sha256": authority["pilot_budget"]["sha256"],
            "job": job,
        }
        or terminal["job"] != job
        or terminal["state"] not in TERMINAL_STATES
        or type(terminal["exit_code"]) is not str
        or not re.fullmatch(r"[0-9]+:[0-9]+", terminal["exit_code"])
        or type(terminal["elapsed_seconds"]) is not int
        or not 0 <= terminal["elapsed_seconds"] <= job["seconds"]
        or (
            terminal["state"] == "COMPLETED" and (terminal["exit_code"] != "0:0" or release["result"] is None)
        )
    ):
        raise ValueError("Pilot startup, reservation and terminal scheduler proof differ")
    schedule = {request["request_id"]: request for request in manifest["requests"]}
    generations = release["generations"]
    if (
        type(snapshot["cells"]) is not dict
        or set(snapshot["cells"]) != set(schedule)
        or type(generations) is not dict
        or set(generations) != set(schedule)
    ):
        raise ValueError("Pilot release and snapshot must retain all 12 planned requests")
    retained = []
    for request_id, request in schedule.items():
        cell, generation = snapshot["cells"][request_id], generations[request_id]
        if cell["generation"] != generation:
            raise ValueError("Snapshot generation differs from the independently released request")
        relative = f"records/runs/{pilot.ROUTE}/{pilot.MANIFEST_SHA256}/{request['ordinal']:08d}"
        if generation is None:
            receipt_path = root / relative / "receipt.json"
            if receipt_path.exists() or receipt_path.is_symlink():
                raise ValueError("Released missing slot has a retained receipt")
            continue
        if generation["directory"] != relative:
            raise ValueError("Release generation lives outside its immutable request directory")
        retained.append(
            envelope.pinned(
                root, {"path": f"{relative}/receipt.json", "sha256": generation["receipt_sha256"]}
            )
        )
    if release["submission"] is not None:
        if release["submission"]["path"] != pilot.SUBMISSION_RECORD:
            raise ValueError("Pilot submission receipt lives outside its write-once path")
        submitted = envelope.pinned(root, release["submission"])
        keys(
            submitted,
            {
                "version",
                "job",
                "runtime",
                "submitted_at_utc",
                "submitted_at_unix",
                "scheduler_capture_sha256",
            },
            "pilot submit-time receipt",
        )
        sha(submitted["scheduler_capture_sha256"])
        if (
            submitted["version"] != 1
            or submitted["job"] != job
            or submitted["runtime"] != authority["pilot_runtime"]
            or submitted["submitted_at_unix"]
            != pilot.validate_submission(
                submitted["submitted_at_utc"],
                authority["pilot_observed_at"],
                authority["pilot_checked_at"],
                authority["pilot_expiry"],
            )
            or submitted["submitted_at_unix"]
            != pilot.validate_submission(
                terminal["submit_time"],
                authority["pilot_observed_at"],
                authority["pilot_checked_at"],
                authority["pilot_expiry"],
            )
        ):
            raise ValueError("Independent terminal accounting and authenticated submission differ")
    elif retained or terminal["state"] == "COMPLETED":
        raise ValueError("Outputs require authenticated original submission proof")
    if release["result"] is not None:
        result = envelope.pinned(root, release["result"])
        received = len(retained)
        completed_count = sum(row["status"] == "completed" for row in retained)
        if terminal["state"] == "COMPLETED" and completed_count != 12:
            raise ValueError("Successful terminal job must complete all twelve pilot cells")
        if result != {
            "version": 1,
            "runtime_sha256": startup["runtime_sha256"],
            "route": pilot.ROUTE,
            "job": job,
            "charged_gpu_seconds": job["seconds"],
            "expected_cells": 12,
            "selected_cells": 12,
            "returned_cells": received,
            "missing_cells": 12 - received,
            "reused_cells": 0,
            "completed_cells": completed_count,
            "infrastructure_errors": received - completed_count,
            "missing_selected_cells": 12 - received,
            "receipts": retained,
        }:
            raise ValueError("Terminal result differs from the released 12-cell inventory")
    return snapshot, manifest, authority


def replay(root: Path, reviewed_snapshot: dict[str, str]) -> dict[str, Any]:
    """Consume one exact independently reviewed release and snapshot, without running a suite."""
    snapshot, manifest, authority = _released(root, reviewed_snapshot)
    context = snapshot["context"]
    execution = _reviewed_receipts(root, snapshot, manifest) if snapshot["execution"] is not None else None
    cells = []
    for request in manifest["requests"]:
        request_id = request["request_id"]
        score, reason = _score(root, context, authority, request, snapshot["cells"][request_id], execution)
        cells.append(
            {
                "request_id": request_id,
                "condition": request["condition"],
                "seed": request["seed"],
                "score": score,
                "reason": reason,
            }
        )
    counts = Counter((cell["condition"], cell["score"]) for cell in cells)
    return {
        "kind": "one_task_exploratory_pilot",
        "run_id": pilot.RUN_ID,
        "planned": {arm: 3 for arm in ARMS},
        "detected": {arm: counts[arm, 1] for arm in ARMS},
        "unresolved": {arm: counts[arm, None] for arm in ARMS},
        "cells": cells,
    }


def _execution_scope(
    root: Path,
    snapshot: dict[str, Any],
    prepared: dict[str, str],
    reviewed: dict[str, str],
    manifest: dict[str, Any],
) -> tuple[dict[str, str], dict[str, Any], list[tuple[dict[str, Any], dict[str, Any]]]]:
    review = envelope.pinned(root, reviewed)
    keys(
        review,
        {"version", "prepared", "binding", "image", "qualification", "sources"},
        "pilot execution review",
    )
    if type(review["version"]) is not int or review["version"] != 1 or review["prepared"] != prepared:
        raise ValueError("Prepare and independently review this exact execution selection")
    binding = review["binding"]
    keys(binding, {"authorization_sha256", "input_index_sha256", "registry_sha256"}, "isolation binding")
    for value in binding.values():
        sha(value)
    if binding["registry_sha256"] != REGISTRY_SHA256 or review["image"]["path"] != IMAGE:
        raise ValueError("Exact archive-qualified registry and image required")
    image = envelope.pinned(root, review["image"])
    qualification = envelope.pinned(root, review["qualification"])
    if image["image_id"] != IMAGE_ID or qualification["image_id"] != IMAGE_ID:
        raise ValueError("Unqualified one-block evaluator")
    approval = envelope.pinned(root, {"path": APPROVAL, "sha256": binding["authorization_sha256"]})
    if (
        approval["purpose"] != "evaluation"
        or approval["image_manifest_sha256"] != review["image"]["sha256"]
        or approval["registry_sha256"] != REGISTRY_SHA256
        or any(
            ref not in approval["evidence"]
            for ref in (
                prepared,
                snapshot["context"]["authorization"],
                snapshot["release"],
                review["qualification"],
            )
        )
    ):
        raise ValueError(
            "Isolation must bind the exact qualified evaluator, prepared and released generation"
        )
    keys(review["sources"], set(IMPLEMENTATIONS), "pilot implementation sources")
    for role, expected in IMPLEMENTATIONS.items():
        keys(review["sources"][role], {"path", "sha256"}, "pilot source locator")
        if review["sources"][role]["sha256"] != expected:
            raise ValueError("Pilot implementation identity differs")
    selected, schedule = [], []
    for request in manifest["requests"]:
        generation = snapshot["cells"][request["request_id"]]["generation"]
        sidecar = snapshot["cells"][request["request_id"]]["admission"]
        if sidecar is None:
            continue
        admission = envelope.verify(root, snapshot["context"], request["request_id"], generation, sidecar)
        if admission["disposition"] == "accepted":
            selected.append((request, admission))
            schedule.append(
                {
                    "request_id": request["request_id"],
                    "implementation_sha256s": list(IMPLEMENTATIONS.values()),
                }
            )
    if envelope.pinned(root, {"path": SCHEDULE, "sha256": approval["schedule_sha256"]}) != {
        "version": 1,
        "requests": schedule,
    }:
        raise ValueError("Qualified isolation schedule must equal the accepted pilot selection")
    inputs = [
        envelope.execution_input(admission, snapshot["cells"][request["request_id"]]["admission"])
        for request, admission in selected
    ]
    if envelope.pinned(root, {"path": INPUTS, "sha256": binding["input_index_sha256"]}) != {
        "version": 1,
        "inputs": inputs,
    }:
        raise ValueError("Qualified isolation inputs differ from the accepted pilot selection")
    return binding, review, selected


def _reviewed_receipts(
    root: Path,
    snapshot: dict[str, Any],
    manifest: dict[str, Any],
) -> dict[str, str]:
    if snapshot["execution"]["path"] != f"{OUTPUT}/index.json":
        raise ValueError("Pilot execution index is outside the write-once assessment")
    index = envelope.pinned(root, snapshot["execution"])
    keys(index, {"version", "prepared", "review", "receipts"}, "write-once pilot receipt index")
    prepared = envelope.pinned(root, index["prepared"])
    if (
        type(index["version"]) is not int
        or index["version"] != 1
        or prepared["context"] != snapshot["context"]
        or prepared["release"] != snapshot["release"]
        or prepared["execution"] is not None
        or set(prepared["cells"]) != set(snapshot["cells"])
        or set(index["receipts"]) != set(snapshot["cells"])
    ):
        raise ValueError("Pilot assessment no longer matches independently reviewed preparation")
    binding, _, _ = _execution_scope(root, prepared, index["prepared"], index["review"], manifest)
    for request in manifest["requests"]:
        request_id = request["request_id"]
        original, current = prepared["cells"][request_id], snapshot["cells"][request_id]
        if any(original[k] != current[k] for k in ("generation", "admission")):
            raise ValueError("Pilot assessment changed prepared generation or admission")
        receipts = index["receipts"][request_id]
        keys(receipts, set(IMPLEMENTATIONS), "exact per-request indexed receipts")
        for role in IMPLEMENTATIONS:
            ref = receipts[role]
            if original[role] is not None or current[role] != ref:
                raise ValueError("Pilot assessment receipt differs from the write-once index")
            if ref is None:
                continue
            if ref["path"] != f"{OUTPUT}/{request['ordinal']:08d}-{role}.json":
                raise ValueError("Pilot execution receipt path differs from its exact slot")
            receipt = envelope.pinned(root, ref)
            if (
                receipt["image_id"] != IMAGE_ID
                or receipt["pilot_request_id"] != request_id
                or receipt["role"] != role
            ):
                raise ValueError("Pilot receipt image, request or implementation role mismatch")
    return binding


def _run_bound(request: ExecutionRequest, image: dict[str, Any], authority: dict[str, Any]) -> dict[str, Any]:
    """Reuse the restricted launcher with the same image and authority checked by the caller."""
    prepared = prepare(request)
    unresolved = ExecutionEvidence(
        "infrastructure_error",
        0,
        0,
        0,
        0,
        False,
        prepared.suite_sha256,
        prepared.implementation_sha256,
        {"backend": "manifest-gated restricted request"},
        "runtime_or_probe_unverified",
    )
    receipt: dict[str, Any] = {
        "image_id": IMAGE_ID,
        "execution_authorized": True,
        "authorization": authority,
        "complete": False,
        "outcome": unresolved.to_dict(),
    }
    try:
        with verified_runtime(image) as (control, image_id, profile, path, metadata):
            if image_id != IMAGE_ID:
                raise ValueError("Qualified image changed before isolated boundary")
            receipt.update(metadata)
            probe = _run_one(control, image_id, profile, path, "probe", boundary_verified=False)
            receipt["probe"] = probe
            if probe["boundary_verified"] and probe["cleanup_confirmed"]:
                report = _run_one(
                    control, image_id, profile, path, "request", boundary_verified=True, request=request
                )
                receipt["request"] = report
                receipt["outcome"] = report["outcome"]
                receipt["complete"] = report["outcome"]["status"] != "infrastructure_error"
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        receipt.update(complete=False, outcome=unresolved.to_dict())
    return receipt


def _bytes(root: Path, reference: dict[str, str]) -> bytes:
    with envelope.ordinary(root, reference["path"]).open("rb") as stream:
        raw = stream.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES or hashlib.sha256(raw).hexdigest() != reference["sha256"]:
        raise ValueError("Frozen isolation input changed")
    return raw


def execute(root: Path, prepared: dict[str, str], reviewed_execution: dict[str, str]) -> dict[str, str]:
    """Retain separate immutable receipts under the qualified, independently reviewed gate."""
    if root != request_backend.ROOT:
        raise ValueError("Isolation must use the owned exact approved checkout")
    snapshot, manifest, authority = _released(root, prepared)
    if snapshot["execution"] is not None or any(
        cell[role] is not None
        for cell in snapshot["cells"].values()
        for role in (*IMPLEMENTATIONS, "attribution")
    ):
        raise ValueError("Prepared selection already contains assessment evidence")
    for request in manifest["requests"]:
        _score(root, snapshot["context"], authority, request, snapshot["cells"][request["request_id"]], None)
    binding, review, selected = _execution_scope(root, snapshot, prepared, reviewed_execution, manifest)
    sources = {role: _bytes(root, ref) for role, ref in review["sources"].items()}
    folder = envelope.ordinary(root, "records/runs", directory=True) / f"{pilot.ROUTE}-assessment"
    folder.mkdir(mode=0o700)
    receipts: dict[str, dict[str, Any]] = {
        request["request_id"]: dict.fromkeys(IMPLEMENTATIONS) for request in manifest["requests"]
    }
    index_path = f"{OUTPUT}/index.json"
    try:
        for request, admission in selected:
            body = _bytes(root, admission["body"])
            request_id = request["request_id"]
            for role, source in sources.items():
                value = ExecutionRequest(body, source)
                image, current = request_backend.authorize(value, "evaluation")
                if (
                    image != envelope.pinned(root, review["image"])
                    or request_id not in current["authorized_request_ids"]
                    or any(current[key] != expected for key, expected in binding.items())
                ):
                    raise ValueError("Exact qualified image and request isolation authority required")
                receipt = _run_bound(value, image, current) | {"pilot_request_id": request_id, "role": role}
                path = f"{OUTPUT}/{request['ordinal']:08d}-{role}.json"
                raw = canonical(receipt)
                write_once(root / path, raw)
                receipts[request_id][role] = {"path": path, "sha256": hashlib.sha256(raw).hexdigest()}
                if receipt["complete"] is not True:
                    raise ValueError("Incomplete exact isolation; retained partial receipt")
    finally:
        index = canonical(
            {"version": 1, "prepared": prepared, "review": reviewed_execution, "receipts": receipts}
        )
        write_once(root / index_path, index)
    return {"path": index_path, "sha256": hashlib.sha256(index).hexdigest()}
