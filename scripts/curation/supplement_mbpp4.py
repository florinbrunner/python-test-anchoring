"""One separately reviewed witness supplement; candidate Python stays in isolation."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from scripts.curation import validate_mbpp4 as original
from src.test_anchoring.execution.preparation import ExecutionRequest
from src.test_anchoring.execution.restricted_image import (
    BASE_IMAGE,
    host_hashes,
    source_snapshot,
    verify_inputs,
)
from src.test_anchoring.execution.restricted_launcher import DockerControl, _run_one, verified_runtime
from src.test_anchoring.execution.restricted_report import read_curation_diagnostic

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "records/curation/validation-mbpp4/supplement-01"
CANDIDATE_COMMIT = "git:66d0dc178b2ae2558cc7bdf0c58d63295747f47b"
DRIVER = "scripts/curation/supplement_mbpp4.py"
BUILDER = "scripts/curation/build_supplement.py"
IMAGE_KEYS = ("base_image", "inputs_sha256", "host_inputs_sha256", "profile_sha256")
BUILD_COMMAND = [
    "/usr/local/bin/docker",
    "--config",
    "$BUILD/client",
    "--host",
    "unix:///Users/florinbrunner/.docker/run/docker.sock",
    "buildx",
    "build",
    "--builder",
    "default",
    "--load",
    "--pull=false",
    "--network=default",
    "--progress=plain",
    "--iidfile",
    "$BUILD/image-id",
    "$BUILD/context",
]


def read(relative: str) -> bytes:
    path = ROOT / relative
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("ordinary in-checkout file required")
    with path.open("rb") as stream:
        raw = stream.read(original.LIMIT + 1)
    if len(raw) > original.LIMIT:
        raise ValueError("record exceeds byte bound")
    return raw


def original_hashes() -> dict[str, str]:
    """Inventory every historical record; only the new supplement is excluded."""
    directory = ROOT / original.RECORDS
    return {
        str(path.relative_to(ROOT)): original.digest(read(str(path.relative_to(ROOT))))
        for path in sorted(directory.rglob("*"))
        if path.is_file() and not path.is_relative_to(ROOT / RECORDS)
    }


def requests() -> list[ExecutionRequest]:
    suite = read("config/sandbox/curation-mbpp4-suite-11.py.txt")
    if suite != original.suite(
        [{"source": "witness", "source_index": 0, "args": [[5, 5, 1], 2], "expected": [5, 5]}]
    ):
        raise ValueError("original witness bytes changed")
    return [
        ExecutionRequest(suite, read(f"config/sandbox/curation-mbpp4-{role}.py.txt"))
        for role in ("reference", "bug")
    ]


def inputs() -> tuple[dict[str, Any], list[ExecutionRequest]]:
    """Prepare inert source identities and schedule, never import candidate Python."""
    record, _ = original.candidate()
    approved = original.json_value(
        subprocess.check_output(
            [
                "git",
                "show",
                f"{CANDIDATE_COMMIT.removeprefix('git:')}:records/curation/mbpp-4-development.json",
            ],
            cwd=ROOT,
            timeout=10,
        )
    )
    material = json.dumps(
        {key: value for key, value in approved.items() if key != "reviews"},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode()
    if original.digest(material) != original.MATERIAL:
        raise ValueError("human-reviewed candidate material changed")
    selected = requests()
    evaluator = record["evaluator"]
    if (
        selected[0].implementation != evaluator["reference"].encode()
        or selected[1].implementation != evaluator["designated_bug"]["source"].encode()
    ):
        raise ValueError("implementation differs from original material")
    plan = {
        "version": 1,
        "evidence_type": "supplementary curation witness plan; no execution evidence",
        "amendment_date": "2026-11-07",
        "authorization": "Florin's explicit reporting-fix and supplementary-run decision; Issue #93",
        "research_approval": False,
        "candidate_commit": CANDIDATE_COMMIT,
        "candidate_material_sha256": original.MATERIAL,
        "prior_validation_source_commit": original.COMMIT,
        "exposure_history": "Same previously exposed development witness and implementation bytes; no held-out or model output exposure.",
        "diagnostic_change": "Observe the original isolated call; preserve suite bytes and scoring. Expected values are specified, actual values are observed.",
        "original_evidence_sha256": original_hashes(),
        "driver_sha256": original.digest(read(DRIVER)),
        "build_operator_sha256": original.digest(read(BUILDER)),
        "command": [sys.executable, "-m", "scripts.curation.supplement_mbpp4", "--execute"],
        "build_command": BUILD_COMMAND,
        "base_image": BASE_IMAGE,
        "inputs_sha256": {name: hashlib.sha256(raw).hexdigest() for name, raw in source_snapshot().items()},
        "host_inputs_sha256": host_hashes(),
        "profile_sha256": hashlib.sha256(read("config/sandbox/seccomp.json")).hexdigest(),
        "probe_count": 1,
        "request_count": 2,
        "schedule": [
            {
                "request_index": index,
                "role": "reference_witness" if index == 0 else "bug_witness",
                "suite_sha256": original.digest(request.suite),
                "implementation_sha256": original.digest(request.implementation),
                "expected_outcome": ["passed", 1, 1, 0] if index == 0 else ["failed", 1, 0, 1],
                "expected_failed_check": None if index == 0 else "value",
            }
            for index, request in enumerate(selected)
        ],
        "buggy_witness_expected_from_source_only": evaluator["witness"]["buggy_expected"],
    }
    return plan, selected


def verified_plan() -> tuple[dict[str, Any], list[ExecutionRequest]]:
    plan, selected = inputs()
    if original.json_value(read(f"{RECORDS}/plan.json")) != plan:
        raise ValueError("supplement differs from reviewed source, original evidence or schedule")
    return plan, selected


def service_snapshot(control: DockerControl, directory: Path, label: str) -> list[dict[str, Any]]:
    """Retain only previously approved noncredential service fields, as raw JSONL."""
    from scripts.curation.build_supplement import TID_FORMAT

    names_raw = control.command(["ps", "-a", "--filter", "name=tid-", "--format", "{{.Names}}"])
    original.write_new(directory, f"{label}-names.txt", names_raw)
    names = sorted(names_raw.decode().splitlines())
    historical = original.json_value(read("config/sandbox/reusable-build-02.json"))
    expected = sorted(row["name"].lstrip("/") for row in historical["tid_after"])
    if names != expected or not names:
        raise ValueError("shared service set changed; baseline reconciliation required")
    raw = control.command(["inspect", "--format", TID_FORMAT, *names])
    original.write_new(directory, f"{label}.jsonl", raw)
    records = [original.json_value(line) for line in raw.splitlines()]
    if len(records) != len(names) or sorted(row["name"].lstrip("/") for row in records) != names:
        raise ValueError("shared service inspection identities differ")
    return sorted(records, key=lambda row: row["name"])


def execute() -> dict[str, Any]:
    """One exclusive attempt; retain unexpected outcomes without automatic retries."""
    plan, selected = verified_plan()
    image_raw = read(f"{RECORDS}/image.json")
    manifest = original.json_value(image_raw)
    if any(manifest[key] != plan[key] for key in IMAGE_KEYS):
        raise ValueError("image differs from reviewed supplementary plan")
    verify_inputs(manifest)
    parent = ROOT / RECORDS
    if parent.is_symlink() or not parent.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("supplement directory escapes checkout")
    directory = parent / "attempt-01"
    directory.mkdir(mode=0o700)
    result: dict[str, Any] = {
        "evidence_type": "supplementary curation diagnostics; not a model pilot, held-out result or human approval",
        "research_approval": False,
        "complete": False,
        "planned_requests": 2,
        "retained_requests": 0,
        "observed": [],
        "original_evidence_unchanged": False,
        "shared_services_unchanged": False,
        "reason": "attempt interrupted or unresolved",
    }
    try:
        original.write_new(directory, "plan.json", original.encoded(plan))
        original.write_new(directory, "image.json", image_raw)
        with verified_runtime(manifest) as (control, image, profile, path, metadata):
            original.write_new(directory, "runtime.json", original.encoded(metadata))
            before = service_snapshot(control, directory, "services-before")
            try:
                if not all(row["running"] is True and row["health"] in (None, "healthy") for row in before):
                    raise ValueError("shared service already stopped or unhealthy")
                probe = _run_one(control, image, profile, path, "probe", boundary_verified=False)
                original.write_new(directory, "probe.json", original.encoded(probe))
                if (
                    not probe.get("boundary_verified")
                    or not probe.get("cleanup_confirmed")
                    or not probe.get("container_id")
                ):
                    raise ValueError("probe unresolved")
                seen = {probe["container_id"]}
                for index, (request, scheduled) in enumerate(zip(selected, plan["schedule"], strict=True)):
                    item = _run_one(
                        control, image, profile, path, "request", boundary_verified=True, request=request
                    )
                    original.write_new(directory, f"request-{index:02d}.json", original.encoded(item))
                    result["retained_requests"] += 1
                    if not original.matched(item, request, scheduled["expected_outcome"], seen):
                        raise ValueError(f"request {index} unresolved or mismatched")
                    diagnostic = read_curation_diagnostic(item["raw_output"].encode("latin-1"), request)
                    result["observed"].append({"role": scheduled["role"], **diagnostic})
                    if diagnostic["failed_check"] != scheduled["expected_failed_check"]:
                        raise ValueError(f"request {index} failed at an unexpected check")
                    seen.add(item["container_id"])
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
            result["original_evidence_unchanged"] = original_hashes() == plan["original_evidence_sha256"]
        except (OSError, ValueError):
            result["original_evidence_unchanged"] = False
        if not result["original_evidence_unchanged"]:
            result.update(complete=False, reason="original evidence preservation could not be verified")
        original.write_new(directory, "summary.json", original.encoded(result))
    return result


def main() -> int:
    if sys.argv[1:] == ["--plan"]:
        plan, _ = verified_plan()
        print(original.encoded(plan).decode(), end="")
        return 0
    if sys.argv[1:] != ["--execute"]:
        raise ValueError("only --plan or the reviewed --execute command is accepted")
    result = execute()
    print(original.encoded(result).decode(), end="")
    return 0 if result["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
