"""Manual fixed-root cleanup transport with a durable local JSONL receipt.

No import performs remote work. A reviewed code digest and explicit quiet-window
acknowledgement are required. Lost SSH means unknown outcome: the remote process
may continue until its hard deadline. Never rerun to discover what happened.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import selectors
import stat
import subprocess
import sys
import time
import uuid
import zlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, BinaryIO

from scripts.slurm import pace_preflight as transport
from scripts.slurm import pace_soccer_cleanup as cleanup
from scripts.slurm import pace_source_compare as compare
from scripts.slurm import pace_source_snapshot as snapshot
from scripts.slurm import pace_storage as base

RECOVERY = Path("/Users/florinbrunner/Documents/soccer-twos-pace-recovery-2026-11-09")
SNAPSHOT = Path(
    "/Users/florinbrunner/Documents/CSE 8803/course-project/.agent-state/pace-source-snapshot-T030-e6.json"
)
SESSION_SECONDS = 420
STREAM_LIMIT = 262144
CODE_NAMES = ("pace_soccer_cleanup.py", "pace_soccer_cleanup_runner.py")


def code_hashes() -> dict[str, str]:
    return {
        **transport.helper_hashes(snapshot.MODE),
        **{
            name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in CODE_NAMES
        },
    }


def code_digest() -> str:
    return hashlib.sha256(
        json.dumps(code_hashes(), sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def prepare(mode: str = "cleanup") -> dict[str, Any]:
    if mode not in {"cleanup", "diagnose", cleanup.ATTESTED_MODE}:
        raise ValueError("Unknown cleanup mode")
    started = time.monotonic()
    raw = compare.read_local(RECOVERY / "manifest.json", 262144, private=True, root=RECOVERY)
    if hashlib.sha256(raw).hexdigest() != cleanup.RECOVERY_SHA256:
        raise ValueError("Accepted recovery manifest changed")
    manifest = json.loads(raw, object_pairs_hook=transport._unique_metadata)
    if len(manifest["files"]) != 346 or not manifest["fixed_source_scope_exhausted"]:
        raise ValueError("Unexpected recovery scope")
    seen, total = set(), 0
    for row in manifest["files"]:
        path = row["path"]
        if (
            not isinstance(path, str)
            or path.startswith("/")
            or not all(base.safe_name(part) for part in path.split("/"))
            or path in seen
            or type(row["bytes"]) is not int
            or not 0 <= row["bytes"] <= 4194304
            or time.monotonic() - started > 120
        ):
            raise ValueError("Recovery path or bound invalid")
        seen.add(path)
        total += row["bytes"]
        if total > 16777216:
            raise ValueError("Recovery byte bound exceeded")
        data = compare.read_local(RECOVERY / path, row["bytes"], root=RECOVERY)
        if len(data) != row["bytes"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise ValueError("Recovery file changed or missing")
    metadata, digest = compare.load_report(SNAPSHOT)
    if digest != cleanup.SNAPSHOT_SHA256:
        raise ValueError("Accepted source snapshot changed")
    roots = []
    for row in metadata["directories"]:
        if row["before"] != row["after"] or any(v for k, v in row["issues"].items() if k != "byte_budget"):
            raise ValueError("Snapshot identity or source scope incomplete")
        roots.append(
            {
                "root": row["root"],
                "identity": row["before"],
                "sources": {
                    f["path"]: {"sha256": f["sha256"], "bytes": f["bytes"]}
                    for f in row["files"]
                    if f["kind"] == "source"
                },
            }
        )
    plan: dict[str, Any] = {
        "mode": mode,
        "operation": str(uuid.uuid4()),
        "recovery_sha256": cleanup.RECOVERY_SHA256,
        "snapshot_sha256": digest,
        "roots": roots,
    }
    if mode == cleanup.ATTESTED_MODE:
        plan["owner_attested_idle"] = True
    cleanup.validate_plan(plan)
    return plan


def payload(plan: dict[str, Any], expected_hashes: dict[str, str] | None = None) -> str:
    cleanup.validate_plan(plan)
    lines = ["import base64,hashlib,json,sys,types,zlib"]
    for name, module in (
        ("_team18_storage_base", base),
        ("_team18_cleanup_source", snapshot),
        ("_team18_cleanup", cleanup),
    ):
        filename = module.__file__
        if not isinstance(filename, str):
            raise ValueError("Helper source unavailable")
        raw = Path(filename).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if expected_hashes is not None and expected_hashes.get(Path(filename).name) != digest:
            raise ValueError("Helper changed since reviewed code binding")
        lines.extend(
            [
                "b=zlib.decompress(base64.b64decode("
                + repr(base64.b64encode(zlib.compress(raw)).decode())
                + "))",
                "assert len(b)==" + str(len(raw)),
                "assert hashlib.sha256(b).hexdigest()==" + repr(digest),
                "m=types.ModuleType(" + repr(name) + ");sys.modules[m.__name__]=m",
                "exec(compile(b," + repr(Path(filename).name) + ",'exec'),m.__dict__)",
            ]
        )
    encoded_plan = base64.b64encode(json.dumps(plan, separators=(",", ":")).encode()).decode()
    lines.append("m.main(json.loads(base64.b64decode(" + repr(encoded_plan) + ")))")
    result = "\n".join(lines)
    if len(result.encode()) > 110000 or len(transport.command(result)[-1].encode()) > 120000:
        raise ValueError("Remote payload exceeds reviewed command bound")
    return result


class Receipt:
    def __init__(self, path: Path) -> None:
        if not path.is_absolute() or ".." in path.parts:
            raise ValueError("Receipt requires an absolute canonical path")
        for ancestor in reversed(path.parents):
            info = ancestor.stat(follow_symlinks=False)
            if not stat.S_ISDIR(info.st_mode) or info.st_uid not in {0, os.getuid()} or info.st_mode & 0o022:
                raise ValueError("Untrusted receipt ancestor")
        expected = base.identity(path.parent.stat(follow_symlinks=False))
        parent = transport.report_directory(path)
        try:
            if base.identity(os.fstat(parent)) != expected or expected["uid"] != os.getuid():
                raise ValueError("Receipt parent changed or is not owned")
            fd = os.open(
                path.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent
            )
            self.stream = os.fdopen(fd, "wb", buffering=0)
            os.fsync(parent)
        finally:
            os.close(parent)

    def record(self, event: dict[str, Any]) -> None:
        raw = (
            json.dumps({**event, "recorded_utc": datetime.now(UTC).isoformat()}, sort_keys=True) + "\n"
        ).encode()
        if len(raw) > 32768:
            raise ValueError("Receipt event too large")
        offset = 0
        while offset < len(raw):
            written = self.stream.write(raw[offset:])
            if written is None or written <= 0:
                raise OSError("Incomplete cleanup receipt write")
            offset += written
        os.fsync(self.stream.fileno())

    def close(self) -> None:
        self.stream.close()


class Events:
    def __init__(self, plan: dict[str, Any]) -> None:
        cleanup.validate_plan(plan)
        self.plan = plan
        self.sequence = 0
        self.stage = "before"
        self.completed = 0
        self.mutations = 0
        self.final: dict[str, Any] | None = None

    def accept(self, event: dict[str, Any]) -> None:
        if (
            self.final is not None
            or event.get("operation") != self.plan["operation"]
            or event.get("mode") != self.plan["mode"]
            or event.get("sequence") != self.sequence + 1
            or (
                event.get("owner_attested_idle") is not True
                if self.plan["mode"] == cleanup.ATTESTED_MODE
                else "owner_attested_idle" in event
            )
        ):
            raise ValueError("Cleanup event binding or ordering failed")
        if self.plan["mode"] == "diagnose":
            self.accept_diagnostic(event)
            self.sequence += 1
            return
        name = event.get("event")
        if name == "quota_before" and self.stage == "before":
            self.stage = "consumers"
        elif name == "consumers" and self.stage == "consumers":
            if self.plan["mode"] == cleanup.ATTESTED_MODE:
                self.accept_attested_observation(event.get("observation"))
            self.stage = "admission"
        elif name == "admitted" and self.stage == "admission":
            self.stage = "start"
        elif name == "mutation_started" and self.stage == "start":
            self.stage = "root"
        elif name == "root_started" and self.stage == "root" and self.completed < len(cleanup.ROOTS):
            if event.get("root") != str(cleanup.ROOTS[self.completed]):
                raise ValueError("Unexpected cleanup root")
            self.stage = "removing"
        elif name == "progress" and self.stage == "removing":
            pass
        elif name == "root_removed" and self.stage == "removing":
            if event.get("root") != str(cleanup.ROOTS[self.completed]):
                raise ValueError("Unexpected removed root")
            self.completed += 1
            self.stage = "root" if self.completed < len(cleanup.ROOTS) else "after"
        elif name == "roots_absent" and self.stage == "after":
            self.stage = "quota"
        elif name == "quota_after" and self.stage == "quota":
            self.stage = "finished"
        elif name == "final":
            if "incomplete_consumer_permission_denials" in event:
                if self.plan["mode"] != cleanup.ATTESTED_MODE:
                    raise ValueError("Unexpected attested consumer evidence")
                self.accept_denials(event["incomplete_consumer_permission_denials"])
            status = event.get("status")
            if status not in {"removed", "partial", "refused"}:
                raise ValueError("Unknown cleanup outcome")
            if status == "removed" and self.stage != "finished":
                raise ValueError("Premature cleanup completion")
            if status == "refused" and (self.mutations or event.get("mutations") != 0):
                raise ValueError("Mutated operation reported refused")
            if status == "partial" and not (
                event.get("mutations") or event.get("mutation_attempted") is True
            ):
                raise ValueError("Invalid partial cleanup count")
            self.final = event
        else:
            raise ValueError("Unexpected cleanup event")
        if "mutations" in event:
            count = event["mutations"]
            if type(count) is not int or not self.mutations <= count <= cleanup.LIMITS["entries"] + 4:
                raise ValueError("Invalid cleanup mutation count")
            self.mutations = count
        self.sequence += 1

    @staticmethod
    def accept_denials(value: Any) -> None:
        if not isinstance(value, list) or not 0 <= len(value) <= cleanup.LIMITS["permission_denials"]:
            raise ValueError("Invalid consumer permission evidence")
        for row in value:
            if (
                not isinstance(row, dict)
                or set(row) != {"probe", "snapshot_stage", "pid", "errno", "uid_classified"}
                or not isinstance(row["probe"], str)
                or row["probe"] not in cleanup.CONSUMER_PROBES
                or row["snapshot_stage"] != "consumers"
                or type(row["pid"]) is not int
                or not 0 < row["pid"] < 2147483648
                or type(row["errno"]) is not int
                or not 0 <= row["errno"] < 4096
                or row["uid_classified"] is not True
            ):
                raise ValueError("Invalid consumer permission evidence")

    def accept_attested_observation(self, value: Any) -> None:
        if (
            not isinstance(value, dict)
            or set(value) != {"own_processes", "fds", "scope", "status", "policy", "permission_denials"}
            or value["scope"] != "execution_login_host_only"
            or value["policy"] != "owner_attested_idle"
            or type(value["own_processes"]) is not int
            or not 0 <= value["own_processes"] <= cleanup.LIMITS["own_processes"]
            or type(value["fds"]) is not int
            or not 0 <= value["fds"] <= cleanup.LIMITS["fds"]
        ):
            raise ValueError("Invalid attested consumer observation")
        self.accept_denials(value["permission_denials"])
        if value["status"] != ("incomplete" if value["permission_denials"] else "complete"):
            raise ValueError("Consumer completeness differs from permission evidence")

    def accept_diagnostic(self, event: dict[str, Any]) -> None:
        if (
            "mutations" in event
            and (type(event["mutations"]) is not int or event["mutations"] != 0)
            or "mutation_attempted" in event
            and event["mutation_attempted"] is not False
        ):
            raise ValueError("Diagnostic event reported mutation")
        name = event.get("event")
        if name == "quota_before" and self.stage == "before":
            self.stage = "consumers"
        elif name == "consumers" and self.stage == "consumers":
            self.stage = "admission"
        elif name == "admitted" and self.stage == "admission":
            self.stage = "finished"
        elif name == "final":
            status = event.get("status")
            if (
                status not in {"admitted_read_only", "refused"}
                or status == "admitted_read_only"
                and self.stage != "finished"
                or type(event.get("mutations")) is not int
                or event["mutations"] != 0
                or event.get("mutation_attempted") is not False
                or event.get("phase") != "admission"
            ):
                raise ValueError("Invalid diagnostic outcome")
            self.final = event
        else:
            raise ValueError("Unexpected diagnostic event")


def read_session(
    process: subprocess.Popen[bytes],
    receipt: Receipt,
    plan: dict[str, Any],
    display: BinaryIO,
    *,
    seconds: float = SESSION_SECONDS,
) -> str:
    events, pending = Events(plan), bytearray()
    total = 0
    deadline = time.monotonic() + seconds
    assert process.stdout is not None
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Cleanup transport deadline; outcome unknown")
            if not selector.select(min(remaining, 0.2)):
                continue
            raw = os.read(process.stdout.fileno(), 4096)
            if not raw:
                selector.unregister(process.stdout)
                break
            total += len(raw)
            if total > STREAM_LIMIT:
                raise ValueError("Cleanup stream exceeded bound; outcome unknown")
            display.write(raw)
            display.flush()
            pending.extend(raw)
            while b"\n" in pending:
                line, _, rest = pending.partition(b"\n")
                pending = bytearray(rest)
                marker = cleanup.PREFIX.encode()
                if marker in line:
                    body = line.split(marker, 1)[1].rstrip(b"\r")
                    event = json.loads(body, object_pairs_hook=transport._unique_metadata)
                    events.accept(event)
                    receipt.record({"kind": "remote_event", "data": event})
            if len(pending) > 32768:
                raise ValueError("Cleanup line exceeded bound; outcome unknown")
    status = process.wait(timeout=max(0.001, deadline - time.monotonic()))
    if status or events.final is None or pending:
        raise ValueError("Cleanup transport incomplete; outcome unknown")
    return str(events.final["status"])


def execute(receipt_path: Path, reviewed_digest: str, *, mode: str = "cleanup") -> str:
    reviewed_hashes = code_hashes()
    observed_digest = hashlib.sha256(
        json.dumps(reviewed_hashes, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if not sys.stdin.isatty() or reviewed_digest != observed_digest:
        raise ValueError("Manual terminal and exact reviewed code digest required")
    plan = prepare(mode)
    cleanup.validate_plan(plan)
    if plan["mode"] != mode:
        raise ValueError("Prepared operation mode changed")
    source = payload(plan, reviewed_hashes)
    if code_hashes() != reviewed_hashes:
        raise ValueError("Helper changed during preparation")
    receipt = Receipt(receipt_path)
    attestation = {"owner_attested_idle": True} if mode == cleanup.ATTESTED_MODE else {}
    process = None
    try:
        receipt.record(
            {
                "kind": "prepared",
                "operation": plan["operation"],
                "mode": mode,
                **attestation,
                "recovery_sha256": cleanup.RECOVERY_SHA256,
                "snapshot_sha256": cleanup.SNAPSHOT_SHA256,
                "code_sha256": reviewed_digest,
                "payload_sha256": hashlib.sha256(source.encode()).hexdigest(),
                "roots": [str(p) for p in cleanup.ROOTS],
                "quiet_window_acknowledged": True,
                "remote_hard_seconds": cleanup.LIMITS["hard_seconds"],
                "status": "not_started",
            }
        )
        receipt.record(
            {"kind": "dispatch", "mode": mode, "status": "unknown_until_completion", **attestation}
        )
        process = subprocess.Popen(
            transport.command(source), stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        )
        result = read_session(process, receipt, plan, sys.stdout.buffer)
        receipt.record({"kind": "outcome", "mode": mode, "status": result, **attestation})
        return result
    except BaseException:
        receipt.record(
            {
                "kind": "outcome",
                "mode": mode,
                **attestation,
                "status": "unknown",
                "automatic_retry": False,
                "next_action": "Wait beyond remote lifetime, then read-only reconcile exact roots",
            }
        )
        raise
    finally:
        if process is not None:
            if process.poll() is None:
                process.terminate()  # This local SSH only; remote completion remains unknown.
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=2)
            if process.stdout is not None:
                process.stdout.close()
        receipt.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--print-code-sha256", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true")
    mode.add_argument("--diagnose", action="store_true")
    parser.add_argument("--quiet-window", action="store_true")
    parser.add_argument("--owner-attested-idle", action="store_true")
    parser.add_argument("--reviewed-code-sha256")
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    if args.print_code_sha256 and not any(
        (
            args.execute,
            args.diagnose,
            args.quiet_window,
            args.owner_attested_idle,
            args.reviewed_code_sha256,
            args.receipt,
        )
    ):
        print(code_digest())
    elif (
        (args.execute or args.diagnose)
        and args.quiet_window
        and args.reviewed_code_sha256
        and args.receipt
        and not args.print_code_sha256
        and (not args.owner_attested_idle or args.execute)
    ):
        operation_mode = (
            cleanup.ATTESTED_MODE if args.owner_attested_idle else "diagnose" if args.diagnose else "cleanup"
        )
        label = "Diagnostic outcome: " if args.diagnose else "Cleanup outcome: "
        print(label + execute(args.receipt, args.reviewed_code_sha256, mode=operation_mode))
    else:
        parser.error(
            "Use --print-code-sha256, or (--execute | --diagnose) --quiet-window "
            "--reviewed-code-sha256 SHA --receipt NEW_ABSOLUTE_PATH; "
            "--owner-attested-idle is permitted only with --execute"
        )


if __name__ == "__main__":
    main()
