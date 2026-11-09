"""Finite batch03 admission and synthetic reports; no stored Python execution."""

import ast
import copy
import hashlib
import unittest
from dataclasses import replace
from unittest.mock import patch

from scripts.curation import prepare_reference_batch03 as preparation
from src.test_anchoring.execution import curation_types as admission
from src.test_anchoring.execution.implementation_registry import RegisteredImplementation
from src.test_anchoring.execution.permitted import GRAMMAR_VERSION, SuiteRejected, admit_suite
from src.test_anchoring.execution.preparation import prepare
from src.test_anchoring.execution.restricted_report import REPORT_KIND, input_receipt, report_evidence
from tests.curation.historical_inputs import retained_batch03_inputs
from tests.execution.test_restricted_report import fixture, wire


class Batch03TypeTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(retained_batch03_inputs())

    def test_exact_finite_pairs_and_default_refusal(self):
        plan, _, requests = preparation.prepared()
        observed = set()
        for item, request in zip(plan["schedule"], requests, strict=True):
            task = int(item["task_id"].split("/")[1])
            public = (preparation.PUBLIC[task],)
            pair = prepare(request)
            observed.add((pair.implementation_sha256, public[0], pair.suite_sha256))
            self.assertEqual(admission.batch03_public(pair.suite_sha256, pair.implementation_sha256), public)
            self.assertEqual(
                admission.admit_request_suite(request, public).grammar_version,
                admission.BATCH03_GRAMMAR_VERSION,
            )
            self.assertEqual(admission.request_grammar(request), admission.BATCH03_GRAMMAR_VERSION)
            with self.assertRaises(SuiteRejected):
                admit_suite(request.suite, public)
            for changed in (
                replace(request, suite=request.suite + b"\n"),
                replace(request, implementation=request.implementation + b"\n"),
            ):
                self.assertEqual(admission.request_grammar(changed), GRAMMAR_VERSION)
                with self.assertRaises(SuiteRejected):
                    admission.admit_request_suite(changed, public)
        expected = {
            (source, function, suite)
            for source, function, suites in admission.BATCH03_AUTHORIZATIONS
            for suite in suites
        }
        self.assertEqual(observed, expected)
        self.assertEqual(len(observed), 24)
        request = requests[0]
        with self.assertRaises(SuiteRejected):
            admission.admit_request_suite(request, ("wrong_function",))
        with patch.object(admission, "BATCH03_AUTHORIZATIONS", ()):
            self.assertEqual(admission.request_grammar(request), GRAMMAR_VERSION)
            with self.assertRaises(SuiteRejected):
                admission.admit_request_suite(request, ("Split",))

    def test_exact_local_type_assertions_and_reserved_names_only(self):
        request = preparation.prepared()[2][0]
        source = prepare(request).implementation_sha256
        for kind in sorted(admission.BATCH02_TYPES):
            raw = f"from implementation import Split\ndef test_value():\n    actual = Split([1, 2])\n    assert type(actual) is {kind}\n".encode()
            auth = ((source, "Split", (hashlib.sha256(raw).hexdigest(),)),)
            with patch.object(admission, "BATCH03_AUTHORIZATIONS", auth):
                self.assertEqual(
                    admission.admit_request_suite(replace(request, suite=raw), ("Split",)).predicted_cases,
                    1,
                )
        invalid = [
            "assert type(missing) is tuple",
            "assert type(actual[0]) is int",
            "assert type(Split([1, 2])) is tuple",
            "assert type(actual) == tuple",
            "assert type(actual) is not tuple",
            "assert type(actual) is tuple is tuple",
            "assert type(actual) is dict",
            "assert type(actual) is complex",
            "assert type(actual, actual) is tuple",
            "assert type(object=actual) is tuple",
            "assert type(actual) is tuple, 'msg'",
            "assert not (type(actual) is tuple)",
            "assert (type(actual) is tuple) and actual == (0,)",
            "kind = type(actual)",
            "alias = type\nassert alias(actual) is tuple",
            "alias = tuple\nassert type(actual) is alias",
            "assert actual.__class__ is tuple",
            "assert isinstance(actual, tuple)",
            "for value in actual:\n    assert type(value) is int",
        ]
        invalid.extend(f"{name} = actual" for name in admission.BATCH02_TYPES | {"type"})
        for body in invalid:
            raw = (
                "from implementation import Split\ndef test_value():\n    actual = Split([1, 2])\n    "
                + body.replace("\n", "\n    ")
                + "\n"
            ).encode()
            auth = ((source, "Split", (hashlib.sha256(raw).hexdigest(),)),)
            with (
                self.subTest(body=body),
                patch.object(admission, "BATCH03_AUTHORIZATIONS", auth),
                self.assertRaises(SuiteRejected),
            ):
                admission.admit_request_suite(replace(request, suite=raw), ("Split",))
        for name in admission.BATCH02_TYPES | {"type"}:
            raw = f"import pytest\nfrom implementation import Split\n@pytest.mark.parametrize('{name}', [1])\ndef test_value({name}):\n    assert {name} == 1\n".encode()
            auth = ((source, "Split", (hashlib.sha256(raw).hexdigest(),)),)
            with patch.object(admission, "BATCH03_AUTHORIZATIONS", auth), self.assertRaises(SuiteRejected):
                admission.admit_request_suite(replace(request, suite=raw), ("Split",))

    def test_synthetic_report_identity_is_distinct_and_pair_bound(self):
        request = preparation.prepared()[2][0]
        prepared = prepare(request)
        _, outer, report = fixture()
        public = ("Split",)
        entry = RegisteredImplementation(prepared.implementation_sha256, public, report["registry_sha256"])
        outer = replace(
            outer, suite_sha256=prepared.suite_sha256, implementation_sha256=prepared.implementation_sha256
        )
        tests = admission.admit_request_suite(request, public).tests
        report.update(
            kind=admission.BATCH03_REPORT_KIND,
            grammar_version=admission.BATCH03_GRAMMAR_VERSION,
            suite_sha256=prepared.suite_sha256,
            implementation_sha256=prepared.implementation_sha256,
            public_functions=list(public),
            predicted=[{"name": name, "cases": count} for name, count in tests],
            collection=[{"nodeid": f"test_suite.py::{name}", "name": name} for name, _ in tests],
            reports=[
                {"nodeid": f"test_suite.py::{name}", "when": phase, "outcome": "passed", "wasxfail": False}
                for name, _ in tests
                for phase in ("setup", "call", "teardown")
            ],
        )
        with patch("src.test_anchoring.execution.restricted_report.implementation_entry", return_value=entry):
            self.assertEqual(input_receipt(request)["grammar_version"], admission.BATCH03_GRAMMAR_VERSION)
            self.assertEqual(
                report_evidence(wire(request, report), request, outer, transport_complete=True).status,
                "passed",
            )
            for field, value in (
                ("kind", REPORT_KIND),
                ("kind", admission.CURATION_TYPE_REPORT_KIND),
                ("kind", admission.BATCH02_REPORT_KIND),
                ("grammar_version", GRAMMAR_VERSION),
                ("grammar_version", admission.CURATION_GRAMMAR_VERSION),
                ("grammar_version", admission.BATCH02_GRAMMAR_VERSION),
            ):
                changed = copy.deepcopy(report)
                changed[field] = value
                self.assertEqual(
                    report_evidence(wire(request, changed), request, outer, transport_complete=True).status,
                    "infrastructure_error",
                )
            with patch.object(admission, "BATCH03_AUTHORIZATIONS", ()):
                self.assertEqual(
                    report_evidence(wire(request, report), request, outer, transport_complete=True).status,
                    "infrastructure_error",
                )
        ordinary, outer, report = fixture()
        report.update(kind=admission.BATCH03_REPORT_KIND, grammar_version=admission.BATCH03_GRAMMAR_VERSION)
        self.assertEqual(
            report_evidence(wire(ordinary, report), ordinary, outer, transport_complete=True).status,
            "infrastructure_error",
        )
        for version, kind in (
            (GRAMMAR_VERSION, REPORT_KIND),
            (admission.CURATION_GRAMMAR_VERSION, admission.CURATION_TYPE_REPORT_KIND),
            (admission.BATCH03_GRAMMAR_VERSION, admission.BATCH03_REPORT_KIND),
        ):
            self.assertEqual(admission.curation_report_kind(version, REPORT_KIND), kind)
        with self.assertRaises(SuiteRejected):
            admission.curation_report_kind("unknown", REPORT_KIND)
        # Both image runtime and reader use the same route; this parses source only.
        for module in ("restricted_runtime", "restricted_report"):
            tree = ast.parse(preparation.read(f"src/test_anchoring/execution/{module}.py"))
            self.assertTrue(
                any(
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "curation_report_kind"
                    for node in ast.walk(tree)
                )
            )


if __name__ == "__main__":
    unittest.main()
