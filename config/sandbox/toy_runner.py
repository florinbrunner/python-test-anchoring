"""Execute only the reviewed, image-baked engineering fixture, never caller source."""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import io
import json
import sys
from pathlib import Path
from typing import Any


class Reporter:
    """Trusted because both the suite and implementation are fixed reviewed bytes."""

    def __init__(self) -> None:
        self.nodeids: list[str] = []
        self.reports: list[dict[str, str]] = []
        self.collection_completed = False
        self.suite_completed = False

    def pytest_collection_finish(self, session: Any) -> None:
        self.nodeids = [item.nodeid for item in session.items]
        self.collection_completed = True

    def pytest_runtest_logreport(self, report: Any) -> None:
        self.reports.append({"nodeid": report.nodeid, "when": report.when, "outcome": report.outcome})

    def pytest_sessionfinish(self, session: Any, exitstatus: int) -> None:
        self.suite_completed = True


class BoundedOutput(io.StringIO):
    """Bound the fixed fixture's combined pytest transcript before JSON encoding."""

    def write(self, value: str) -> int:
        if len(self.getvalue().encode()) + len(value.encode()) > 16_384:
            raise RuntimeError("trusted_fixture_output_limit")
        return super().write(value)


def main() -> None:
    """Copy exact approved bytes to neutral filenames and invoke pinned pytest."""
    if len(sys.argv) != 1:
        raise SystemExit("The fixed fixture runner accepts no arguments")
    image_root = Path("/opt/team18")
    sys.path.insert(0, str(image_root))
    boundary = importlib.import_module("probe").observe()
    suite = (image_root / "test_suite.py.txt").read_bytes()
    implementation = (image_root / "implementation.py.txt").read_bytes()
    Path("/tmp/test_suite.py").write_bytes(suite)
    Path("/tmp/implementation.py").write_bytes(implementation)
    Path("/tmp/pytest.ini").write_text("[pytest]\n")
    sys.path.insert(0, "/tmp")
    pytest = importlib.import_module("pytest")
    reporter = Reporter()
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
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        exit_code = int(pytest.main(arguments, plugins=[reporter]))
    transcript = output.getvalue()
    print(
        json.dumps(
            {
                "kind": "trusted_toy_pytest_v1",
                "image_files": sorted(path.name for path in image_root.iterdir()),
                "boundary": boundary,
                "suite_sha256": hashlib.sha256(suite).hexdigest(),
                "implementation_sha256": hashlib.sha256(implementation).hexdigest(),
                "pytest_version": pytest.__version__,
                "pytest_arguments": arguments,
                "pytest_exit_code": exit_code,
                "collection_completed": reporter.collection_completed,
                "suite_completed": reporter.suite_completed,
                "nodeids": reporter.nodeids,
                "reports": reporter.reports,
                "pytest_transcript": transcript,
                "pytest_transcript_digest": "sha256:" + hashlib.sha256(transcript.encode()).hexdigest(),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
