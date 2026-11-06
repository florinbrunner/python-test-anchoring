"""Prepare inert bytes and refuse execution until a verified backend is implemented."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from .contract import ExecutionEvidence

MAX_INPUT_BYTES = 131_072


@dataclass(frozen=True)
class ExecutionRequest:
    """Only the current raw suite and one neutral-named implementation may enter."""

    suite: bytes
    implementation: bytes

    def __post_init__(self) -> None:
        for content in (self.suite, self.implementation):
            if not isinstance(content, bytes):
                raise TypeError("Inputs must be immutable raw bytes")
            if len(content) > MAX_INPUT_BYTES:
                raise ValueError("Input exceeds the preparation byte limit; retain original externally")


@dataclass(frozen=True)
class PreparedRun:
    """Inert input package. It is not executable isolation or permission to run."""

    suite_sha256: str
    implementation_sha256: str
    suite: bytes
    implementation: bytes

    def files(self) -> dict[str, bytes]:
        """Fixed names prevent task identity, reference labels or paths from leaking."""
        return {"test_suite.py": self.suite, "implementation.py": self.implementation}


def prepare(request: ExecutionRequest) -> PreparedRun:
    """Hash exact bytes without decoding, parsing, normalizing or evaluating them."""
    return PreparedRun(
        suite_sha256=hashlib.sha256(request.suite).hexdigest(),
        implementation_sha256=hashlib.sha256(request.implementation).hexdigest(),
        suite=request.suite,
        implementation=request.implementation,
    )


def execute(request: ExecutionRequest) -> ExecutionEvidence:
    """Fail closed. No environment flag, supplied report, or executable bypass exists.

    Collection is execution too. A later reviewed backend must establish its boundary
    before accepting these bytes; this implementation starts no child process.
    """
    prepared = prepare(request)
    return ExecutionEvidence(
        status="infrastructure_error",
        collected=0,
        passed=0,
        failed=0,
        skipped=0,
        trusted_outer_completion=False,
        suite_sha256=prepared.suite_sha256,
        implementation_sha256=prepared.implementation_sha256,
        runtime_provenance={"backend": "unavailable", "contract_version": "1"},
        reason="unverified_boundary",
    )
