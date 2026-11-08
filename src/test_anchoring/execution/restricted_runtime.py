"""Image-only framed-input runner with a finite pinned implementation registry.

Importing this module is inert. Never call main on the host or bypass its guard.
Only the future independently verified pinned image may execute admitted suites.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import io
import json
import os
import sys
from pathlib import Path
from typing import Any

from .curation_diagnostics import WitnessObserver, diagnostic_request
from .curation_types import (
    CURATION_GRAMMAR_VERSION,
    CURATION_TYPE_REPORT_KIND,
    admit_request_suite,
    request_grammar,
)
from .framing import read_frame
from .implementation_registry import implementation_entry
from .permitted import SuiteRejected
from .preparation import prepare
from .restricted_report import (
    CURATION_REPORT_KIND,
    PYTEST_VERSION,
    REPORT_KIND,
    REPORT_LIMIT,
    TRANSCRIPT_LIMIT,
    input_receipt,
)


class Reporter:
    """Image-owned plugin inaccessible through the restricted source grammar."""

    def __init__(self, tests: tuple[tuple[str, int], ...]) -> None:
        self.expected_names = [name for name, count in tests for _ in range(count)]
        self.collection: list[dict[str, str]] = []
        self.reports: list[dict[str, object]] = []
        self.collection_failures: list[dict[str, object]] = []
        self.collection_completed = False
        self.suite_completed = False

    def pytest_collection_finish(self, session: Any) -> None:
        if not session.items and self.collection_failures:
            self.collection_completed = True
            return
        if not 1 <= len(session.items) <= 10:
            raise RuntimeError("actual collection outside admitted bound")
        self.collection = [
            {"nodeid": item.nodeid, "name": item.originalname or item.name} for item in session.items
        ]
        if [item["name"] for item in self.collection] != self.expected_names or len(
            {item["nodeid"] for item in self.collection}
        ) != len(self.collection):
            raise RuntimeError("actual collection differs from admission")
        self.collection_completed = True

    def pytest_collectreport(self, report: Any) -> None:
        if report.outcome != "passed":
            crash = getattr(report.longrepr, "reprcrash", None)
            self.collection_failures.append(
                {
                    "nodeid": report.nodeid,
                    "outcome": report.outcome,
                    "path": getattr(crash, "path", None),
                    "line": getattr(crash, "lineno", None),
                }
            )

    def pytest_runtest_logreport(self, report: Any) -> None:
        self.reports.append(
            {
                "nodeid": report.nodeid,
                "when": report.when,
                "outcome": report.outcome,
                "wasxfail": hasattr(report, "wasxfail"),
            }
        )

    def pytest_sessionfinish(self, session: Any, exitstatus: int) -> None:
        self.suite_completed = True


class TranscriptLimit(Exception):
    """The explicitly bounded pytest transcript filled; not a generic runtime error."""


class BoundedOutput(io.StringIO):
    """Retain the full transcript or fail; never emit a truncated success report."""

    def __init__(self) -> None:
        super().__init__()
        self.exceeded = False

    def write(self, value: str) -> int:
        if (
            self.exceeded
            or len(self.getvalue().encode("utf-8")) + len(value.encode("utf-8")) > TRANSCRIPT_LIMIT
        ):
            self.exceeded = True
            raise TranscriptLimit("restricted transcript limit")
        return super().write(value)


def limit_report(report: dict[str, Any], reason: str, transcript: str) -> None:
    """Explicitly retain only a labeled prefix for a known local output bound."""
    prefix = transcript[:1024]
    report.update(
        {
            "disposition": "limited",
            "reason": reason,
            "predicted": [],
            "collection": [],
            "reports": [],
            "collection_failures": [],
            "collection_completed": False,
            "suite_completed": False,
            "pytest_exit_code": None,
            "transcript": prefix,
            "transcript_complete": False,
            "transcript_sha256": hashlib.sha256(prefix.encode("utf-8")).hexdigest(),
        }
    )
    if report["kind"] == CURATION_REPORT_KIND:
        report["curation_diagnostic"] = None


def main() -> int:
    """Only future fixed image entrypoint may call this; no argv or path override."""
    if len(sys.argv) != 1 or not Path(__file__).resolve().is_relative_to(Path("/opt/team18")):
        raise RuntimeError("restricted runner is image-only")
    if Path.cwd() != Path("/tmp") or os.environ.get("PYTEST_DISABLE_PLUGIN_AUTOLOAD") != "1":
        raise RuntimeError("restricted image environment mismatch")
    if any(os.environ.get(key) for key in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTHONPATH")):
        raise RuntimeError("external pytest configuration forbidden")
    request = read_frame(sys.stdin.buffer)
    prepared = prepare(request)
    entry = implementation_entry(prepared.implementation_sha256)
    observer = (
        WitnessObserver()
        if diagnostic_request(prepared.suite_sha256, prepared.implementation_sha256)
        else None
    )
    pytest = importlib.import_module("pytest")
    if pytest.__version__ != PYTEST_VERSION:
        raise RuntimeError("pytest version mismatch")
    receipt = json.dumps(input_receipt(request), sort_keys=True).encode("utf-8") + b"\n"
    sys.stdout.buffer.write(receipt)
    sys.stdout.buffer.flush()
    grammar_version = request_grammar(request)
    kind = CURATION_TYPE_REPORT_KIND if grammar_version == CURATION_GRAMMAR_VERSION else REPORT_KIND
    report: dict[str, Any] = {
        "kind": CURATION_REPORT_KIND if observer is not None else kind,
        "grammar_version": grammar_version,
        "registry_sha256": entry.registry_sha256,
        "suite_sha256": prepared.suite_sha256,
        "implementation_sha256": prepared.implementation_sha256,
        "public_functions": list(entry.public_functions),
        "pytest_version": PYTEST_VERSION,
        "disposition": "rejected",
        "reason": "grammar_rejected",
        "predicted": [],
        "collection": [],
        "reports": [],
        "collection_failures": [],
        "collection_completed": False,
        "suite_completed": False,
        "pytest_exit_code": None,
        "transcript": "",
        "transcript_complete": True,
        "transcript_sha256": hashlib.sha256(b"").hexdigest(),
    }
    if observer is not None:
        report["curation_diagnostic"] = None
    try:
        admission = admit_request_suite(request, entry.public_functions)
    except SuiteRejected:
        pass
    else:
        for name, content in prepared.files().items():
            with Path("/tmp", name).open("xb") as file:
                file.write(content)
        with Path("/tmp/pytest.ini").open("x", encoding="utf-8") as file:
            file.write("[pytest]\npython_functions = test_*\n")
        sys.path.insert(0, "/tmp")
        reporter = Reporter(admission.tests)
        output = BoundedOutput()
        arguments = [
            "-q",
            "--tb=short",
            "-c",
            "/tmp/pytest.ini",
            "--rootdir=/tmp",
            "--noconftest",
            "-p",
            "no:cacheprovider",
            "--assert=plain",
            "/tmp/test_suite.py",
        ]
        exit_code = None
        try:
            with (
                contextlib.redirect_stdout(output),
                contextlib.redirect_stderr(output),
                observer.observe() if observer is not None else contextlib.nullcontext(),
            ):
                exit_code = int(pytest.main(arguments, plugins=[reporter]))
        except TranscriptLimit:
            pass
        transcript = output.getvalue()
        report.update(
            {
                "disposition": "collection_invalid" if reporter.collection_failures else "completed",
                "reason": "suite_collection_error" if reporter.collection_failures else None,
                "predicted": [{"name": name, "cases": count} for name, count in admission.tests],
                "collection": reporter.collection,
                "reports": reporter.reports,
                "collection_failures": reporter.collection_failures,
                "collection_completed": reporter.collection_completed,
                "suite_completed": reporter.suite_completed,
                "pytest_exit_code": exit_code,
                "transcript": transcript,
                "transcript_sha256": hashlib.sha256(transcript.encode("utf-8")).hexdigest(),
            }
        )
        if observer is not None and not reporter.collection_failures:
            report["curation_diagnostic"] = observer.result()
        if output.exceeded:
            limit_report(report, "transcript_limit", transcript)
    encoded = json.dumps(report, ensure_ascii=False, sort_keys=True).encode("utf-8")
    if len(receipt) + len(encoded) + 1 > REPORT_LIMIT:
        limit_report(report, "report_limit", report["transcript"])
        encoded = json.dumps(report, ensure_ascii=False, sort_keys=True).encode("utf-8")
        if len(receipt) + len(encoded) + 1 > REPORT_LIMIT:
            raise RuntimeError("compact limit report exceeds protocol bound")
    sys.stdout.buffer.write(encoded + b"\n")
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
