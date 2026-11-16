"""One fixed Lucas engineering qualification; no stored Python host admission or execution."""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path
from typing import Any

from scripts.curation import build_supplement as builder
from scripts.curation import reference_batch04_admission as baseline
from scripts.curation import validate_mbpp4 as common
from scripts.curation.supplement_mbpp4 import service_snapshot
from src.test_anchoring.execution.preparation import ExecutionRequest
from src.test_anchoring.execution.restricted_image import (
    BASE_IMAGE,
    host_hashes,
    source_snapshot,
    verify_inputs,
)
from src.test_anchoring.execution.restricted_launcher import _run_one, verified_runtime

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "records/curation/development-reference-batch-04-qualification"
PRIVATE_RECORDS = Path("/Users/florinbrunner/Documents/CSE 8803/course-project/.agent-state/T057")
DRIVER = "scripts/curation/qualify_reference_batch04.py"
BUILDER = "scripts/curation/build_supplement.py"
PYTHON = "/Users/florinbrunner/Documents/CSE 8803/course-project/.venv/bin/python"
IMAGE_KEYS = ("base_image", "inputs_sha256", "host_inputs_sha256", "profile_sha256")
# Separate lead-reviewed activation revisions are required before each phase.
BUILD_AUTHORIZED = True
EXECUTION_AUTHORIZED = True
BUILT_PLAN_SHA256 = "sha256:ebe01e2092f4d840f2da69a9ff7ce7eb62594d294a5cf066d95c685a018b738b"
BUILD_EVIDENCE_SHA256 = "sha256:e040ea431b996945b935e012585ea909c1fa15514826d6dbd4c5882a4fa535b2"


def verified_build(root: Path = ROOT) -> dict[str, bytes]:
    """Bind one observed build to its immutable plan, literal log and exact image inputs."""
    names = ("build-plan.json", "build-01.json", "build-output.txt", "image.json")
    files = {f"{RECORDS}/{name}": baseline.preparation.read(f"{RECORDS}/{name}", root) for name in names}
    plan_raw, record_raw, output, image_raw = (files[f"{RECORDS}/{name}"] for name in names)
    if common.digest(plan_raw) != BUILT_PLAN_SHA256 or common.digest(record_raw) != BUILD_EVIDENCE_SHA256:
        raise ValueError("fixed build evidence differs")
    plan, record, image = (common.json_value(raw) for raw in (plan_raw, record_raw, image_raw))
    verify_inputs(image)
    observed = record["observed_image"]
    if (
        record["build_plan_sha256"] != common.digest(plan_raw)
        or record["build_operator_sha256"] != plan["build_operator_sha256"]
        or record["build_operator_sha256"] != common.digest(baseline.read(BUILDER))
        or record["build_output_path"] != f"{RECORDS}/build-output.txt"
        or record["build_output_sha256"] != common.digest(output)
        or record["image_manifest_sha256"] != common.digest(image_raw)
        or record["candidate_manifest"] != image
        or any(image[key] != plan[key] for key in IMAGE_KEYS)
        or observed["Id"] != image["image_id"]
        or observed["Architecture"] != "arm64"
        or record["runtime_verified"] is not False
        or record["shared_services_unchanged"] is not True
        or record["shared_services_count"] != 8
        or record["remaining_course_containers"] != []
        or record["owned_context_removed"] is not True
        or record["build_capture"]
        != {
            "client_reaped": True,
            "input_complete": True,
            "input_error": None,
            "input_requested": 0,
            "input_written": 0,
            "overflow": False,
            "returncode": 0,
            "timed_out": False,
        }
        or b"#6 CACHED\n" not in output
        or b"#7 CACHED\n" not in output
        or b"Downloading" in output
        or f"writing image {image['image_id']} done".encode() not in output
    ):
        raise ValueError("build/image/output identity or preservation evidence differs")
    return files


def inputs() -> tuple[dict[str, Any], list[ExecutionRequest]]:
    """Hash/data verification only; actual suite admission is exclusively in-container."""
    prepared, artifacts = baseline.verified_master()
    if baseline.read("config/sandbox/implementation-registry.json") != baseline.enrolled_registry():
        raise ValueError("active registry differs from exact nine-reference enrollment")
    schedule = baseline.schedule()
    selected = schedule[69]
    if (
        selected["task_id"],
        selected["request_index"],
        selected["role"],
        selected["case_count"],
        selected["suite_sha256"],
        selected["implementation_sha256"],
    ) != (
        "Mbpp/389",
        45,
        "separate_controls",
        1,
        "sha256:9e61a4fa1d547ace50c701411a47a290ee48dac9c0c2f71a41728329c46f434d",
        "sha256:1f44f681bbc1ee3569a67c411b00a689ef94736eba4536e7df1a9f66ccb0b6bb",
    ):
        raise ValueError("qualification identity differs")
    original = baseline.value(artifacts[f"{baseline.preparation.RECORDS}/plans/mbpp-389.json"])["schedule"][
        45
    ]
    if original["cases"][0]["original_args"] != [33]:
        raise ValueError("qualification input differs")
    image_path = f"{RECORDS}/image.json"
    image_digest = common.digest(baseline.read(image_path)) if (ROOT / image_path).exists() else None
    if image_digest is not None:
        verified_build()
    plan = {
        "version": 1,
        "task": "T057",
        "evidence_type": "one engineering resource qualification; full 143-request validation unexecuted",
        "research_approval": False,
        "build_authorized": BUILD_AUTHORIZED,
        "execution_authorized": EXECUTION_AUTHORIZED,
        "full_validation_authorized": False,
        "build_target": "reference-batch04-qualification",
        "preparation_plan_sha256": baseline.MASTER,
        "preparation_commit": baseline.PREPARATION_COMMIT,
        "admission_plan_sha256": common.digest(common.encoded(baseline.admission_plan())),
        "baseline_verifier_sha256": common.digest(
            baseline.read("scripts/curation/reference_batch04_admission.py")
        ),
        "driver_sha256": common.digest(baseline.read(DRIVER)),
        "build_operator_sha256": common.digest(baseline.read(BUILDER)),
        "build_operator_command": [
            PYTHON,
            "-m",
            "scripts.curation.build_supplement",
            "--target",
            "reference-batch04-qualification",
            "--reviewed-operator-sha256",
            common.digest(baseline.read(BUILDER)),
            "--reviewed-plan-sha256",
            "$PLAN_SHA256",
        ],
        "build_command": builder.BUILD_COMMAND,
        "command": [PYTHON, "-m", "scripts.curation.qualify_reference_batch04", "--execute"],
        "base_image": BASE_IMAGE,
        "inputs_sha256": {
            name: hashlib.sha256(raw).hexdigest() for name, raw in sorted(source_snapshot().items())
        },
        "host_inputs_sha256": dict(sorted(host_hashes().items())),
        "profile_sha256": hashlib.sha256(baseline.read("config/sandbox/seccomp.json")).hexdigest(),
        "image_manifest_path": image_path,
        "image_manifest_sha256": image_digest,
        "image_status": "Absent; build and boundary proof pending."
        if image_digest is None
        else "Candidate image; fresh boundary proof required.",
        "private_build_evidence": str(builder.BATCH04_PRIVATE_BUILD),
        "private_attempt_evidence": str(PRIVATE_RECORDS / "qualification-attempt-01"),
        "probe_count": 1,
        "request_count": 1,
        "expected_distinct_cleaned_containers": 2,
        "qualification": {
            **selected,
            "input": [33],
            "recursive_calls": 11405773,
            "depth_bound": 34,
            "expected_outcome": ["passed", 1, 1, 0],
        },
        "schedule": [{**selected, "expected_outcome": ["passed", 1, 1, 0]}],
        "future_validation_schedule": schedule,
        "future_validation_denominators": {
            key: prepared[key]
            for key in (
                "original_input_count",
                "proposed_domain_input_count",
                "upstream_only_input_count",
                "separate_control_count",
                "request_count",
            )
        },
        "resources": baseline.preparation.RESOURCES,
        "retention": "One probe and one unchanged control, no retry. Persist raw/partial receipts before interpretation. Stop on mismatch or uncertain boundary/cleanup. Original 143 requests remain unexecuted and unchanged.",
        "exposure": "A later full validation must prospectively disclose repeated control exposure; this is neither an automatic retry nor independent scientific evidence.",
        "scientific_limit": "One pass cannot prove every suite resource-safe. Human scientific reference/domain/defect/witness reviews remain pending. Mbpp/429 remains excluded with its human oracle-before-use gate.",
        "next_action": "Independent exact-head source/command review before build; separate image/source/capacity review and affirmative lead activation before one probe plus one control. No full batch activation.",
    }
    request = ExecutionRequest(artifacts[selected["suite_path"]], artifacts[selected["reference_path"]])
    return plan, [request]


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
    directory = parent / "qualification-attempt-01"
    directory.mkdir(mode=0o700)
    result: dict[str, Any] = {
        "evidence_type": "one engineering resource qualification; full validation unexecuted",
        "full_validation_denominators": plan["future_validation_denominators"],
        "research_approval": False,
        "complete": False,
        "planned_original_inputs": 0,
        "planned_proposed_domain_inputs": 0,
        "planned_upstream_only_inputs": 0,
        "planned_separate_controls": 1,
        "planned_requests": 1,
        "planned_distinct_cleaned_containers": 2,
        "confirmed_distinct_cleaned_containers": 0,
        "probe_started": False,
        "probe_retained": False,
        "retained_requests": 0,
        "started_requests": 0,
        "unstarted_requests": 1,
        "unretained_requests": 1,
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
