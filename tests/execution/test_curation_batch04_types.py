"""Host-authored synthetic grammar fixtures only; batch04 research bytes stay inert."""

import unittest
from unittest.mock import patch

from src.test_anchoring.execution import curation_types as admission
from src.test_anchoring.execution.permitted import SuiteRejected, _admit_suite, admit_suite
from src.test_anchoring.execution.preparation import ExecutionRequest


def synthetic(body: str) -> bytes:
    return ("from implementation import sample\ndef test_case():\n" + body).encode()


class Batch04GrammarTests(unittest.TestCase):
    def admit(self, body):
        return _admit_suite(
            synthetic(body), ("sample",), admission._Batch04Grammar, admission.BATCH04_GRAMMAR_VERSION
        )

    def test_bound_nested_types_and_guarded_float_hex(self):
        result = self.admit(
            "    value = sample()\n    assert type(value) is list\n    assert type(value[0]) is list\n    assert type(value[0][1]) is float\n    assert value[0][1].hex() == '-0x0.0p+0'\n"
        )
        self.assertEqual(result.predicted_cases, 1)
        self.assertEqual(result.grammar_version, admission.BATCH04_GRAMMAR_VERSION)

    def test_dynamic_unbound_negative_boolean_indices_and_type_expressions_refused(self):
        for expression in (
            "value[index]",
            "value[-1]",
            "value[True]",
            "unknown",
            "value[0:1]",
            "sample()",
            "value.attr",
        ):
            with self.subTest(expression=expression), self.assertRaises(SuiteRejected):
                self.admit(f"    value = sample()\n    index = 0\n    assert type({expression}) is float\n")
        for tail in ("int()", "value", "type", "object", "float and int"):
            with self.subTest(tail=tail), self.assertRaises(SuiteRejected):
                self.admit(f"    value = sample()\n    assert type(value) is {tail}\n")

    def test_hex_guard_alias_arguments_attributes_shadowing_and_guard_invalidation_refused(self):
        bodies = [
            "    value = sample()\n    assert value.hex() == '0x0.0p+0'\n",
            "    value = sample()\n    assert type(value) is int\n    assert value.hex() == '0x0.0p+0'\n",
            "    value = sample()\n    assert type(value[0]) is float\n    assert value[1].hex() == '0x0.0p+0'\n",
            "    value = sample()\n    assert type(value) is float\n    value = sample()\n    assert value.hex() == '0x0.0p+0'\n",
            "    value = sample()\n    assert type(value) is float\n    alias = value\n    assert alias.hex() == '0x0.0p+0'\n",
            "    value = sample()\n    assert type(value) is float\n    assert value.hex(1) == '0x0.0p+0'\n",
            "    value = sample()\n    assert type(value) is float\n    assert value.real.hex() == '0x0.0p+0'\n",
            "    value = sample()\n    assert type(value) is float\n    call = value.hex\n",
            "    float = 1\n    value = sample()\n",
            "    type = sample()\n",
            "    value = sample()\n    assert type(value) is float, 'guard'\n",
        ]
        for body in bodies:
            with self.subTest(body=body), self.assertRaises(SuiteRejected):
                self.admit(body)

    def test_guards_do_not_cross_functions_and_default_grammar_is_unchanged(self):
        raw = (
            synthetic("    value = sample()\n    assert type(value) is float\n")
            + b"def test_second():\n    value = sample()\n    assert value.hex() == '0x0.0p+0'\n"
        )
        with self.assertRaises(SuiteRejected):
            _admit_suite(raw, ("sample",), admission._Batch04Grammar, admission.BATCH04_GRAMMAR_VERSION)
        with self.assertRaises(SuiteRejected):
            admit_suite(synthetic("    value = sample()\n    assert type(value) is float\n"), ("sample",))

    def test_exact_routing_interface_report_and_altered_pairs(self):
        raw = synthetic("    value = sample()\n    assert type(value) is int\n")
        import hashlib

        request = ExecutionRequest(raw, b"inert synthetic implementation")
        pair = (
            (
                hashlib.sha256(request.implementation).hexdigest(),
                "sample",
                (hashlib.sha256(raw).hexdigest(),),
            ),
        )
        with patch.object(admission, "BATCH04_AUTHORIZATIONS", pair):
            self.assertEqual(admission.request_grammar(request), admission.BATCH04_GRAMMAR_VERSION)
            self.assertEqual(admission.admit_request_suite(request, ("sample",)).predicted_cases, 1)
            with self.assertRaises(SuiteRejected):
                admission.admit_request_suite(request, ("other",))
            self.assertNotEqual(
                admission.request_grammar(ExecutionRequest(raw + b"\n", request.implementation)),
                admission.BATCH04_GRAMMAR_VERSION,
            )
            self.assertNotEqual(
                admission.request_grammar(ExecutionRequest(raw, request.implementation + b"\n")),
                admission.BATCH04_GRAMMAR_VERSION,
            )
        self.assertEqual(
            admission.curation_report_kind(admission.BATCH04_GRAMMAR_VERSION, "ordinary"),
            admission.BATCH04_REPORT_KIND,
        )

    def test_synthetic_reports_require_batch04_version_and_exact_pair(self):
        import copy
        import hashlib
        from dataclasses import replace

        from src.test_anchoring.execution.implementation_registry import RegisteredImplementation
        from src.test_anchoring.execution.preparation import prepare
        from src.test_anchoring.execution.restricted_report import REPORT_KIND, report_evidence
        from tests.execution.test_restricted_report import fixture, wire

        _, outer, report = fixture()
        request = ExecutionRequest(
            synthetic(
                "    value = sample()\n    assert type(value) is float\n    assert value.hex() == '-0x0.0p+0'\n"
            ),
            b"inert synthetic implementation",
        )
        prepared = prepare(request)
        pair = ((prepared.implementation_sha256, "sample", (prepared.suite_sha256,)),)
        outer = replace(
            outer, suite_sha256=prepared.suite_sha256, implementation_sha256=prepared.implementation_sha256
        )
        entry = RegisteredImplementation(
            prepared.implementation_sha256, ("sample",), report["registry_sha256"]
        )
        report.update(
            kind=admission.BATCH04_REPORT_KIND,
            grammar_version=admission.BATCH04_GRAMMAR_VERSION,
            suite_sha256=prepared.suite_sha256,
            implementation_sha256=prepared.implementation_sha256,
            public_functions=["sample"],
            predicted=[dict(name="test_case", cases=1)],
            collection=[dict(nodeid="test_suite.py::test_case", name="test_case")],
            reports=[
                dict(nodeid="test_suite.py::test_case", when=phase, outcome="passed", wasxfail=False)
                for phase in ("setup", "call", "teardown")
            ],
        )
        with (
            patch.object(admission, "BATCH04_AUTHORIZATIONS", pair),
            patch("src.test_anchoring.execution.restricted_report.implementation_entry", return_value=entry),
        ):
            self.assertEqual(
                report_evidence(wire(request, report), request, outer, transport_complete=True).status,
                "passed",
            )
            for field, value in [
                ("kind", REPORT_KIND),
                ("kind", admission.BATCH03_REPORT_KIND),
                ("grammar_version", admission.BATCH03_GRAMMAR_VERSION),
                ("suite_sha256", hashlib.sha256(b"wrong").hexdigest()),
            ]:
                changed = copy.deepcopy(report)
                changed[field] = value
                self.assertEqual(
                    report_evidence(wire(request, changed), request, outer, transport_complete=True).status,
                    "infrastructure_error",
                )
            with patch.object(admission, "BATCH04_AUTHORIZATIONS", ()):
                self.assertEqual(
                    report_evidence(wire(request, report), request, outer, transport_complete=True).status,
                    "infrastructure_error",
                )
