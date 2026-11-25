"""The held-out record contract, separate from the frozen development image inputs."""

from __future__ import annotations

from typing import Any

from . import evaluation_domains
from .contracts import HUMANS, PRIVATE, PUBLIC, DataTask, exact_keys, source, text
from .domains import same_typed_value

BUGGY_WITNESS_EXCEPTIONS = frozenset(
    {"IndexError", "KeyError", "ZeroDivisionError", "TypeError", "ValueError", "OverflowError"}
)


class EvaluationDataTask(DataTask):
    """Validate the evaluation record and use the existing review and bundle gates."""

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
        if public["split"] != "evaluation":
            raise ValueError("Held-out evaluation split required")
        if not public["entry_point"].isidentifier():
            raise ValueError("Invalid entry point")
        if not isinstance(public["imports"], list) or not all(isinstance(v, str) for v in public["imports"]):
            raise ValueError("imports must be a list of text")
        exact_keys(public["domain"], {"id", "description"}, "domain")
        domain_id = public["domain"]["id"]
        if type(domain_id) is not str or domain_id not in evaluation_domains.DOMAIN_IDS:
            raise ValueError("Registered held-out evaluation domain required")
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
        exception_witness = isinstance(witness, dict) and "buggy_exception" in witness
        outcome_key = "buggy_exception" if exception_witness else "buggy_expected"
        exact_keys(witness, {"args", "expected", outcome_key, "independent_reason"}, "witness")
        args = evaluation_domains.decode_witness(witness["args"], arguments=True)
        if not self.in_domain(args):
            raise ValueError("Witness is outside the declared domain")
        output_keys = ("expected",) if exception_witness else ("expected", "buggy_expected")
        outputs = [evaluation_domains.decode_witness(witness[key]) for key in output_keys]
        if not all(evaluation_domains.accepts_output(domain_id, value) for value in outputs):
            raise ValueError("Witness outputs must match the registered result type")
        if exception_witness:
            exception = witness["buggy_exception"]
            if type(exception) is not str or exception not in BUGGY_WITNESS_EXCEPTIONS:
                raise ValueError("Buggy witness exception must be an allowlisted built-in type")
        elif same_typed_value(*outputs):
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

    def in_domain(self, args: Any) -> bool:
        """Check the exact held-out family without running evaluator code."""
        return evaluation_domains.accepts_input(self._record["public"]["domain"]["id"], args)
