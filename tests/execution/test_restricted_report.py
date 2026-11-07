"""Inert JSON/AST fixtures only: candidate runtime main is never called on host."""

import copy
import hashlib
import json
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from src.test_anchoring.execution.contract import Observation
from src.test_anchoring.execution.implementation_registry import implementation_entry, load_registry
from src.test_anchoring.execution.permitted import GRAMMAR_VERSION, admit_suite
from src.test_anchoring.execution.preparation import ExecutionRequest, execute, prepare
from src.test_anchoring.execution.restricted_report import (
    PYTEST_VERSION,
    REPORT_KIND,
    input_receipt,
    receipt_valid,
    report_evidence,
)
from src.test_anchoring.execution.restricted_runtime import (
    BoundedOutput,
    Reporter,
    TranscriptLimit,
    limit_report,
)

PUBLIC_FUNCTIONS = ("is_nonnegative",)

CONFIG = Path(__file__).resolve().parents[2] / "config/sandbox"


def fixture():
    request = ExecutionRequest(
        (CONFIG / "restricted_suite.py.txt").read_bytes(),
        (CONFIG / "toy_reference.py.txt").read_bytes(),
    )
    prepared = prepare(request)
    admission = admit_suite(request.suite, PUBLIC_FUNCTIONS)
    nodes = [f"test_suite.py::{name}" for name, _ in admission.tests]
    outer = Observation(
        prepared.suite_sha256,
        prepared.implementation_sha256,
        {"backend": "synthetic outer fixture; no live execution"},
        boundary_verified=True,
        fresh_environment=True,
        cleanup_confirmed=True,
        outer_observer_healthy=True,
        trusted_outer_completion=True,
        exit_code=0,
    )
    report = {
        "kind": REPORT_KIND,
        "grammar_version": GRAMMAR_VERSION,
        "registry_sha256": implementation_entry(prepared.implementation_sha256).registry_sha256,
        "suite_sha256": prepared.suite_sha256,
        "implementation_sha256": prepared.implementation_sha256,
        "public_functions": list(PUBLIC_FUNCTIONS),
        "pytest_version": PYTEST_VERSION,
        "disposition": "completed",
        "reason": None,
        "predicted": [{"name": name, "cases": cases} for name, cases in admission.tests],
        "collection": [
            {"nodeid": node, "name": name} for node, (name, _) in zip(nodes, admission.tests, strict=True)
        ],
        "collection_failures": [],
        "collection_completed": True,
        "suite_completed": True,
        "pytest_exit_code": 0,
        "reports": [
            {"nodeid": node, "when": phase, "outcome": "passed", "wasxfail": False}
            for node in nodes
            for phase in ("setup", "call", "teardown")
        ],
        "transcript": "",
        "transcript_complete": True,
        "transcript_sha256": hashlib.sha256(b"").hexdigest(),
    }
    return request, outer, report


def wire(request, report):
    return (json.dumps(input_receipt(request)) + "\n" + json.dumps(report) + "\n").encode()


class RestrictedReportTests(unittest.TestCase):
    def test_known_registry_and_separate_restricted_fixture_preserve_old_bytes(self):
        entries = {entry.implementation_sha256: entry for entry in load_registry()}
        for variant, identity in {
            "reference": "5d815d4788c0ba51040544cc21d771ab00cadc3d6fe377f15466f553e6e27ce3",
            "bug": "4ee27a9c75c47a894a1c26d9d810ebe0af873ea2cdac88d79cc9c944eeb1c072",
        }.items():
            with self.subTest(variant=variant):
                self.assertEqual(
                    hashlib.sha256((CONFIG / f"toy_{variant}.py.txt").read_bytes()).hexdigest(), identity
                )
                self.assertIn(identity, entries)
                self.assertEqual(entries[identity].public_functions, PUBLIC_FUNCTIONS)
        self.assertEqual(
            hashlib.sha256((CONFIG / "toy_suite.py.txt").read_bytes()).hexdigest(),
            "2ec7759b34680dfd1fc07a46c4a2c2cf31e7553060075588bd42f545f2a14f96",
        )
        request, outer, report = fixture()
        evidence = report_evidence(wire(request, report), request, outer, transport_complete=True)
        self.assertEqual((evidence.status, evidence.collected, evidence.passed), ("passed", 3, 3))
        report["reports"][4]["outcome"] = "failed"
        report["pytest_exit_code"] = 1
        evidence = report_evidence(wire(request, report), request, outer, transport_complete=True)
        self.assertEqual((evidence.status, evidence.failed), ("failed", 1))
        self.assertEqual(execute(request).status, "infrastructure_error")

    def test_phase_collection_identity_types_and_exit_corruption_stay_infrastructure(self):
        request, outer, original = fixture()
        mutations = [
            lambda r: r.update(suite_sha256="0" * 64),
            lambda r: r.update(public_functions=["other"]),
            lambda r: r.update(grammar_version="other"),
            lambda r: r.update(suite_completed=1),
            lambda r: r.update(pytest_exit_code=False),
            lambda r: r.update(pytest_exit_code=1),
            lambda r: r.update(extra=True),
            lambda r: r["predicted"][0].update(cases=True),
            lambda r: r["collection"].reverse(),
            lambda r: r["collection"][1].update(nodeid=r["collection"][0]["nodeid"]),
            lambda r: r["reports"].pop(),
            lambda r: r["reports"][0].update(outcome="failed"),
            lambda r: r["reports"][1].update(outcome="skipped"),
            lambda r: r["reports"][1].update(wasxfail=True),
            lambda r: r["reports"][1].update(when="setup"),
            lambda r: r.update(transcript="changed"),
        ]
        for index, mutate in enumerate(mutations):
            report = copy.deepcopy(original)
            mutate(report)
            with self.subTest(index=index):
                self.assertEqual(
                    report_evidence(wire(request, report), request, outer, transport_complete=True).status,
                    "infrastructure_error",
                )

    def test_outer_flags_and_delivery_cannot_be_asserted_by_payload(self):
        request, outer, report = fixture()
        for flag in (
            "boundary_verified",
            "fresh_environment",
            "cleanup_confirmed",
            "outer_observer_healthy",
            "trusted_outer_completion",
        ):
            with self.subTest(flag=flag):
                result = report_evidence(
                    wire(request, report), request, replace(outer, **{flag: False}), transport_complete=True
                )
                self.assertEqual(result.status, "infrastructure_error")
        for changed in (
            replace(outer, exit_code=1),
            replace(outer, deadline_exceeded=True),
            replace(outer, output_limit_exceeded=True),
        ):
            self.assertEqual(
                report_evidence(wire(request, report), request, changed, transport_complete=True).status,
                "infrastructure_error",
            )
        self.assertEqual(
            report_evidence(wire(request, report), request, outer, transport_complete=False).status,
            "infrastructure_error",
        )

    def test_strict_two_record_protocol_and_separate_receipt(self):
        request, outer, report = fixture()
        raw = wire(request, report)
        receipt = raw.splitlines()[0]
        self.assertTrue(receipt_valid(receipt, request))
        self.assertFalse(receipt_valid(receipt + b"{}", request))
        self.assertFalse(receipt_valid(receipt.replace(b'"kind":', b'"kind":"duplicate", "kind":'), request))
        unknown = ExecutionRequest(request.suite, b"unknown implementation")
        self.assertFalse(receipt_valid(receipt, unknown))
        damaged = [
            raw.splitlines()[1],
            receipt,
            raw + b"{}\n",
            raw[:-2],
            b"x" * 65_537,
            raw.replace(b'"kind":', b'"kind":"duplicate", "kind":'),
            raw.replace(b'"is_nonnegative"', b'"other"', 1),
        ]
        for value in damaged:
            self.assertEqual(
                report_evidence(value, request, outer, transport_complete=True).status, "infrastructure_error"
            )

    def test_rejected_suite_requires_empty_execution_report_and_matching_receipt(self):
        request, outer, report = fixture()
        report.update(
            disposition="rejected",
            reason="grammar_rejected",
            predicted=[],
            collection=[],
            reports=[],
            collection_completed=False,
            suite_completed=False,
            pytest_exit_code=None,
        )
        self.assertEqual(
            report_evidence(wire(request, report), request, outer, transport_complete=True).status, "invalid"
        )
        report["collection_completed"] = True
        self.assertEqual(
            report_evidence(wire(request, report), request, outer, transport_complete=True).status,
            "infrastructure_error",
        )

    def test_test_grammar_name_and_opaque_parameter_nodeids(self):
        request, _, report = fixture()
        request = ExecutionRequest(
            b"from implementation import is_nonnegative\ndef test_():\n    assert is_nonnegative(0)\n",
            request.implementation,
        )
        admission = admit_suite(request.suite, PUBLIC_FUNCTIONS)
        self.assertEqual(admission.tests, (("test_", 1),))
        prepared = prepare(request)
        _, old_outer, _ = fixture()
        outer = replace(old_outer, suite_sha256=prepared.suite_sha256)
        report.update(suite_sha256=prepared.suite_sha256, predicted=[{"name": "test_", "cases": 1}])
        node = "test_suite.py::test_[literal::with[brackets]]"
        report["collection"] = [{"nodeid": node, "name": "test_"}]
        report["reports"] = [
            {"nodeid": node, "when": phase, "outcome": "passed", "wasxfail": False}
            for phase in ("setup", "call", "teardown")
        ]
        self.assertEqual(
            report_evidence(wire(request, report), request, outer, transport_complete=True).status, "passed"
        )
        report["collection"][0]["nodeid"] = node[:-1]
        self.assertEqual(
            report_evidence(wire(request, report), request, outer, transport_complete=True).status,
            "infrastructure_error",
        )

    def test_known_output_limits_latch_and_require_trusted_outer_disposition(self):
        request, outer, report = fixture()
        output = BoundedOutput()
        output.write("retained prefix")
        with self.assertRaises(TranscriptLimit):
            output.write("x" * 16_384)
        self.assertTrue(output.exceeded)
        with self.assertRaises(TranscriptLimit):
            output.write("later")
        for reason in ("transcript_limit", "report_limit"):
            limited = copy.deepcopy(report)
            limit_report(limited, reason, output.getvalue())
            evidence = report_evidence(wire(request, limited), request, outer, transport_complete=True)
            self.assertEqual((evidence.status, evidence.reason), ("invalid", "output_limit"))
            self.assertFalse(limited["transcript_complete"])
            self.assertEqual(limited["transcript"], "retained prefix")
            self.assertEqual(
                report_evidence(
                    wire(request, limited),
                    request,
                    replace(outer, cleanup_confirmed=False),
                    transport_complete=True,
                ).status,
                "infrastructure_error",
            )
        limited["reason"] = "arbitrary_error"
        self.assertEqual(
            report_evidence(wire(request, limited), request, outer, transport_complete=True).status,
            "infrastructure_error",
        )

        limit_report(limited, "report_limit", "\0" * 16_384)
        limited_bytes = wire(request, limited)
        self.assertLess(len(limited_bytes), 65_536)
        self.assertEqual(len(limited["transcript"]), 1024)
        self.assertEqual(
            report_evidence(limited_bytes, request, outer, transport_complete=True).status, "invalid"
        )

    def test_reporter_stops_collection_mismatch_before_test_execution(self):
        item = SimpleNamespace(
            nodeid="test_suite.py::test_[opaque::id]", originalname="test_", name="test_[opaque::id]"
        )
        reporter = Reporter((("test_", 1),))
        reporter.pytest_collection_finish(SimpleNamespace(items=[item]))
        self.assertTrue(reporter.collection_completed)
        self.assertEqual(reporter.collection[0]["name"], "test_")
        for items in (
            [],
            [item] * 11,
            [item, item],
            [
                SimpleNamespace(
                    nodeid="test_suite.py::test_other", originalname="test_other", name="test_other"
                )
            ],
        ):
            invalid = Reporter((("test_", 1),))
            with self.assertRaises(RuntimeError):
                invalid.pytest_collection_finish(SimpleNamespace(items=items))
            self.assertFalse(invalid.collection_completed)

    def test_admitted_literal_and_import_order_collection_failures_are_source_invalid(self):
        request, outer, report = fixture()
        fixed_sources = [
            b"from implementation import is_nonnegative\n@pytest.mark.parametrize('x', [0])\ndef test_x(x):\n    assert is_nonnegative(x)\nimport pytest\n",
            b"from implementation import is_nonnegative\nimport pytest\n@pytest.mark.parametrize('x', [{[]}])\ndef test_x(x):\n    assert is_nonnegative(x)\n",
        ]
        for source in fixed_sources:
            candidate = ExecutionRequest(source, request.implementation)
            admission = admit_suite(source, PUBLIC_FUNCTIONS)  # Fixed AST only; never executed.
            candidate_outer = replace(outer, suite_sha256=prepare(candidate).suite_sha256)
            failed = copy.deepcopy(report)
            failed.update(
                suite_sha256=prepare(candidate).suite_sha256,
                disposition="collection_invalid",
                reason="suite_collection_error",
                predicted=[{"name": name, "cases": cases} for name, cases in admission.tests],
                collection=[],
                reports=[],
                pytest_exit_code=2,
                collection_failures=[
                    {"nodeid": "test_suite.py", "outcome": "failed", "path": "/tmp/test_suite.py", "line": 3}
                ],
            )
            self.assertEqual(
                report_evidence(
                    wire(candidate, failed), candidate, candidate_outer, transport_complete=True
                ).status,
                "invalid",
            )
            for path in (
                None,
                "/opt/team18/restricted_runtime.py",
                "/usr/local/lib/python3.12/site-packages/_pytest/python.py",
            ):
                unknown = copy.deepcopy(failed)
                unknown["collection_failures"][0]["path"] = path
                self.assertEqual(
                    report_evidence(
                        wire(candidate, unknown), candidate, candidate_outer, transport_complete=True
                    ).status,
                    "infrastructure_error",
                )
        reporter = Reporter((("test_x", 1),))
        reporter.pytest_collectreport(
            SimpleNamespace(
                nodeid="test_suite.py",
                outcome="failed",
                longrepr=SimpleNamespace(reprcrash=SimpleNamespace(path="/tmp/test_suite.py", lineno=3)),
            )
        )
        reporter.pytest_collection_finish(SimpleNamespace(items=[]))
        self.assertTrue(reporter.collection_completed)
        self.assertEqual(reporter.reports, [])
        self.assertEqual(reporter.collection_failures[0]["path"], "/tmp/test_suite.py")
