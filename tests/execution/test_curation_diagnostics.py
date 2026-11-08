"""Inert frame and report fixtures; no candidate or suite is executed on the host."""

import copy
import hashlib
import json
import unittest
from dataclasses import replace
from pathlib import Path
from types import FrameType, SimpleNamespace
from typing import cast
from unittest.mock import patch

from src.test_anchoring.execution import implementation_registry
from src.test_anchoring.execution.curation_diagnostics import (
    CHECK_LINES,
    DIAGNOSTIC_KIND,
    IMPLEMENTATION_SHA256S,
    WITNESS_SHA256,
    WitnessObserver,
    diagnostic_request,
    integer_list,
    validate_diagnostic,
)
from src.test_anchoring.execution.preparation import ExecutionRequest, prepare
from src.test_anchoring.execution.restricted_report import (
    CURATION_REPORT_KIND,
    read_curation_diagnostic,
    report_evidence,
)
from tests.execution.test_restricted_report import fixture, wire

ROOT = Path(__file__).resolve().parents[2]
HISTORICAL_REGISTRY = ROOT / "tests/execution/curation_diagnostic_inputs/registry-before-development.json"


def frame(filename, name, *, parent=None, values=None):
    return cast(
        FrameType,
        SimpleNamespace(
            f_code=SimpleNamespace(co_filename=filename, co_name=name),
            f_back=parent,
            f_lineno=3,
            f_locals={} if values is None else values,
        ),
    )


def observed(actual, *, failure=None, after=None, same_object=False):
    nums = [5, 5, 1] if after is None else after
    values = {"original": [5, 5, 1], "nums": nums, "actual": nums if same_object else actual}
    test = frame("/tmp/test_suite.py", "test_witness_000", values=values)
    implementation = frame("/tmp/implementation.py", "heap_queue_largest", parent=test)
    observer = WitnessObserver()
    observer.trace(test, "call", None)
    observer.trace(implementation, "call", None)
    for line in CHECK_LINES:
        test.f_lineno = line
        observer.trace(test, "line", None)
        if line == failure:
            observer.trace(test, "exception", (AssertionError, object(), None))
            break
    observer.trace(test, "return", None)
    return observer, test, implementation


def report_fixture(*, bug=False):
    config = ROOT / "config/sandbox"
    request = ExecutionRequest(
        (config / "curation-mbpp4-suite-11.py.txt").read_bytes(),
        (config / f"curation-mbpp4-{'bug' if bug else 'reference'}.py.txt").read_bytes(),
    )
    _, outer, _ = fixture()
    prepared = prepare(request)
    outer = replace(
        outer, suite_sha256=prepared.suite_sha256, implementation_sha256=prepared.implementation_sha256
    )
    receipt = json.loads(
        (ROOT / f"records/curation/validation-mbpp4/attempt-01/request-{12 if bug else 11}.json").read_text()
    )
    report = json.loads(receipt["raw_output"].splitlines()[1])
    return request, outer, report


class CurationDiagnosticTests(unittest.TestCase):
    def test_allowlist_binds_exact_unchanged_authored_bytes(self):
        for bug in (False, True):
            request, _, _ = report_fixture(bug=bug)
            prepared = prepare(request)
            self.assertEqual(prepared.suite_sha256, WITNESS_SHA256)
            self.assertIn(prepared.implementation_sha256, IMPLEMENTATION_SHA256S)
            self.assertTrue(diagnostic_request(prepared.suite_sha256, prepared.implementation_sha256))
            self.assertFalse(
                diagnostic_request(
                    hashlib.sha256(request.suite + b"\n").hexdigest(), prepared.implementation_sha256
                )
            )
            self.assertFalse(
                diagnostic_request(
                    prepared.suite_sha256, hashlib.sha256(request.implementation + b"\n").hexdigest()
                )
            )

    def test_same_call_values_and_reached_assertions_for_pass_and_fail(self):
        for actual, line, outcome in (([5, 5], None, "passed"), ([5, 1], 9, "failed")):
            observer, test, _ = observed(actual, failure=line)
            result = observer.result()
            self.assertEqual(result["actual"], actual)
            self.assertEqual(result["expected"], [5, 5])
            self.assertEqual(result["failed_check"], None if line is None else "value")
            self.assertEqual((result["test_calls"], result["implementation_calls"]), (1, 1))
            self.assertEqual(validate_diagnostic(result, outcome), result)
            test.f_locals["actual"].append(999)
            self.assertNotIn(999, result["actual"])

    def test_early_failure_does_not_claim_later_checks_passed(self):
        observer, _, _ = observed([5, 5], failure=7, after=[5, 1])
        self.assertEqual(
            observer.result()["checks"],
            {"input_unchanged": "failed", "new_object": "not_reached", "value": "not_reached"},
        )
        observer, _, _ = observed([], failure=8, same_object=True)
        self.assertEqual(
            observer.result()["checks"],
            {"input_unchanged": "passed", "new_object": "failed", "value": "not_reached"},
        )

    def test_missing_repeated_or_unexpected_events_are_unresolved(self):
        for mode in (
            "missing_call",
            "repeated_call",
            "repeated_test",
            "missing_line",
            "bad_failure",
            "repeated_return",
            "different_parent",
        ):
            observer, test, implementation = observed([5, 5])
            if mode == "missing_call":
                observer.implementation_calls = 0
            elif mode == "repeated_call":
                observer.trace(implementation, "call", None)
            elif mode == "repeated_test":
                observer.trace(test, "call", None)
            elif mode == "missing_line":
                observer.reached.pop()
            elif mode == "bad_failure":
                test.f_lineno = 6
                observer.trace(test, "exception", (ValueError, object(), None))
            elif mode == "repeated_return":
                observer.trace(test, "return", None)
            else:
                observer.implementation_calls = 0
                observer.trace(frame("/tmp/implementation.py", "heap_queue_largest"), "call", None)
            with self.subTest(mode=mode):
                self.assertFalse(observer.result()["complete"])
        observer = WitnessObserver()
        self.assertIsNone(observer.trace(frame("/other/test_suite.py", "test_witness_000"), "call", None))
        self.assertFalse(observer.result()["complete"])

    def test_primitive_bounds_never_render_or_convert_unknown_objects(self):
        class Unknown:
            def __repr__(self):
                raise AssertionError("must not render")

        class ListSubclass(list):
            def __len__(self):
                raise AssertionError("must not inspect subclass")

        for value in (Unknown(), ListSubclass(), [True], [1 << 65], [1] * 17, None):
            with self.assertRaises(ValueError):
                integer_list(value)
            observer, _, _ = observed(value)
            self.assertFalse(observer.result()["complete"])

    def test_tracer_is_refused_or_restored_even_on_exception(self):
        observer = WitnessObserver()
        with patch("sys.gettrace", return_value=object()), patch("sys.settrace") as setter:
            with self.assertRaisesRegex(RuntimeError, "existing tracer"), observer.observe():
                self.fail("existing tracer was overwritten")
            setter.assert_not_called()
        with patch("sys.gettrace", return_value=None), patch("sys.settrace") as setter:
            with self.assertRaisesRegex(ValueError, "synthetic"), observer.observe():
                raise ValueError("synthetic")
            self.assertEqual(setter.call_count, 2)
            setter.assert_any_call(observer.trace)
            setter.assert_called_with(None)

    def test_legacy_receipts_and_new_strict_diagnostics_are_both_readable(self):
        for bug in (False, True):
            request, outer, report = report_fixture(bug=bug)
            expected = "failed" if bug else "passed"
            with patch.object(implementation_registry, "REGISTRY_PATH", HISTORICAL_REGISTRY):
                self.assertEqual(
                    report["registry_sha256"], hashlib.sha256(HISTORICAL_REGISTRY.read_bytes()).hexdigest()
                )
                self.assertEqual(
                    report_evidence(wire(request, report), request, outer, transport_complete=True).status,
                    expected,
                )
                with self.assertRaisesRegex(ValueError, "diagnostic report required"):
                    read_curation_diagnostic(wire(request, report), request)
            observer, _, _ = observed([5, 1] if bug else [5, 5], failure=9 if bug else None)
            # Only this in-memory synthetic diagnostic report adopts the live identity.
            report.update(
                registry_sha256=implementation_registry.load_registry()[0].registry_sha256,
                kind=CURATION_REPORT_KIND,
                curation_diagnostic=observer.result(),
            )
            self.assertEqual(
                report_evidence(wire(request, report), request, outer, transport_complete=True).status,
                expected,
            )
            self.assertEqual(read_curation_diagnostic(wire(request, report), request), observer.result())

    def test_registry_extension_does_not_mask_diagnostic_validation(self):
        archived = json.loads(HISTORICAL_REGISTRY.read_bytes())
        archived["entries"].append(
            {
                "implementation_sha256": hashlib.sha256(b"synthetic additional registry entry").hexdigest(),
                "public_functions": ["additional_function"],
            }
        )
        extended = implementation_registry.parse_registry(json.dumps(archived).encode())
        original_loader = implementation_registry.load_registry

        def selected_registry():
            if implementation_registry.REGISTRY_PATH == HISTORICAL_REGISTRY:
                return original_loader()
            return extended

        with patch.object(implementation_registry, "load_registry", side_effect=selected_registry):
            # Exercise both existing test paths against a genuine new registry digest.
            self.test_legacy_receipts_and_new_strict_diagnostics_are_both_readable()
            self.test_diagnostics_corruption_remains_infrastructure_failure()
            request, outer, historical = report_fixture()
            self.assertNotEqual(historical["registry_sha256"], extended[0].registry_sha256)
            self.assertEqual(
                report_evidence(wire(request, historical), request, outer, transport_complete=True).status,
                "infrastructure_error",
            )

    def test_diagnostics_corruption_remains_infrastructure_failure(self):
        request, outer, original = report_fixture(bug=True)
        observer, _, _ = observed([5, 1], failure=9)
        original.update(
            registry_sha256=implementation_registry.load_registry()[0].registry_sha256,
            kind=CURATION_REPORT_KIND,
            curation_diagnostic=observer.result(),
        )
        self.assertEqual(
            report_evidence(wire(request, original), request, outer, transport_complete=True).status,
            "failed",
        )
        self.assertEqual(read_curation_diagnostic(wire(request, original), request), observer.result())
        mutations = [
            lambda d: d.update(extra=True),
            lambda d: d.update(expected=[5, 1]),
            lambda d: d.update(actual=[5, 5]),
            lambda d: d.update(actual=[True]),
            lambda d: d.update(implementation_calls=2),
            lambda d: d.update(test_calls=True),
            lambda d: d.update(complete=False),
            lambda d: d.update(failed_check="new_object"),
            lambda d: d.update(returned_input=True),
            lambda d: d["checks"].update(value="not_reached"),
        ]
        for index, mutate in enumerate(mutations):
            report = copy.deepcopy(original)
            mutate(report["curation_diagnostic"])
            with self.subTest(index=index):
                self.assertEqual(
                    report_evidence(wire(request, report), request, outer, transport_complete=True).status,
                    "infrastructure_error",
                )
        report = copy.deepcopy(original)
        report["curation_diagnostic"] = {
            "kind": DIAGNOSTIC_KIND,
            "complete": False,
            "reason": "observation_incomplete",
        }
        self.assertEqual(
            report_evidence(wire(request, report), request, outer, transport_complete=True).status,
            "infrastructure_error",
        )
        unrelated, unrelated_outer, unrelated_report = fixture()
        unrelated_report.update(kind=CURATION_REPORT_KIND, curation_diagnostic=observer.result())
        self.assertEqual(
            report_evidence(
                wire(unrelated, unrelated_report), unrelated, unrelated_outer, transport_complete=True
            ).status,
            "infrastructure_error",
        )
