"""Exact prospective Mbpp/135 admission; records are published after external review."""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .adapter import Backend, _authorize_records, _run_shard
from .manifest import digest, keys, sha
from .primary_successor import CD_PREDECESSORS

RUN_ID = "team18-mbpp135-one-block-feasibility-20261128"
GATE = "config/freeze/mbpp135-one-block"
ROUTE = "mbpp135-one-block"
MANIFEST_SHA256 = (
    "120f81906ef352d4deb7b955c985b00ec421de9292c4c2a412f8eb60d42aa8b2"  # pragma: allowlist secret
)
MATERIAL_EVIDENCE = f"{GATE}/material-review-amendment.json"
MATERIAL_SHA256 = (
    "ffa4b9c1fbd941d5a64880fd1d469b1f41ebc82ed32d76c6df55c9d2f072be25"  # pragma: allowlist secret
)
BUDGET_ENVELOPE = {
    "path": f"{GATE}/conditional-budget-approval.json",
    "sha256": "b33d3cc4e7562ed0f3bbfd5485cd2f2581cf4b5696c523f3fac9dde63e80dc1b",  # pragma: allowlist secret
}
STAGED_CODE = {
    "src/test_anchoring/inference/one_block_pilot.py",
    "src/test_anchoring/inference/evaluation_runtime.py",
    "src/test_anchoring/inference/response_envelope.py",
    "src/test_anchoring/execution/one_block_pilot.py",
}
UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
CD_JOBS = {str(job) for job in range(7408961, 7408969)}
WALL_SECONDS = 3600
TOTAL_GPU_SECONDS = 68400
PREFLIGHT_SECONDS = 15 * 60
SCHEDULE = {"allocations": 1, "gpu_type": "a100", "gpus": 1, "seconds": WALL_SECONDS}


def manifest_digest(value: Any) -> str:
    """Admit only the reviewed one-shard, twelve-call manifest."""
    identity = digest(value)
    if identity != MANIFEST_SHA256:
        raise ValueError("Mbpp/135 one-block pilot requires the exact frozen manifest")
    return identity


def _launch(root: Path, evidence: list[dict[str, str]]) -> dict[str, Any]:
    """Verify links in the trusted publisher's reviewed launch records."""
    from .response_envelope import LIMIT, ordinary, pinned

    def reviewed(name: str, reference: Any) -> Any:
        keys(reference, {"path", "sha256"}, "separately reviewed pilot evidence")
        if reference not in evidence or reference["path"] != f"{GATE}/{name}.json":
            raise ValueError(f"Missing separate reviewed Mbpp/135 {name}")
        return pinned(root, reference)

    preflight_ref = next((ref for ref in evidence if ref["path"] == f"{GATE}/compute-preflight.json"), None)
    preflight = reviewed("compute-preflight", preflight_ref)
    keys(
        preflight,
        {
            "version",
            "evidence_type",
            "task",
            "decision",
            "pace",
            "engineering",
            "inventory",
            "checked_at",
            "launch_authorized",
        },
        "reviewed Mbpp/135 preflight",
    )
    owner = reviewed("owner-decision", preflight["decision"])
    pace = reviewed("pace-accounting", preflight["pace"])
    engineering = reviewed("engineering-acceptance", preflight["engineering"])
    keys(
        owner,
        {"version", "kind", "owner", "native_item", "approved_at", "expires_at", "approved", "proposal"},
        "authenticated Mbpp/135 owner decision",
    )
    keys(
        engineering,
        {
            "version",
            "kind",
            "reviewer_session",
            "source_head",
            "staged_inventory_sha256",
            "proposal_sha256",
            "accepted",
        },
        "Mbpp/135 engineering acceptance",
    )
    inventory = reviewed("staged-inventory", preflight["inventory"])
    keys(inventory, {"source_head", "files"}, "reviewed staged code inventory")
    proposal = owner["proposal"]
    keys(
        proposal,
        {
            "run_id",
            "manifest_sha256",
            "material_sha256",
            "request_count",
            "source_head",
            "staged_inventory_sha256",
            "runtime",
            "budget",
            "allocation",
            "total_gpu_seconds",
        },
        "Mbpp/135 launch proposal",
    )
    keys(
        pace,
        {"version", "kind", "observed_at", "proposal_sha256", "queue", "jobs", "raw_capture"},
        "authenticated PACE accounting",
    )
    binding = digest(proposal)
    raw = reviewed("pace-readonly-capture", pace["raw_capture"])
    if (
        type(preflight["version"]) is not int
        or preflight["version"] != 1
        or preflight["evidence_type"] != "compute_preflight"
        or preflight["task"] != "T095"
        or preflight["launch_authorized"] is not True
        or owner["version"] != 1
        or owner["kind"] != "verified_native_pilot_decision"
        or owner["owner"] != "florinbrunner"
        or owner["approved"] is not True
        or type(owner["native_item"]) is not str
        or not re.fullmatch(UUID, owner["native_item"])
        or engineering["version"] != 1
        or engineering["kind"] != "independent_pilot_engineering_review"
        or engineering["accepted"] is not True
        or engineering["proposal_sha256"] != binding
        or type(engineering["reviewer_session"]) is not str
        or not re.fullmatch(UUID, engineering["reviewer_session"])
        or pace["version"] != 1
        or pace["kind"] != "verified_course_queue_and_accounting"
        or pace["proposal_sha256"] != binding
        or raw != {k: pace[k] for k in ("observed_at", "queue", "jobs")}
        or pace["queue"] != []
        or proposal["run_id"] != RUN_ID
        or proposal["manifest_sha256"] != MANIFEST_SHA256
        or proposal["material_sha256"] != MATERIAL_SHA256
        or proposal["request_count"] != 12
        or proposal["allocation"] != SCHEDULE
        or type(proposal["total_gpu_seconds"]) is not int
        or not WALL_SECONDS <= proposal["total_gpu_seconds"] <= TOTAL_GPU_SECONDS
        or proposal["source_head"] != engineering["source_head"]
        or type(proposal["source_head"]) is not str
        or not re.fullmatch(r"[0-9a-f]{40}", proposal["source_head"])
        or proposal["staged_inventory_sha256"] != engineering["staged_inventory_sha256"]
        or proposal["staged_inventory_sha256"] != preflight["inventory"]["sha256"]
        or proposal["source_head"] != inventory["source_head"]
        or type(inventory["files"]) is not dict
        or set(inventory["files"]) != STAGED_CODE
        or proposal["runtime"] not in evidence
        or proposal["budget"] not in evidence
        or proposal["runtime"] == proposal["budget"]
        or any(
            type(value) is not int
            for value in (
                owner["approved_at"],
                owner["expires_at"],
                pace["observed_at"],
                preflight["checked_at"],
            )
        )
        or not owner["approved_at"] <= pace["observed_at"] <= preflight["checked_at"] < owner["expires_at"]
        or preflight["checked_at"] - pace["observed_at"] > PREFLIGHT_SECONDS
    ):
        raise ValueError("Exact approved Mbpp/135 launch, staging and fresh empty PACE queue required")
    for name, expected in inventory["files"].items():
        sha(expected)
        with ordinary(root, name).open("rb") as stream:
            raw_source = stream.read(LIMIT + 1)
        if len(raw_source) > LIMIT or hashlib.sha256(raw_source).hexdigest() != expected:
            raise ValueError("Reviewed staged source changed")
    return {
        "pilot_runtime": proposal["runtime"],
        "pilot_budget": proposal["budget"],
        "pilot_expiry": owner["expires_at"],
        "pilot_total_gpu_seconds": proposal["total_gpu_seconds"],
        "pilot_checked_at": preflight["checked_at"],
        "pilot_pace": preflight["pace"],
    }


def verify_budget(
    root: Path, authority: dict[str, Any], budget: dict[str, Any], receipts: dict[str, dict[str, Any]]
) -> None:
    """Require C/D terminal reconciliation and count only retained reservations."""
    from .evaluation_runtime import TERMINAL_STATES
    from .response_envelope import pinned

    jobs = pinned(root, authority["pilot_pace"])["jobs"]
    if type(jobs) is not dict or set(jobs) != set(CD_PREDECESSORS) | CD_JOBS:
        raise ValueError("Retain the ten earlier and eight C/D allocations")
    if budget["version"] != 2 or budget["total_gpu_seconds"] != authority["pilot_total_gpu_seconds"]:
        raise ValueError("Exact inclusive pilot budget required")
    reserved = set()
    for job_id, row in jobs.items():
        keys(row, {"state", "exit_code", "elapsed_seconds", "started", "reservation_sha256"}, "PACE job")
        reservation = row["reservation_sha256"]
        if (
            row["state"] not in TERMINAL_STATES
            or type(row["exit_code"]) is not str
            or not re.fullmatch(r"[0-9]+:[0-9]+", row["exit_code"])
            or type(row["elapsed_seconds"]) is not int
            or not 0 <= row["elapsed_seconds"] <= WALL_SECONDS
            or type(row["started"]) is not bool
        ):
            raise ValueError("Pending or unresolved C/D work still blocks the pilot")
        if reservation is None and job_id in CD_JOBS and row["started"] is False:
            if row["state"] == "COMPLETED" or row["elapsed_seconds"] != 0:
                raise ValueError("Absent C/D reservation requires terminal proof of no start")
            continue
        receipt = receipts.get(job_id, {})
        if (
            reservation is None
            or row["started"] is not True
            or reservation != CD_PREDECESSORS.get(job_id, reservation)
            or receipt.get("reservation_sha256") != reservation
            or receipt.get("terminal_state") != row["state"]
            or receipt.get("exit_code") != row["exit_code"]
            or receipt.get("elapsed_seconds") != row["elapsed_seconds"]
            or receipt.get("scheduler_accounting_sha256") != digest(row)
            or receipt.get("reserved_gpu_seconds") != WALL_SECONDS
        ):
            raise ValueError("Exact prior scheduler and reservation charge required")
        reserved.add(job_id)
    if (
        set(receipts) != reserved
        or budget["prior_gpu_seconds"] != 0
        or budget["total_gpu_seconds"] != (len(reserved) + 1) * WALL_SECONDS
    ):
        raise ValueError("All prior charges must be counted exactly once")


def authorize_once(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Verify distinct one-block generation authority without reading model output."""
    from .response_envelope import _validate_policy, ordinary, pinned

    for filename in ("generation-manifest.json", "generation-authorization.json"):
        ordinary(root, f"{GATE}/{filename}")
    manifest, authority = _authorize_records(root, "evaluation", GATE, manifest_digest)
    evidence = authority["evidence"]
    material_ref = {"path": MATERIAL_EVIDENCE, "sha256": MATERIAL_SHA256}
    if material_ref not in evidence:
        raise ValueError("Mbpp/135 requires its separate pre-output material disposition")
    material = pinned(root, material_ref)
    if (
        material["run_id"] != RUN_ID
        or material["pre_output"] is not True
        or material["existing_qualification"]["unresolved_substantive_concern"] is not False
        or material["private_human_review_intake"]["unresolved_substantive_concern"] is not False
    ):
        raise ValueError("Mbpp/135 material changed or needs independent escalation")
    policy_ref = next((ref for ref in evidence if ref["path"] == f"{GATE}/response-policy.json"), None)
    _validate_policy(
        pinned(root, policy_ref),
        {"path": f"{GATE}/generation-manifest.json", "sha256": authority["manifest_file_sha256"]},
    )
    if BUDGET_ENVELOPE not in evidence:
        raise ValueError("Exact conditional budget envelope required")
    budget_envelope = pinned(root, BUDGET_ENVELOPE)
    if (
        budget_envelope["c_d_priority"] is not True
        or budget_envelope["allocation_authorized"] is not False
        or budget_envelope["generation_authorized"] is not False
        or budget_envelope["exact_package_owner_approval_pending"] is not True
    ):
        raise ValueError("Budget envelope cannot confer launch authority")
    for ref in evidence:
        pinned(root, ref)
    return manifest, authority | _launch(root, evidence)


def run_shard(
    root: Path, *, shard: int, backend_factory: Callable[[dict[str, Any]], Backend]
) -> list[dict[str, Any]]:
    from .evaluation_runtime import BINDING, COURSE
    from .response_envelope import pinned

    def admit() -> tuple[dict[str, Any], dict[str, Any], dict[int, dict[str, Any]]]:
        manifest, authority = authorize_once(root)
        runtime = pinned(root, authority["pilot_runtime"])
        job = runtime["job"] | {"id": os.environ.get("SLURM_JOB_ID")}
        from .evaluation_runtime import validate_job

        validate_job(job)
        startup_path = root / BINDING
        from .adapter import read_record

        startup, _ = read_record(root, BINDING)
        reservation, _ = read_record(COURSE / "state", f"evaluation-job-{job['id']}.json")
        if (
            startup_path.is_symlink()
            or startup
            != {
                "version": 1,
                "runtime_sha256": authority["pilot_runtime"]["sha256"],
                "generation_authorization_sha256": authority["authorization_sha256"],
                "manifest_sha256": MANIFEST_SHA256,
                "job": job,
            }
            or reservation
            != {
                "version": 1,
                "runtime_sha256": authority["pilot_runtime"]["sha256"],
                "budget_sha256": authority["pilot_budget"]["sha256"],
                "job": job,
            }
            or os.environ.get("SLURM_CLUSTER_NAME") != job["cluster"]
            or os.environ.get("SLURM_JOB_USER") != job["principal"]
            or os.environ.get("SLURM_JOB_NAME") != job["name"]
        ):
            raise ValueError("Pilot shard requires its actual bound PACE startup and reservation")
        return manifest, authority, {}

    return _run_shard(root, "evaluation", shard, backend_factory, admit, ROUTE)
