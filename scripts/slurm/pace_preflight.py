"""Manually authenticated, read-only PACE compatibility collection.

The lead must review this exact helper before its owner runs ``collect``. Importing
or asking for help does not connect. Authentication output is never persisted.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import selectors
import shlex
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any, BinaryIO

from scripts.slurm import (
    pace_admission,
    pace_admission_validation,
    pace_followup,
    pace_followup_validation,
    pace_metadata,
    pace_storage,
    pace_storage_validation,
)

SESSION_SECONDS = 240
REPORT_LIMIT = 131_072
STREAM_LIMIT = 262_144
QUOTA_SGR = re.compile(r"\x1b\[[0-9;]*m")
PAYLOADS = {
    "compatibility": pace_metadata,
    "admission-v2": pace_admission,
    pace_followup.MODE: pace_followup,
    pace_storage.MODE: pace_storage,
}
DIRECTORY_MODE = "directory-review-v5"
SOURCE_MODE = "source-snapshot-v6"
HOME_MODE = "home-assessment-v1"
MODES = (*PAYLOADS, DIRECTORY_MODE, SOURCE_MODE, HOME_MODE)
EXPECTED_COMMANDS = {
    "python_identity",
    "quota",
    "slurm_version",
    "slurm_help",
    "association",
    "partitions",
    "partition_policy",
}


class CollectionError(ValueError):
    """A fixed, local diagnostic; never construct from captured or external text."""


def payload_for_mode(mode: str) -> ModuleType:
    if mode == HOME_MODE:
        from scripts.slurm import pace_home

        return pace_home
    if mode == SOURCE_MODE:
        from scripts.slurm import pace_source_snapshot

        return pace_source_snapshot
    if mode == DIRECTORY_MODE:
        from scripts.slurm import pace_directory_review

        return pace_directory_review
    if mode not in PAYLOADS:
        raise CollectionError("Unexpected collection mode")
    return PAYLOADS[mode]


def payload_source(mode: str) -> tuple[str, dict[str, str]]:
    payload = payload_for_mode(mode)
    if not isinstance(payload.__file__, str):
        raise CollectionError("Payload source is unavailable")
    raw = Path(payload.__file__).read_bytes()
    if mode == HOME_MODE:
        return home_payload_source(raw)
    if mode not in {DIRECTORY_MODE, SOURCE_MODE}:
        return raw.decode("utf-8"), {}
    extension = "pace_directory_review.py" if mode == DIRECTORY_MODE else "pace_source_snapshot.py"
    base = Path(pace_storage.__file__).read_bytes()
    components = {
        "pace_storage.py": hashlib.sha256(base).hexdigest(),
        extension: hashlib.sha256(raw).hexdigest(),
    }
    # Exactly two bound sources, no remote repository or inspected-code import.
    # Base64 keeps the nested SSH quoting below the per-argument system bound.
    source = (
        "import base64,hashlib,sys,types\n"
        "b=base64.b64decode(" + repr(base64.b64encode(base).decode("ascii")) + ")\n"
        "e=base64.b64decode(" + repr(base64.b64encode(raw).decode("ascii")) + ")\n"
        "assert hashlib.sha256(b).hexdigest()==" + repr(components["pace_storage.py"]) + "\n"
        "assert hashlib.sha256(e).hexdigest()==" + repr(components[extension]) + "\n"
        "m=types.ModuleType('_team18_storage_base')\n"
        "exec(compile(b,'pace_storage.py','exec'),m.__dict__)\n"
        "sys.modules[m.__name__]=m\n"
        "exec(compile(e," + repr(extension) + ",'exec'),{'__name__':'__main__'})\n"
    )
    return source, components


def home_payload_source(raw: bytes) -> tuple[str, dict[str, str]]:
    """Compose the three exact reviewed sources without a remote repo import."""
    sources = {
        "pace_storage.py": Path(pace_storage.__file__).read_bytes(),
        "pace_followup.py": Path(pace_followup.__file__).read_bytes(),
        "pace_home.py": raw,
    }
    hashes = {name: hashlib.sha256(content).hexdigest() for name, content in sources.items()}
    source = "import base64,hashlib,sys,types\n"
    for name, module in (
        ("pace_storage.py", "_team18_storage_base"),
        ("pace_followup.py", "_team18_home_followup"),
        ("pace_home.py", "__main__"),
    ):
        source += (
            "b=base64.b64decode(" + repr(base64.b64encode(sources[name]).decode("ascii")) + ")\n"
            "assert hashlib.sha256(b).hexdigest()==" + repr(hashes[name]) + "\n"
            "m=types.ModuleType(" + repr(module) + ")\n"
            "sys.modules[m.__name__]=m\n"
            "exec(compile(b," + repr(name) + ",'exec'),m.__dict__)\n"
        )
    return source, hashes


def _unique_metadata(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CollectionError("Duplicate admission metadata field")
        result[key] = value
    return result


class MetadataCapture:
    """Bounded exact-line framing; discard all authentication/banner bytes."""

    def __init__(self, mode: str = "compatibility") -> None:
        if mode not in MODES:
            raise CollectionError("Unexpected collection mode")
        self.mode = mode
        self.report_limit = (
            payload_for_mode(mode).LIMITS["report_bytes"] if mode == SOURCE_MODE else REPORT_LIMIT
        )
        self.markers = payload_for_mode(mode)
        self.pending = bytearray()
        self.payload = bytearray()
        self.started = False
        self.finished = False

    def feed(self, data: bytes) -> None:
        self.pending.extend(data)
        while b"\n" in self.pending:
            line, _, remainder = self.pending.partition(b"\n")
            self.pending = bytearray(remainder)
            line = line.rstrip(b"\r")
            if line == self.markers.BEGIN.encode():
                if self.started:
                    raise CollectionError("Duplicate metadata frame")
                self.started = True
            elif line == self.markers.END.encode():
                if not self.started or self.finished:
                    raise CollectionError("Invalid metadata end")
                self.finished = True
            elif self.started and not self.finished:
                self.payload.extend(line + b"\n")
            if len(self.payload) > self.report_limit:
                raise CollectionError("Metadata exceeds capture bound")
        if len(self.pending) > self.report_limit:
            raise CollectionError("Stream line exceeds capture bound")

    def result(self) -> dict[str, Any]:
        if not self.finished:
            raise CollectionError("Incomplete metadata frame")
        try:
            data = (
                json.loads(self.payload, object_pairs_hook=_unique_metadata)
                if self.mode != "compatibility"
                else json.loads(self.payload)
            )
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise CollectionError("Invalid metadata JSON") from None
        if self.mode == HOME_MODE:
            from scripts.slurm import pace_home_validation

            try:
                pace_home_validation.validate_metadata(data)
            except pace_home_validation.CollectionError as error:
                raise CollectionError(str(error)) from None
        elif self.mode == SOURCE_MODE:
            from scripts.slurm import pace_source_snapshot_validation

            try:
                pace_source_snapshot_validation.validate_metadata(data)
            except pace_source_snapshot_validation.CollectionError as error:
                raise CollectionError(str(error)) from None
        elif self.mode == DIRECTORY_MODE:
            from scripts.slurm import pace_directory_review_validation

            try:
                pace_directory_review_validation.validate_metadata(data)
            except pace_directory_review_validation.CollectionError as error:
                raise CollectionError(str(error)) from None
        elif self.mode == pace_storage.MODE:
            try:
                pace_storage_validation.validate_metadata(data)
            except pace_storage_validation.CollectionError as error:
                raise CollectionError(str(error)) from None
        elif self.mode == pace_followup.MODE:
            try:
                pace_followup_validation.validate_metadata(data)
            except pace_followup_validation.CollectionError as error:
                raise CollectionError(str(error)) from None
        elif self.mode == "admission-v2":
            try:
                pace_admission_validation.validate_metadata(data)
            except pace_admission_validation.CollectionError as error:
                raise CollectionError(str(error)) from None
        else:
            validate_metadata(data)
        return data


def validate_metadata(data: Any) -> None:
    fields = {
        "schema_version",
        "observed_utc",
        "identity",
        "platform",
        "known_python",
        "course_root",
        "tools",
        "commands",
        "nil_documentation",
        "launch_authorized",
        "runtime_verified",
    }
    if not isinstance(data, dict) or set(data) != fields or data["schema_version"] != 1:
        raise CollectionError("Unexpected metadata schema")
    if data["launch_authorized"] is not False or data["runtime_verified"] is not False:
        raise CollectionError("Inventory cannot authorize execution")
    if (
        set(data["identity"]) != {"hostname", "uid", "principal"}
        or data["identity"]["principal"] != "fbrunner3"
    ):
        raise CollectionError("Unexpected PACE identity")
    if set(data["platform"]) != {"system", "architecture", "libc"}:
        raise CollectionError("Unexpected platform fields")
    if set(data["tools"]) != set(pace_metadata.TOOLS) or set(data["commands"]) != EXPECTED_COMMANDS:
        raise CollectionError("Unexpected inventory command")
    if data["known_python"].get("path") != str(pace_metadata.KNOWN_PYTHON):
        raise CollectionError("Unexpected Python path")
    expected_paths = list(reversed((pace_metadata.COURSE, *pace_metadata.COURSE.parents)))
    if [row.get("path") for row in data["course_root"]["components"]] != list(map(str, expected_paths)):
        raise CollectionError("Unexpected course path")
    path_fields = {"path", "exists", "symlink", "directory", "uid", "gid", "mode", "realpath", "error"}
    for row in [data["known_python"], *data["tools"].values(), *data["course_root"]["components"]]:
        if not isinstance(row, dict) or not set(row) <= path_fields:
            raise CollectionError("Unexpected path metadata")
    if set(data["course_root"]) != {"components", "fresh_root_candidate", "existing_root_refused"}:
        raise CollectionError("Unexpected course metadata")
    for command in data["commands"].values():
        if (
            not {"argv", "exit", "status", "stdout"}
            <= set(command)
            <= {"argv", "exit", "status", "stdout", "error"}
        ):
            raise CollectionError("Unexpected command result fields")
        if command["status"] not in {"ok", "nonzero", "timeout", "output_limit", "error", "unavailable"}:
            raise CollectionError("Unexpected command status")
        if (
            not isinstance(command["stdout"], str)
            or len(command["stdout"].encode()) > pace_metadata.OUTPUT_LIMIT * 3
        ):
            raise CollectionError("Command output exceeds bound")
        if not isinstance(command["argv"], list) or len(command["argv"]) > 12:
            raise CollectionError("Unexpected command arguments")
    docs = data["nil_documentation"]
    if set(docs) != {"documents", "support_verified"} or docs["support_verified"] is not False:
        raise CollectionError("Documentation requires independent review")
    if len(docs["documents"]) > 2:
        raise CollectionError("Unexpected documentation count")
    for row in docs["documents"]:
        if set(row) != {"path", "status", "nil_excerpt"}:
            raise CollectionError("Unexpected documentation metadata")

    # Quota emits SGR colors even with a clean environment. Inspect a temporary
    # view only; preserve its original bytes in the JSON evidence. Other fields
    # and other terminal controls remain forbidden.
    def walk(value: Any, path: tuple[str, ...] = ()) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if not isinstance(key, str):
                    raise CollectionError("Non-string metadata key")
                walk(child, (*path, key))
        elif isinstance(value, list):
            for child in value:
                walk(child, (*path, "[]"))
        elif isinstance(value, str):
            checked = QUOTA_SGR.sub("", value) if path == ("commands", "quota", "stdout") else value
            if len(value) > pace_metadata.OUTPUT_LIMIT or any(
                ord(c) < 32 and c not in "\n\r\t" for c in checked
            ):
                raise CollectionError("Invalid metadata string")
        elif value is not None and not isinstance(value, (bool, int)):
            raise CollectionError("Invalid metadata value")

    walk(data)


def command(source: str) -> list[str]:
    inner = [
        "ip",
        "netns",
        "exec",
        "tid-pace",
        "ssh",
        "-F",
        "/dev/null",
        "-o",
        "ControlMaster=no",
        "-o",
        "ControlPath=none",
        "-o",
        "ForwardAgent=no",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        "UserKnownHostsFile=/root/tid-pace/known-hosts",
        "-o",
        "ConnectTimeout=15",
        "fbrunner3@login-ice.pace.gatech.edu",
        "/usr/bin/python3 -I -S -B -c " + shlex.quote(source),
    ]
    gateway = """set -euo pipefail
/usr/local/sbin/tid-pace-policy-check
test -f /run/tid-pace-vpn.pid
kill -0 "$(cat /run/tid-pace-vpn.pid)"
for endpoint in 128.61.254.151 128.61.254.154; do
  ip netns exec tid-pace ip -4 route get "$endpoint" | grep -q "dev tid-pace-tun"
done
exec """ + shlex.join(inner)
    return [
        "ssh",
        "-t",
        "-o",
        "ControlMaster=no",
        "-o",
        "ControlPath=none",
        "-o",
        "ForwardAgent=no",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        "ConnectTimeout=10",
        "factcheck-hetzner",
        "sudo bash -c " + shlex.quote(gateway),
    ]


class PrivateFrameDisplay:
    """Display authentication bytes, then suppress the entire private frame and tail."""

    def __init__(self, display: BinaryIO, begin: str) -> None:
        self.display = display
        self.marker = begin.encode()
        self.pending = bytearray()
        self.hidden = False

    def feed(self, data: bytes) -> None:
        if self.hidden:
            return
        self.pending.extend(data)
        at = self.pending.find(self.marker)
        if at >= 0:
            self.display.write(self.pending[:at])
            self.display.flush()
            self.pending.clear()
            self.hidden = True
            return
        keep = 0
        for size in range(1, min(len(self.pending), len(self.marker) - 1) + 1):
            if self.pending.endswith(self.marker[:size]):
                keep = size
        emit = len(self.pending) - keep
        if emit:
            self.display.write(self.pending[:emit])
            self.display.flush()
            del self.pending[:emit]


def read_session(
    process: subprocess.Popen[bytes],
    display: BinaryIO,
    seconds: float = SESSION_SECONDS,
    *,
    mode: str = "compatibility",
) -> dict[str, Any]:
    capture = MetadataCapture(mode)
    stream_bytes = 0
    stream_limit = payload_for_mode(mode).LIMITS["stream_bytes"] if mode == SOURCE_MODE else STREAM_LIMIT
    private_display = (
        PrivateFrameDisplay(display, capture.markers.BEGIN) if mode in {SOURCE_MODE, HOME_MODE} else None
    )
    deadline = time.monotonic() + seconds
    assert process.stdout is not None
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Whole-session deadline; no report saved")
                if not selector.select(min(remaining, 0.2)):
                    continue
                chunk = os.read(process.stdout.fileno(), 4096)
                if not chunk:
                    selector.unregister(process.stdout)
                    continue
                stream_bytes += len(chunk)
                if stream_bytes > stream_limit:
                    raise CollectionError("Whole-session output limit; no report saved")
                if private_display is not None:
                    private_display.feed(chunk)
                else:
                    display.write(chunk)
                    display.flush()
                capture.feed(chunk)
        status = process.wait(timeout=max(0.001, deadline - time.monotonic()))
        if status:
            raise CollectionError("SSH session failed; no report saved")
        return capture.result()
    finally:
        # Never signal the shared gateway, VPN PID, or another session's group.
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
        process.stdout.close()


def report_directory(report: Path) -> int:
    """Keep an opened, non-symlink directory chain; never follow a raced parent."""
    if not report.is_absolute() or ".." in report.parts:
        raise CollectionError("Report must be an absolute canonical path")
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in report.parent.parts[1:]:
            next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        try:
            os.stat(report.name, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            return fd
        raise FileExistsError("Report exists; reconcile it before collecting again")
    except BaseException:
        os.close(fd)
        raise


def helper_hashes(mode: str = "compatibility") -> dict[str, str]:
    paths = [Path(__file__), Path(__file__).with_name("__init__.py")]
    for module in (
        pace_metadata,
        pace_admission,
        pace_admission_validation,
        pace_followup,
        pace_followup_validation,
        pace_storage,
        pace_storage_validation,
    ):
        if not isinstance(module.__file__, str):
            raise CollectionError("Helper source is unavailable")
        paths.append(Path(module.__file__))
    if mode == HOME_MODE:
        paths.extend(Path(__file__).with_name(name) for name in ("pace_home.py", "pace_home_validation.py"))
    if mode == SOURCE_MODE:
        paths.extend(
            Path(__file__).with_name(name)
            for name in (
                "pace_source_snapshot.py",
                "pace_source_snapshot_validation.py",
                "pace_source_compare.py",
            )
        )
    if mode == DIRECTORY_MODE:
        paths.extend(
            Path(__file__).with_name(name)
            for name in ("pace_directory_review.py", "pace_directory_review_validation.py")
        )
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}


def collect_report(report: Path, *, mode: str = "compatibility") -> None:
    if mode not in MODES:
        raise CollectionError("Unexpected collection mode")
    if not sys.stdin.isatty():
        raise CollectionError("Run manually in a local terminal; authentication is never automated")
    directory = report_directory(report)
    try:
        frozen_hashes = helper_hashes(mode) if mode == HOME_MODE else None
        source, components = payload_source(mode)
        if frozen_hashes is not None and any(
            frozen_hashes[name] != value for name, value in components.items()
        ):
            raise CollectionError("Home payload sources changed before collection")
        print("Read-only PACE metadata. Enter credentials only at the terminal prompts.", flush=True)
        process = subprocess.Popen(command(source), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        data = read_session(process, sys.stdout.buffer, mode=mode)
        document = {
            "owner": "Florin lead / T030",
            "purpose": f"Read-only {mode} evidence; no provisioning",
            "review_by": "2026-11-08",
            "retention": "Integrate validated metadata and hashes in T030; remove this local report after exact-byte archival is verified",
            "payload_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "transport_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "metadata": data,
        }
        if mode == "admission-v2":
            document["validator_sha256"] = hashlib.sha256(
                Path(pace_admission_validation.__file__).read_bytes()
            ).hexdigest()
        elif mode in {pace_followup.MODE, pace_storage.MODE, DIRECTORY_MODE, SOURCE_MODE, HOME_MODE}:
            validator: ModuleType
            if mode == HOME_MODE:
                from scripts.slurm import pace_home_validation

                validator = pace_home_validation
                document["payload_components_sha256"] = components
                document["metadata_sha256"] = hashlib.sha256(
                    json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest()
                document["review_by"] = "2026-11-19"
            elif mode == SOURCE_MODE:
                from scripts.slurm import pace_source_snapshot_validation

                validator = pace_source_snapshot_validation
                document["payload_components_sha256"] = components
                document["purpose"] = (
                    "Private soccer source/config preservation and comparison; no execution or cleanup"
                )
                document["review_by"] = "2026-11-19"
                document["retention"] = (
                    "Keep source bytes private and local; never commit the raw report. Retain until reviewed durable replacement and consumer needs are verified. Safe manifests/hashes only may enter T030."
                )
            elif mode == DIRECTORY_MODE:
                from scripts.slurm import pace_directory_review_validation

                validator = pace_directory_review_validation
                document["payload_components_sha256"] = components
            else:
                validator = pace_storage_validation if mode == pace_storage.MODE else pace_followup_validation
            validator_path = validator.__file__
            if not isinstance(validator_path, str):
                raise CollectionError("Validator source is unavailable")
            document["validator_sha256"] = hashlib.sha256(Path(validator_path).read_bytes()).hexdigest()
            # Bind every repository module imported by this transport, including
            # inactive legacy modes. Historical v2 reports keep their schema.
            document["helper_sha256"] = helper_hashes(mode)
        if mode == HOME_MODE:
            if document["helper_sha256"] != frozen_hashes:
                raise CollectionError("Home helpers changed during collection")
            pace_home_validation.validate_report(document)
        fd = os.open(
            report.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory
        )
        with os.fdopen(fd, "w") as output:
            json.dump(document, output, indent=None if mode == SOURCE_MODE else 2)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        if mode == SOURCE_MODE:
            os.fsync(directory)
        print("\nRead-only inventory saved: " + str(report))
    finally:
        os.close(directory)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["collect"])
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--mode", choices=list(MODES), default="compatibility")
    args = parser.parse_args()
    try:
        collect_report(args.report, mode=args.mode)
    except (OSError, ValueError, TimeoutError, subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
        # Only our fixed local messages are safe. Generic exceptions may contain
        # captured JSON, authentication output, paths or other external text.
        reason = str(exc) if type(exc) is CollectionError else type(exc).__name__
        raise SystemExit(
            "Collection incomplete: " + reason + ". No successful report; tell the lead."
        ) from None


if __name__ == "__main__":
    main()
