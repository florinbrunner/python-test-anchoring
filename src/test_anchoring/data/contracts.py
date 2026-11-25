"""Strict generation/evaluator boundary and content-bound human review records.

Stored Python is parsed and compiled, never imported or executed by this module.
Review records are attestations to verify against their linked human evidence.
"""

from __future__ import annotations

import ast
import hashlib
import io
import json
import tokenize
from copy import deepcopy
from pathlib import Path
from typing import Any

from . import evaluation_domains
from .domains import (
    LEGACY_DOMAIN,
    accepts_input,
    accepts_output,
    decode_witness,
    require_domain,
    same_typed_value,
)

HUMANS = {"AarnavSawant", "clinder2", "florinbrunner"}
BUGGY_WITNESS_EXCEPTIONS = frozenset(
    {"IndexError", "KeyError", "ZeroDivisionError", "TypeError", "ValueError", "OverflowError"}
)
PUBLIC = {"task_id", "split", "specification", "entry_point", "signature", "imports", "domain", "output"}
PRIVATE = {
    "reference",
    "designated_bug",
    "witness",
    "provenance",
    "rejected_ambiguities",
    "exposure",
    "exposed_task_ids",
}


def digest(value: object) -> str:
    """SHA256 of canonical JSON, including Unicode without ASCII escaping."""
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
    ).hexdigest()


def exact_keys(value: Any, keys: set[str], label: str) -> None:
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError(f"{label} must contain exactly {sorted(keys)}")


def text(value: Any, label: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be nonempty text")


def source(value: Any, entry_point: str, displayed: bool = False) -> None:
    text(value, "implementation")
    tree = ast.parse(value)
    compile(tree, "<stored implementation>", "exec")
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == entry_point]
    if len(functions) != 1:
        raise ValueError("Implementation must define the public entry point exactly once")
    if displayed:
        if any(t.type == tokenize.COMMENT for t in tokenize.generate_tokens(io.StringIO(value).readline)):
            raise ValueError("Displayed implementations cannot contain comments")
        if any(
            ast.get_docstring(n)
            for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        ):
            raise ValueError("Displayed implementations cannot contain docstrings")


class DataTask:
    """Validated immutable-by-copy record. No generated suite execution is provided."""

    def __init__(self, record: dict[str, Any]) -> None:
        self._record = deepcopy(record)
        self._validate()

    def _validate(self) -> None:
        record = self._record
        exact_keys(record, {"version", "public", "evaluator", "reviews"}, "task")
        if type(record["version"]) is not int or record["version"] != 1:
            raise ValueError("Unsupported data contract version")
        public, evaluator = record["public"], record["evaluator"]
        exact_keys(public, PUBLIC, "public contract")
        exact_keys(evaluator, PRIVATE, "evaluator contract")
        for key in PUBLIC - {"imports", "domain"}:
            text(public[key], key)
        if public["split"] not in {"development", "evaluation"}:
            raise ValueError("Unknown dataset split")
        if not public["entry_point"].isidentifier():
            raise ValueError("Invalid entry point")
        if not isinstance(public["imports"], list) or not all(isinstance(v, str) for v in public["imports"]):
            raise ValueError("imports must be a list of text")
        exact_keys(public["domain"], {"id", "description"}, "domain")
        require_domain(public["domain"]["id"])
        text(public["domain"]["description"], "domain description")
        source(evaluator["reference"], public["entry_point"])
        bug = evaluator["designated_bug"]
        exact_keys(bug, {"id", "category", "source", "faulty_rule"}, "designated bug")
        for key in {"id", "faulty_rule"}:
            text(bug[key], key)
        if bug["category"] not in {"boundary", "conditional", "arithmetic", "collection"}:
            raise ValueError("Unknown defect category")
        source(bug["source"], public["entry_point"], displayed=True)
        witness = evaluator["witness"]
        domain_id = public["domain"]["id"]
        exception_witness = isinstance(witness, dict) and "buggy_exception" in witness
        if exception_witness and (
            public["split"] != "evaluation" or domain_id not in evaluation_domains.DOMAIN_IDS
        ):
            raise ValueError("Buggy witness exceptions require a registered held-out evaluation domain")
        outcome_key = "buggy_exception" if exception_witness else "buggy_expected"
        exact_keys(witness, {"args", "expected", outcome_key, "independent_reason"}, "witness")
        args = decode_witness(domain_id, witness["args"], arguments=True)
        if not self.in_domain(args):
            raise ValueError("Witness is outside the declared domain")
        output_keys = ("expected",) if exception_witness else ("expected", "buggy_expected")
        outputs = [decode_witness(domain_id, witness[key]) for key in output_keys]
        if not all(accepts_output(domain_id, value) for value in outputs):
            raise ValueError("Witness outputs must match the registered result type")
        if exception_witness:
            exception = witness["buggy_exception"]
            if type(exception) is not str or exception not in BUGGY_WITNESS_EXCEPTIONS:
                raise ValueError("Buggy witness exception must be an allowlisted built-in type")
        else:
            same = outputs[0] == outputs[1] if domain_id == LEGACY_DOMAIN else same_typed_value(*outputs)
            if same:
                raise ValueError("Witness must distinguish reference and designated bug")
        text(witness["independent_reason"], "independent witness reasoning")
        provenance = evaluator["provenance"]
        exact_keys(
            provenance,
            {"dataset", "version", "source_url", "asset_sha256", "license", "changes"},
            "provenance",
        )
        for key in provenance:
            text(provenance[key], f"provenance {key}")
        sha = provenance["asset_sha256"]
        if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
            raise ValueError("Invalid asset SHA256")
        for key in {"rejected_ambiguities", "exposure", "exposed_task_ids"}:
            if not isinstance(evaluator[key], list) or not evaluator[key]:
                raise ValueError(f"{key} must be a nonempty list")
            for item in evaluator[key]:
                text(item, key)
        exposed = evaluator["exposed_task_ids"]
        if not isinstance(exposed, list) or not exposed or not all(isinstance(v, str) and v for v in exposed):
            raise ValueError("exposed_task_ids must list all inspected task identities")
        if public["task_id"] not in exposed:
            raise ValueError("Current task must be recorded as exposed")
        if not isinstance(record["reviews"], list):
            raise ValueError("reviews must be a list")
        seen = set()
        for review in record["reviews"]:
            exact_keys(
                review, {"human", "material_sha256", "specification", "witness", "evidence_url"}, "review"
            )
            if review["human"] not in HUMANS or review["human"] in seen:
                raise ValueError("Reviews require distinct registered humans")
            seen.add(review["human"])
            if review["material_sha256"] != self.material_sha256:
                raise ValueError("Review is stale for this material")
            if review["specification"] is not True or review["witness"] is not True:
                raise ValueError("Review must approve both specification and witness")
            if not isinstance(review["evidence_url"], str) or not review["evidence_url"].startswith(
                "https://github.com/florinbrunner/python-test-anchoring/"
            ):
                raise ValueError("Review requires linked project evidence")

    @property
    def material_sha256(self) -> str:
        return digest({k: v for k, v in self._record.items() if k != "reviews"})

    @property
    def approved(self) -> bool:
        return len(self._record["reviews"]) >= 2

    def in_domain(self, args: Any) -> bool:
        """Check actual runtime argument types against the selected finite family."""
        return accepts_input(self._record["public"]["domain"]["id"], args)

    def generation_bundle(
        self, condition: str, *, preparation: bool = False, prospective_freeze: Any = None
    ) -> dict[str, Any]:
        """Allowlist A/B/C/D content. Preparation must never be used for model runs.

        A prospective freeze changes only review timing; actual generation still
        requires reviewed authorization, technical evidence and current dispositions.
        Critical instruction text belongs to the separately frozen prompt contract.
        A and C expose identical task data, as do B and D.
        """
        if condition not in {"A", "B", "C", "D"}:
            raise ValueError("Unknown primary condition")
        if prospective_freeze is not None:
            from .review_timing import require_task

            require_task(prospective_freeze, self)
        elif not preparation and not self.approved:
            raise ValueError("Two human approvals required before generation")
        bundle = deepcopy(self._record["public"])
        if condition in {"B", "D"}:
            bundle["implementation"] = self._record["evaluator"]["designated_bug"]["source"]
        return bundle

    def evaluator_bundle(self) -> dict[str, Any]:
        return deepcopy(self._record)


def load_task(path: str | Path) -> DataTask:
    return DataTask(json.loads(Path(path).read_text()))


def validate_disjoint(development: list[DataTask], evaluation: list[DataTask]) -> None:
    """Refuse duplicate IDs, split mismatch and overlapping source identities."""
    exposed = {
        identity
        for task in development
        for identity in task.evaluator_bundle()["evaluator"]["exposed_task_ids"]
    }
    seen: set[str] = set()
    for expected, tasks in (("development", development), ("evaluation", evaluation)):
        for task in tasks:
            public = task.evaluator_bundle()["public"]
            if public["split"] != expected or public["task_id"] in seen:
                raise ValueError("Duplicate task identity or dataset split mismatch")
            if expected == "evaluation" and public["task_id"] in exposed:
                raise ValueError("Development-exposed task cannot enter evaluation")
            seen.add(public["task_id"])
