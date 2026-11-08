"""Fixed two-reference batch and one serial isolated attempt; no host source execution."""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path
from typing import Any

from scripts.curation import build_supplement as builder
from scripts.curation import reference_batch03_baseline as baseline
from scripts.curation import validate_mbpp4 as common
from scripts.curation.supplement_mbpp4 import service_snapshot
from src.test_anchoring.execution.curation_types import admit_request_suite, request_grammar
from src.test_anchoring.execution.implementation_registry import parse_registry
from src.test_anchoring.execution.preparation import ExecutionRequest
from src.test_anchoring.execution.restricted_image import (
    BASE_IMAGE,
    host_hashes,
    source_snapshot,
    verify_inputs,
)
from src.test_anchoring.execution.restricted_launcher import _run_one, verified_runtime

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "records/curation/development-reference-batch-03-validation"
DRIVER = "scripts/curation/validate_reference_batch03.py"
BUILDER = "scripts/curation/build_supplement.py"
PYTHON = "/Users/florinbrunner/Documents/CSE 8803/course-project/.venv/bin/python"
IMAGE_KEYS = ("base_image", "inputs_sha256", "host_inputs_sha256", "profile_sha256")
# Separate lead-reviewed activation revisions are required before each phase.
BUILD_AUTHORIZED = True
EXECUTION_AUTHORIZED = True


def inputs() -> tuple[dict[str, Any], list[ExecutionRequest]]:
    prepared, artifacts = baseline.verified_master()
    registry_raw = baseline.read("config/sandbox/implementation-registry.json")
    if registry_raw != baseline.enrolled_registry():
        raise ValueError("active registry differs from exact two-reference batch")
    registry = {entry.implementation_sha256: entry.public_functions for entry in parse_registry(registry_raw)}
    requests = []
    schedule = []
    for index in range(24):
        item = prepared["schedule"][index]
        request = ExecutionRequest(artifacts[item["suite_path"]], artifacts[item["reference_path"]])
        identity = item["implementation_sha256"].removeprefix("sha256:")
        admitted = admit_request_suite(request, registry[identity])
        if admitted.predicted_cases != len(item["cases"]) or request_grammar(request) != item["admission"]:
            raise ValueError("fixed admission or case count differs")
        requests.append(request)
        schedule.append(
            {
                **{
                    key: item[key]
                    for key in (
                        "request_index",
                        "task_id",
                        "role",
                        "suite_path",
                        "suite_sha256",
                        "reference_path",
                        "implementation_sha256",
                        "admission",
                    )
                },
                "case_count": len(item["cases"]),
                "expected_outcome": item["proposed_expected_outcome"],
            }
        )
    image_path = f"{RECORDS}/image.json"
    image_digest = common.digest(baseline.read(image_path)) if (ROOT / image_path).exists() else None
    plan = {
        "version": 1,
        "task": "T038",
        "evidence_type": "fixed isolated reference batch plan; no execution evidence",
        "research_approval": False,
        "build_authorized": BUILD_AUTHORIZED,
        "execution_authorized": EXECUTION_AUTHORIZED,
        "build_target": "reference-batch03",
        "preparation_plan_sha256": baseline.MASTER,
        "preparation_commit": "git:399658d340a0c4006fcf6a52621a6c9ef958ef4d",
        "candidate_commit": prepared["candidate_commit"],
        "baseline_verifier_sha256": common.digest(
            baseline.read("scripts/curation/reference_batch03_baseline.py")
        ),
        "driver_sha256": common.digest(baseline.read(DRIVER)),
        "build_operator_sha256": common.digest(baseline.read(BUILDER)),
        "build_operator_command": [
            PYTHON,
            "-m",
            "scripts.curation.build_supplement",
            "--target",
            "reference-batch03",
            "--reviewed-operator-sha256",
            common.digest(baseline.read(BUILDER)),
            "--reviewed-plan-sha256",
            "$PLAN_SHA256",
        ],
        "build_command": builder.BUILD_COMMAND,
        "command": [PYTHON, "-m", "scripts.curation.validate_reference_batch03", "--execute"],
        "base_image": BASE_IMAGE,
        "inputs_sha256": {
            name: hashlib.sha256(raw).hexdigest() for name, raw in sorted(source_snapshot().items())
        },
        "host_inputs_sha256": dict(sorted(host_hashes().items())),
        "profile_sha256": hashlib.sha256(baseline.read("config/sandbox/seccomp.json")).hexdigest(),
        "image_manifest_path": image_path,
        "image_manifest_sha256": image_digest,
        "image_status": "Absent; no claimed image or runtime proof."
        if image_digest is None
        else "Build-verified candidate manifest; fresh isolation proof remains pending.",
        "probe_count": 1,
        "request_count": 24,
        "original_input_count": 213,
        "proposed_domain_input_count": 212,
        "upstream_only_input_count": 1,
        "separate_control_count": 11,
        "expected_distinct_cleaned_containers": 25,
        "max_cases_per_request": 10,
        "scientific_limit": "Reference engineering evidence only. Keep 212 proposed-domain originals, the one upstream-only three-False original and eleven separate controls distinct. The empty-list Mbpp/554 control is an explicitly proposed domain extension, not human adoption. Aarnav retains candidate custody and two distinct human specification/reference reviews before defects. Deferred Mbpp/429 remains outside this task.",
        "target_dates": {"ready": "2026-11-19", "recovery": "2026-11-26"},
        "schedule": schedule,
        "retention": "One exclusive attempt; persist raw receipts before interpretation. Stop on mismatch or uncertain boundary/cleanup; retain global request indices, all planned denominators, unstarted/unretained counts, and every planned original and control. No automatic retry.",
        "diagnostic_limit": "Assertion outcomes only; no generic same-call actual-value diagnostics.",
        "next_action": "One reviewed build completed; do not rebuild. Execution activation is prepared for independent exact-head review of the image, capacity evidence, command and full unchanged schedule. The lead must approve the exact revision and plan before the sole fresh probe and 24 serial requests. No probe or reference run has occurred; any failure is retained without automatic retry.",
    }
    return plan, requests


def verified_plan() -> tuple[dict[str, Any], list[ExecutionRequest]]:
    plan, requests = inputs()
    if baseline.read(f"{RECORDS}/execution-plan.json") != common.encoded(plan):
        raise ValueError("execution plan differs from source, schedule or build inputs")
    return plan, requests


def execute() -> dict[str, Any]:
    """Retain one reviewed serial attempt; every candidate call stays in verified isolation."""
    plan, requests = verified_plan()
    if plan["execution_authorized"] is not True:
        raise ValueError("development reference execution is not authorized")
    image_raw = baseline.read(plan["image_manifest_path"])
    manifest = common.json_value(image_raw)
    if common.digest(image_raw) != plan["image_manifest_sha256"] or any(
        manifest[key] != plan[key] for key in IMAGE_KEYS
    ):
        raise ValueError("image differs from reviewed execution plan")
    verify_inputs(manifest)
    parent = ROOT / RECORDS
    if parent.is_symlink() or not parent.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("attempt directory escapes checkout")
    directory = parent / "attempt-01"
    directory.mkdir(mode=0o700)
    result: dict[str, Any] = {
        "evidence_type": "curation reference validation; not human approval, model output or held-out evidence",
        "research_approval": False,
        "complete": False,
        "planned_original_inputs": 213,
        "planned_proposed_domain_inputs": 212,
        "planned_upstream_only_inputs": 1,
        "planned_separate_controls": 11,
        "planned_requests": 24,
        "planned_distinct_cleaned_containers": 25,
        "confirmed_distinct_cleaned_containers": 0,
        "probe_started": False,
        "probe_retained": False,
        "retained_requests": 0,
        "started_requests": 0,
        "unstarted_requests": 24,
        "unretained_requests": 24,
        "shared_services_unchanged": False,
        "prepared_evidence_unchanged": False,
        "reason": "attempt interrupted or unresolved",
    }
    try:
        common.write_new(directory, "plan.json", common.encoded(plan))
        common.write_new(directory, "image.json", image_raw)
        with verified_runtime(manifest) as (control, image, profile, path, metadata):
            common.write_new(directory, "runtime.json", common.encoded(metadata))
            before = service_snapshot(control, directory, "services-before")
            try:
                if not all(row["running"] is True and row["health"] in (None, "healthy") for row in before):
                    raise ValueError("shared service already stopped or unhealthy")
                common.write_new(
                    directory,
                    "probe-intent.json",
                    common.encoded(
                        {
                            "status": "Reserved before probe launch; no receipt means unresolved execution and cleanup."
                        }
                    ),
                )
                result["probe_started"] = True
                probe = _run_one(control, image, profile, path, "probe", boundary_verified=False)
                common.write_new(directory, "probe.json", common.encoded(probe))
                result["probe_retained"] = True
                seen: set[str] = set()
                if (
                    probe.get("cleanup_confirmed") is True
                    and type(probe.get("container_id")) is str
                    and probe["container_id"]
                ):
                    seen.add(probe["container_id"])
                result["confirmed_distinct_cleaned_containers"] = len(seen)
                if probe.get("boundary_verified") is not True or len(seen) != 1:
                    raise ValueError("probe unresolved")
                for request, scheduled in zip(requests, plan["schedule"], strict=True):
                    index = scheduled["request_index"]
                    common.write_new(
                        directory,
                        f"request-{index:02d}-intent.json",
                        common.encoded(
                            {
                                "request_index": index,
                                "suite_sha256": scheduled["suite_sha256"],
                                "implementation_sha256": scheduled["implementation_sha256"],
                                "status": "Reserved before launcher invocation; without a receipt, execution and cleanup are unresolved.",
                            }
                        ),
                    )
                    result["started_requests"] += 1
                    result["unstarted_requests"] -= 1
                    item = _run_one(
                        control, image, profile, path, "request", boundary_verified=True, request=request
                    )
                    common.write_new(directory, f"request-{index:02d}.json", common.encoded(item))
                    result["retained_requests"] += 1
                    result["unretained_requests"] -= 1
                    matched = common.matched(item, request, scheduled["expected_outcome"], seen)
                    if (
                        item.get("cleanup_confirmed") is True
                        and type(item.get("container_id")) is str
                        and item["container_id"]
                    ):
                        seen.add(item["container_id"])
                    else:
                        matched = False
                    result["confirmed_distinct_cleaned_containers"] = len(seen)
                    if not matched:
                        raise ValueError(f"request {index} unresolved or mismatched")
                if len(seen) != plan["expected_distinct_cleaned_containers"]:
                    raise ValueError("distinct cleaned container count differs")
            finally:
                after = service_snapshot(control, directory, "services-after")
                result["shared_services_unchanged"] = before == after
                if before != after:
                    raise ValueError("shared service baseline changed")
        result.update(complete=True, reason=None)
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as error:
        result.update(complete=False, reason=f"{type(error).__name__}: {error}")
    finally:
        try:
            current, _ = verified_plan()
            result["prepared_evidence_unchanged"] = current == plan
        except (OSError, ValueError, KeyError, TypeError):
            result["prepared_evidence_unchanged"] = False
        if not result["prepared_evidence_unchanged"]:
            result.update(complete=False, reason="prepared evidence preservation could not be verified")
        common.write_new(directory, "summary.json", common.encoded(result))
    return result


def main() -> int:
    if sys.argv[1:] == ["--plan"]:
        plan, _ = verified_plan()
        print(common.encoded(plan).decode(), end="")
        return 0
    if sys.argv[1:] != ["--execute"]:
        raise ValueError("only --plan or the separately authorized --execute command is accepted")
    result = execute()
    print(common.encoded(result).decode(), end="")
    return 0 if result["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
