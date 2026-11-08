"""Standalone read-only follow-up for quota, exact-parent mount and cgroup policy.

Compatible with isolated Python 3.7+ startup. No provisioning or launch authority.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import platform
import pwd
import re
import selectors
import signal
import stat
import subprocess
import time
from pathlib import Path
from typing import Any

BEGIN = "TEAM18_PACE_FOLLOWUP_BEGIN_v3"
END = "TEAM18_PACE_FOLLOWUP_END_v3"
MODE = "admission-followup-v3"
PARENT = Path("/storage/ice1/6/2/fbrunner3")
CGROUP = Path("/etc/slurm/cgroup.conf")
BASIS = "sha256:7d155785228a1846964a908939a7042f76d96e5241acedcaf96c6750892491e7"
QUOTA = ["/opt/pace-common/bin/pace-quota"]
EXPECTED_UID = 3030262
QUOTA_SECONDS = 45
HARD_SECONDS = 155
OUTPUT_LIMIT = 16384
FILE_LIMIT = 65536
MOUNT_LIMIT = 1048576
MOUNT_LINES = 8192
LINE_LIMIT = 16384
LINK_LIMIT = 8
COMPONENT_LIMIT = 64
REPORT_LIMIT = 131072
CGROUP_FIELDS = (
    "CgroupPlugin",
    "CgroupMountpoint",
    "CgroupJobIdPaths",
    "ConstrainCores",
    "ConstrainRAMSpace",
    "ConstrainSwapSpace",
    "AllowedRAMSpace",
    "AllowedSwapSpace",
    "SignalChildrenProcesses",
    "EnableControllers",
)
IDENTITY_FIELDS = ("device", "inode", "uid", "gid", "mode", "size", "mtime_ns", "ctime_ns")
MOUNT_FIELDS = ("mount_id", "parent_id", "major_minor", "root", "mountpoint", "filesystem_type", "source")
FLAGS = (
    "launch_authorized",
    "provisioning_authorized",
    "runtime_verified",
    "allocation_bound_verified",
    "containment_verified",
)


class DeadlineExpired(Exception):
    """Caught only by main, never converted into an observation failure."""


def timestamp() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()  # noqa: UP017 -- remote Python 3.7+


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def trusted_executable(path: Path) -> bool:
    try:
        resolved = path.resolve(strict=True)
        target = resolved.stat()
        return (
            stat.S_ISREG(target.st_mode)
            and bool(target.st_mode & 0o111)
            and all(
                item.stat().st_uid == 0 and not item.stat().st_mode & 0o022
                for item in dict.fromkeys((resolved, *resolved.parents, *path.parents))
            )
        )
    except OSError:
        return False


def identity(info: os.stat_result) -> dict[str, int]:
    return dict(
        device=info.st_dev,
        inode=info.st_ino,
        uid=info.st_uid,
        gid=info.st_gid,
        mode=info.st_mode,
        size=info.st_size,
        mtime_ns=info.st_mtime_ns,
        ctime_ns=info.st_ctime_ns,
    )


def failure(
    stage: str, component: str, error: OSError | None, metadata: dict[str, int] | None
) -> dict[str, Any]:
    return {
        "stage": stage,
        "component": component,
        "errno": error.errno if error else None,
        "metadata": metadata,
    }


def quota() -> dict[str, Any]:
    row: dict[str, Any] = {
        "argv": QUOTA,
        "timeout_seconds": QUOTA_SECONDS,
        "started_utc": timestamp(),
        "finished_utc": "",
        "status": "unavailable",
        "exit": None,
        "stdout": "",
        "stdout_sha256": digest(b""),
        "observed_bytes": 0,
        "observed_sha256": digest(b""),
    }
    output = bytearray()
    process = None
    deadline = time.monotonic() + QUOTA_SECONDS
    try:
        if not hasattr(os, "waitid") or not trusted_executable(Path(QUOTA[0])):
            return row
        process = subprocess.Popen(
            QUOTA,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "PYTHONDONTWRITEBYTECODE": "1"},
        )
        assert process.stdout is not None
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    row["status"] = "timeout"
                    break
                if not selector.select(min(remaining, 0.2)):
                    continue
                raw = os.read(process.stdout.fileno(), min(4096, OUTPUT_LIMIT + 1 - len(output)))
                if not raw:
                    while True:
                        exited = os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                        if exited is not None:
                            row["status"] = (
                                "ok"
                                if exited.si_code == os.CLD_EXITED and exited.si_status == 0
                                else "nonzero"
                            )
                            break
                        if time.monotonic() >= deadline:
                            row["status"] = "timeout"
                            break
                        time.sleep(0.01)
                    break
                output.extend(raw)
                if len(output) > OUTPUT_LIMIT:
                    row["status"] = "output_limit"
                    break
    except OSError:
        row["status"] = "error"
    finally:
        if process is not None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=2)
            row["exit"] = process.returncode
            if process.stdout is not None:
                process.stdout.close()
        raw = bytes(output[:OUTPUT_LIMIT])
        row.update(observed_bytes=len(raw), observed_sha256=digest(raw), finished_utc=timestamp())
        try:
            row["stdout"] = raw.decode("utf-8")
        except UnicodeError:
            row["status"] = "invalid"
        row["stdout_sha256"] = digest(row["stdout"].encode())
    return row


def open_parent() -> int:
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in PARENT.parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        info = os.fstat(fd)
        if info.st_uid != EXPECTED_UID or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError("Parent ownership or permissions differ")
        return fd
    except BaseException:
        os.close(fd)
        raise


def mount_id(text: str) -> str | None:
    values = [line.split(":", 1)[1].strip() for line in text.splitlines() if line.startswith("mnt_id:")]
    return values[0] if len(values) == 1 and re.fullmatch(r"[1-9][0-9]*", values[0]) else None


def mount_record(line: str) -> dict[str, str] | None:
    left, separator, right = line.partition(" - ")
    before, after = left.split(), right.split()
    if (
        not line.endswith("\n")
        or line.count("\n") != 1
        or not separator
        or len(before) < 6
        or len(after) != 3
        or not re.fullmatch(r"[1-9][0-9]*", before[0])
        or not before[1].isdigit()
        or not re.fullmatch(r"[0-9]+:[0-9]+", before[2])
        or not before[3].startswith("/")
        or not before[4].startswith("/")
    ):
        return None
    values = (before[0], before[1], before[2], before[3], before[4], after[0], after[1])
    return {key: values[index] for index, key in enumerate(MOUNT_FIELDS)}


def linux_device(device: int) -> str:
    major = ((device & 0xFFF00) >> 8) | ((device & 0xFFFFF00000000000) >> 32)
    minor = (device & 0xFF) | ((device & 0xFFFFFF00000) >> 12)
    return f"{major}:{minor}"


def mount_observation() -> dict[str, Any]:
    row: dict[str, Any] = {
        "path": str(PARENT),
        "observed_utc": timestamp(),
        "status": "error",
        "identity_before": None,
        "identity_after": None,
        "fdinfo": "",
        "mount_id": None,
        "observed_bytes": 0,
        "observed_lines": 0,
        "observed_sha256": digest(b""),
        "selected_line": "",
        "mount": None,
        "failure": None,
    }
    fd = None
    stage = "open_parent"
    hashed = hashlib.sha256()
    try:
        fd = open_parent()
        row["identity_before"] = identity(os.fstat(fd))
        stage = "read_fdinfo"
        with open(f"/proc/self/fdinfo/{fd}", "rb") as source:
            raw = source.read(4097)
        if len(raw) > 4096:
            raise ValueError("fdinfo exceeds bound")
        row["fdinfo"] = raw.decode("utf-8")
        wanted = mount_id(row["fdinfo"])
        row["mount_id"] = wanted
        if wanted is None:
            raise ValueError("Mount ID unavailable")
        stage = "read_mountinfo"
        selected = []
        with open("/proc/self/mountinfo", "rb") as source:
            while True:
                if row["observed_bytes"] >= MOUNT_LIMIT or row["observed_lines"] >= MOUNT_LINES:
                    row["status"] = "output_limit"
                    raise ValueError("Mount stream exceeds bound")
                raw = source.readline(min(LINE_LIMIT, MOUNT_LIMIT - row["observed_bytes"]))
                if not raw:
                    break
                row["observed_lines"] += 1
                remaining = MOUNT_LIMIT - row["observed_bytes"]
                hashed.update(raw[:remaining])
                row["observed_bytes"] += min(len(raw), remaining)
                if not raw.endswith(b"\n") and len(raw) == min(LINE_LIMIT, remaining):
                    row["status"] = "output_limit"
                    raise ValueError("Mount stream exceeds bound")
                line = raw.decode("utf-8")
                parsed = mount_record(line)
                if parsed is None:
                    raise ValueError("Malformed mount line")
                if parsed["mount_id"] == wanted:
                    selected.append((line, parsed))
        stage = "match_mount"
        info = os.fstat(fd)
        row["identity_after"] = identity(info)
        if len(selected) != 1 or row["identity_after"] != row["identity_before"]:
            raise ValueError("Mount identity changed or is ambiguous")
        line, parsed = selected[0]
        if parsed["major_minor"] != f"{os.major(info.st_dev)}:{os.minor(info.st_dev)}":
            raise ValueError("Mount device differs from held parent")
        row.update(status="ok", selected_line=line, mount=parsed)
    except OSError as error:
        row["failure"] = failure(stage, str(PARENT), error, row["identity_before"])
    except (ValueError, UnicodeError):
        if row["status"] != "output_limit":
            row["status"] = "invalid"
        row["failure"] = failure(stage, str(PARENT), None, row["identity_before"])
    finally:
        row["observed_sha256"] = hashed.hexdigest()
        if fd is not None:
            os.close(fd)
    return row


def projected_settings(text: str) -> str:
    return "".join(
        line for line in text.splitlines(keepends=True) if line.partition("=")[0].strip() in CGROUP_FIELDS
    )


def parsed_settings(text: str, status: str) -> dict[str, str | None]:
    fields: dict[str, str | None] = dict.fromkeys(CGROUP_FIELDS)
    seen: set[str] = set()
    if status != "ok":
        return fields
    for line in text.splitlines():
        key, separator, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if key in fields:
            fields[key] = value if separator and value and key not in seen and "#" not in value else None
            seen.add(key)
    return fields


def link_destination(parent: Path, target: str) -> Path:
    if (
        not target
        or len(target.encode()) > 1024
        or any(part in {".", ".."} for part in target.split("/"))
        or any(ord(char) < 32 or ord(char) == 127 for char in target)
    ):
        raise ValueError("Unsafe observed link target")
    return parent / target


def cgroup_observation() -> dict[str, Any]:
    row: dict[str, Any] = {
        "path": str(CGROUP),
        "basis": BASIS,
        "observed_utc": timestamp(),
        "status": "error",
        "components": [],
        "resolved_path": None,
        "failure": None,
        "stdout": "",
        "stdout_sha256": digest(b""),
        "observed_bytes": 0,
        "observed_sha256": digest(b""),
        "fields": dict.fromkeys(CGROUP_FIELDS),
    }
    parent = None
    witnesses: list[tuple[int, str, dict[str, Any]]] = []
    pending = list(CGROUP.parts[1:])
    resolved = Path("/")
    links: set[tuple[int, int]] = set()
    stage, component, before = "open_root", "/", None
    try:
        parent = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        root = os.fstat(parent)
        if root.st_uid != 0 or root.st_mode & 0o022:
            raise ValueError("Untrusted root")
        while pending:
            part = pending.pop(0)
            component = str(resolved / part)
            stage = "lstat_component"
            before = None
            before = identity(os.stat(part, dir_fd=parent, follow_symlinks=False))
            link = stat.S_ISLNK(before["mode"])
            stage = "trust_component"
            if before["uid"] != 0 or (not link and before["mode"] & 0o022):
                raise ValueError("Untrusted configured component")
            if len(witnesses) >= COMPONENT_LIMIT:
                raise ValueError("Component bound exceeded")
            entry = {"path": component, "before": before, "after": None, "link_target": None}
            row["components"].append(entry)
            witnesses.append((os.dup(parent), part, entry))
            if link:
                stage = "readlink_component"
                target = os.readlink(part, dir_fd=parent)
                entry["link_target"] = target
                current = (before["device"], before["inode"])
                if current in links or len(links) >= LINK_LIMIT:
                    raise ValueError("Link cycle or bound exceeded")
                links.add(current)
                destination = link_destination(resolved, target)
                if (
                    identity(os.stat(part, dir_fd=parent, follow_symlinks=False)) != before
                    or os.readlink(part, dir_fd=parent) != target
                ):
                    raise ValueError("Link changed during observation")
                pending = list(destination.parts[1:]) + pending
                if not pending:
                    raise ValueError("Configured target is not regular")
                restarted = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
                os.close(parent)
                parent = restarted
                resolved = Path("/")
                continue
            if pending:
                stage = "open_directory"
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                if identity(os.fstat(child)) != before:
                    os.close(child)
                    raise ValueError("Directory identity changed")
                os.close(parent)
                parent = child
                resolved = Path(component)
                continue
            stage = "open_file"
            if not stat.S_ISREG(before["mode"]):
                raise ValueError("Configured target is not regular")
            fd = os.open(part, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
            with os.fdopen(fd, "rb") as source:
                info = os.fstat(source.fileno())
                if identity(info) != before or info.st_nlink != 1:
                    raise ValueError("File identity changed or is linked")
                stage = "read_file"
                raw = source.read(FILE_LIMIT + 1)
                row.update(observed_bytes=min(len(raw), FILE_LIMIT), observed_sha256=digest(raw[:FILE_LIMIT]))
                if len(raw) > FILE_LIMIT:
                    row["status"] = "output_limit"
                    raise ValueError("Configuration exceeds bound")
                if identity(os.fstat(source.fileno())) != before:
                    raise ValueError("File changed while reading")
            text = raw.decode("utf-8")
            selected = projected_settings(text)
            if not text.endswith("\n") or any(ord(char) < 32 and char not in "\n\r\t" for char in selected):
                raise ValueError("Malformed configuration output")
            if len(selected.encode()) > OUTPUT_LIMIT:
                row["status"] = "output_limit"
                raise ValueError("Selected output exceeds bound")
            stage = "verify_components"
            final_path = component
            for held, name, witness in witnesses:
                component, before = witness["path"], witness["before"]
                after = identity(os.stat(name, dir_fd=held, follow_symlinks=False))
                witness["after"] = after
                if after != witness["before"] or (
                    witness["link_target"] is not None
                    and os.readlink(name, dir_fd=held) != witness["link_target"]
                ):
                    component, before = witness["path"], witness["before"]
                    raise ValueError("Configured chain changed")
            row.update(
                status="ok",
                resolved_path=final_path,
                stdout=selected,
                stdout_sha256=digest(selected.encode()),
                fields=parsed_settings(selected, "ok"),
            )
        return row
    except OSError as error:
        row["failure"] = failure(stage, component, error, before)
    except (ValueError, UnicodeError):
        if row["status"] != "output_limit":
            row["status"] = "invalid"
        row["failure"] = failure(stage, component, None, before)
    finally:
        if parent is not None:
            os.close(parent)
        for held, _, _ in witnesses:
            os.close(held)
    return row


def collect() -> dict[str, Any]:
    result: dict[str, Any] = {
        "schema_version": 3,
        "mode": MODE,
        "observed_utc": timestamp(),
        "identity": {
            "hostname": platform.node(),
            "uid": os.getuid(),
            "principal": pwd.getpwuid(os.getuid()).pw_name,
        },
        "quota": quota(),
        "parent_mount": mount_observation(),
        "cgroup_config": cgroup_observation(),
    }
    result.update({key: False for key in FLAGS})
    return result


def main() -> None:
    def expired(signum: int, frame: Any) -> None:
        raise DeadlineExpired("Follow-up deadline")

    signal.signal(signal.SIGALRM, expired)
    signal.alarm(HARD_SECONDS)
    try:
        encoded = json.dumps(collect())
        if len(encoded.encode()) > REPORT_LIMIT:
            raise ValueError("Follow-up report exceeds bound")
        print("\n" + BEGIN, flush=True)
        print(encoded, flush=True)
        print(END, flush=True)
    except DeadlineExpired:
        # Observation finally blocks already ran. SystemExit would flush a
        # blocked stdout again during interpreter shutdown, past this alarm.
        os._exit(70)
    except (OSError, ValueError, TimeoutError, subprocess.TimeoutExpired):
        # Even a fixed stderr diagnostic could block during shutdown. The local
        # transport reports a nonzero SSH exit without saving an incomplete frame.
        os._exit(71)
    finally:
        signal.alarm(0)


if __name__ == "__main__":
    main()
