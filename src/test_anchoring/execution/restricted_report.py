"""Inert validation for a candidate image-only restricted-pytest runner.

JSON and digests are not authentication. Only a separately verified outer runner
may supply the boundary/cleanup/completion observation. Public execute is disabled.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from .contract import ExecutionEvidence, Observation, classify
from .curation_diagnostics import diagnostic_request, validate_diagnostic
from .curation_types import CURATION_GRAMMAR_VERSION, CURATION_TYPE_REPORT_KIND, request_grammar
from .implementation_registry import implementation_entry
from .preparation import ExecutionRequest, prepare

PYTEST_VERSION = "9.2.0"
REPORT_KIND = "restricted_pytest_v1_candidate"
CURATION_REPORT_KIND = "restricted_pytest_curation_diagnostic_v1"
RECEIPT_KIND = "restricted_input_v1_candidate"
REPORT_LIMIT = 65_536
RECEIPT_LIMIT = 1024
TRANSCRIPT_LIMIT = 16_384
REPORT_KEYS = {
    "kind",
    "grammar_version",
    "registry_sha256",
    "suite_sha256",
    "implementation_sha256",
    "public_functions",
    "disposition",
    "reason",
    "predicted",
    "collection",
    "collection_failures",
    "reports",
    "collection_completed",
    "suite_completed",
    "pytest_version",
    "pytest_exit_code",
    "transcript",
    "transcript_sha256",
    "transcript_complete",
}


class ReportRejected(ValueError):
    """Missing, corrupt or inconsistent evidence remains infrastructure failure."""


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise ReportRejected(reason)


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for name, value in pairs:
        _require(name not in result, "duplicate JSON key")
        result[name] = value
    return result


def _keys(value: Any, expected: set[str]) -> None:
    _require(type(value) is dict and set(value) == expected, "report keys differ")


def input_receipt(request: ExecutionRequest) -> dict[str, object]:
    """Identity fields only; not authority to execute or evidence of containment."""
    prepared = prepare(request)
    entry = implementation_entry(prepared.implementation_sha256)
    return {
        "kind": RECEIPT_KIND,
        "grammar_version": request_grammar(request),
        "registry_sha256": entry.registry_sha256,
        "suite_sha256": prepared.suite_sha256,
        "implementation_sha256": prepared.implementation_sha256,
        "public_functions": list(entry.public_functions),
        "pytest_version": PYTEST_VERSION,
    }


def receipt_valid(raw: bytes, request: ExecutionRequest) -> bool:
    """Validate an inert receipt separately, for future outer timeout accounting.

    A matching receipt is meaningful only from the separately verified image and
    observer. It cannot, by itself, classify a timeout or authenticate the sender.
    """
    try:
        _require(type(raw) is bytes and len(raw) <= RECEIPT_LIMIT, "receipt limit")
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_object)
        return value == input_receipt(request)
    except (OSError, ValueError, TypeError, UnicodeError, RecursionError):
        return False


def _details(raw: bytes, request: ExecutionRequest) -> tuple[str, int, int, int]:
    """Validate only inert evidence; this helper establishes no outer authority."""
    _require(type(raw) is bytes and len(raw) <= REPORT_LIMIT, "report byte limit")
    lines = raw.splitlines()
    _require(len(lines) == 2 and receipt_valid(lines[0], request), "input receipt missing/mismatch")
    report = json.loads(lines[1].decode("utf-8"), object_pairs_hook=_object)
    _require(type(report) is dict, "report object")
    diagnostic = report.get("kind") == CURATION_REPORT_KIND
    _keys(report, REPORT_KEYS | {"curation_diagnostic"} if diagnostic else REPORT_KEYS)
    prepared = prepare(request)
    if diagnostic:
        _require(
            diagnostic_request(prepared.suite_sha256, prepared.implementation_sha256),
            "curation diagnostics outside fixed witness request",
        )
    entry = implementation_entry(prepared.implementation_sha256)
    grammar_version = request_grammar(request)
    kind = CURATION_TYPE_REPORT_KIND if grammar_version == CURATION_GRAMMAR_VERSION else REPORT_KIND
    for key, expected in (
        ("kind", CURATION_REPORT_KIND if diagnostic else kind),
        ("grammar_version", grammar_version),
        ("registry_sha256", entry.registry_sha256),
        ("suite_sha256", prepared.suite_sha256),
        ("implementation_sha256", prepared.implementation_sha256),
        ("public_functions", list(entry.public_functions)),
        ("pytest_version", PYTEST_VERSION),
    ):
        _require(report[key] == expected, "report identity mismatch")
    transcript = report["transcript"]
    _require(type(transcript) is str, "transcript type")
    transcript_bytes = transcript.encode("utf-8")
    _require(len(transcript_bytes) <= TRANSCRIPT_LIMIT, "transcript limit")
    _require(
        report["transcript_sha256"] == hashlib.sha256(transcript_bytes).hexdigest(),
        "transcript digest mismatch",
    )
    for key in ("collection_completed", "suite_completed", "transcript_complete"):
        _require(type(report[key]) is bool, "completion type")
    for key in ("predicted", "collection", "reports", "collection_failures"):
        _require(type(report[key]) is list, "sequence type")
    if report["disposition"] in ("rejected", "limited"):
        _require(not diagnostic or report["curation_diagnostic"] is None, "unexecuted diagnostic values")
        rejected = report["disposition"] == "rejected"
        _require(
            (
                report["reason"] == "grammar_rejected"
                if rejected
                else report["reason"] in ("transcript_limit", "report_limit")
            )
            and not report["predicted"]
            and not report["collection"]
            and not report["reports"]
            and not report["collection_failures"]
            and report["collection_completed"] is False
            and report["suite_completed"] is False
            and report["pytest_exit_code"] is None
            and report["transcript_complete"] is rejected
            and (transcript == "" if rejected else len(transcript) <= 1024),
            "rejection contains execution evidence",
        )
        return report["disposition"], 0, 0, 0
    collection_invalid = report["disposition"] == "collection_invalid"
    _require(
        (collection_invalid and report["reason"] == "suite_collection_error")
        or (report["disposition"] == "completed" and report["reason"] is None),
        "disposition",
    )
    _require(
        report["collection_completed"] and report["suite_completed"] and report["transcript_complete"],
        "completion missing",
    )
    names: list[str] = []
    expanded: list[str] = []
    _require(1 <= len(report["predicted"]) <= 10, "prediction count")
    for predicted in report["predicted"]:
        _keys(predicted, {"name", "cases"})
        name, cases = predicted["name"], predicted["cases"]
        _require(
            type(name) is str
            and re.fullmatch(r"test_[A-Za-z0-9_]*", name) is not None
            and name not in names
            and type(cases) is int
            and 1 <= cases <= 10,
            "prediction shape",
        )
        names.append(name)
        expanded.extend([name] * cases)
    _require(1 <= len(expanded) <= 10, "prediction total")
    if collection_invalid:
        _require(not diagnostic or report["curation_diagnostic"] is None, "uncollected diagnostic values")
        _require(
            not report["collection"]
            and not report["reports"]
            and len(report["collection_failures"]) == 1
            and type(report["pytest_exit_code"]) is int
            and report["pytest_exit_code"] == 2,
            "collection failure accounting",
        )
        failure = report["collection_failures"][0]
        _keys(failure, {"nodeid", "outcome", "path", "line"})
        _require(
            failure["nodeid"] == "test_suite.py"
            and failure["outcome"] == "failed"
            and failure["path"] in ("test_suite.py", "/tmp/test_suite.py")
            and type(failure["line"]) is int
            and failure["line"] > 0,
            "collection failure is not attributable to suite source",
        )
        return "collection_invalid", 0, 0, 0
    _require(not report["collection_failures"], "unexpected collection failure")
    _require(len(report["collection"]) == len(expanded), "collection count mismatch")
    nodes: list[str] = []
    for item, name in zip(report["collection"], expanded, strict=True):
        _keys(item, {"nodeid", "name"})
        node = item["nodeid"]
        _require(
            item["name"] == name
            and type(node) is str
            and (
                node == f"test_suite.py::{name}"
                or (node.startswith(f"test_suite.py::{name}[") and node.endswith("]"))
            )
            and node not in nodes,
            "collection identity mismatch",
        )
        nodes.append(node)
    _require(len(report["reports"]) == 3 * len(nodes), "phase count mismatch")
    passed = failed = 0
    for index, node in enumerate(nodes):
        for offset, phase in enumerate(("setup", "call", "teardown")):
            item = report["reports"][3 * index + offset]
            _keys(item, {"nodeid", "when", "outcome", "wasxfail"})
            _require(
                item["nodeid"] == node
                and item["when"] == phase
                and item["wasxfail"] is False
                and item["outcome"] in ("passed", "failed"),
                "phase identity/outcome mismatch",
            )
            if phase != "call":
                _require(item["outcome"] == "passed", "setup/teardown failure")
            else:
                passed += item["outcome"] == "passed"
                failed += item["outcome"] == "failed"
    _require(
        type(report["pytest_exit_code"]) is int and report["pytest_exit_code"] == (1 if failed else 0),
        "pytest exit mismatch",
    )
    if diagnostic:
        _require(
            names == ["test_witness_000"] and nodes == ["test_suite.py::test_witness_000"],
            "curation diagnostic test identity",
        )
        validate_diagnostic(report["curation_diagnostic"], "failed" if failed else "passed")
    return "completed", len(nodes), passed, failed


def read_curation_diagnostic(raw: bytes, request: ExecutionRequest) -> dict[str, Any]:
    """Read validated supplementary values; outer completion remains separately required."""
    disposition, _, _, _ = _details(raw, request)
    report = json.loads(raw.splitlines()[1].decode("utf-8"), object_pairs_hook=_object)
    _require(
        disposition == "completed" and report["kind"] == CURATION_REPORT_KIND,
        "supplementary curation diagnostic report required",
    )
    value: dict[str, Any] = report["curation_diagnostic"]
    return value


def report_evidence(
    raw: bytes, request: ExecutionRequest, outer: Observation, *, transport_complete: bool
) -> ExecutionEvidence:
    """Require separate verified outer facts, then validate the candidate report.

    This is an inert adapter, not a runnable backend or proof that flags are true.
    Missing/malformed reports, registry mismatches and incomplete delivery remain
    infrastructure errors. Trusted, well-delivered grammar rejection and explicit
    known output-limit or source-attributed collection-error reports are model-zero
    dispositions.
    Outer exit_code is the runner process exit (0), not pytest's test-result exit.
    """
    prepared = prepare(request)

    def unresolved(reason: str) -> ExecutionEvidence:
        return ExecutionEvidence(
            "infrastructure_error",
            0,
            0,
            0,
            0,
            False,
            prepared.suite_sha256,
            prepared.implementation_sha256,
            dict(outer.runtime_provenance),
            reason,
        )

    if (
        transport_complete is not True
        or not outer.boundary_verified
        or not outer.fresh_environment
        or not outer.cleanup_confirmed
        or not outer.outer_observer_healthy
        or not outer.trusted_outer_completion
        or outer.deadline_exceeded
        or outer.output_limit_exceeded
        or outer.exit_code != 0
        or outer.suite_sha256 != prepared.suite_sha256
        or outer.implementation_sha256 != prepared.implementation_sha256
    ):
        return unresolved("restricted_outer_evidence_incomplete")
    try:
        disposition, collected, passed, failed = _details(raw, request)
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, RecursionError):
        return unresolved("restricted_report_invalid")
    return classify(
        Observation(
            suite_sha256=prepared.suite_sha256,
            implementation_sha256=prepared.implementation_sha256,
            runtime_provenance=dict(outer.runtime_provenance),
            boundary_verified=True,
            fresh_environment=True,
            cleanup_confirmed=True,
            outer_observer_healthy=True,
            trusted_outer_completion=True,
            forbidden=disposition == "rejected",
            malformed=disposition == "collection_invalid",
            output_limit_exceeded=disposition == "limited",
            collection_completed=disposition == "completed",
            suite_completed=disposition == "completed",
            exit_code=1 if failed else 0,
            collected=collected,
            passed=passed,
            failed=failed,
        )
    )
