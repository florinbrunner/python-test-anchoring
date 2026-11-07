"""Fixed trusted helper programs move/hash inert bytes; never execute their input."""

import errno
import hashlib
import os
import sys
import unittest
from unittest.mock import patch

from src.test_anchoring.execution.docker_probe import OUTPUT_LIMIT, capture
from src.test_anchoring.execution.framing import MAX_FRAME_BYTES

# Reviewed fixed commands: payload bytes are only read/hashed, never compiled/evaluated.
BACKPRESSURE = (
    "import hashlib,sys; "
    "sys.stdout.buffer.write(b'p' * 32768); sys.stdout.buffer.flush(); "
    "data=sys.stdin.buffer.read(); "
    "sys.stdout.buffer.write(hashlib.sha256(data).hexdigest().encode()); sys.stdout.buffer.flush()"
)
HASH_INPUT = "import hashlib,sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())"
CLOSE_INPUT = "import os,time; os.close(0); time.sleep(2)"
NEVER_READ = "import time; time.sleep(2)"
CLOSE_OUTPUT = "import os,sys,time; os.close(1); os.close(2); sys.stdin.buffer.read(); time.sleep(2)"
OVERFLOW = "import sys,time; sys.stdout.buffer.write(b'x' * 100000); sys.stdout.buffer.flush(); time.sleep(2)"


def command(source):
    return [sys.executable, "-I", "-c", source]


class InputCaptureTests(unittest.TestCase):
    def test_output_backpressure_and_large_input_complete_without_deadlock(self):
        data = bytes(range(256)) * 1024
        result = capture(command(BACKPRESSURE), env={"PATH": os.defpath}, seconds=3, input_data=data)
        self.assertEqual(result.output, b"p" * 32768 + hashlib.sha256(data).hexdigest().encode())
        self.assertEqual(result.returncode, 0)
        self.assertEqual((result.input_requested, result.input_written), (len(data), len(data)))
        self.assertTrue(result.input_complete)
        self.assertIsNone(result.input_error)
        self.assertFalse(result.timed_out or result.overflow)

    def test_partial_writes_eagain_and_eintr_preserve_all_bytes(self):
        actual_write = os.write
        calls = 0

        def short_write(fd, data):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise BlockingIOError(errno.EAGAIN, "fixed fixture")
            if calls == 2:
                raise InterruptedError(errno.EINTR, "fixed fixture")
            return actual_write(fd, data[:17])

        data = bytes(range(256)) * 16
        with patch("src.test_anchoring.execution.docker_probe.os.write", side_effect=short_write):
            result = capture(command(HASH_INPUT), env={"PATH": os.defpath}, seconds=3, input_data=data)
        self.assertGreater(calls, 3)
        self.assertEqual(result.output.strip(), hashlib.sha256(data).hexdigest().encode())
        self.assertTrue(result.input_complete)
        self.assertEqual(result.input_written, len(data))

    def test_never_reading_and_early_closed_input_retain_incomplete_delivery(self):
        data = b"i" * MAX_FRAME_BYTES
        result = capture(command(NEVER_READ), env={"PATH": os.defpath}, seconds=0.1, input_data=data)
        self.assertTrue(result.timed_out)
        self.assertFalse(result.input_complete)
        self.assertLess(result.input_written, result.input_requested)
        self.assertNotEqual(result.returncode, 0)
        result = capture(command(CLOSE_INPUT), env={"PATH": os.defpath}, seconds=1, input_data=data)
        self.assertFalse(result.input_complete)
        self.assertEqual(result.input_error, "broken_pipe")
        self.assertNotEqual(result.returncode, 0)

    def test_closed_stdout_does_not_allow_child_to_outlive_deadline(self):
        result = capture(command(CLOSE_OUTPUT), env={"PATH": os.defpath}, seconds=0.1, input_data=b"x")
        self.assertTrue(result.input_complete)
        self.assertTrue(result.timed_out)
        self.assertNotEqual(result.returncode, 0)

    def test_output_cap_stops_a_child_that_has_not_consumed_input(self):
        result = capture(command(OVERFLOW), env={"PATH": os.defpath}, input_data=b"i" * MAX_FRAME_BYTES)
        self.assertTrue(result.overflow)
        self.assertEqual(len(result.output), OUTPUT_LIMIT)
        self.assertFalse(result.input_complete)
        self.assertNotEqual(result.returncode, 0)

    def test_empty_input_closes_stdin_and_no_input_keeps_legacy_semantics(self):
        for data in (b"", None):
            result = capture(command(HASH_INPUT), env={"PATH": os.defpath}, input_data=data)
            self.assertEqual(result.output.strip(), hashlib.sha256(b"").hexdigest().encode())
            self.assertTrue(result.input_complete)
            self.assertEqual(result.input_written, 0)

    def test_bad_input_and_deadline_never_launch_a_process(self):
        with patch("subprocess.Popen", side_effect=AssertionError("unexpected launch")):
            for data in (b"x" * (MAX_FRAME_BYTES + 1), bytearray(b"x")):
                with self.subTest(data_type=type(data)), self.assertRaises(ValueError):
                    capture(command(HASH_INPUT), env={}, input_data=data)  # type: ignore[arg-type]
            for seconds in (0, -1, 11, True, float("nan"), float("inf")):
                with self.subTest(seconds=seconds), self.assertRaises(ValueError):
                    capture(command(HASH_INPUT), env={}, seconds=seconds)
