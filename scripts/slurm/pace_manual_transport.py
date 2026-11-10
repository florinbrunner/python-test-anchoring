"""Owner-terminal upload framing for the separately reviewed provisioning runner.

This module does not authenticate task/owner authority, load uploaded code, write
remote files or submit jobs. COMPLETE means only that the bounded upload matched
its independently supplied length and digest. The eventual runner must verify a
separate application result and retain exact job identity for reconciliation.
"""

from __future__ import annotations

import base64
import errno
import hashlib
import inspect
import os
import pty
import re
import selectors
import shlex
import signal
import sys
import termios
import time
import tty
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import BinaryIO

from scripts.slurm import pace_preflight as preflight

MAX_PAYLOAD = 16_200_000
CHUNK_BYTES = 384
MAX_LINE = 640
MAX_SOURCE = 120_000
MAX_RESULT = 131_072


class TransferError(ValueError):
    """Fixed local diagnostics only; authentication output is never included."""


@dataclass(frozen=True)
class TransferSpec:
    operation: str
    length: int
    sha256: str

    def validate(self) -> None:
        try:
            operation = str(uuid.UUID(self.operation))
        except (ValueError, TypeError, AttributeError):
            raise TransferError("Invalid upload operation") from None
        if operation != self.operation:
            raise TransferError("Upload operation must be a canonical UUID")
        if type(self.length) is not int or not 0 < self.length <= MAX_PAYLOAD:
            raise TransferError("Upload exceeds its byte bound")
        if not isinstance(self.sha256, str) or re.fullmatch(r"[0-9a-f]{64}", self.sha256) is None:
            raise TransferError("Invalid upload digest")

    def marker(self, kind: str) -> bytes:
        return f"TEAM18-UPLOAD-{kind} {self.operation} {self.length} {self.sha256}".encode("ascii")


def _line(reader: BinaryIO) -> bytes:
    raw = reader.readline(MAX_LINE + 1)
    if len(raw) > MAX_LINE or not raw.endswith(b"\n"):
        raise TransferError("Upload line is oversized or incomplete")
    return raw[:-2] if raw.endswith(b"\r\n") else raw[:-1]


def receive_frame(reader: BinaryIO, writer: BinaryIO, spec: TransferSpec) -> bytes:
    """Verify a single frame in memory; return bytes without executing them.

    The caller supplies a hard whole-session deadline. Only the exact declared
    frame is consumed; later input is never part of the verified payload.
    """
    spec.validate()
    writer.write(b"\n" + spec.marker("READY") + b"\n")
    writer.flush()
    if _line(reader) != spec.marker("BEGIN"):
        raise TransferError("Upload header differs from the reviewed transfer")
    result = bytearray()
    while len(result) < spec.length:
        encoded = _line(reader)
        try:
            raw = base64.b64decode(encoded, validate=True)
        except ValueError:
            raise TransferError("Invalid upload encoding") from None
        expected = min(CHUNK_BYTES, spec.length - len(result))
        if len(raw) != expected or base64.b64encode(raw) != encoded:
            raise TransferError("Upload chunk differs from its declared length")
        result.extend(raw)
    if _line(reader) != spec.marker("END"):
        raise TransferError("Upload end differs from the reviewed transfer")
    if hashlib.sha256(result).hexdigest() != spec.sha256:
        raise TransferError("Upload digest differs from the reviewed transfer")
    writer.write(spec.marker("COMPLETE") + b"\n")
    writer.flush()
    return bytes(result)


def encode_frame(payload: bytes, spec: TransferSpec) -> bytes:
    spec.validate()
    if (
        not isinstance(payload, bytes)
        or len(payload) != spec.length
        or hashlib.sha256(payload).hexdigest() != spec.sha256
    ):
        raise TransferError("Local payload differs from the reviewed transfer")
    lines = [spec.marker("BEGIN")]
    lines.extend(
        base64.b64encode(payload[start : start + CHUNK_BYTES])
        for start in range(0, len(payload), CHUNK_BYTES)
    )
    lines.append(spec.marker("END"))
    return b"\n".join(lines) + b"\n"


def bootstrap_source(spec: TransferSpec) -> str:
    """Reviewed stdlib receiver; leaves verified_payload for a fixed later loader.

    No loader is supplied here. Any appended program is separately reviewed code,
    passed through the existing command channel, never sourced from the upload.
    The alarm continues through that program and bounds the manual session only.
    """
    spec.validate()
    declarations = "\n\n".join(
        inspect.getsource(item) for item in (TransferError, TransferSpec, _line, receive_frame)
    )
    source = (
        "from __future__ import annotations\n"
        "import base64,hashlib,re,signal,sys,uuid\n"
        "from dataclasses import dataclass\n"
        "from typing import BinaryIO\n"
        f"MAX_PAYLOAD={MAX_PAYLOAD}\nCHUNK_BYTES={CHUNK_BYTES}\nMAX_LINE={MAX_LINE}\n"
        + declarations
        + f"\nsignal.alarm({preflight.SESSION_SECONDS})\n"
        + f"verified_payload=receive_frame(sys.stdin.buffer,sys.stdout.buffer,TransferSpec({spec.operation!r},{spec.length},{spec.sha256!r}))\n"
    )
    if len(source.encode()) > MAX_SOURCE:
        raise TransferError("Upload bootstrap exceeds command bound")
    return source


def upload_command(source: str) -> list[str]:
    """Preserve the collector's confined route; disable echo only in this session."""
    if not isinstance(source, str) or not source or len(source.encode()) > MAX_SOURCE:
        raise TransferError("Reviewed upload source exceeds command bound")
    argv = preflight.command(source)
    wrapper = shlex.split(argv[-1])
    if len(wrapper) != 4 or wrapper[:3] != ["sudo", "bash", "-c"]:
        raise TransferError("Existing gateway command shape changed")
    gateway = wrapper[3]
    anchor = "\nexec ip netns exec tid-pace ssh "
    if gateway.count(anchor) != 1:
        raise TransferError("Existing confined gateway route changed")
    # This is a per-session terminal setting, not a shared gateway mutation.
    gateway = gateway.replace(anchor, "\ntest -t 0\nstty -echo -echonl" + anchor, 1)
    adapted = [*argv[:-1], "sudo bash -c " + shlex.quote(gateway)]
    if any(len(argument.encode()) > MAX_SOURCE for argument in adapted):
        raise TransferError("Quoted upload command exceeds argument bound")
    return adapted


class _Capture:
    def __init__(self, spec: TransferSpec) -> None:
        self.spec = spec
        self.pending = bytearray()
        self.ready = False
        self.complete = False
        self.result = bytearray()

    def feed(self, chunk: bytes) -> None:
        if self.complete:
            self.result.extend(chunk)
            if len(self.result) > MAX_RESULT:
                raise TransferError("Post-upload result exceeds byte bound")
            return
        self.pending.extend(chunk)
        while b"\n" in self.pending:
            line, _, tail = self.pending.partition(b"\n")
            self.pending = bytearray(tail)
            line = line.removesuffix(b"\r")
            if not self.ready:
                if line == self.spec.marker("READY"):
                    self.ready = True
                elif line.startswith(b"TEAM18-UPLOAD-READY "):
                    raise TransferError("Upload readiness belongs to another transfer")
            elif line == self.spec.marker("COMPLETE"):
                self.complete = True
                self.result.extend(self.pending)
                self.pending.clear()
                if len(self.result) > MAX_RESULT:
                    raise TransferError("Post-upload result exceeds byte bound")
                return
            elif line:
                raise TransferError("Unexpected output during upload")
        if len(self.pending) > preflight.REPORT_LIMIT:
            raise TransferError("Upload session line exceeds byte bound")


def _stop_child(pid: int, reaped: bool) -> None:
    if reaped:
        return
    # Exact locally owned child only; this never proves a remote job has stopped.
    for action, seconds in ((signal.SIGTERM, 2.0), (signal.SIGKILL, 2.0)):
        try:
            os.kill(pid, action)
        except ProcessLookupError:
            pass
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if os.waitpid(pid, os.WNOHANG)[0]:
                return
            time.sleep(0.02)
    raise TransferError("Owned SSH child could not be reaped; reconcile locally")


@dataclass(frozen=True)
class UploadResult:
    exit_code: int
    output: bytes


def _relay(
    argv: list[str],
    frame: bytes,
    spec: TransferSpec,
    terminal: int,
    display: BinaryIO,
    seconds: float,
    application: Callable[[bytes], bytes] | None = None,
    *,
    retain_application_output: bool = True,
) -> UploadResult:
    if not os.isatty(terminal):
        raise TransferError("Run manually in an interactive owner terminal")
    if not 0 < seconds <= preflight.SESSION_SECONDS:
        raise TransferError("Invalid manual session deadline")
    saved = termios.tcgetattr(terminal)
    capture = _Capture(spec)
    deadline = time.monotonic() + seconds
    pid, master = pty.fork()
    if pid == 0:
        try:
            private = termios.tcgetattr(0)
            private[3] &= ~(termios.ECHO | termios.ECHONL)
            termios.tcsetattr(0, termios.TCSANOW, private)
            os.execvp(argv[0], argv)
        finally:
            os._exit(127)
    reaped = False
    status = 0
    total = 0
    sent = 0
    auth_input = bytearray()
    application_input = bytearray()
    application_offset = 0
    eof = False
    try:
        os.set_blocking(master, False)
        tty.setraw(terminal)
        with selectors.DefaultSelector() as selector:
            selector.register(master, selectors.EVENT_READ)
            selector.register(terminal, selectors.EVENT_READ)
            while not (eof and reaped):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Manual upload session expired; reconcile before retry")
                for key, mask in selector.select(min(remaining, 0.2)):
                    if key.fd == terminal:
                        raw = os.read(terminal, 1024)
                        if not raw or b"\x03" in raw:
                            raise KeyboardInterrupt
                        if not capture.ready:
                            auth_input.extend(raw)
                            if len(auth_input) > 4096:
                                raise TransferError("Terminal input exceeds pending bound")
                    else:
                        if mask & selectors.EVENT_READ:
                            try:
                                raw = os.read(master, 4096)
                            except OSError as error:
                                if error.errno != errno.EIO:
                                    raise
                                raw = b""
                            if not raw:
                                eof = True
                                selector.unregister(master)
                            else:
                                total += len(raw)
                                if total > preflight.STREAM_LIMIT:
                                    raise TransferError("Manual session output exceeds byte bound")
                                was_ready = capture.ready
                                capture.feed(raw)
                                if capture.complete and application is not None:
                                    part = bytes(capture.result[application_offset:])
                                    application_offset = len(capture.result)
                                    response = application(part)
                                    if not retain_application_output:
                                        capture.result.clear()
                                        application_offset = 0
                                    if time.monotonic() >= deadline:
                                        raise TransferError(
                                            "Manual session timed out during authority acquisition"
                                        )
                                    application_input.extend(response)
                                    if len(application_input) > 3_000_000:
                                        raise TransferError("Authority reply exceeds pending bound")
                                if not was_ready:
                                    marker_at = raw.find(spec.marker("READY"))
                                    visible = raw if not capture.ready else raw[: max(0, marker_at)]
                                    display.write(visible)
                                    display.flush()
                        if not eof and mask & selectors.EVENT_WRITE:
                            if not capture.ready:
                                outgoing: bytes | bytearray = auth_input
                            elif sent < len(frame):
                                outgoing = frame[sent : sent + 4096]
                            else:
                                outgoing = application_input[:4096]
                            if outgoing:
                                try:
                                    written = os.write(master, outgoing)
                                except BlockingIOError:
                                    written = 0
                                if not capture.ready:
                                    del auth_input[:written]
                                elif sent < len(frame):
                                    sent += written
                                else:
                                    del application_input[:written]
                if capture.complete and sent != len(frame):
                    raise TransferError("Upload completion preceded the complete transfer")
                if not eof:
                    write = (
                        bool(auth_input)
                        if not capture.ready
                        else sent < len(frame) or bool(application_input)
                    )
                    selector.modify(master, selectors.EVENT_READ | (selectors.EVENT_WRITE if write else 0))
                if not reaped:
                    child, status = os.waitpid(pid, os.WNOHANG)
                    reaped = bool(child)
            if not capture.complete or sent != len(frame):
                raise TransferError("Manual session ended without verified upload; reconcile")
            return UploadResult(os.waitstatus_to_exitcode(status), bytes(capture.result))
    finally:
        auth_input.clear()
        application_input.clear()
        try:
            termios.tcsetattr(terminal, termios.TCSANOW, saved)
        finally:
            try:
                os.close(master)
            finally:
                _stop_child(pid, reaped)


def run_manual(
    source: str,
    payload: bytes,
    spec: TransferSpec,
    *,
    seconds: float = preflight.SESSION_SECONDS,
    application: Callable[[bytes], bytes] | None = None,
) -> UploadResult:
    """Owner-only entry; importing or composing commands never connects.

    The source must start with the exact receiver for this transfer; its fixed
    appended runner must be independently reviewed. Output begins only after the
    upload COMPLETE marker. Exit status/output are not scheduler termination proof.
    """
    frame = encode_frame(payload, spec)
    if not source.startswith(bootstrap_source(spec)):
        raise TransferError("Command differs from this transfer's reviewed bootstrap")
    argv = upload_command(source)
    return _relay(argv, frame, spec, sys.stdin.fileno(), sys.stdout.buffer, seconds, application)
