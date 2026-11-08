"""Inert batch03 reference proposals. No candidate import, collection, build or execution."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from typing import Any

from scripts.curation import validate_mbpp4 as common
from src.test_anchoring.execution.curation_types import admit_request_suite, request_grammar
from src.test_anchoring.execution.implementation_registry import parse_registry
from src.test_anchoring.execution.preparation import ExecutionRequest
from src.test_anchoring.execution.restricted_image import BASE_IMAGE, host_hashes, source_snapshot

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "records/curation/development-reference-batch-03"
FIXTURES = "config/sandbox/development-reference-batch-03"
DRIVER = "scripts/curation/prepare_reference_batch03.py"
COMMIT = "git:91c283be7ef6f1fadecd63954add78234d9d5182"
TASKS = (554, 11)
PUBLIC = {554: "Split", 11: "remove_Occ"}
COUNTS = {554: (3, 104), 11: (3, 103)}
SOURCE_DIGESTS = {
    "mbpp-554-upstream.json": "sha256:0523cc88917e045e6329dbe3082883784935b9e88d72625a167e095191bddf3e",
    "mbpp-554-reference-review.json": "sha256:2be820fa7ec05cffdab2f60cb3f50f3e1d533385f033f14644a65c04bcbe918e",
    "mbpp-11-upstream.json": "sha256:c560faf32e6533c1cf11afd3834e0310f166bd8b192900cb36fef2bd70146072",
    "mbpp-11-reference-review.json": "sha256:3c743091b47d0de2f27bd0f8d50318ac31a1510747c6a6b856d2e8012d08066f",
}


def read(relative: str) -> bytes:
    path = ROOT / relative
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("ordinary in-checkout file required")
    with path.open("rb") as stream:
        raw = stream.read(common.LIMIT + 1)
    if len(raw) > common.LIMIT:
        raise ValueError("record byte bound")
    return raw


def sources(task: int) -> tuple[dict[str, Any], dict[str, Any]]:
    values = []
    for suffix in ("reference-review", "upstream"):
        name = f"mbpp-{task}-{suffix}.json"
        raw = read(f"{RECORDS}/sources/{name}")
        if common.digest(raw) != SOURCE_DIGESTS[name]:
            raise ValueError("pinned source identity mismatch")
        values.append(common.json_value(raw))
    packet, upstream = values
    if (
        packet["task_id"] != f"Mbpp/{task}"
        or upstream["task_id"] != packet["task_id"]
        or packet["approval"] is not False
        or packet["human_reference_reviews"]
        or packet["execution_evidence"]
        or packet["public_proposal"]["entry_point"] != PUBLIC[task]
        or upstream["entry_point"] != PUBLIC[task]
        or (len(upstream["base_input"]), len(upstream["plus_input"])) != COUNTS[task]
    ):
        raise ValueError("inactive fixed source schema mismatch")
    return packet, upstream


def runtime_args(task: int, raw: Any) -> list[Any]:
    """Validate bounded inert data without coercion; preserve the one Boolean original."""
    arity = {554: 1, 11: 2}.get(task)
    if type(raw) is not list or len(raw) != arity:
        raise ValueError("fixed argument arity")
    if task == 554:
        if (
            type(raw[0]) is not list
            or len(raw[0]) > 100
            or any(type(x) is not int or x.bit_length() > 128 for x in raw[0])
            and not (len(raw[0]) == 3 and all(x is False for x in raw[0]))
        ):
            raise ValueError("bounded exact integer list or the pinned three-False original")
        return [raw[0][:]]
    if (
        type(raw[0]) is not str
        or not 1 <= len(raw[0]) <= 10000
        or type(raw[1]) is not str
        or len(raw[1]) != 1
    ):
        raise ValueError("bounded nonempty Unicode string and one code point")
    return raw[:]


def oracle(task: int, raw: Any) -> Any:
    """Data-only positional proposals; no candidate evaluation or human approval."""
    args = runtime_args(task, raw)
    if task == 554:
        return [value for value in args[0] if value & 1]
    matches = [index for index, character in enumerate(args[0]) if character == args[1]]
    omitted = {matches[0], matches[-1]} if matches else set()
    return "".join(character for index, character in enumerate(args[0]) if index not in omitted)


def controls(task: int) -> list[list[Any]]:
    """Keep exactly the existing packet controls, separately from all originals."""
    packet, _ = sources(task)
    checks = packet["hand_derived_checks"]
    if len(checks) != {554: 5, 11: 6}[task]:
        raise ValueError("fixed control count")
    for check in checks:
        if common.encoded(oracle(task, check["args"])) != common.encoded(check["expected"]):
            raise ValueError("existing control expectation differs from positional proposal")
    return [check["args"] for check in checks]


def case_record(task: int, args: list[Any], source: str, index: int, position: int | None) -> dict[str, Any]:
    runtime = runtime_args(task, args)
    expected = oracle(task, args)
    excluded = task == 554 and any(type(x) is bool for x in args[0])
    if position is not None and excluded != (task == 554 and position == 32):
        raise ValueError("original Boolean position changed")
    return {
        "source": source,
        "source_index": index,
        "position": position,
        "classification": "separate_control"
        if position is None
        else "upstream_only"
        if excluded
        else "proposed_domain",
        "original_args": args,
        "runtime_arguments": [
            {
                "raw_argument_index": i,
                "type": type(value).__name__,
                "literal": repr(value),
                "mapping": "identity; no coercion",
            }
            for i, value in enumerate(runtime)
        ],
        "expected": expected,
        "expected_literal": repr(expected),
        "return_type": type(expected).__name__,
        "element_types": [type(x).__name__ for x in expected] if type(expected) is list else [],
        "mutation": "new output list; preserve input values, length and exact element identities"
        if task == 554
        else "immutable string arguments unchanged",
        "domain_status": "empty-input extension proposed; human domain review pending"
        if task == 554 and not args[0]
        else "proposed domain pending human review"
        if not excluded
        else "upstream-only Boolean original; not in the proposed exact-integer domain",
        "oracle_status": "agent proposal pending real two-human specification/reference review",
    }


def cases(task: int, upstream: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    originals: list[dict[str, Any]] = []
    for origin in ("base", "plus"):
        for index, args in enumerate(upstream[f"{origin}_input"]):
            originals.append(case_record(task, args, origin, index, len(originals)))
    separate = [case_record(task, args, "control", index, None) for index, args in enumerate(controls(task))]
    return originals, separate


def suite(task: int, batch: list[dict[str, Any]]) -> bytes:
    """Authored literals and assertions; never eval, compile, import or execute them."""
    lines = [f"from implementation import {PUBLIC[task]}", ""]
    for case in batch:
        lines.append(f"def test_{case['source']}_{case['source_index']:03d}():")
        runtime = runtime_args(task, case["original_args"])
        for i, value in enumerate(runtime):
            lines.append(f"    argument_{i} = {value!r}")
            if type(value) in (list, tuple):
                lines.append(f"    original_{i} = argument_{i}[:]")
        arguments = ", ".join(f"argument_{i}" for i in range(len(runtime)))
        lines.extend(
            [
                f"    actual = {PUBLIC[task]}({arguments})",
                f"    assert type(actual) is {case['return_type']}",
                f"    assert actual == {case['expected_literal']}",
            ]
        )
        for i, kind in enumerate(case["element_types"]):
            lines.extend([f"    element_{i} = actual[{i}]", f"    assert type(element_{i}) is {kind}"])
        for i, value in enumerate(runtime):
            if type(value) not in (list, tuple):
                continue
            lines.append(f"    assert len(argument_{i}) == len(original_{i})")
            lines.append(f"    assert actual is not argument_{i}")
            lines.append(f"    assert argument_{i} == original_{i}")
            lines.extend(f"    assert argument_{i}[{j}] is original_{i}[{j}]" for j in range(len(value)))
        lines.append("")
    return "\n".join(lines).encode()


def prepared() -> tuple[dict[str, Any], dict[str, bytes], list[ExecutionRequest]]:
    """Prepare a disabled proposal, including prospective registry bytes, without activation."""
    registry_raw = read("config/sandbox/implementation-registry.json")
    registry = common.json_value(registry_raw)
    parse_registry(registry_raw)
    artifacts: dict[str, bytes] = {}
    requests = []
    schedule: list[dict[str, Any]] = []
    for task in TASKS:
        _, upstream = sources(task)
        reference = upstream["canonical_solution"].encode()
        identity = hashlib.sha256(reference).hexdigest()
        if any(entry["implementation_sha256"] == identity for entry in registry["entries"]):
            raise ValueError("later reference unexpectedly active")
        registry["entries"].append({"implementation_sha256": identity, "public_functions": [PUBLIC[task]]})
        reference_path = f"{FIXTURES}/mbpp-{task}-reference.py.txt"
        artifacts[reference_path] = reference
        originals, separate = cases(task, upstream)
        batches = [
            ("original_inputs", originals[start : start + 10]) for start in range(0, len(originals), 10)
        ]
        batches.extend(
            ("separate_controls", separate[start : start + 10]) for start in range(0, len(separate), 10)
        )
        for index, (role, batch) in enumerate(batches):
            raw = suite(task, batch)
            name = f"{FIXTURES}/mbpp-{task}-suite-{index:02d}.py.txt"
            artifacts[name] = raw
            request = ExecutionRequest(raw, reference)
            if admit_request_suite(request, (PUBLIC[task],)).predicted_cases != len(batch):
                raise ValueError("AST case prediction mismatch")
            requests.append(request)
            schedule.append(
                {
                    "request_index": len(schedule),
                    "task_id": f"Mbpp/{task}",
                    "role": role,
                    "cases": batch,
                    "suite_path": name,
                    "suite_sha256": common.digest(raw),
                    "reference_path": reference_path,
                    "implementation_sha256": common.digest(reference),
                    "admission": request_grammar(request),
                    "proposed_expected_outcome": ["passed", len(batch), len(batch), 0],
                }
            )
    proposed_registry = common.encoded(registry)
    parse_registry(proposed_registry)
    artifacts[f"{RECORDS}/proposed-registry.json"] = proposed_registry
    current_inputs = {name: common.digest(raw) for name, raw in source_snapshot().items()}
    prospective = dict(current_inputs)
    prospective["config/sandbox/implementation-registry.json"] = common.digest(proposed_registry)
    pending = {
        "version": 1,
        "task": "T037",
        "status": "pending; no build, image or runtime verification",
        "build_authorized": False,
        "execution_authorized": False,
        "image_id": None,
        "base_image": BASE_IMAGE,
        "current_source_inputs_sha256": current_inputs,
        "prospective_source_inputs_sha256": prospective,
        "proposed_registry_path": f"{RECORDS}/proposed-registry.json",
        "host_inputs_sha256": {name: "sha256:" + value for name, value in sorted(host_hashes().items())},
        "profile_sha256": common.digest(read("config/sandbox/seccomp.json")),
        "current_reusable_image_manifest_sha256": common.digest(read("config/sandbox/reusable-image.json")),
        "requirement": "Separate registered execution task and reviewed source/plan/build/image/schedule plus fresh isolation proof. Current reusable image is historical and cannot verify changed sources. These prospective hashes are not an image manifest.",
    }
    artifacts[f"{RECORDS}/pending-build-inputs.json"] = common.encoded(pending)
    plan = {
        "version": 1,
        "task": "T037",
        "evidence_type": "inert fixed oracle proposals; no execution evidence",
        "candidate_commit": COMMIT,
        "research_approval": False,
        "build_authorized": False,
        "execution_authorized": False,
        "human_reference_reviews": [],
        "source_sha256": SOURCE_DIGESTS,
        "driver_sha256": common.digest(read(DRIVER)),
        "current_registry_sha256": common.digest(registry_raw),
        "proposed_registry_sha256": common.digest(proposed_registry),
        "pending_build_inputs_sha256": common.digest(artifacts[f"{RECORDS}/pending-build-inputs.json"]),
        "original_input_count": 213,
        "proposed_domain_input_count": 212,
        "upstream_only_input_count": 1,
        "separate_control_count": sum(len(controls(task)) for task in TASKS),
        "request_count": len(schedule),
        "max_cases_per_request": 10,
        "schedule": schedule,
        "oracle_bounds": {
            "554": "at most 100 list positions; 128-bit exact integers or the one retained three-False original; low-bit filtering preserves position and multiplicity",
            "11": "1..10000 Unicode code points and one matching code point; omit the set of first/last matching indices, so a single occurrence is omitted once",
        },
        "human_domain_review": "PENDING: Mbpp/554 empty input is an explicitly proposed extension of the upstream nonempty domain. No agent calculation adopts it or supplies a human verdict.",
        "next_action": "Real two-human specification/reference review remains required. Separately register execution, review exact source/oracle/plan/build/image/schedule and verify isolation before any execution. No command here builds or executes.",
        "custody": "T011 and Aarnav retain candidate ownership, ordering, exposure and review records. No packet is adopted, approved, repaired or assigned a defect.",
        "exposure": "November 8, 2026: Florin Codex preparation read only pinned Mbpp/554 and Mbpp/11 packets/upstream as inert data. Already-development exposure; no Mbpp/608 or later candidate body inspected.",
        "target_dates": {"ready": "2026-11-19", "recovery": "2026-11-26", "deadline": "2026-12-03"},
        "attribution": "Austin et al. MBPP and Liu et al. EvalPlus, underlying CC-BY-4.0 and retained release Apache-2.0 notice. Codex authored these oracle proposals, literal suites, finite admission table and operational prose; humans must verify and substantially revise coursework prose before submission.",
    }
    return plan, artifacts, requests


def verified_plan() -> dict[str, Any]:
    plan, artifacts, _ = prepared()
    if read(f"{RECORDS}/plan.json") != common.encoded(plan):
        raise ValueError("retained preparation plan differs")
    for name, raw in artifacts.items():
        if read(name) != raw:
            raise ValueError("retained preparation artifact differs")
    return plan


def main() -> int:
    if sys.argv[1:] != ["--plan"]:
        raise ValueError("preparation only; no build or execution command")
    print(common.encoded(verified_plan()).decode(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
