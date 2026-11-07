"""Bounded observations for one exact authored witness; never a generic tracer."""

from __future__ import annotations

import contextlib
import sys
from collections.abc import Iterator
from types import FrameType
from typing import Any

WITNESS_SHA256 = "07668b5948da2ea65d1953d487259c178ee9b59a60607a4551a3c3b39d33abfe"
IMPLEMENTATION_SHA256S = frozenset(
    {
        "b0448e5c6abf3580b88718fc29dbd1f54615f3bf81d13efdb962d8ebb682583c",
        "1aab02958bdf122c0bcd2594b0855e54e46f97fd20bca941b7fd67af91cbbbed",
    }
)
DIAGNOSTIC_KIND = "mbpp4_witness_diagnostic_v1"
CHECK_LINES = {7: "input_unchanged", 8: "new_object", 9: "value"}
CHECKS = tuple(CHECK_LINES.values())
MAX_ITEMS = 16
MAX_INTEGER_BITS = 64


def diagnostic_request(suite_sha256: str, implementation_sha256: str) -> bool:
    return suite_sha256 == WITNESS_SHA256 and implementation_sha256 in IMPLEMENTATION_SHA256S


def integer_list(value: Any) -> list[int]:
    """Copy only small exact built-ins; no arbitrary repr or conversion methods."""
    if (
        type(value) is not list
        or len(value) > MAX_ITEMS
        or any(type(item) is not int or item.bit_length() > MAX_INTEGER_BITS for item in value)
    ):
        raise ValueError("curation diagnostic primitive bound")
    return value[:]


def validate_diagnostic(value: Any, outcome: str) -> dict[str, Any]:
    """Validate inert observed values and reached checks, not execution authority."""
    keys = {
        "kind",
        "complete",
        "test_calls",
        "implementation_calls",
        "input_before",
        "input_after",
        "expected",
        "actual",
        "returned_input",
        "checks",
        "failed_check",
    }
    if type(value) is not dict or set(value) != keys:
        raise ValueError("curation diagnostic schema or incomplete observation")
    if (
        value["kind"] != DIAGNOSTIC_KIND
        or value["complete"] is not True
        or type(value["test_calls"]) is not int
        or value["test_calls"] != 1
        or type(value["implementation_calls"]) is not int
        or value["implementation_calls"] != 1
        or type(value["returned_input"]) is not bool
        or type(value["checks"]) is not dict
        or set(value["checks"]) != set(CHECKS)
    ):
        raise ValueError("curation diagnostic identity or counts")
    before = integer_list(value["input_before"])
    after = integer_list(value["input_after"])
    expected = integer_list(value["expected"])
    actual = integer_list(value["actual"])
    if before != [5, 5, 1] or expected != [5, 5] or (value["returned_input"] and actual != after):
        raise ValueError("curation diagnostic fixed witness differs")
    truth = (after == before, not value["returned_input"], actual == expected)
    failed = None
    expected_checks = {}
    for name, passed in zip(CHECKS, truth, strict=True):
        expected_checks[name] = "not_reached" if failed else "passed" if passed else "failed"
        if not passed and failed is None:
            failed = name
    if (
        value["checks"] != expected_checks
        or value["failed_check"] != failed
        or outcome != ("passed" if failed is None else "failed")
    ):
        raise ValueError("curation diagnostic outcome/check mismatch")
    return value


class WitnessObserver:
    """Observe exact pinned frames without changing or repeating their calls."""

    def __init__(self) -> None:
        self.test_calls = 0
        self.implementation_calls = 0
        self.frame: FrameType | None = None
        self.reached: list[int] = []
        self.failure_line: int | None = None
        self.exception_count = 0
        self.return_count = 0
        self.snapshot: dict[str, Any] | None = None
        self.invalid = False

    def trace(self, frame: FrameType, event: str, arg: Any) -> Any:
        code = frame.f_code
        if event == "call":
            if code.co_filename == "/tmp/implementation.py" and code.co_name == "heap_queue_largest":
                self.implementation_calls += 1
                if self.frame is None or frame.f_back is not self.frame:
                    self.invalid = True
            if code.co_filename != "/tmp/test_suite.py" or code.co_name != "test_witness_000":
                return None
            self.test_calls += 1
            if self.frame is not None:
                self.invalid = True
            self.frame = frame
            return self.trace
        if frame is not self.frame:
            return None
        if event == "line" and frame.f_lineno in CHECK_LINES:
            self.reached.append(frame.f_lineno)
        elif event == "exception":
            self.exception_count += 1
            if type(arg) is not tuple or len(arg) != 3 or arg[0] is not AssertionError:
                self.invalid = True
            self.failure_line = frame.f_lineno
        elif event == "return":
            self.return_count += 1
            values = frame.f_locals
            try:
                self.snapshot = {
                    "input_before": integer_list(values.get("original")),
                    "input_after": integer_list(values.get("nums")),
                    "actual": integer_list(values.get("actual")),
                    "returned_input": values.get("actual") is values.get("nums"),
                }
            except ValueError:
                self.invalid = True
        return self.trace

    @contextlib.contextmanager
    def observe(self) -> Iterator[None]:
        previous = sys.gettrace()
        if previous is not None:
            raise RuntimeError("curation diagnostics refuse an existing tracer")
        try:
            sys.settrace(self.trace)
            yield
        finally:
            sys.settrace(previous)

    def result(self) -> dict[str, Any]:
        """An unresolved observation remains explicit raw evidence, never a value."""
        unresolved = {"kind": DIAGNOSTIC_KIND, "complete": False, "reason": "observation_incomplete"}
        if (
            self.invalid
            or self.snapshot is None
            or self.test_calls != 1
            or self.implementation_calls != 1
            or self.return_count != 1
            or self.exception_count not in (0, 1)
            or (self.exception_count == 1 and self.failure_line not in CHECK_LINES)
        ):
            return unresolved
        expected_lines = [
            line for line in CHECK_LINES if self.failure_line is None or line <= self.failure_line
        ]
        if self.reached != expected_lines:
            return unresolved
        failed = CHECK_LINES.get(self.failure_line) if self.failure_line is not None else None
        checks = {
            name: "not_reached"
            if line not in self.reached
            else "failed"
            if line == self.failure_line
            else "passed"
            for line, name in CHECK_LINES.items()
        }
        result = {
            "kind": DIAGNOSTIC_KIND,
            "complete": True,
            "test_calls": self.test_calls,
            "implementation_calls": self.implementation_calls,
            **self.snapshot,
            "expected": [5, 5],
            "checks": checks,
            "failed_check": failed,
        }
        try:
            validate_diagnostic(result, "passed" if failed is None else "failed")
        except ValueError:
            return unresolved
        return result
