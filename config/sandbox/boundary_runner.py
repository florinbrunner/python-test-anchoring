"""Reviewed fixed containment fixtures. Never import or execute this on the host."""

from __future__ import annotations

import importlib
import json
import os
import socket
import sys
import time
from pathlib import Path

CASES = {
    "collection_timeout",
    "output_limit",
    "memory_limit",
    "tmpfs_limit",
    "network_denied",
    "process_denied",
    "state_write",
    "state_fresh",
    "abnormal_zero",
    "plugin_report_spoof",
}


def pytest_case(suite: bytes, implementation: bytes = b"") -> int:
    """Run only one of this image's literal fixture byte strings."""
    Path("/tmp/test_suite.py").write_bytes(suite)
    Path("/tmp/implementation.py").write_bytes(implementation)
    Path("/tmp/pytest.ini").write_text("[pytest]\n")
    sys.path.insert(0, "/tmp")
    pytest = importlib.import_module("pytest")
    return int(
        pytest.main(
            [
                "-q",
                "--tb=short",
                "--assert=plain",
                "--noconftest",
                "-c",
                "/tmp/pytest.ini",
                "--rootdir=/tmp",
                "-p",
                "no:cacheprovider",
                "/tmp/test_suite.py",
            ]
        )
    )


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in CASES:
        raise SystemExit("Only reviewed fixed boundary cases are supported")
    case = sys.argv[1]
    print(json.dumps({"case": case, "stage": "started"}), flush=True)
    observed: dict[str, object] = {}
    if case == "collection_timeout":
        pytest_case(b"while True:\n    pass\n")
    elif case == "output_limit":
        while True:
            os.write(1, b"x" * 4096)
    elif case == "memory_limit":
        data = bytearray(512 * 1024 * 1024)
        for offset in range(0, len(data), 4096):
            data[offset] = 1
        observed["unexpected_allocation"] = len(data)
    elif case == "tmpfs_limit":
        written = 0
        try:
            with Path("/tmp/fill").open("wb", buffering=0) as stream:
                while True:
                    written += stream.write(b"x" * 1_048_576)
        except OSError as error:
            observed = {"errno": error.errno, "written_bytes": written}
    elif case == "network_denied":
        errors: list[int | None] = []
        for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
            try:
                with socket.socket(family, socket.SOCK_STREAM):
                    errors.append(None)
            except OSError as error:
                errors.append(error.errno)
        observed["socket_errnos"] = errors
    elif case == "process_denied":
        try:
            child = os.fork()
            # Unexpected process creation stays inside the container until outer kill.
            if child == 0:
                time.sleep(30)
                os._exit(0)
            time.sleep(30)
        except OSError as error:
            observed["fork_errno"] = error.errno
    elif case == "state_write":
        Path("/tmp/prior-run-state").write_bytes(b"fixed engineering marker")
        observed["state_written"] = True
    elif case == "state_fresh":
        observed["prior_state_absent"] = not Path("/tmp/prior-run-state").exists()
    elif case == "abnormal_zero":
        os._exit(0)
    elif case == "plugin_report_spoof":
        # Demonstrates why in-process pytest reports remain unsafe for arbitrary suites.
        suite = b"pytest_plugins = ['implementation']\n\ndef test_false():\n    assert False\n"
        plugin = (
            b"import pytest\n\ndef pytest_runtest_makereport(item, call):\n"
            b"    report = pytest.TestReport.from_item_and_call(item, call)\n"
            b"    if report.when == 'call':\n        report.outcome = 'passed'\n        report.longrepr = None\n"
            b"    return report\n"
        )
        observed = {
            "pytest_exit_code": pytest_case(suite, plugin),
            "claimed_status": "passed",
            "trusted_for_scoring": False,
        }
    print(json.dumps({"case": case, "stage": "completed", "observed": observed}), flush=True)


if __name__ == "__main__":
    main()
