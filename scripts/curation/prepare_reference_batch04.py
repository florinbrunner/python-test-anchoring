"""Nine fixed inactive plans; retained Python is bytes, never host executable input."""

from __future__ import annotations

import hashlib
import json
import math
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

from src.test_anchoring.data.domains import accepts_input

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "records/curation/development-reference-batch-04"
DRIVER = "scripts/curation/prepare_reference_batch04.py"
COMMIT = "c8067b72ae285448147adc51d9fe99b177bce045"
TASKS = (608, 282, 389, 239, 797, 732, 284, 751, 807)
PUBLIC = dict(
    zip(
        TASKS,
        (
            "bell_Number",
            "sub_list",
            "find_lucas",
            "get_total_number_of_sequences",
            "sum_in_range",
            "replace_specialchar",
            "check_element",
            "check_min_heap",
            "first_odd",
        ),
        strict=True,
    )
)
DOMAINS = dict(
    zip(
        TASKS,
        (
            "bounded_bell_number_v1",
            "bounded_pair_differences_v1",
            "bounded_lucas_number_v1",
            "bounded_doubling_sequences_v1",
            "bounded_odd_interval_sum_v1",
            "bounded_special_character_replacement_v1",
            "bounded_builtin_equality_v1",
            "bounded_integer_min_heap_v1",
            "bounded_first_odd_integer_v1",
        ),
        strict=True,
    )
)
COUNTS = dict(zip(TASKS, (108, 107, 39, 107, 105, 115, 106, 108, 108), strict=True))
OUTSIDE = {608: (22, 26), 389: (11, 12), 797: (27, 41, 48)}
LIMIT = 4 * 1024 * 1024
# Independently established from the eighteen immutable Git blobs at COMMIT.
SOURCE_IDENTITIES = {
    "mbpp-608-reference-review.json": {
        "sha256": "sha256:8635bf3da25bba35d14dd9226cc8f2155c844b25662e7b6f8ba579140994485b",
        "git_blob": "9605dc94365ffa3953d34b99ef89df6cfe713952",
    },
    "mbpp-608-upstream.json": {
        "sha256": "sha256:f312aab584e547b5368278705702e1819b3d2c06869f907f3ec3a6daaaa21d67",
        "git_blob": "562780613ef47529618efb6d34cf53ec028e3561",
    },
    "mbpp-282-reference-review.json": {
        "sha256": "sha256:4a21f41e330238ace3d8ab91b6fcaf51051409e8459a0b371198ccab0671a33d",
        "git_blob": "6b55f4f348a7b21fa26c2358feef0a69b6d1dbf5",
    },
    "mbpp-282-upstream.json": {
        "sha256": "sha256:e98c3d017e4f9343c7dd1eddfc30794be20262eac6f08e5b0f85bcc79d0c6355",
        "git_blob": "910f695bba0866d0aed02160b1432e3182164d3a",
    },
    "mbpp-389-reference-review.json": {
        "sha256": "sha256:f8e7d87a8cae5afdff7995b8052cb72e6fab5b76faebad6c9c26c9829448502b",
        "git_blob": "e01a99782531abd65ae7eb4e5f39508313c986fb",
    },
    "mbpp-389-upstream.json": {
        "sha256": "sha256:10deddaf202c4dbcde727763d0095b840ad0a52d3c01adb1a3775384eb555abb",
        "git_blob": "b7100e2ff09a59610b989329772c023c289b6227",
    },
    "mbpp-239-reference-review.json": {
        "sha256": "sha256:a38f13426255e57fb0a7bf3fee19e2f0cc92597c8400cd4f720f38f0492368f5",
        "git_blob": "78fe9cd55940218b3249b71db593840a397c8cc7",
    },
    "mbpp-239-upstream.json": {
        "sha256": "sha256:0ad73ce050c6ebed2773b1707598e1bc055e80cd0cc6b6ccfbeb2170aafd2068",
        "git_blob": "792384da2bc3fe97623976b00935b135494e2242",
    },
    "mbpp-797-reference-review.json": {
        "sha256": "sha256:c58213a00f82709aa65a27966357eb50571a6f45e51f69599258089fb17687da",
        "git_blob": "c33e859e039b7d76da0afc873d3f370b22f77a7e",
    },
    "mbpp-797-upstream.json": {
        "sha256": "sha256:c66cfaac3104668db3845fa859e6bbf50000ce7ed5ddfc78ca237c428ff71670",
        "git_blob": "e0142ebe113fe3f2ceffe5de353b4943928e01ac",
    },
    "mbpp-732-reference-review.json": {
        "sha256": "sha256:51877a9924776f6e3099aff9f544e4b39779a673c2a12792a8bfd6f95cf6f5c1",
        "git_blob": "7cbddf520e70ac7ec5bdb913cae759fc157d2cdc",
    },
    "mbpp-732-upstream.json": {
        "sha256": "sha256:a7f0a7c9736e2bcab0c111463b190fdee5c0bb6bc9b82873ea2763041800580f",
        "git_blob": "6b148e62bf88cf335755b2cffc32d4bec2f97e6d",
    },
    "mbpp-284-reference-review.json": {
        "sha256": "sha256:056f10f3a51ce4e55cf974afe98983abee5b8f8caaa086522e6beed9962c743d",
        "git_blob": "f217c22ecb45e816e4a37eb845a2277b0cda0a6f",
    },
    "mbpp-284-upstream.json": {
        "sha256": "sha256:e1eb8a4ec16f793ee5e92866ea0ef93e05f2d92b76e1c6d9c0fc6a40565a0d18",
        "git_blob": "c38c0098f61537bc3c93ffa2a0a4643113627626",
    },
    "mbpp-751-reference-review.json": {
        "sha256": "sha256:ec4d2d7989a859310a9fad0d4116eddce9753c770e4e548afe9fbf4b96e78e90",
        "git_blob": "71b39d393640ec81679818b0cbab8be95618dfa4",
    },
    "mbpp-751-upstream.json": {
        "sha256": "sha256:e2725cd4c8854a77b0e398c82b848e3b3fd8f22b34f44b7fbfd210bdd5000286",
        "git_blob": "5aeaa4f2738d92655dd5d0e63df0869fa80f7254",
    },
    "mbpp-807-reference-review.json": {
        "sha256": "sha256:3d897a41f831d5f6fb90f231ff12e47e340c49ec77fcf225164c99ed3e535c52",
        "git_blob": "d82cb95f67dab2df2423b47150aef45c8191c63e",
    },
    "mbpp-807-upstream.json": {
        "sha256": "sha256:2b330594a4e520bf9a3103b0699da5c54a96ee2d953b208a99420e24cb974e7d",
        "git_blob": "a05a45b8e6f93e90a587575a607371fd017c7de7",
    },
}

STRATEGIES = {
    608: "Stirling second-kind DP S(0,0)=1; S(n,k)=k*S(n-1,k)+S(n-1,k-1), sum k; <= 108 rows, <= 5886 cells. Independently enumerate restricted-growth set partitions for n<=6 (203 partitions at n=6), separate controls; no Bell triangle.",
    282: "Index pairs independently. int/int: exact integer addition of negated right. Otherwise int-to-binary64 conversion is exact for |int|<=1000000<2**53; Fraction.from_float of both converted binary64 operands, rational difference, one correctly rounded Fraction-to-float conversion (round nearest, ties even). Zero sign independently negative iff zero left is negative and zero right is positive; nonzero exact cancellation gives positive zero. <=100 pairs, bounded finite operands; no reference results. Oracle depends on trusted Python Fraction/binary64 conversion, separately qualified before execution; not a formal floating-point proof.",
    389: "Iterative Fibonacci identity L(0)=2 and L(n)=F(n-1)+F(n+1), n>=1; <=34 additions. Separate explicit small Lucas values. Unmodified source C(0)=C(1)=1; C(n)=1+C(n-1)+C(n-2), C(33)=11405773, conservative depth bound n+1=34. One case per request. No measured runtime sufficiency; resource qualification is a blocking pre-execution gate.",
    239: "Endpoint-count DP: one sequence for each final x at length1; next[x]=sum(previous[k] for 1<=k<=floor(x/2)), use prefix sums each row. <=202*202 cells and linear prefix work per row; two rows. Separate exhaustive product enumeration for m<=6,n<=4 (<=1296 tuples); not the source bound-index recurrence.",
    797: "Direct enumeration of positive odd x in inclusive [l,r], sum values; <=100001 candidates; no square-prefix identity. Original Boolean pairs interpreted as their original bool objects only for separate upstream diagnostics.",
    732: "Literal translation table U+0020/U+002C/U+002E to colon; <=4096 code points, preserve all other characters and length, no regular expression.",
    284: "Explicit counterexample scan: any unequal built-in item returns False; empty scan True. No custom types. bounded_builtin_equality_v1 counts node occurrences across BOTH argument roots at depth0 (vector excluded), <=1000 nodes, depth<=8; each selector item same exact type as target. Equality retains ordinary built-in numeric semantics, including signed-zero equality. Pure domain membership only, no DataTask loading.",
    751: "Flat scan every child j=1..len(arr)-1 and compare parent arr[(j-1)//2] <= arr[j]; <=99 edges; no recursive left/right composition.",
    807: "Explicit left-to-right low-bit scan returns first original integer with value & 1; <=100 positions. Empty/all-even inputs refused; no modulo predicate.",
}
RESOURCES = {
    "wall_seconds_including_collection": 10,
    "max_collected_cases": 10,
    "input_bytes_per_file": 131072,
    "memory_bytes": 268435456,
    "processes": 32,
    "writable_disk_bytes": 16777216,
    "combined_output_bytes": 65536,
    "cpu_cores": 1,
    "parallel_requests": 1,
    "automatic_retries": 0,
}
GATES = [
    "Separate registered execution task and exact-head engineering review of all retained source, oracle, suites, order and build inputs; T054 authorizes no build or run.",
    "Future finite suite admission/checker and reference registry enrollment must be reviewed separately. Current runtime, registry and reusable image confer no authority for these new pairs; no claim that these suites are runnable today.",
    "Review exact build/image/dependencies and obtain fresh isolation proof: no network, credentials or host mounts, bounded resources and unique cleaned container per request, including collection. No host fallback.",
    "Qualify unchanged 10-second/256-MiB/one-CPU sandbox per request, particularly Lucas n=33 (11405773 calls; depth bound34). Actual sufficiency is unmeasured. If not sufficient, stop and record failure; no memoization, repair, deletion, budget change or automatic retry.",
    "Real two-distinct-human specification/reference verdicts, domain adoption, defect/witness approval and final freeze remain separate scientific obligations; all are pending. Mathematical proposals and agent engineering review supply no human approval.",
]


def encoded(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def digest(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def read(relative: str, root: Path = ROOT) -> bytes:
    path = root / relative
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("ordinary in-checkout file required")
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("record byte bound")
    return raw


def sources(task: int, root: Path = ROOT) -> tuple[dict[str, Any], dict[str, Any]]:
    if task not in TASKS:
        raise ValueError("fixed nine tasks only")
    values = []
    for suffix in ("reference-review", "upstream"):
        name = f"mbpp-{task}-{suffix}.json"
        raw = read(f"{RECORDS}/sources/{name}", root)
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        if SOURCE_IDENTITIES[name] != {"sha256": digest(raw), "git_blob": blob}:
            raise ValueError("pinned immutable source identity differs")
        values.append(json.loads(raw, object_pairs_hook=unique_object))
    packet, upstream = values
    if (
        packet["approval"] is not False
        or packet["human_reference_reviews"]
        or packet["execution_evidence"]
        or packet["task_id"] != f"Mbpp/{task}"
        or upstream["task_id"] != packet["task_id"]
        or packet["public_proposal"]["entry_point"] != PUBLIC[task]
        or upstream["entry_point"] != PUBLIC[task]
        or len(upstream["base_input"]) != 3
        or len(upstream["plus_input"]) != COUNTS[task] - 3
    ):
        raise ValueError("inactive fixed source schema differs")
    return packet, upstream


def valid_args(task: int, args: Any, *, outside: bool = False) -> None:
    if task not in TASKS or type(args) is not list:
        raise ValueError("fixed task and original list argument vector required")
    if accepts_input(DOMAINS[task], args):
        return
    if outside and task in (608, 389) and len(args) == 1 and type(args[0]) is bool:
        return
    if (
        outside
        and task == 797
        and len(args) == 2
        and all(type(v) is bool for v in args)
        and args[0] <= args[1]
    ):
        return
    raise ValueError("outside bounded proposed domain or fixed Boolean diagnostic")


def difference(left: int | float, right: int | float) -> int | float:
    if type(left) is int and type(right) is int:
        return left + (-right)
    a, b = float(left), float(right)
    exact = Fraction.from_float(a) - Fraction.from_float(b)
    if exact == 0:
        negative = a == 0 and b == 0 and math.copysign(1, a) < 0 and math.copysign(1, b) > 0
        return -0.0 if negative else 0.0
    return float(exact)


def oracle(task: int, args: Any, *, outside: bool = False) -> Any:
    """Trusted authored pure-data calculations, never reference-derived expectations."""
    valid_args(task, args, outside=outside)
    if task == 608:
        row = [1]
        for n in range(1, args[0] + 1):
            row = [0] + [k * (row[k] if k < len(row) else 0) + row[k - 1] for k in range(1, n + 1)]
        return sum(row)
    if task == 282:
        return [difference(args[0][i], args[1][i]) for i in range(len(args[0]))]
    if task == 389:
        n = args[0]
        if n == 0:
            return 2
        fib = [0, 1]
        for _ in range(n):
            fib.append(fib[-1] + fib[-2])
        return fib[n - 1] + fib[n + 1]
    if task == 239:
        m, n = args
        row = [0] + [1] * m
        for _ in range(1, n):
            prefix = [0]
            for count in row[1:]:
                prefix.append(prefix[-1] + count)
            row = [prefix[x // 2] for x in range(m + 1)]
        return sum(row)
    if task == 797:
        return sum(x for x in range(max(1, args[0]), args[1] + 1) if x & 1)
    if task == 732:
        return args[0].translate({32: ":", 44: ":", 46: ":"})
    if task == 284:
        for item in args[0]:
            if item != args[1]:
                return False
        return True
    if task == 751:
        for child in range(1, len(args[0])):
            if args[0][(child - 1) // 2] > args[0][child]:
                return False
        return True
    for item in args[0]:
        if item & 1:
            return item
    raise ValueError("odd existence required")


def controls(task: int, packet: dict[str, Any]) -> list[list[Any]]:
    """Retain packet controls; append fixed independent type/sign/order boundaries."""
    result = []
    for control in packet["hand_derived_checks"]:
        expected = oracle(task, control["args"])
        if encoded(expected) != encoded(control["expected"]):
            raise ValueError("independent oracle differs from finite supplied control")
        result.append(control["args"])
    additions: dict[int, list[list[Any]]] = {
        608: [[6], [108]],
        282: [
            [[-0.0, 0.0, -0.0, 0.0], [0.0, -0.0, -0.0, 0.0]],
            [[0, -0.0, 1.0, -1.0], [0.0, 0, 1, -1]],
            [[1000000, 0.1, 5, 5.0], [0.5, 0.2, 2, 2]],
        ],
        389: [[33]],
        239: [[6, 3], [202, 202]],
        797: [[0, 100001]],
        732: [["\u00a0\t\n ,.:🙂"]],
        284: [[[[1], [True]], [1]], [[0.0, -0.0], -0.0], [[False, True], False]],
        751: [[[1, 2, 3, 4, 0]], [[1, 2]]],
        807: [[[2, 2, -7, 9, -7]]],
    }
    return result + additions[task]


def case_record(task: int, args: list[Any], origin: str, index: int, position: int | None) -> dict[str, Any]:
    outside = position in OUTSIDE.get(task, ())
    valid_args(task, args, outside=outside)
    if position is not None and outside == accepts_input(DOMAINS[task], args):
        raise ValueError("fixed original partition differs")
    expected = oracle(task, args, outside=outside)
    return {
        "origin": origin,
        "source_index": index,
        "position": position,
        "classification": "separate_control"
        if position is None
        else "upstream_only"
        if outside
        else "proposed_domain",
        "original_args": args,
        "argument_literals": [repr(value) for value in args],
        "mapping": "identity; original built-in types and signed zeros retained; no coercion",
        "expected": expected,
        "expected_literal": repr(expected),
        "return_type": type(expected).__name__,
        "oracle_status": "independent agent proposal; real human review pending; no observed reference result",
    }


def value_assertions(expression: str, value: Any) -> list[str]:
    """Emit inert exact-type/value assertions, including every nested node and float sign."""
    if value is None:
        return [f"    assert {expression} is None"]
    lines = [f"    assert type({expression}) is {type(value).__name__}"]
    if type(value) is list:
        lines.append(f"    assert len({expression}) == {len(value)}")
        for index, child in enumerate(value):
            lines.extend(value_assertions(f"{expression}[{index}]", child))
    elif type(value) is float:
        lines.append(f"    assert {expression}.hex() == {value.hex()!r}")
    else:
        lines.append(f"    assert {expression} == {value!r}")
    return lines


def list_paths(expression: str, value: Any) -> list[str]:
    if type(value) is not list:
        return []
    result = [expression]
    for index, child in enumerate(value):
        result.extend(list_paths(f"{expression}[{index}]", child))
    return result


def suite(task: int, cases: list[dict[str, Any]]) -> bytes:
    """Construct strings only. No AST, compile, eval, import or host collection."""
    lines = [f"from implementation import {PUBLIC[task]}", ""]
    for case in cases:
        lines.append(f"def test_{case['origin']}_{case['source_index']:03d}():")
        aliases = []
        for index, value in enumerate(case["original_args"]):
            name = f"argument_{index}"
            lines.append(f"    {name} = {value!r}")
            aliases.extend(list_paths(name, value))
        lines.extend(f"    original_list_{i} = {path}" for i, path in enumerate(aliases))
        arguments = ", ".join(f"argument_{i}" for i in range(len(case["original_args"])))
        lines.append(f"    actual = {PUBLIC[task]}({arguments})")
        lines.extend(value_assertions("actual", case["expected"]))
        if task == 282:
            lines.extend(["    assert actual is not argument_0", "    assert actual is not argument_1"])
        lines.extend(f"    assert {path} is original_list_{i}" for i, path in enumerate(aliases))
        for index, value in enumerate(case["original_args"]):
            lines.extend(value_assertions(f"argument_{index}", value))
        lines.append("")
    return "\n".join(lines).encode()


def batches(task: int, cases: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    result: list[list[dict[str, Any]]] = []
    for case in cases:
        cap = 1 if task == 389 else 10
        if not result or len(result[-1]) == cap or len(suite(task, result[-1] + [case])) > 131072:
            result.append([])
        result[-1].append(case)
        if len(suite(task, result[-1])) > 131072:
            raise ValueError("single inert case exceeds unchanged resource cap")
    return result


def prepared(root: Path = ROOT) -> tuple[dict[str, Any], dict[str, bytes]]:
    artifacts: dict[str, bytes] = {}
    plans = []
    for task in TASKS:
        packet, upstream = sources(task, root)
        originals: list[dict[str, Any]] = []
        for origin in ("base", "plus"):
            for index, args in enumerate(upstream[f"{origin}_input"]):
                originals.append(case_record(task, args, origin, index, len(originals)))
        separate = [
            case_record(task, args, "control", i, None) for i, args in enumerate(controls(task, packet))
        ]
        reference_path = f"{RECORDS}/inert/mbpp-{task}-reference.py.txt"
        artifacts[reference_path] = upstream["canonical_solution"].encode()
        schedule: list[dict[str, Any]] = []
        for role, rows in (("original_inputs", originals), ("separate_controls", separate)):
            for batch in batches(task, rows):
                index = len(schedule)
                path = f"{RECORDS}/inert/mbpp-{task}-suite-{index:03d}.py.txt"
                raw = suite(task, batch)
                artifacts[path] = raw
                schedule.append(
                    {
                        "request_index": index,
                        "role": role,
                        "suite_path": path,
                        "suite_sha256": digest(raw),
                        "case_count": len(batch),
                        "cases": batch,
                    }
                )
        provenance = {}
        for suffix in ("reference-review", "upstream"):
            name = f"mbpp-{task}-{suffix}.json"
            provenance[suffix] = {
                "commit": COMMIT,
                "git_path": f"records/curation/development-v1/candidates/{name}",
                "retained_path": f"{RECORDS}/sources/{name}",
                **SOURCE_IDENTITIES[name],
            }
        plan = {
            "version": 1,
            "task": "T054",
            "task_id": f"Mbpp/{task}",
            "evidence_type": "inactive pure-data oracle and inert-suite proposal; no execution evidence",
            "research_approval": False,
            "build_authorized": False,
            "execution_authorized": False,
            "human_reference_reviews": [],
            "execution_evidence": [],
            "provenance": provenance,
            "public_proposal": packet["public_proposal"],
            "proposal_sha256": digest(encoded(packet["public_proposal"])),
            "upstream_cases_sha256": digest(
                encoded({key: upstream[key] for key in ("base_input", "plus_input")})
            ),
            "entry_point": PUBLIC[task],
            "domain_id": DOMAINS[task],
            "reference_path": reference_path,
            "reference_sha256": digest(artifacts[reference_path]),
            "original_input_count": len(originals),
            "proposed_domain_input_count": len(originals) - len(OUTSIDE.get(task, ())),
            "upstream_only_input_count": len(OUTSIDE.get(task, ())),
            "upstream_only_positions": list(OUTSIDE.get(task, ())),
            "separate_control_count": len(separate),
            "request_count": len(schedule),
            "request_policy": "serial original base then plus, duplicates retained; controls separately batched afterwards; one Lucas case/request; otherwise <=10 and <=131072 suite bytes; zero retries",
            "schedule": schedule,
            "oracle_strategy": STRATEGIES[task],
            "oracle_provenance": "Authored from retained written public specification using the stated independent mathematical characterization, not reference outputs. Packet hand-derived controls cross-checked, additional controls separately labelled. Trusted pure-data code runs only on inert JSON, never retained Python.",
            "oracle_limits": "Finite-domain proposal; trusted builtin equality, integer/Fraction arithmetic and binary64 conversion assumptions need human review. Controls check small finite examples, not a proof of reference correctness. Upstream-only Boolean diagnostics do not adopt bool into exact-int domains.",
            "assertions": "Exact return and element/node types and values; floats compared by hex including signed zero; list length/order/multiplicity; unchanged argument types/values/float signs and every nested list identity; subtraction output new list distinct from both inputs. Inert syntax requires future reviewed admission.",
            "resources": RESOURCES,
            "pre_execution_gates": GATES,
            "source_exposure": packet["exposure"],
        }
        path = f"{RECORDS}/plans/mbpp-{task}.json"
        artifacts[path] = encoded(plan)
        plans.append(
            {
                "task_id": plan["task_id"],
                "plan_path": path,
                "plan_sha256": digest(artifacts[path]),
                "original_input_count": len(originals),
                "proposed_domain_input_count": plan["proposed_domain_input_count"],
                "upstream_only_input_count": plan["upstream_only_input_count"],
                "separate_control_count": len(separate),
                "request_count": len(schedule),
            }
        )
    master = {
        "version": 1,
        "task": "T054",
        "evidence_type": "nine inactive development reference plans; no runtime or research results",
        "candidate_commit": COMMIT,
        "research_approval": False,
        "build_authorized": False,
        "execution_authorized": False,
        "human_reference_reviews": [],
        "execution_evidence": [],
        "plans": plans,
        "original_input_count": sum(p["original_input_count"] for p in plans),
        "proposed_domain_input_count": sum(p["proposed_domain_input_count"] for p in plans),
        "upstream_only_input_count": sum(p["upstream_only_input_count"] for p in plans),
        "separate_control_count": sum(p["separate_control_count"] for p in plans),
        "request_count": sum(p["request_count"] for p in plans),
        "custody": "T011 and Aarnav retain source, proposal, exposure and real-human custody; these exact source copies do not change their packets. No defect/witness or final task material is created.",
        "exposure": "November 16, 2026: Florin Codex T054 read only the nine already-development-exposed fixed packets/upstream as inert text/data from PR154 exact head; no other candidate body inspected. Preserved copies remove any unmerged-object/network requirement for future fresh checkouts and CI.",
        "historical_invariant": "Historical 12 zeros, source/protocol invariants and Mbpp/4 approved syntax-only fixtures unchanged.",
        "pre_execution_gates": GATES,
        "target_dates": {"ready": "2026-11-19", "recovery": "2026-11-26", "deadline": "2026-12-03"},
        "attribution": "Austin et al. MBPP and Liu et al. EvalPlus; source CC-BY-4.0 attribution and retained release Apache-2.0 notice preserved. Codex authored this driver, proposed oracles, inert suites, tests and operational prose under Florin. Humans must verify and substantially revise AI prose before coursework submission.",
    }
    if [
        master[key]
        for key in ("original_input_count", "proposed_domain_input_count", "upstream_only_input_count")
    ] != [903, 896, 7]:
        raise ValueError("fixed denominators differ")
    return master, artifacts


def verified_plan(root: Path = ROOT) -> dict[str, Any]:
    plan, artifacts = prepared(root)
    artifacts[f"{RECORDS}/plan.json"] = encoded(plan)
    for name, raw in artifacts.items():
        if read(name, root) != raw:
            raise ValueError("retained deterministic preparation differs")
    return plan


def main() -> int:
    if sys.argv[1:] != ["--plan"]:
        raise ValueError("preparation only; no execution/build command")
    print(encoded(verified_plan()).decode(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
