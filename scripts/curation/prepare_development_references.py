"""Fixed reference-stage planning only; stored candidate Python remains inert."""

from __future__ import annotations

import hashlib
import math
import sys
from pathlib import Path
from typing import Any

from scripts.curation import validate_mbpp4 as common
from src.test_anchoring.execution.implementation_registry import parse_registry
from src.test_anchoring.execution.permitted import SuiteRejected, admit_suite
from src.test_anchoring.execution.preparation import ExecutionRequest

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "records/curation/development-reference-validation"
DRIVER = "scripts/curation/prepare_development_references.py"
COMMIT = "git:da6188a610b828f838720f867c83dc12f20ad540"
TASKS = (555, 77, 100, 567)
PUBLIC = {555: "difference", 77: "is_Diff", 100: "next_smallest_palindrome", 567: "issort_list"}
COUNTS = {555: (3, 103), 77: (3, 116), 100: (3, 102), 567: (3, 105)}
BOOL_POSITIONS = {555: (14, 15), 77: (22, 31), 100: (), 567: ()}
SOURCE_DIGESTS = {
    "mbpp-555-reference-review.json": "200d7b4e8d189f2f77229fecd6bf4ab61808ada72209c54bf2ba68197af7fdcd",
    "mbpp-555-upstream.json": "ba9ae9c010d50e59e7343307a3806ee1ba4225abdb412c4bc44cccf84e46eee2",
    "mbpp-77-reference-review.json": "d7f86029d22956e66b1bf43ee2acbe9e5ee1e3c02affa3a384c1b1c119a28bea",
    "mbpp-77-upstream.json": "5d75fc627845562db9476a34c26d2f7cd188ac9813bdee411426aee7e1bece1c",
    "mbpp-100-reference-review.json": "9616faaecde66796a637b9308ea9b17c9dfb3385f24409f490bfacccfaf57365",
    "mbpp-100-upstream.json": "b7ebed546ab06d00bcf60eb52f66fa9595084cefd6a5ddab7434941c3bb543ce",
    "mbpp-567-reference-review.json": "bc37b8406985a599937821f11e5ee3b2d0500ee95ef4989a4aa8bbae48a039f4",
    "mbpp-567-upstream.json": "5277cb933b9ebca2d3893a8dd9e13d14431acaf5af7deb8298d2260cb796e263",
}


def read(relative: str) -> bytes:
    path = ROOT / relative
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("ordinary in-checkout file required")
    with path.open("rb") as stream:
        raw = stream.read(common.LIMIT + 1)
    if len(raw) > common.LIMIT:
        raise ValueError("record exceeds byte bound")
    return raw


def sources(task: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Verify archived bytes from the fixed commit; no import, eval or collection."""
    values = []
    for suffix in ("reference-review", "upstream"):
        name = f"mbpp-{task}-{suffix}.json"
        raw = read(f"{RECORDS}/sources/{name}")
        if hashlib.sha256(raw).hexdigest() != SOURCE_DIGESTS[name]:
            raise ValueError("pinned packet/source identity mismatch")
        values.append(common.json_value(raw))
    packet, upstream = values
    if (
        packet["task_id"] != f"Mbpp/{task}"
        or upstream["task_id"] != packet["task_id"]
        or packet["approval"] is not False
        or packet["human_reference_reviews"]
        or packet["execution_evidence"]
        or packet["public_proposal"]["entry_point"] != PUBLIC[task]
        or (len(upstream["base_input"]), len(upstream["plus_input"])) != COUNTS[task]
    ):
        raise ValueError("fixed source schema, identity or inactive stage differs")
    return packet, upstream


def oracle(task: int, args: Any) -> int | bool:
    """Independent written-spec calculations on bounded inert original input data."""
    if type(args) is not list or len(args) != 1:
        raise ValueError("one argument required")
    value = args[0]
    if task in (555, 77):
        # Original upstream Boolean cases remain literal inputs, separately classified.
        if type(value) not in (int, bool):
            raise ValueError("original scalar input type")
        if task == 555:
            if not 0 <= value <= 108:
                raise ValueError("original sum-oracle work bound")
            return sum(k**3 - k for k in range(1, value + 1))
        if value.bit_length() > 128:
            raise ValueError("original divisibility-oracle bit bound")
        return (value // 11) * 11 == value
    if task == 100:
        if type(value) is not int or not 0 <= value <= 45689:
            raise ValueError("original palindrome-oracle work bound")
        # 99999 is a palindrome above every original input; search is finite.
        for candidate in range(value + 1, 100000):
            digits = str(candidate)
            if digits == digits[::-1]:
                return candidate
        raise ValueError("finite palindrome ceiling exhausted")
    if task != 567 or type(value) is not list or len(value) > 14:
        raise ValueError("original collection-oracle bound")
    strings = all(type(item) is str for item in value)
    numbers = all(type(item) in (int, float) and (type(item) is int or math.isfinite(item)) for item in value)
    if not (strings or numbers):
        raise ValueError("outside proposed comparable-element domain")
    return value == sorted(value)


def controls(task: int) -> list[tuple[list[Any], int | bool]]:
    """Fixed independently derived controls; never folded into original denominators."""
    if task == 555:
        return [([0], 0), ([1], 0), ([2], 6), ([3], 30), ([5], 210)]
    if task == 77:
        return [([0], True), ([-22], True), ([-12], False), ([11 * 10**30], True), ([11 * 10**30 + 1], False)]
    if task == 100:
        return [
            ([0], 1),
            ([9], 11),
            ([10], 11),
            ([99], 101),
            ([120], 121),
            ([1221], 1331),
            ([1991], 2002),
            ([10**99], 10**99 + 1),
            ([10**100 - 1], 10**100 + 1),
            ([10**99 + 1], 10**99 + 10**50 + 10**49 + 1),
        ]
    if task == 567:
        return [
            ([[]], True),
            ([[1]], True),
            ([[1, 1, 2]], True),
            ([[2, 1]], False),
            ([["a", "b"]], True),
            ([[2, 1.5]], False),
            ([[1, 1.0]], True),
        ]
    raise ValueError("unknown fixed task")


def cases(task: int, upstream: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    original: list[dict[str, Any]] = []
    for origin in ("base", "plus"):
        for index, args in enumerate(upstream[f"{origin}_input"]):
            position = len(original)
            upstream_only = type(args[0]) is bool
            if upstream_only != (position in BOOL_POSITIONS[task]):
                raise ValueError("upstream Boolean position changed")
            original.append(
                {
                    "source": origin,
                    "source_index": index,
                    "position": position,
                    "classification": "upstream_only" if upstream_only else "proposed_domain",
                    "args": args,
                    "expected": oracle(task, args),
                }
            )
    separate = [
        {
            "source": "control",
            "source_index": index,
            "classification": "separate_control",
            "args": args,
            "expected": expected,
        }
        for index, (args, expected) in enumerate(controls(task))
    ]
    return original, separate


def suite(task: int, batch: list[dict[str, Any]]) -> bytes:
    """Render authored assertion bytes only. Exact-int assertions await admission support."""
    lines = [f"from implementation import {PUBLIC[task]}", ""]
    for case in batch:
        lines.extend(
            [f"def test_{case['source']}_{case['source_index']:03d}():", f"    value = {case['args'][0]!r}"]
        )
        if task == 567:
            lines.append("    original = value[:]")
        lines.append(f"    actual = {PUBLIC[task]}(value)")
        if task in (555, 100):
            lines.extend(["    assert type(actual) is int", f"    assert actual == {case['expected']!r}"])
        else:
            lines.append(f"    assert actual is {case['expected']!r}")
        if task == 567:
            lines.extend(["    assert len(value) == len(original)", "    assert value == original"])
            lines.extend(
                f"    assert value[{index}] is original[{index}]" for index in range(len(case["args"][0]))
            )
        lines.append("")
    return "\n".join(lines).encode()


def prepared() -> tuple[dict[str, Any], dict[str, bytes], list[ExecutionRequest]]:
    """Return exact artifacts and a non-executable plan; no source is evaluated."""
    registry = common.json_value(read("config/sandbox/implementation-registry.json"))
    parse_registry(common.encoded(registry))
    artifacts: dict[str, bytes] = {}
    requests = []
    schedule: list[dict[str, Any]] = []
    for task in TASKS:
        _, upstream = sources(task)
        reference = upstream["canonical_solution"].encode()
        identity = hashlib.sha256(reference).hexdigest()
        if any(entry["implementation_sha256"] == identity for entry in registry["entries"]):
            raise ValueError("reference already registered; reconcile before changing the proposal")
        registry["entries"].append({"implementation_sha256": identity, "public_functions": [PUBLIC[task]]})
        artifacts[f"config/sandbox/curation-development-mbpp{task}-reference.py.txt"] = reference
        original, separate = cases(task, upstream)
        batches = [original[start : start + 10] for start in range(0, len(original), 10)] + [separate]
        for index, batch in enumerate(batches):
            raw = suite(task, batch)
            name = f"config/sandbox/curation-development-mbpp{task}-suite-{index:02d}.py.txt"
            artifacts[name] = raw
            admission = "ordinary grammar admitted"
            try:
                admitted = admit_suite(raw, (PUBLIC[task],))
                if admitted.predicted_cases != len(batch):
                    raise ValueError("fixture collection prediction differs")
            except SuiteRejected as error:
                if task not in (555, 100) or str(error) != "unapproved direct call":
                    raise
                admission = (
                    "blocked: exact integer type assertion needs separately reviewed curation admission"
                )
            requests.append(ExecutionRequest(raw, reference))
            schedule.append(
                {
                    "request_index": len(schedule),
                    "task_id": f"Mbpp/{task}",
                    "role": "separate_controls" if index == len(batches) - 1 else "original_inputs",
                    "cases": batch,
                    "suite_path": name,
                    "suite_sha256": common.digest(raw),
                    "implementation_sha256": common.digest(reference),
                    "admission": admission,
                    "expected_outcome": ["passed", len(batch), len(batch), 0],
                }
            )
    proposed_registry = common.encoded(registry)
    parse_registry(proposed_registry)
    artifacts[f"{RECORDS}/proposed-registry.json"] = proposed_registry
    plan = {
        "version": 1,
        "evidence_type": "fixed reference validation preparation; no execution evidence",
        "task": "T032",
        "candidate_commit": COMMIT,
        "research_approval": False,
        "build_authorized": False,
        "execution_authorized": False,
        "source_sha256": {name: "sha256:" + identity for name, identity in SOURCE_DIGESTS.items()},
        "driver_sha256": common.digest(read(DRIVER)),
        "current_registry_sha256": common.digest(read("config/sandbox/implementation-registry.json")),
        "proposed_registry_sha256": common.digest(proposed_registry),
        "command": ["python3", "-m", "scripts.curation.prepare_development_references", "--plan"],
        "original_input_count": 438,
        "proposed_domain_input_count": 434,
        "upstream_only_input_count": 4,
        "separate_control_count": sum(len(controls(task)) for task in TASKS),
        "request_count": len(schedule),
        "max_cases_per_request": 10,
        "schedule": schedule,
        "blocker": "The ordinary suite grammar rejects exact integer type assertions. A separate exact-request curation admission prerequisite is required; no type approximation or source rewriting is permitted.",
        "next_action": "Review the finite suite/implementation pairs independently, implement the separately scoped admission prerequisite, then bind registry/image/build/command and inspect actual runtime before any serial execution.",
        "evidence_limit": "Ordinary raw pytest reports establish observed assertion outcomes only. No generic same-call actual-value diagnostics are present; existing Mbpp/4 diagnostics remain unchanged.",
        "isolation": "Reuse the existing restricted runner/profile/probe/cleanup, at most 10 cases per serial request, no host execution or automatic retry. No build or execution is exposed by this preparation CLI.",
        "human_review": "T011 retains two distinct real humans' specification/reference verdicts before any defect preparation. These inactive packets and calculations grant no human approval.",
    }
    return plan, artifacts, requests


def verified_plan() -> dict[str, Any]:
    plan, artifacts, _ = prepared()
    if common.json_value(read(f"{RECORDS}/plan.json")) != plan:
        raise ValueError("retained preparation plan differs from fixed inputs or driver")
    for name, raw in artifacts.items():
        if read(name) != raw:
            raise ValueError("retained source/suite/registry proposal differs")
    return plan


def main() -> int:
    if sys.argv[1:] != ["--plan"]:
        raise ValueError("preparation only; no build or execution command is available")
    print(common.encoded(verified_plan()).decode(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
