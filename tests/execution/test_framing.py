"""Framing treats all payloads as inert bytes; no source is parsed or executed."""

import io
import unittest

from src.test_anchoring.execution.framing import (
    HEADER,
    MAGIC,
    MAX_FRAME_BYTES,
    FrameRejected,
    decode_frame,
    frame_request,
    read_frame,
)
from src.test_anchoring.execution.preparation import MAX_INPUT_BYTES, ExecutionRequest


class ShortReads(io.BytesIO):
    def read(self, size=-1):
        return super().read(min(size, 3))


class FramingTests(unittest.TestCase):
    def test_binary_bytes_and_empty_fields_round_trip_without_normalization(self):
        for suite, implementation in ((bytes(range(256)), b"\r\n\x00not source\xff"), (b"", b"")):
            request = ExecutionRequest(suite, implementation)
            framed = frame_request(request)
            self.assertEqual(len(framed), HEADER.size + len(suite) + len(implementation))
            self.assertEqual(decode_frame(framed), request)
            self.assertEqual(read_frame(ShortReads(framed)), request)

    def test_truncation_trailing_bytes_and_corruption_reject_entire_frame(self):
        frame = frame_request(ExecutionRequest(b"first\r\n", b"second\x00"))
        for length in range(len(frame)):
            with self.subTest(length=length), self.assertRaises(FrameRejected):
                decode_frame(frame[:length])
        for damaged in (frame + b"x", b"?" + frame[1:], frame[:-1] + b"!", frame[:16] + b"!" + frame[17:]):
            with self.subTest(damaged=damaged), self.assertRaises(FrameRejected):
                decode_frame(damaged)

    def test_declared_limits_are_checked_before_body_read(self):
        stream = io.BytesIO(HEADER.pack(MAGIC, MAX_INPUT_BYTES + 1, 0, b"\0" * 32, b"\0" * 32) + b"body")
        with self.assertRaises(FrameRejected):
            read_frame(stream)
        self.assertEqual(stream.tell(), HEADER.size)
        with self.assertRaises(FrameRejected):
            decode_frame(b"x" * (MAX_FRAME_BYTES + 1))
        with self.assertRaises(FrameRejected):
            decode_frame(bytearray())  # type: ignore[arg-type]

    def test_exact_maximum_sized_request_is_supported(self):
        request = ExecutionRequest(b"s" * MAX_INPUT_BYTES, b"i" * MAX_INPUT_BYTES)
        frame = frame_request(request)
        self.assertEqual(len(frame), MAX_FRAME_BYTES)
        self.assertEqual(decode_frame(frame), request)
