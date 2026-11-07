"""AST and synthetic report regressions only; archived research Python stays inert."""

import copy
import hashlib
import json
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from src.test_anchoring.execution import curation_types
from src.test_anchoring.execution.curation_types import (
    AUTHORIZATIONS,
    CURATION_GRAMMAR_VERSION,
    CURATION_TYPE_REPORT_KIND,
    admit_request_suite,
    curation_public,
    request_grammar,
)
from src.test_anchoring.execution.implementation_registry import RegisteredImplementation
from src.test_anchoring.execution.permitted import GRAMMAR_VERSION, SuiteRejected, admit_suite
from src.test_anchoring.execution.preparation import ExecutionRequest, prepare
from src.test_anchoring.execution.restricted_image import source_snapshot
from src.test_anchoring.execution.restricted_report import REPORT_KIND, input_receipt, report_evidence
from tests.execution.test_restricted_report import fixture, wire

ARCHIVE = Path(__file__).parent / "curation_type_inputs"


def requests():
    for task, function in ((555, "difference"), (100, "next_smallest_palindrome")):
        implementation = (ARCHIVE / f"curation-development-mbpp{task}-reference.py.txt").read_bytes()
        for index in range(12):
            suite = (ARCHIVE / f"curation-development-mbpp{task}-suite-{index:02}.py.txt").read_bytes()
            yield ExecutionRequest(suite, implementation), (function,)


class CurationTypeTests(unittest.TestCase):
    def test_exact_reviewed_archive_is_the_complete_finite_authorization(self):
        actual = set()
        for request, public in requests():
            prepared = prepare(request)
            pair = (prepared.suite_sha256, prepared.implementation_sha256, public)
            actual.add(pair)
            self.assertEqual(curation_public(*pair[:2]), public)
            admission = admit_request_suite(request, public)
            self.assertEqual(admission.grammar_version, CURATION_GRAMMAR_VERSION)
            self.assertEqual(request_grammar(request), CURATION_GRAMMAR_VERSION)
            self.assertTrue(1 <= sum(count for _, count in admission.tests) <= 10)
            with self.assertRaises(SuiteRejected):
                admit_suite(request.suite, public)
        expected = {
            (suite, implementation, (function,))
            for implementation, function, suites in AUTHORIZATIONS
            for suite in suites
        }
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual), 24)

    def test_changed_pair_missing_authority_and_wrong_interface_fail_closed(self):
        request, public = next(requests())
        for changed in (
            replace(request, suite=request.suite + b"\n"),
            replace(request, implementation=request.implementation + b"\n"),
            replace(request, implementation=list(requests())[-1][0].implementation),
        ):
            with self.subTest(changed=prepare(changed).implementation_sha256):
                self.assertEqual(request_grammar(changed), GRAMMAR_VERSION)
                with self.assertRaises(SuiteRejected):
                    admit_request_suite(changed, public)
        with self.assertRaises(SuiteRejected):
            admit_request_suite(request, ("other",))
        with patch.object(curation_types, "AUTHORIZATIONS", ()):
            self.assertEqual(request_grammar(request), GRAMMAR_VERSION)
            with self.assertRaises(SuiteRejected):
                admit_request_suite(request, public)

    def test_extension_is_one_statement_not_general_reflection(self):
        request, public = next(requests())
        bodies = (
            "assert type(missing) is int",
            "actual = difference(3)\nassert type(actual) == int",
            "actual = difference(3)\nassert type(actual) is not int",
            "actual = difference(3)\nassert type(actual) is int is int",
            "assert type(difference(3)) is int",
            "actual = difference(3)\nassert type(actual, actual) is int",
            "actual = difference(3)\nassert type(object=actual) is int",
            "actual = difference(3)\nassert type(actual) is int, 'message'",
            "actual = difference(3)\nassert not (type(actual) is int)",
            "actual = difference(3)\nassert (type(actual) is int) and actual == 30",
            "actual = difference(3)\nkind = type(actual)",
            "actual = difference(3)\nalias = type\nassert alias(actual) is int",
            "actual = difference(3)\nalias = int\nassert type(actual) is alias",
            "actual = difference(3)\nassert actual.__class__ is int",
            "type = difference(3)\nassert type == 30",
            "int = difference(3)\nassert int == 30",
            "actual = difference(3)\nassert isinstance(actual, int)",
        )
        for body in bodies:
            raw = (
                "from implementation import difference\n\ndef test_check():\n    "
                + body.replace("\n", "\n    ")
                + "\n"
            ).encode()
            changed = replace(request, suite=raw)
            # Test the grammar itself behind a synthetic test-only authorization;
            # production authorization is independently checked above against fixed bytes.
            authorization = (
                (prepare(request).implementation_sha256, public[0], (hashlib.sha256(raw).hexdigest(),)),
            )
            with self.subTest(body=body), patch.object(curation_types, "AUTHORIZATIONS", authorization):
                with self.assertRaises(SuiteRejected):
                    admit_request_suite(changed, public)
        for reserved in ("type", "int"):
            raw = f"import pytest\nfrom implementation import difference\n@pytest.mark.parametrize('{reserved}', [1])\ndef test_check({reserved}):\n    assert {reserved} == 1\n".encode()
            authorization = (
                (prepare(request).implementation_sha256, public[0], (hashlib.sha256(raw).hexdigest(),)),
            )
            with (
                patch.object(curation_types, "AUTHORIZATIONS", authorization),
                self.assertRaises(SuiteRejected),
            ):
                admit_request_suite(replace(request, suite=raw), public)

    def test_default_routing_and_image_binding(self):
        request, _, _ = fixture()
        self.assertEqual(
            admit_request_suite(request, ("is_nonnegative",)), admit_suite(request.suite, ("is_nonnegative",))
        )
        self.assertEqual(request_grammar(request), GRAMMAR_VERSION)
        path = "src/test_anchoring/execution/curation_types.py"
        self.assertEqual(source_snapshot()[path], (ARCHIVE.parents[2] / path).read_bytes())

    def test_report_identity_requires_exact_pair_and_distinct_curation_mode(self):
        request, public = next(requests())
        prepared = prepare(request)
        _, outer, report = fixture()
        entry = RegisteredImplementation(prepared.implementation_sha256, public, report["registry_sha256"])
        outer = replace(
            outer, suite_sha256=prepared.suite_sha256, implementation_sha256=prepared.implementation_sha256
        )
        admission = admit_request_suite(request, public)
        nodes = [f"test_suite.py::{name}" for name, _ in admission.tests]
        report.update(
            kind=CURATION_TYPE_REPORT_KIND,
            grammar_version=CURATION_GRAMMAR_VERSION,
            suite_sha256=prepared.suite_sha256,
            implementation_sha256=prepared.implementation_sha256,
            public_functions=list(public),
            predicted=[{"name": name, "cases": count} for name, count in admission.tests],
            collection=[
                {"nodeid": node, "name": name} for node, (name, _) in zip(nodes, admission.tests, strict=True)
            ],
            reports=[
                {"nodeid": node, "when": phase, "outcome": "passed", "wasxfail": False}
                for node in nodes
                for phase in ("setup", "call", "teardown")
            ],
        )
        with patch("src.test_anchoring.execution.restricted_report.implementation_entry", return_value=entry):
            self.assertEqual(input_receipt(request)["grammar_version"], CURATION_GRAMMAR_VERSION)
            result = report_evidence(wire(request, report), request, outer, transport_complete=True)
            self.assertEqual((result.status, result.collected), ("passed", 10))
            bad_receipt = input_receipt(request)
            bad_receipt["grammar_version"] = GRAMMAR_VERSION
            bad_wire = (json.dumps(bad_receipt) + "\n" + json.dumps(report) + "\n").encode()
            self.assertEqual(
                report_evidence(bad_wire, request, outer, transport_complete=True).status,
                "infrastructure_error",
            )
            for field, value in (("kind", REPORT_KIND), ("grammar_version", GRAMMAR_VERSION)):
                changed = copy.deepcopy(report)
                changed[field] = value
                self.assertEqual(
                    report_evidence(wire(request, changed), request, outer, transport_complete=True).status,
                    "infrastructure_error",
                )
            with patch.object(curation_types, "AUTHORIZATIONS", ()):
                self.assertEqual(
                    report_evidence(wire(request, report), request, outer, transport_complete=True).status,
                    "infrastructure_error",
                )
            for changed in (
                replace(request, suite=request.suite + b"\n"),
                replace(request, implementation=request.implementation + b"\n"),
            ):
                changed_prepared = prepare(changed)
                changed_outer = replace(
                    outer,
                    suite_sha256=changed_prepared.suite_sha256,
                    implementation_sha256=changed_prepared.implementation_sha256,
                )
                changed_report = dict(
                    report,
                    suite_sha256=changed_prepared.suite_sha256,
                    implementation_sha256=changed_prepared.implementation_sha256,
                )
                self.assertEqual(
                    report_evidence(
                        wire(changed, changed_report), changed, changed_outer, transport_complete=True
                    ).status,
                    "infrastructure_error",
                )
        ordinary, outer, report = fixture()
        report.update(kind=CURATION_TYPE_REPORT_KIND, grammar_version=CURATION_GRAMMAR_VERSION)
        self.assertEqual(
            report_evidence(wire(ordinary, report), ordinary, outer, transport_complete=True).status,
            "infrastructure_error",
        )
