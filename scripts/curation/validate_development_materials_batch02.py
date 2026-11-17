"""One fixed fifteen-task engineering qualification; source admission stays in verified isolation."""

from __future__ import annotations

import hashlib
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from scripts.curation import build_supplement as builder
from scripts.curation import development_materials_batch02 as baseline
from scripts.curation import validate_mbpp4 as common
from scripts.curation.supplement_mbpp4 import service_snapshot
from src.test_anchoring.execution import implementation_registry
from src.test_anchoring.execution.contract import Observation
from src.test_anchoring.execution.framing import frame_request
from src.test_anchoring.execution.preparation import ExecutionRequest, prepare
from src.test_anchoring.execution.restricted_image import (
    BASE_IMAGE,
    host_hashes,
    source_snapshot,
    verify_inputs,
)
from src.test_anchoring.execution.restricted_launcher import _run_one, verified_runtime
from src.test_anchoring.execution.restricted_report import report_evidence

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "records/curation/development-materials-batch-02-validation"
PRIVATE_RECORDS = Path("/Users/florinbrunner/Documents/CSE 8803/course-project/.agent-state/T065")
DRIVER = "scripts/curation/validate_development_materials_batch02.py"
BUILDER = "scripts/curation/build_supplement.py"
PYTHON = "/Users/florinbrunner/Documents/CSE 8803/course-project/.venv/bin/python3.12"
IMAGE_KEYS = (
    "base_image",
    "inputs_sha256",
    "host_inputs_sha256",
    "profile_sha256",
    "dependency_base",
    "source_map",
)
BUILD_AUTHORIZED = False
EXECUTION_AUTHORIZED = False
ATTEMPT_CUSTODY_SHA256 = "sha256:6bac60d9752663b77fb9be44ab496044bfb5adaa79cc905cb6027b5f0a115953"
IMAGE_REGISTRY_SHA256 = "738c07be677c48f5bdc372c5122d7b906a38e873a338ca0647b57c0b3455142d"
BUILD_ARTIFACTS = {
    "build-image.json": "sha256:b3c3693c5fb28b35c2f249add8b153535ed6b839112d0c82bfe8f70dc9f3748c",
    "build-plan.json": "sha256:91c9f9c466d6f6c547fb2217edc5552f76d99c0832184e1fd607a4f1885bd5a7",
    "build-custody.json": "sha256:d144b65e67c5bfe296e948aef3bf48f666406329069a50959f91ab0090603e67",
}


@contextmanager
def fixed_registry() -> Iterator[None]:
    """Select the predeclared image registry for this fixed host driver only."""
    default = ROOT / "config/sandbox/implementation-registry.json"
    selected = ROOT / baseline.RECORDS / "implementation-registry.json"
    if implementation_registry.REGISTRY_PATH != default:
        raise ValueError("unexpected ambient registry selector")
    raw = baseline.read(f"{baseline.RECORDS}/implementation-registry.json")
    if hashlib.sha256(raw).hexdigest() != IMAGE_REGISTRY_SHA256 or raw != baseline.enrolled_registry():
        raise ValueError("fixed image registry identity differs")
    implementation_registry.REGISTRY_PATH = selected
    try:
        yield
    finally:
        implementation_registry.REGISTRY_PATH = default


def original_attempt() -> dict[str, Any]:
    """Verify immutable custody before reading the stopped attempt as inert data."""
    raw = baseline.read(f"{RECORDS}/attempt-01-custody.json")
    if common.digest(raw) != ATTEMPT_CUSTODY_SHA256:
        raise ValueError("original attempt custody differs")
    custody = common.json_value(raw)
    values = {}
    for name, identity in custody["files"].items():
        raw = baseline.read(f"{RECORDS}/attempt-01/{name}")
        if common.digest(raw) != identity:
            raise ValueError("original attempt artifact differs")
        if name.endswith(".json"):
            values[name] = common.json_value(raw)
    return {"custody": custody, **values}


def adoption_replay() -> dict[str, Any]:
    """Replay actual retained frames strictly; preserve the original infrastructure result."""
    original = original_attempt()
    plan, image = original["plan.json"], original["image.json"]
    schedule, requests = baseline.schedule()
    if plan["schedule"] != schedule or plan["request_count"] != 30:
        raise ValueError("original qualification schedule differs")
    current_image = {name: hashlib.sha256(raw).hexdigest() for name, raw in source_snapshot().items()}
    current_host = host_hashes()
    if (
        current_image != plan["inputs_sha256"]
        or image["inputs_sha256"] != current_image
        or any(
            value != current_host[name]
            for name, value in plan["host_inputs_sha256"].items()
            if name != DRIVER
        )
        or image["host_inputs_sha256"] != plan["host_inputs_sha256"]
        or original["runtime.json"]["inputs_sha256"] != current_image
        or original["custody"]["source_commit"] != "ef8f18755ecccc635da9842ec87c03cba1411fe3"
        or original["activation.json"]["source_commit"] != original["custody"]["source_commit"]
        or original["activation.json"]["approved"] is not True
        or original["activation.json"]["plan_sha256"] != original["custody"]["files"]["plan.json"]
        or original["summary.json"]["started_requests"] != 1
        or original["summary.json"]["unstarted_requests"] != 29
        or original["summary.json"]["complete"] is not False
        or original["summary.json"]["shared_services_unchanged"] is not True
        or original["summary.json"]["prepared_evidence_unchanged"] is not True
    ):
        raise ValueError("original source, authority or denominator differs")
    item, probe = original["request-00.json"], original["probe.json"]
    for observed in (item, probe):
        state, capture = observed["outer_state"], observed["capture"]
        if (
            observed["boundary_verified"] is not True
            or observed["configuration_verified"] is not True
            or observed["cleanup_confirmed"] is not True
            or observed["removal_response_uncertain"] is not False
            or observed["image_id"] != image["image_id"]
            or state["Status"] != "exited"
            or state["Running"] is not False
            or type(state["ExitCode"]) is not int
            or state["ExitCode"] != 0
            or state["Pid"] != 0
            or state["OOMKilled"] is not False
            or state["Error"]
            or capture["returncode"] != 0
            or capture["timed_out"] is not False
            or capture["overflow"] is not False
            or capture["input_error"] is not None
            or capture["client_reaped"] is not True
        ):
            raise ValueError("original trusted outer evidence incomplete")
    request = requests[0]
    prepared, capture = prepare(request), item["capture"]
    raw = item["raw_output"].encode(item["raw_output_encoding"])
    if (
        item["container_id"] == probe["container_id"]
        or capture["input_complete"] is not True
        or capture["input_requested"] != len(frame_request(request))
        or capture["input_written"] != len(frame_request(request))
        or hashlib.sha256(raw).hexdigest() != item["output_sha256"]
        or item["outcome"]["status"] != "infrastructure_error"
        or item["outcome"]["reason"] != "restricted_report_invalid"
        or item["outcome"]["suite_sha256"] != prepared.suite_sha256
        or item["outcome"]["implementation_sha256"] != prepared.implementation_sha256
    ):
        raise ValueError("original request identity or capture differs")
    outcome = report_evidence(
        raw,
        request,
        Observation(
            prepared.suite_sha256,
            prepared.implementation_sha256,
            dict(item["outcome"]["runtime_provenance"]),
            boundary_verified=True,
            fresh_environment=True,
            cleanup_confirmed=True,
            outer_observer_healthy=True,
            trusted_outer_completion=True,
            exit_code=0,
        ),
        transport_complete=True,
    ).to_dict()
    if [outcome[key] for key in ("status", "collected", "passed", "failed")] != schedule[0][
        "expected_outcome"
    ]:
        raise ValueError("original request strict replay did not match")
    return {
        "version": 1,
        "evidence_type": "Strict inert replay for prospective lead adoption; original runtime outcome retained",
        "research_approval": False,
        "lead_adoption_required": True,
        "original_source": original["custody"]["source_commit"],
        "original_custody_sha256": ATTEMPT_CUSTODY_SHA256,
        "original_artifacts": original["custody"]["files"],
        "corrected_driver_sha256": common.digest(baseline.read(DRIVER)),
        "selected_registry_sha256": IMAGE_REGISTRY_SHA256,
        "request_index": 0,
        "original_outcome": item["outcome"],
        "adopted_outcome": outcome,
        "original_container_ids": [probe["container_id"], item["container_id"]],
        "runtime_reexecution": False,
        "limitation": "No original receipt is rewritten. The new continuation requires independent exact review and affirmative lead activation, including explicit adoption of this separate replay result.",
    }


def _inputs() -> tuple[dict[str, Any], list[ExecutionRequest]]:
    for name, identity in BUILD_ARTIFACTS.items():
        if common.digest(baseline.read(f"{RECORDS}/{name}")) != identity:
            raise ValueError("accepted build artifact differs")
    manifest, _ = baseline.materials()
    if baseline.read(f"{baseline.RECORDS}/implementation-registry.json") != baseline.enrolled_registry():
        raise ValueError("fixed fifteen-bug enrollment differs")
    schedule, requests = baseline.schedule()
    image_path = f"{RECORDS}/continuation-image.json"
    image_digest = common.digest(baseline.read(image_path)) if (ROOT / image_path).exists() else None
    plan = {
        "version": 1,
        "task": "T065",
        "evidence_type": "fixed fifteen-task material engineering plan; no new execution evidence",
        "research_approval": False,
        "whole_T060_complete": False,
        "protocol_amendment": {
            "date_utc": "2026-11-17",
            "reason": "Attempt 01 stopped on host registry identity mismatch; strict replay selects the predeclared image registry.",
            "change": "Prospective lead adoption of request 0, then one fresh probe and unchanged original indices 1 through 29.",
            "preserved": "Original outcomes and denominators, materials, suites, oracles, implementations, registry bytes, image inputs, limits and scientific gates.",
        },
        "build_authorized": BUILD_AUTHORIZED,
        "execution_authorized": EXECUTION_AUTHORIZED,
        "build_target": baseline.TARGET,
        "materials_manifest_sha256": baseline.MATERIALS_SHA256,
        "qualification_handoff_sha256": baseline.HANDOFF_SHA256,
        "inherited_original_reference_evidence": common.json_value(
            baseline.read(f"{baseline.RECORDS}/qualification-handoff.json")
        )["inherited_reference_evidence"],
        "selection_freeze_sha256": manifest["selection_freeze"]["sha256"],
        "adopted_nine_reference_result_sha256": common.digest(
            baseline.read("records/curation/development-reference-batch-04-validation/result.json")
        ),
        "adopted_nine_reference_executed_source": "git:692d73a3c454f1b752781d4aa43c0a02f3ab08bd",
        "retained_prior_image_sha256": baseline.DEPENDENCY_BASE["qualification_manifest_sha256"],
        "baseline_verifier_sha256": common.digest(
            baseline.read("scripts/curation/development_materials_batch02.py")
        ),
        "driver_sha256": common.digest(baseline.read(DRIVER)),
        "build_operator_sha256": common.digest(baseline.read(BUILDER)),
        "build_operator_command": [
            PYTHON,
            "-m",
            "scripts.curation.build_supplement",
            "--target",
            baseline.TARGET,
            "--reviewed-operator-sha256",
            common.digest(baseline.read(BUILDER)),
            "--reviewed-plan-sha256",
            "$PLAN_SHA256",
        ],
        "build_command": builder.SMALL_BATCH_BUILD_COMMAND,
        "command": [PYTHON, "-m", "scripts.curation.validate_development_materials_batch02", "--continue"],
        "base_image": BASE_IMAGE,
        "dependency_base": baseline.DEPENDENCY_BASE,
        "dependency_tag_command": builder.SMALL_BATCH_TAG_COMMAND,
        "source_map": baseline.source_map(),
        "inputs_sha256": {
            name: hashlib.sha256(raw).hexdigest() for name, raw in sorted(source_snapshot().items())
        },
        "host_inputs_sha256": dict(sorted(host_hashes().items())),
        "profile_sha256": hashlib.sha256(baseline.read("config/sandbox/seccomp.json")).hexdigest(),
        "image_manifest_path": image_path,
        "image_manifest_sha256": image_digest,
        "image_status": "Accepted cached build and retained request-0 replay; the remaining fresh probe and 29 request outcomes are pending.",
        "preserved_build_artifacts": {
            name: {"path": f"{RECORDS}/{name}", "sha256": identity}
            for name, identity in BUILD_ARTIFACTS.items()
        },
        "runtime_host_binding_path": f"{RECORDS}/continuation-host-binding.json",
        "prior_build_refusal": {
            "path": f"{RECORDS}/build-01-refusal.json",
            "sha256": common.digest(baseline.read(f"{RECORDS}/build-01-refusal.json")),
        },
        "private_build_evidence": str(PRIVATE_RECORDS / "build-02"),
        "private_attempt_evidence": str(PRIVATE_RECORDS / "material-continuation-02"),
        "probe_count": 1,
        "request_count": 29,
        "reference_witnesses": 14,
        "designated_bug_witnesses": 15,
        "expected_distinct_cleaned_containers": 32,
        "new_containers": 30,
        "original_denominators": {
            "planned_requests": 30,
            "planned_containers": 31,
            "started_requests": 1,
            "unstarted_requests": 29,
        },
        "combined_denominators": {
            "scheduled_requests": 30,
            "request_executions": 30,
            "probes": 2,
            "containers": 32,
        },
        "adoption_receipt_path": f"{RECORDS}/adoption-replay.json",
        "adoption_receipt_sha256": common.digest(common.encoded(adoption_replay())),
        "resources": {
            "wall_seconds_including_collection": 10,
            "memory_bytes": 268435456,
            "cpu_cores": 1,
            "processes": 32,
            "writable_disk_bytes": 16777216,
            "combined_output_bytes": 65536,
            "max_collected_cases": 10,
            "input_bytes_per_file": 131072,
            "parallel_requests": 1,
            "automatic_retries": 0,
        },
        "aggregate_bounds": {"containers": 30, "in_container_seconds": 300, "max_active_containers": 1},
        "schedule": schedule[1:],
        "schema_preflight": "The fixed image entrypoint first verifies the exact readonly three-record and additional fifteen-record manifest/hash set and runs actual DataTask parsing/schema/domain validation inside every request container, before any input receipt or collection. It cannot be bypassed by request bytes; failure is infrastructure/refusal, never an expected witness failure. Twenty-nine new request containers repeat this fixed schema check; this is not independent scientific validation.",
        "retention": "Preserve the single accepted cached build and stopped attempt 01. This separately activated continuation adopts request 0 through strict inert replay and executes original indices 1 through 29 once. One fresh probe then identical witness assertions against each original reference and designated bug: reference PASS and bug assertion FAIL are predeclared expected outcomes. Preserve all raw/partial reports and denominators before interpretation. Stop unexpected outcomes, resource insufficiency, timeout, infrastructure, identity, boundary or cleanup uncertainty; no retry, repair, changed oracle or larger limits.",
        "exposure": "The fifteen specifications/references and inherited reference outcomes were exposed before fixed selection/material preparation. Attempt 01 ran request 0 only; its original infrastructure result and complete passed pytest frame are retained separately. Requests 1 through 29 remain unstarted. The fixed registry correction changes no suite, source, witness, oracle or bounds. No prior accepted reference/control is rerun.",
        "scientific_limit": "Technical preparation only. Empty human reviews stay empty; authentic two-human domain/reference/defect/witness adoption and all-20 closure remain separate. Mbpp/429 stays excluded behind its oracle gate. No model, held-out, GPU, license, download, paid or launch authority.",
        "next_action": "One formal recovery: review and explicitly adopt the strict separate request-0 replay, then separately activate one fresh probe and unchanged original indices 1 through 29. Preserve attempt 01 and all build evidence. No build, automatic retry or accepted-case rerun. Another stall requires split/rethink/replace.",
    }
    return plan, requests[1:]


def _verified_plan() -> tuple[dict[str, Any], list[ExecutionRequest]]:
    plan, requests = _inputs()
    if baseline.read(f"{RECORDS}/continuation-plan.json") != common.encoded(plan):
        raise ValueError("execution plan differs from fixed source, schedule or image inputs")
    if baseline.read(plan["runtime_host_binding_path"]) != common.encoded(runtime_host_binding(plan)):
        raise ValueError("runtime host binding differs from preserved build or current plan")
    if baseline.read(plan["adoption_receipt_path"]) != common.encoded(adoption_replay()):
        raise ValueError("separate adoption replay differs")
    return plan, requests


def runtime_host_binding(plan: dict[str, Any]) -> dict[str, Any]:
    """Link the reviewed build to one driver-only host rebind; never replace a verifier."""
    for name, identity in BUILD_ARTIFACTS.items():
        if common.digest(baseline.read(f"{RECORDS}/{name}")) != identity:
            raise ValueError("accepted build artifact differs")
    build = common.json_value(baseline.read(f"{RECORDS}/build-image.json"))
    runtime_raw = baseline.read(plan["image_manifest_path"])
    runtime = common.json_value(runtime_raw)
    expected = {
        **build,
        "host_inputs_sha256": {
            **build["host_inputs_sha256"],
            DRIVER: plan["host_inputs_sha256"][DRIVER],
        },
    }
    if runtime_raw != common.encoded(expected) or common.digest(runtime_raw) != plan["image_manifest_sha256"]:
        raise ValueError("runtime envelope changes more than the reviewed driver host binding")
    verify_inputs(runtime)
    custody = common.json_value(baseline.read(f"{RECORDS}/build-custody.json"))
    return {
        "version": 1,
        "evidence_type": "Runtime host binding only; no new image or execution evidence",
        "build_source": custody["build_source"],
        "build_plan": custody["build_plan"],
        "build_operator_sha256": custody["build_operator_sha256"],
        "raw_build_receipt": custody["raw_receipt"],
        "build_image": custody["build_image"],
        "build_custody": plan["preserved_build_artifacts"]["build-custody.json"],
        "runtime_plan": {
            "path": f"{RECORDS}/continuation-plan.json",
            "sha256": common.digest(common.encoded(plan)),
        },
        "runtime_image": {
            "path": plan["image_manifest_path"],
            "sha256": common.digest(runtime_raw),
            "image_id": runtime["image_id"],
        },
        "changed_host_inputs": {
            DRIVER: {
                "build_sha256": build["host_inputs_sha256"][DRIVER],
                "runtime_sha256": runtime["host_inputs_sha256"][DRIVER],
            }
        },
        "unchanged_host_inputs": 25,
        "unchanged_image_inputs": 38,
        "runtime_verified": False,
        "probe_verified": False,
        "schema_verified": False,
        "qualified": False,
        "limitation": "Only the reviewed host driver phase changed. The exact image, all image inputs, other host inputs, dependency, source map and seccomp profile remain the accepted build values. Current strict input verification is not fresh runtime, probe, schema or material qualification proof; separate affirmative execution activation remains required.",
    }


def assertion_mismatch(item: dict[str, Any]) -> bool:
    """Require the retained complete one-case transcript to identify AssertionError.

    The ordinary trusted report verifier still supplies phase/identity accounting.
    A failed call caused by ValueError or another source exception is not the
    predeclared wrong-value witness and must stop this qualification attempt.
    """
    try:
        lines = [line for line in item["raw_output"].splitlines() if line]
        if len(lines) != 2:
            return False
        report = common.json_value(lines[1].encode())
        transcript = report["transcript"].splitlines()
        return bool(
            report["transcript_complete"] is True
            and "E   AssertionError" in transcript
            and "FAILED test_suite.py::test_witness - AssertionError" in transcript
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        return False


def _execute() -> dict[str, Any]:
    """Retain one reviewed serial attempt; every candidate call stays in verified isolation."""
    plan, requests = _verified_plan()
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
    directory = parent / "material-continuation-02"
    directory.mkdir(mode=0o700)
    result: dict[str, Any] = {
        "evidence_type": "fixed development material engineering qualification; not model or human evidence",
        "research_approval": False,
        "complete": False,
        "planned_reference_witnesses": 14,
        "planned_designated_bug_witnesses": 15,
        "planned_requests": 29,
        "planned_distinct_cleaned_containers": 32,
        "confirmed_distinct_cleaned_containers": 2,
        "original_denominators": plan["original_denominators"],
        "combined_denominators": plan["combined_denominators"],
        "adopted_prior_requests": 1,
        "probe_started": False,
        "probe_retained": False,
        "retained_requests": 0,
        "started_requests": 0,
        "unstarted_requests": 29,
        "unretained_requests": 29,
        "shared_services_unchanged": False,
        "prepared_evidence_unchanged": False,
        "reason": "attempt interrupted or unresolved",
    }
    try:
        common.write_new(directory, "plan.json", common.encoded(plan))
        common.write_new(directory, "image.json", image_raw)
        common.write_new(directory, "adoption-replay.json", baseline.read(plan["adoption_receipt_path"]))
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
                seen: set[str] = set(adoption_replay()["original_container_ids"])
                if (
                    probe.get("cleanup_confirmed") is True
                    and type(probe.get("container_id")) is str
                    and probe["container_id"]
                    and probe["container_id"] not in seen
                ):
                    seen.add(probe["container_id"])
                result["confirmed_distinct_cleaned_containers"] = len(seen)
                if probe.get("boundary_verified") is not True or len(seen) != 3:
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
                    if scheduled["role"] == "designated_bug_witness":
                        matched = matched and assertion_mismatch(item)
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
            current, _ = _verified_plan()
            result["prepared_evidence_unchanged"] = current == plan
        except (OSError, ValueError, KeyError, TypeError):
            result["prepared_evidence_unchanged"] = False
        if not result["prepared_evidence_unchanged"]:
            result.update(complete=False, reason="prepared evidence preservation could not be verified")
        common.write_new(directory, "summary.json", common.encoded(result))
    return result


def inputs() -> tuple[dict[str, Any], list[ExecutionRequest]]:
    with baseline.image_profile(), fixed_registry():
        return _inputs()


def verified_plan() -> tuple[dict[str, Any], list[ExecutionRequest]]:
    with baseline.image_profile(), fixed_registry():
        return _verified_plan()


def execute() -> dict[str, Any]:
    with baseline.image_profile(), fixed_registry():
        return _execute()


def main() -> int:
    if sys.argv[1:] == ["--plan"]:
        plan, _ = verified_plan()
        print(common.encoded(plan).decode(), end="")
        return 0
    if sys.argv[1:] != ["--continue"]:
        raise ValueError("only --plan or the separately authorized --continue command is accepted")
    result = execute()
    print(common.encoded(result).decode(), end="")
    return 0 if result["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
