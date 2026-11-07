"""Prepare inert bytes and adapt manifest-gated isolated execution."""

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


def execute(request: ExecutionRequest, *, purpose: str = "pilot") -> ExecutionEvidence:
    """Use the fixed reviewed run gate; no caller authority flags or host fallback.

    The import is lazy because preparation is also shipped in the isolated image.
    Missing activation records return infrastructure evidence before Docker access.
    Use run_request when the complete outer receipt must be retained.
    """
    from .request_backend import run_request

    return ExecutionEvidence(**run_request(request, purpose=purpose)["outcome"])
