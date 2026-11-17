"""One fixed 143-request reference attempt; stored Python remains inert on the host."""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path
from typing import Any

from scripts.curation import qualify_reference_batch04 as qualification
from scripts.curation import reference_batch04_admission as baseline
from scripts.curation import validate_mbpp4 as common
from scripts.curation.supplement_mbpp4 import service_snapshot
from src.test_anchoring.execution.preparation import ExecutionRequest
from src.test_anchoring.execution.restricted_image import verify_inputs
from src.test_anchoring.execution.restricted_launcher import _run_one, verified_runtime

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "records/curation/development-reference-batch-04-validation"
PRIVATE_RECORDS = Path("/Users/florinbrunner/Documents/CSE 8803/course-project/.agent-state/T060")
DRIVER = "scripts/curation/validate_reference_batch04.py"
PYTHON = "/Users/florinbrunner/Documents/CSE 8803/course-project/.venv/bin/python3.12"
IMAGE_KEYS = qualification.IMAGE_KEYS
# A separate reviewed activation commit is required before any Docker access.
EXECUTION_AUTHORIZED = False


def inputs() -> tuple[dict[str, Any], list[ExecutionRequest]]:
    """Bind the complete frozen schedule using bounded bytes and pure-data JSON only."""
    prepared, artifacts = baseline.verified_master()
    if baseline.read("config/sandbox/implementation-registry.json") != baseline.enrolled_registry():
        raise ValueError("active registry differs from exact nine-reference enrollment")
    qualification.verified_build()
    image_path = "config/sandbox/reusable-image.json"
    image_raw = baseline.read(image_path)
    image = common.json_value(image_raw)
    if image_raw != baseline.read(f"{qualification.RECORDS}/image.json"):
        raise ValueError("reusable image differs from qualified image")
    verify_inputs(image)
    if hashlib.sha256(baseline.read("config/sandbox/seccomp.json")).hexdigest() != image["profile_sha256"]:
        raise ValueError("qualified profile differs")
    schedule = [
        {**row, "expected_outcome": ["passed", row["case_count"], row["case_count"], 0]}
        for row in baseline.schedule()
    ]
    requests = [
        ExecutionRequest(artifacts[row["suite_path"]], artifacts[row["reference_path"]]) for row in schedule
    ]
    plan = {
        "version": 1,
        "task": "T060",
        "evidence_type": "fixed development reference engineering plan; no execution evidence",
        "research_approval": False,
        "build_authorized": False,
        "execution_authorized": EXECUTION_AUTHORIZED,
        "preparation_plan_sha256": baseline.MASTER,
        "preparation_commit": baseline.PREPARATION_COMMIT,
        "admission_plan_sha256": common.digest(common.encoded(baseline.admission_plan())),
        "baseline_verifier_sha256": common.digest(
            baseline.read("scripts/curation/reference_batch04_admission.py")
        ),
        "driver_sha256": common.digest(baseline.read(DRIVER)),
        "orchestration_inputs_sha256": {
            name: common.digest(baseline.read(name))
            for name in (
                "scripts/curation/prepare_reference_batch04.py",
                "scripts/curation/validate_mbpp4.py",
                "scripts/curation/supplement_mbpp4.py",
            )
        },
        "qualification_driver_sha256": common.digest(baseline.read(qualification.DRIVER)),
        "qualification_result_sha256": common.digest(baseline.read(f"{qualification.RECORDS}/result.json")),
        "command": [PYTHON, "-m", "scripts.curation.validate_reference_batch04", "--execute"],
        **{key: image[key] for key in IMAGE_KEYS},
        "image_id": image["image_id"],
        "image_manifest_path": image_path,
        "image_manifest_sha256": common.digest(image_raw),
        "private_attempt_evidence": str(PRIVATE_RECORDS / "reference-attempt-01"),
        "probe_count": 1,
        **{
            key: prepared[key]
            for key in (
                "request_count",
                "original_input_count",
                "proposed_domain_input_count",
                "upstream_only_input_count",
                "separate_control_count",
            )
        },
        "expected_distinct_cleaned_containers": 144,
        "resources": baseline.preparation.RESOURCES,
        "aggregate_bounds": {
            "containers": 144,
            "in_container_seconds": 1440,
            "max_active_containers": 1,
            "automatic_retries": 0,
        },
        "schedule": schedule,
        "retention": "One exclusive attempt. Write launch intents and raw receipts before interpretation, preserve partial counts and all planned denominators. Continue normal completed assertion outcomes in unchanged order; stop immediately on infrastructure, timeout, invalid admission/report, resource insufficiency, identity, boundary or cleanup uncertainty. No retry, repair, new limits or suite trimming.",
        "retention_basis": "T054 prepare_reference_batch04.GATES[3] stops on resource insufficiency. T057 mismatch-stop applies to its separate one-control qualification (full_validation_authorized=false), not this full schedule. Both historical plans remain unchanged; ordinary assertion outcomes here are retained while continuing all 143 requests.",
        "exposure_date": "2026-11-16",
        "exposure": "Mbpp/389 n=33 separate control (global request 69, local 45) already passed once in T057 engineering qualification. This unchanged full batch repeats that exposure; it is not independent scientific validation or an automatic retry. Preserve all 903 originals, including seven upstream-only Boolean diagnostics, and 69 separate controls.",
        "scientific_limit": "Engineering evidence only; no human domain/reference/defect/witness verdict, held-out or model result. Aarnav retains material and human-review custody. Mbpp/429 remains excluded behind its human oracle-before-use gate. This substep does not complete T060's all-20 technical-material closure.",
        "next_action": "Independent exact-head source/plan review, current image/capacity/shared-state review and affirmative lead activation are required before one fresh probe and the unchanged 143-request schedule. No build or download.",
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
    parent = PRIVATE_RECORDS
    if parent.is_symlink() or parent.resolve() != parent or not parent.is_dir():
        raise ValueError("attempt directory escapes checkout")
    directory = parent / "reference-attempt-01"
    directory.mkdir(mode=0o700)
    result: dict[str, Any] = {
        "evidence_type": "development reference engineering attempt; not human approval or held-out evidence",
        "research_approval": False,
        "complete": False,
        "planned_original_inputs": 903,
        "planned_proposed_domain_inputs": 896,
        "planned_upstream_only_inputs": 7,
        "planned_separate_controls": 69,
        "planned_requests": 143,
        "planned_distinct_cleaned_containers": 144,
        "confirmed_distinct_cleaned_containers": 0,
        "probe_started": False,
        "probe_retained": False,
        "retained_requests": 0,
        "started_requests": 0,
        "unstarted_requests": 143,
        "unretained_requests": 143,
        "shared_services_unchanged": False,
        "prepared_evidence_unchanged": False,
        "assertion_mismatch_indices": [],
        "validation_passed": False,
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
                    index = scheduled["global_request_index"]
                    common.write_new(
                        directory,
                        f"request-{index:03d}-intent.json",
                        common.encoded(
                            {
                                "global_request_index": index,
                                "local_request_index": scheduled["request_index"],
                                "task_id": scheduled["task_id"],
                                "suite_sha256": scheduled["suite_sha256"],
                                "implementation_sha256": scheduled["implementation_sha256"],
                                "status": "Reserved before launcher invocation; without a receipt, execution and cleanup are unresolved.",
                            }
                        ),
                    )
                    result["started_requests"] += 1
                    result["unstarted_requests"] -= 1
                    common.write_new(directory, f"request-{index:03d}-started.json", common.encoded(result))
                    item = _run_one(
                        control, image, profile, path, "request", boundary_verified=True, request=request
                    )
                    common.write_new(directory, f"request-{index:03d}.json", common.encoded(item))
                    result["retained_requests"] += 1
                    result["unretained_requests"] -= 1
                    outcome = item.get("outcome", {})
                    expected = scheduled["expected_outcome"]
                    # The trusted launcher reports ordinary assertion failure separately from infrastructure.
                    actual = [outcome.get(key) for key in ("status", "collected", "passed", "failed")]
                    ordinary = (
                        actual[0] in ("passed", "failed")
                        and type(actual[1]) is int
                        and actual[1] == scheduled["case_count"]
                        and type(actual[2]) is int
                        and type(actual[3]) is int
                        and actual[2] >= 0
                        and actual[3] >= 0
                        and actual[2] + actual[3] == actual[1]
                        and (
                            (actual[0] == "passed" and actual[3] == 0)
                            or (actual[0] == "failed" and actual[3] > 0)
                        )
                        and outcome.get("skipped") == 0
                        and outcome.get("trusted_outer_completion") is True
                    )
                    matched = ordinary and common.matched(item, request, actual, seen)
                    if (
                        item.get("cleanup_confirmed") is True
                        and type(item.get("container_id")) is str
                        and item["container_id"]
                    ):
                        seen.add(item["container_id"])
                    else:
                        matched = False
                    result["confirmed_distinct_cleaned_containers"] = len(seen)
                    if matched and actual != expected:
                        result["assertion_mismatch_indices"].append(index)
                    common.write_new(directory, f"request-{index:03d}-retained.json", common.encoded(result))
                    if not matched:
                        raise ValueError(
                            f"request {index} infrastructure, identity, resource or cleanup unresolved"
                        )
                if len(seen) != plan["expected_distinct_cleaned_containers"]:
                    raise ValueError("distinct cleaned container count differs")
            finally:
                after = service_snapshot(control, directory, "services-after")
                result["shared_services_unchanged"] = before == after
                if before != after:
                    raise ValueError("shared service baseline changed")
        result.update(complete=True, validation_passed=not result["assertion_mismatch_indices"], reason=None)
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as error:
        result.update(complete=False, reason=f"{type(error).__name__}: {error}")
    finally:
        try:
            current, _ = verified_plan()
            result["prepared_evidence_unchanged"] = current == plan
        except (OSError, ValueError, KeyError, TypeError):
            result["prepared_evidence_unchanged"] = False
        if not result["prepared_evidence_unchanged"]:
            result.update(
                complete=False,
                validation_passed=False,
                reason="prepared evidence preservation could not be verified",
            )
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
    return 0 if result["complete"] and result["validation_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
