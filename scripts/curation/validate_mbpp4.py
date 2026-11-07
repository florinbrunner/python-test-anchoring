"""One fixed curation validation; candidate Python stays inert on the host."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from src.test_anchoring.execution.implementation_registry import implementation_entry, unique_object
from src.test_anchoring.execution.preparation import ExecutionRequest, prepare
from src.test_anchoring.execution.restricted_image import (
    BASE_IMAGE,
    host_hashes,
    source_snapshot,
    verify_inputs,
)
from src.test_anchoring.execution.restricted_launcher import _run_one, verified_runtime

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "records/curation/validation-mbpp4"
COMMIT = "git:96a93ee0f8c9448e2419ad20d2ac763eabba7ca4"
MATERIAL = "sha256:d17673f905dc3befce4ccf1db39023270bffa866a3992ab922cc9a6892d2e782"
UPSTREAM = "sha256:4976dbb0c84ef9264dba59f0786afdda8f3fa4d246b88d83c095e7f6f469cc85"
PUBLIC = ("heap_queue_largest",)
LIMIT = 4 * 1024 * 1024


def digest(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def encoded(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def read(relative: str) -> bytes:
    path = ROOT / relative
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("ordinary in-checkout file required")
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("record exceeds byte bound")
    return raw


def json_value(raw: bytes) -> Any:
    return json.loads(raw, object_pairs_hook=unique_object)


def candidate() -> tuple[dict[str, Any], dict[str, Any]]:
    """Read only fixed Git objects; no checkout, imports, compilation or collection."""
    raws = [
        subprocess.check_output(
            ["git", "show", f"{COMMIT.removeprefix('git:')}:records/curation/mbpp-4-{name}.json"],
            cwd=ROOT,
            timeout=10,
        )
        for name in ("development", "upstream")
    ]
    if any(len(raw) > LIMIT for raw in raws):
        raise ValueError("candidate record exceeds byte bound")
    record, upstream = map(json_value, raws)
    material = json.dumps(
        {key: value for key, value in record.items() if key != "reviews"},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode()
    if digest(material) != MATERIAL or digest(raws[1]) != UPSTREAM:
        raise ValueError("fixed candidate or upstream identity mismatch")
    if (
        record["public"]["task_id"] != "Mbpp/4"
        or record["public"]["entry_point"] != PUBLIC[0]
        or record["public"]["split"] != "development"
        or upstream["task_id"] != "Mbpp/4"
        or upstream["canonical_solution"] != record["evaluator"]["reference"]
        or len(upstream["base_input"]) != 3
        or len(upstream["plus_input"]) != 106
    ):
        raise ValueError("candidate identity, reference or denominator mismatch")
    return record, upstream


def oracle(args: Any) -> list[int]:
    """Written-spec oracle: descending integer positions, retaining multiplicity."""
    if type(args) is not list or len(args) != 2:
        raise ValueError("input arity")
    nums, n = args
    if (
        type(nums) is not list
        or not all(type(value) is int for value in nums)
        or type(n) is not int
        or not 0 < n < len(nums)
    ):
        raise ValueError("input outside written domain")
    return sorted(nums, reverse=True)[:n]


def suite(cases: list[dict[str, Any]]) -> bytes:
    """Emit literal assertions as inert bytes, without evaluating candidate code."""
    lines = ["from implementation import heap_queue_largest", ""]
    for case in cases:
        nums, n = case["args"]
        lines.extend(
            [
                f"def test_{case['source']}_{case['source_index']:03d}():",
                f"    nums = {nums!r}",
                "    original = nums[:]",
                f"    actual = heap_queue_largest(nums, {n})",
                "    assert nums == original",
                "    assert actual is not nums",
                f"    assert actual == {case['expected']!r}",
                "",
            ]
        )
    return ("\n".join(lines) + "\n").encode()


def inputs() -> tuple[dict[str, Any], list[ExecutionRequest]]:
    record, upstream = candidate()
    evaluator = record["evaluator"]
    cases = [
        {"source": source, "source_index": index, "args": args, "expected": oracle(args)}
        for source in ("base", "plus")
        for index, args in enumerate(upstream[f"{source}_input"])
    ]
    reference = evaluator["reference"].encode()
    bug = evaluator["designated_bug"]["source"].encode()
    witness = evaluator["witness"]
    if oracle(witness["args"]) != witness["expected"] or witness["expected"] == witness["buggy_expected"]:
        raise ValueError("witness contradicts written-spec oracle")
    witness_case = {
        "source": "witness",
        "source_index": 0,
        "args": witness["args"],
        "expected": witness["expected"],
    }
    batches = [cases[start : start + 10] for start in range(0, 109, 10)]
    suites = [suite(batch) for batch in batches] + [suite([witness_case])]
    for name, raw in (("reference", reference), ("bug", bug)):
        if read(f"config/sandbox/curation-mbpp4-{name}.py.txt") != raw:
            raise ValueError("implementation literal differs from fixed candidate")
        if implementation_entry(hashlib.sha256(raw).hexdigest()).public_functions != PUBLIC:
            raise ValueError("registry interface differs")
    for index, raw in enumerate(suites):
        if read(f"config/sandbox/curation-mbpp4-suite-{index:02d}.py.txt") != raw:
            raise ValueError("suite literal differs from written-spec oracle")
    requests = [ExecutionRequest(raw, reference) for raw in suites] + [ExecutionRequest(suites[-1], bug)]
    schedule = []
    for index, request in enumerate(requests):
        count = len(batches[index]) if index < 11 else 1
        schedule.append(
            {
                "request_index": index,
                "role": "reference_inputs"
                if index < 11
                else "reference_witness"
                if index == 11
                else "bug_witness",
                "cases": batches[index] if index < 11 else [witness_case],
                "suite_sha256": digest(request.suite),
                "implementation_sha256": digest(request.implementation),
                "expected_outcome": ["failed", 1, 0, 1] if index == 12 else ["passed", count, count, 0],
            }
        )
    provenance = evaluator["provenance"]
    plan = {
        "version": 1,
        "evidence_type": "curation validation plan; no execution evidence",
        "research_approval": False,
        "candidate_commit": COMMIT,
        "candidate_material_sha256": MATERIAL,
        "upstream_sha256": UPSTREAM,
        "dataset": provenance["dataset"],
        "dataset_version": provenance["version"],
        "asset_url": provenance["source_url"],
        "asset_sha256": "sha256:" + provenance["asset_sha256"],
        "driver_sha256": digest(read("scripts/curation/validate_mbpp4.py")),
        "command": [
            "/Users/florinbrunner/Documents/CSE 8803/course-project/.venv/bin/python",
            "-m",
            "scripts.curation.validate_mbpp4",
            "--execute",
        ],
        "build_command": [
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
        ],
        "base_image": BASE_IMAGE,
        "inputs_sha256": {name: hashlib.sha256(raw).hexdigest() for name, raw in source_snapshot().items()},
        "host_inputs_sha256": host_hashes(),
        "profile_sha256": hashlib.sha256(read("config/sandbox/seccomp.json")).hexdigest(),
        "probe_count": 1,
        "request_count": 13,
        "schedule": schedule,
        "buggy_witness_expected_from_source_only": witness["buggy_expected"],
    }
    return plan, requests


def verified_plan() -> tuple[dict[str, Any], list[ExecutionRequest]]:
    plan, requests = inputs()
    if json_value(read(f"{RECORDS}/plan.json")) != plan:
        raise ValueError("fixed reviewed plan differs from driver, source, inputs or schedule")
    return plan, requests


def write_new(directory: Path, name: str, raw: bytes) -> None:
    with (directory / name).open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def matched(item: dict[str, Any], request: ExecutionRequest, expected: list[Any], seen: set[str]) -> bool:
    outcome = item.get("outcome", {})
    prepared = prepare(request)
    identity = item.get("container_id")
    return bool(
        item.get("boundary_verified") is True
        and item.get("cleanup_confirmed") is True
        and type(identity) is str
        and identity not in seen
        and outcome.get("suite_sha256") == prepared.suite_sha256
        and outcome.get("implementation_sha256") == prepared.implementation_sha256
        and [outcome.get(key) for key in ("status", "collected", "passed", "failed")] == expected
    )


def execute() -> dict[str, Any]:
    """One exclusive attempt; persist each receipt before deciding to continue."""
    plan, requests = verified_plan()
    image_raw = read(f"{RECORDS}/current-image.json")
    manifest = json_value(image_raw)
    for key in ("base_image", "inputs_sha256", "host_inputs_sha256", "profile_sha256"):
        if manifest[key] != plan[key]:
            raise ValueError("image differs from reviewed build plan")
    verify_inputs(manifest)
    directory = ROOT / RECORDS / "attempt-01"
    if directory.parent.is_symlink() or not directory.parent.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("attempt directory escapes checkout")
    directory.mkdir(mode=0o700)
    result: dict[str, Any] = {
        "evidence_type": "curation validation; not a model pilot or held-out result",
        "research_approval": False,
        "complete": False,
        "planned_inputs": 109,
        "planned_requests": 13,
        "retained_requests": 0,
        "reason": "attempt interrupted or unresolved",
    }
    try:
        write_new(directory, "plan.json", encoded(plan))
        write_new(directory, "image.json", image_raw)
        with verified_runtime(manifest) as (control, image, profile, path, metadata):
            write_new(directory, "runtime.json", encoded(metadata))
            probe = _run_one(control, image, profile, path, "probe", boundary_verified=False)
            write_new(directory, "probe.json", encoded(probe))
            if (
                not probe.get("boundary_verified")
                or not probe.get("cleanup_confirmed")
                or not probe.get("container_id")
            ):
                result["reason"] = "probe unresolved"
                return result
            seen = {probe["container_id"]}
            for index, (request, scheduled) in enumerate(zip(requests, plan["schedule"], strict=True)):
                item = _run_one(
                    control, image, profile, path, "request", boundary_verified=True, request=request
                )
                write_new(directory, f"request-{index:02d}.json", encoded(item))
                result["retained_requests"] += 1
                if not matched(item, request, scheduled["expected_outcome"], seen):
                    result["reason"] = f"request {index} unresolved or mismatched"
                    return result
                seen.add(item["container_id"])
        result.update(complete=True, reason=None)
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as error:
        result["reason"] = f"{type(error).__name__}: {error}"
    finally:
        write_new(directory, "summary.json", encoded(result))
    return result


def main() -> int:
    if sys.argv[1:] == ["--plan"]:
        plan, _ = verified_plan()
        print(encoded(plan).decode(), end="")
        return 0
    if sys.argv[1:] != ["--execute"]:
        raise ValueError("only --plan or the separately reviewed --execute command is accepted")
    result = execute()
    print(encoded(result).decode(), end="")
    return 0 if result["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
