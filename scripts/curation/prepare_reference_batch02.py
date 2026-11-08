"""Inert later-reference proposals. No candidate import, collection, build or execution."""

from __future__ import annotations

import hashlib
import heapq
import math
import sys
from pathlib import Path
from typing import Any

from scripts.curation import validate_mbpp4 as common
from src.test_anchoring.execution.curation_types import admit_request_suite, request_grammar
from src.test_anchoring.execution.implementation_registry import parse_registry
from src.test_anchoring.execution.preparation import ExecutionRequest
from src.test_anchoring.execution.restricted_image import BASE_IMAGE, host_hashes, source_snapshot

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "records/curation/development-reference-batch-02"
FIXTURES = "config/sandbox/development-reference-batch-02"
DRIVER = "scripts/curation/prepare_reference_batch02.py"
COMMIT = "git:16ba03a9a6b671cea72044cad8cb073b5606b8b2"
TASKS = (429, 57, 226, 308)
PUBLIC = {429: "and_tuples", 57: "find_Max_Num", 226: "odd_values_string", 308: "large_product"}
COUNTS = {429: (3, 113), 57: (3, 102), 226: (4, 103), 308: (3, 101)}
SOURCE_DIGESTS = {
    "mbpp-429-reference-review.json": "sha256:b6b32acafd3f350d9c1daa8711bdaac0371351199c08b8f443ce84eab32ef021",
    "mbpp-429-upstream.json": "sha256:d8b64c9b39b3cbd868283f2992cbcc7fb0a4f88ea1ebdf9949162741041541ac",
    "mbpp-57-reference-review.json": "sha256:b57c532dd3de0a515b6389f906b72eb43da08884d56f6b8682e91e82ba900340",
    "mbpp-57-upstream.json": "sha256:c313c26b7e48c7e8c51eb0023df5c82dd9cc1d79c5b2800715b4577e4e41ff3e",
    "mbpp-226-reference-review.json": "sha256:e65bb90f860e295301d3326c4d328bc17c15a9b5dd95f9ee6dc8f539d4d21a68",
    "mbpp-226-upstream.json": "sha256:c45b52b26f525538561f17097236ef20a9fa9b4fb190d6ce998b08e2ee9ab27d",
    "mbpp-308-reference-review.json": "sha256:a9ca61a156ea7be900473f6a569377a25119466fc2e4a3e9071c481ad38cff50",
    "mbpp-308-upstream.json": "sha256:893954778e4e35460656091ac6fabf97dc39e8655ee865d902874c7660137a1a",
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
    """Validate inert data, reconstructing only Mbpp/429's two top-level arguments."""
    arity = {429: 2, 57: 1, 226: 1, 308: 3}.get(task)
    if type(raw) is not list or len(raw) != arity:
        raise ValueError("fixed argument arity")
    if task == 429:
        if (
            any(type(value) is not list or len(value) > 100 for value in raw)
            or len(raw[0]) != len(raw[1])
            or any(type(x) not in (int, bool) or x.bit_length() > 128 for value in raw for x in value)
        ):
            raise ValueError("bounded tuple reconstruction requires scalar integers or original Booleans")
        return [tuple(value) for value in raw]
    if task == 57:
        if (
            type(raw[0]) is not list
            or not 1 <= len(raw[0]) <= 100
            or any(type(x) is not int or not 0 <= x <= 9 for x in raw[0])
        ):
            raise ValueError("bounded nonempty exact digit list")
        return [raw[0][:]]
    if task == 226:
        if type(raw[0]) is not str or len(raw[0]) > 10000:
            raise ValueError("bounded exact Unicode string")
        return raw[:]
    if (
        any(type(value) is not list or len(value) > 100 for value in raw[:2])
        or any(
            type(x) not in (bool, int, float) or not math.isfinite(x) or abs(x) > 1000000
            for value in raw[:2]
            for x in value
        )
        or type(raw[2]) not in (bool, int)
        or not 0 <= raw[2] <= len(raw[0]) * len(raw[1])
    ):
        raise ValueError("bounded numeric lists and count")
    return [raw[0][:], raw[1][:], raw[2]]


def oracle(task: int, raw: Any) -> Any:
    """Bounded proposed calculations on data only; Mbpp/429 still needs human review."""
    args = runtime_args(task, raw)
    if task == 429:
        return tuple(
            (x and y) if type(x) is bool and type(y) is bool else (x + y - (x ^ y)) // 2
            for x, y in zip(args[0], args[1], strict=True)
        )
    if task == 57:
        frequencies = [0] * 10
        for digit in args[0]:
            frequencies[digit] += 1
        result = 0
        for digit in range(9, -1, -1):
            for _ in range(frequencies[digit]):
                result = 10 * result + digit
        return result
    if task == 226:
        return "".join(character for index, character in enumerate(args[0]) if index % 2 == 0)
    # The heap retains earlier positional pairs on equal numeric values, including
    # equal int/float products. This reproduces stable tie order without sorting
    # the full Cartesian product. Primitive multiplication itself is shared.
    heap: list[tuple[int | float, int]] = []
    limit = args[2]
    if not limit:
        return []
    for i, x in enumerate(args[0]):
        for j, y in enumerate(args[1]):
            item = (x * y, -(i * len(args[1]) + j))
            if len(heap) < limit:
                heapq.heappush(heap, item)
            elif item > heap[0]:
                heapq.heapreplace(heap, item)
    return [value for value, _ in sorted(heap, reverse=True)]


def controls(task: int) -> list[list[Any]]:
    """Separate finite controls; these never change the original denominator."""
    examples: dict[int, list[list[Any]]] = {
        429: [[[], []], [[10, 7], [5, 3]], [[-1, -2, 0], [5, -3, -1]], [[False, True], [True, True]]],
        57: [[[0]], [[0, 0]], [[0, 1, 1]], [[9]], [[2, 9, 2, 0]], [[9] * 100]],
        226: [[""], ["a"], ["ab"], ["abc"], ["abcd"], ["é🙂x"], ["a\u0301b"]],
        308: [
            [[2, 3], [4, 5], 3],
            [[2, 2], [3], 2],
            [[-2, 1], [-3, 4], 3],
            [[1], [2], 0],
            [[], [1], 0],
            [[True, False], [2], True],
            [[True], [False], 1],
            [[1.5, -2.0], [2, 0.5], 4],
            [[1, 1.0], [1.0, 1], 4],
            [[-0.0, 0], [True], 2],
        ],
    }
    return examples[task]


def case_record(task: int, args: list[Any], source: str, index: int, position: int | None) -> dict[str, Any]:
    runtime = runtime_args(task, args)
    expected = oracle(task, args)
    excluded = task == 429 and any(type(x) is bool for value in args for x in value)
    if position is not None and excluded != (task == 429 and position in (58, 90)):
        raise ValueError("original Boolean positions changed")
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
                "mapping": "top-level array to tuple; scalar elements unchanged"
                if task == 429
                else "identity; no coercion",
            }
            for i, value in enumerate(runtime)
        ],
        "expected": expected,
        "expected_literal": repr(expected),
        "return_type": type(expected).__name__,
        "element_types": [type(x).__name__ for x in expected] if type(expected) in (list, tuple) else [],
        "mutation": "list order may change; preserve digit multiset and exact element types"
        if task == 57
        else "preserve input values and element identities; immutable scalar arguments unchanged",
        "oracle_status": "arithmetic proposal pending human review; Boolean logical conjunction retained"
        if task == 429
        else "agent proposal pending real two-human specification/reference review",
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
            if task == 57:
                lines.append(f"    assert sorted(argument_{i}) == sorted(original_{i})")
                for j in range(len(value)):
                    lines.extend([f"    digit_{j} = argument_{i}[{j}]", f"    assert type(digit_{j}) is int"])
            else:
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
        "task": "T035",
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
        "task": "T035",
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
        "original_input_count": 432,
        "proposed_domain_input_count": 430,
        "upstream_only_input_count": 2,
        "separate_control_count": sum(len(controls(task)) for task in TASKS),
        "request_count": len(schedule),
        "max_cases_per_request": 10,
        "schedule": schedule,
        "oracle_bounds": {
            "429": "100 elements per tuple; 128-bit integers; arithmetic identity proposed only",
            "57": "1..100 digits; ten frequency buckets and at most 100 place-value steps",
            "226": "at most 10000 Unicode code points; enumerate/parity filter",
            "308": "at most 10000 positional products; absolute factors <=1000000; bounded top-N heap with stable positional tie order",
        },
        "oracle_limit": "Mbpp/308 shares primitive multiplication with its reference; no independent verification of Python multiplication or signed-zero identity is claimed.",
        "mbpp429_human_review": "PENDING: source validation_plan permits the arithmetic oracle only after human review. Agent calculations do not satisfy that clause; a separate execution task must explicitly reconcile it before any run.",
        "next_action": "Real two-human specification/reference review remains required. Separately register execution, reconcile Mbpp/429 oracle clause, review exact source/plan/build/image/schedule and verify isolation before any execution. No command here builds or executes.",
        "custody": "T011 and Aarnav retain candidate ownership, ordering, exposure and review records. No packet is adopted, approved, repaired or assigned a defect.",
        "exposure": "November 8, 2026: Florin Codex preparation read only pinned Mbpp/429, 57, 226 and 308 packets/upstream as inert data. Already-development exposure; no Mbpp/554 or later candidate body inspected.",
        "target_dates": {"ready": "2026-11-19", "recovery": "2026-11-26", "deadline": "2026-12-03"},
        "attribution": "Austin et al. MBPP and Liu et al. EvalPlus, underlying CC-BY-4.0 and retained release Apache-2.0 notice. Codex authored these oracle proposals, literal suites, parser extension and operational prose; humans must verify and substantially revise coursework prose before submission.",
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
