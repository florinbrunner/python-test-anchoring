"""Bounded inert framing for a future sandbox input path; no source execution."""

from __future__ import annotations

import hashlib
import hmac
import io
import struct
from typing import BinaryIO

from .preparation import MAX_INPUT_BYTES, ExecutionRequest

MAGIC = b"T18INP1\n"
HEADER = struct.Struct("!8sII32s32s")
MAX_FRAME_BYTES = HEADER.size + 2 * MAX_INPUT_BYTES


class FrameRejected(ValueError):
    """Malformed frame; no partial source package may proceed to execution."""


def frame_request(request: ExecutionRequest) -> bytes:
    """Preserve two exact byte strings; digests bind integrity, not trust/authorship."""
    for content in (request.suite, request.implementation):
        if type(content) is not bytes or len(content) > MAX_INPUT_BYTES:
            raise FrameRejected("bounded immutable input bytes required")
    header = HEADER.pack(
        MAGIC,
        len(request.suite),
        len(request.implementation),
        hashlib.sha256(request.suite).digest(),
        hashlib.sha256(request.implementation).digest(),
    )
    return header + request.suite + request.implementation


def _read_exact(stream: BinaryIO, length: int) -> bytes:
    result = bytearray()
    while len(result) < length:
        chunk = stream.read(length - len(result))
        if type(chunk) is not bytes or len(chunk) > length - len(result):
            raise FrameRejected("invalid binary stream read")
        if not chunk:
            raise FrameRejected("truncated frame")
        result.extend(chunk)
    return bytes(result)


def read_frame(stream: BinaryIO) -> ExecutionRequest:
    """Read a bounded frame from a blocking stream, requiring EOF after its payload.

    This reader has no independent clock. Production use belongs inside verified
    isolation under the outer wall deadline; a sender withholding data/EOF must be
    stopped there. Lengths are checked before reading/allocating either source.
    Malformed transport is infrastructure failure, not a model-zero observation;
    only a fully delivered suite can proceed to a separate grammar decision.
    """
    magic, suite_length, implementation_length, suite_hash, implementation_hash = HEADER.unpack(
        _read_exact(stream, HEADER.size)
    )
    if magic != MAGIC:
        raise FrameRejected("unknown frame version")
    if suite_length > MAX_INPUT_BYTES or implementation_length > MAX_INPUT_BYTES:
        raise FrameRejected("declared input exceeds byte limit")
    suite = _read_exact(stream, suite_length)
    implementation = _read_exact(stream, implementation_length)
    tail = stream.read(1)
    if type(tail) is not bytes or tail:
        raise FrameRejected("trailing or invalid frame input")
    if not hmac.compare_digest(hashlib.sha256(suite).digest(), suite_hash) or not hmac.compare_digest(
        hashlib.sha256(implementation).digest(), implementation_hash
    ):
        raise FrameRejected("input digest mismatch")
    return ExecutionRequest(suite, implementation)


def decode_frame(raw: bytes) -> ExecutionRequest:
    """Decode only inert bytes, rejecting extra/truncated/oversized frames in full."""
    if type(raw) is not bytes or len(raw) > MAX_FRAME_BYTES:
        raise FrameRejected("bounded immutable frame bytes required")
    return read_frame(io.BytesIO(raw))
