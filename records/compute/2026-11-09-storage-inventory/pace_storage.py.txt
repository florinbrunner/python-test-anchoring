"""Standalone bounded storage metadata observation; compatible with Python 3.7+.

No file contents, cleanup, provisioning or authorization. Names are emitted only
for immediate scratch children and immediate tid-lab children.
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

MODE = "storage-inventory-v4"
BEGIN = "TEAM18_PACE_STORAGE_BEGIN_v4"
END = "TEAM18_PACE_STORAGE_END_v4"
ROOT = Path("/storage/ice1/6/2/fbrunner3")
MOUNT = Path("/storage/ice1")
HOME_PARENT = Path("/home/hice1/fbrunner3")
HOME_CANDIDATE = HOME_PARENT / "python-test-anchoring"
UID = 3030262
LFS_CANDIDATES = ("/usr/bin/lfs", "/bin/lfs", "/usr/sbin/lfs", "/sbin/lfs")
SQUEUE = "/opt/slurm/current/bin/squeue"
JOB_ARGS = ("--noheader", "--user=3030262", "--states=all", "--format=%i|%U|%T")
LIMITS = {
    "entries": 200000,
    "depth": 24,
    "directory_fds": 64,
    "groups": 64,
    "tid_lab_groups": 64,
    "emitted_tid_lab_groups": 20,
    "traversal_seconds": 80,
    "command_output_bytes": 4096,
    "command_seconds_total": 45,
    "hard_seconds": 155,
    "report_bytes": 131072,
    "job_rows": 100,
    "name_bytes": 255,
}
FLAGS = (
    "launch_authorized",
    "provisioning_authorized",
    "runtime_verified",
    "allocation_bound_verified",
    "containment_verified",
)
ISSUES = (
    "entry_limit",
    "depth_limit",
    "group_limit",
    "time_limit",
    "error",
    "race",
    "foreign_owner",
    "symlink",
    "mount",
    "special",
    "invalid_name",
    "hardlink",
    "shared_inode",
)
TIMESTAMP_LIMIT = 2**95  # Covers signed 64-bit seconds converted to nanoseconds.
IDENTITY = ("device", "inode", "uid", "gid", "mode", "nlink", "size", "blocks", "mtime_ns", "ctime_ns")


class DeadlineExpired(Exception):
    """Only main catches the hard alarm, including during output emission."""


class WalkStopped(Exception):
    """A cooperative traversal cap leaves incomplete totals unknown."""


def timestamp() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()  # noqa: UP017 -- remote Python 3.7+


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def identity(info: os.stat_result) -> dict[str, int]:
    if any(
        type(value) is not int or not -TIMESTAMP_LIMIT <= value < TIMESTAMP_LIMIT
        for value in (info.st_mtime_ns, info.st_ctime_ns)
    ):
        raise ValueError("Unsupported metadata timestamp")
    return {
        "device": info.st_dev,
        "inode": info.st_ino,
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": info.st_mode,
        "nlink": info.st_nlink,
        "size": info.st_size,
        "blocks": info.st_blocks,
        "mtime_ns": info.st_mtime_ns,
        "ctime_ns": info.st_ctime_ns,
    }


def safe_name(name: str) -> bool:
    try:
        return (
            bool(name)
            and name not in {".", ".."}
            and "/" not in name
            and len(name.encode("utf-8")) <= LIMITS["name_bytes"]
            and not any(ord(c) < 32 or ord(c) == 127 for c in name)
        )
    except UnicodeError:
        return False


def mount_id(fd: int) -> int:
    # Kernel descriptor metadata only; never a pathname in the traversed tree.
    with open("/proc/self/fdinfo/" + str(fd), "rb") as stream:
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise ValueError("Descriptor metadata exceeded bound")
    matches = re.findall(rb"^mnt_id:\s*([0-9]+)$", raw, re.M)
    if len(matches) != 1:
        raise ValueError("Descriptor mount identity unavailable")
    return int(matches[0])


def open_chain(path: Path) -> list[tuple[int, str, dict[str, int]]]:
    """Hold each exact no-follow ancestor so a later replacement is detectable."""
    chain: list[tuple[int, str, dict[str, int]]] = []
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        initial = identity(os.fstat(fd))
    except BaseException:
        os.close(fd)
        raise
    chain.append((fd, "", initial))
    try:
        for name in path.parts[1:]:
            parent = chain[-1][0]
            before = identity(os.stat(name, dir_fd=parent, follow_symlinks=False))
            if not stat.S_ISDIR(before["mode"]) or before["uid"] not in {0, UID} or before["mode"] & 0o022:
                raise ValueError("Untrusted directory ancestor")
            child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            chain.append((child, name, before))
            if identity(os.fstat(child)) != before:
                raise ValueError("Directory identity changed")
        if chain[-1][2]["uid"] != UID:
            raise ValueError("Unexpected root owner")
        return chain
    except BaseException:
        close_chain(chain)
        raise


def chain_unchanged(chain: list[tuple[int, str, dict[str, int]]]) -> bool:
    for index, (fd, name, before) in enumerate(chain):
        if identity(os.fstat(fd)) != before:
            return False
        if index and identity(os.stat(name, dir_fd=chain[index - 1][0], follow_symlinks=False)) != before:
            return False
    return True


def close_chain(chain: list[tuple[int, str, dict[str, int]]]) -> None:
    for fd, _, _ in reversed(chain):
        os.close(fd)


def counter() -> dict[str, Any]:
    return {
        "entries_seen": 0,
        "unique_inodes_seen": 0,
        "observed_allocated_bytes": 0,
        "observed_logical_bytes": 0,
        "complete_allocated_bytes": None,
        "complete_logical_bytes": None,
        "issues": dict.fromkeys(ISSUES, 0),
    }


class Inventory:
    def __init__(self, fd: int, root_info: dict[str, int]) -> None:
        self.fd = fd
        self.root_info = root_info
        self.mount = mount_id(fd)
        self.deadline = time.monotonic() + LIMITS["traversal_seconds"]
        self.entries_considered = 0
        self.total = counter()
        self.groups: dict[str, dict[str, Any]] = {}
        self.tid: dict[str, dict[str, Any]] = {}
        # Each descriptor observation is charged once per scope. Group totals
        # can overlap through hardlinks and must never be summed as free space.
        self.seen: dict[tuple[int, int], dict[str, Any]] = {}
        self.scopes: dict[int, set[tuple[int, int]]] = {}

    def issue(self, key: str, scopes: list[dict[str, Any]]) -> None:
        for scope in scopes:
            scope["issues"][key] += 1

    def check(self, scopes: list[dict[str, Any]]) -> None:
        if time.monotonic() >= self.deadline:
            self.issue("time_limit", scopes)
            raise WalkStopped()
        if self.entries_considered >= LIMITS["entries"]:
            self.issue("entry_limit", scopes)
            raise WalkStopped()

    def account(self, info: dict[str, int], scopes: list[dict[str, Any]]) -> None:
        key = (info["device"], info["inode"])
        old = self.seen.get(key)
        if old is None:
            self.seen[key] = {"identity": info, "scopes": []}
            old = self.seen[key]
        elif old["identity"] != info:
            self.issue("race", scopes)
            self.issue("race", [s for s in old["scopes"] if s not in scopes])
        for scope in scopes:
            scope["entries_seen"] += 1
            scope_seen = self.scopes.setdefault(id(scope), set())
            if key not in scope_seen:
                scope_seen.add(key)
                scope["unique_inodes_seen"] += 1
                # Use the first observed identity consistently across scopes.
                # A later size/identity change already marks all affected totals
                # incomplete; it must not inflate one group beyond the root.
                scope["observed_allocated_bytes"] += old["identity"]["blocks"] * 512
                scope["observed_logical_bytes"] += old["identity"]["size"]
                old["scopes"].append(scope)
        if stat.S_ISREG(info["mode"]) and info["nlink"] > 1:
            self.issue("hardlink", scopes)
            peers = [s for s in old["scopes"] if s is not self.total]
            primary = [s for s in peers if s in self.groups.values()]
            secondary = [s for s in peers if s in self.tid.values()]
            if len(primary) > 1 or len(secondary) > 1:
                for scope in [self.total, *peers]:
                    scope["issues"]["shared_inode"] += 1

    def group(
        self, name: str, info: dict[str, int], tid: bool, scopes: list[dict[str, Any]]
    ) -> dict[str, Any]:
        groups = self.tid if tid else self.groups
        maximum = LIMITS["tid_lab_groups"] if tid else LIMITS["groups"]
        if len(groups) >= maximum:
            self.issue("group_limit", scopes)
            raise WalkStopped()
        result = {"name": name, "identity": info, **counter()}
        groups[name] = result
        return result

    def walk(self, fd: int, depth: int, scopes: list[dict[str, Any]], in_tid: bool = False) -> None:
        before = identity(os.fstat(fd))
        with os.scandir(fd) as entries:
            while True:
                # Check before requesting another directory entry. At an exact
                # cap we cannot prove exhaustion, so totals remain incomplete.
                self.check(scopes)
                try:
                    entry = next(entries)
                except StopIteration:
                    break
                self.entries_considered += 1
                name = entry.name
                if not safe_name(name):
                    self.issue("invalid_name", scopes)
                    continue
                child_scopes = list(scopes)
                try:
                    info = identity(os.stat(name, dir_fd=fd, follow_symlinks=False))
                    if depth == 0:
                        child_scopes.append(self.group(name, info, False, scopes))
                    elif depth == 1 and in_tid:
                        child_scopes.append(self.group(name, info, True, scopes))
                    if info["device"] != self.root_info["device"]:
                        self.issue("mount", child_scopes)
                        continue
                    # O_PATH observes metadata without reading contents, following
                    # links or opening devices/FIFOs for I/O. Mount IDs also catch
                    # same-filesystem bind mounts of regular files.
                    if not hasattr(os, "O_PATH"):
                        raise ValueError("Metadata-only descriptor unavailable")
                    observed = os.open(name, os.O_PATH | os.O_NOFOLLOW, dir_fd=fd)
                    try:
                        if identity(os.fstat(observed)) != info:
                            self.issue("race", child_scopes)
                            continue
                        if mount_id(observed) != self.mount:
                            self.issue("mount", child_scopes)
                            continue
                    finally:
                        os.close(observed)
                    self.account(info, child_scopes)
                    if info["uid"] != UID:
                        self.issue("foreign_owner", child_scopes)
                        continue
                    if stat.S_ISLNK(info["mode"]):
                        self.issue("symlink", child_scopes)
                        continue
                    if stat.S_ISDIR(info["mode"]):
                        if depth + 1 >= LIMITS["depth"]:
                            self.issue("depth_limit", child_scopes)
                            continue
                        child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                        try:
                            if identity(os.fstat(child)) != info:
                                self.issue("race", child_scopes)
                            elif mount_id(child) != self.mount:
                                self.issue("mount", child_scopes)
                            else:
                                self.walk(
                                    child,
                                    depth + 1,
                                    child_scopes,
                                    in_tid or (depth == 0 and name == "tid-lab"),
                                )
                        finally:
                            os.close(child)
                    elif not stat.S_ISREG(info["mode"]):
                        self.issue("special", child_scopes)
                    if identity(os.stat(name, dir_fd=fd, follow_symlinks=False)) != info:
                        self.issue("race", child_scopes)
                except (OSError, ValueError):
                    self.issue("error", child_scopes)
        if identity(os.fstat(fd)) != before:
            self.issue("race", scopes)

    def finish(self) -> None:
        # Hardlinks and symlinks are counted as inodes, not followed. They alone
        # do not hide metadata, but their bytes are never a reclaimable estimate.
        incomplete = set(ISSUES) - {"hardlink", "shared_inode", "symlink"}
        for scope in [self.total, *self.groups.values(), *self.tid.values()]:
            if not any(scope["issues"][key] for key in incomplete):
                scope["complete_allocated_bytes"] = scope["observed_allocated_bytes"]
                scope["complete_logical_bytes"] = scope["observed_logical_bytes"]


def storage() -> dict[str, Any]:
    row: dict[str, Any] = {
        "root": str(ROOT),
        "started_utc": timestamp(),
        "finished_utc": "",
        "status": "unavailable",
        "root_before": None,
        "root_after": None,
        **counter(),
        "entries_considered": 0,
        "groups": [],
        "tid_lab_groups": [],
        "tid_lab_groups_omitted": 0,
        "snapshot_atomic": False,
        "group_totals_additive": False,
    }
    chain: list[tuple[int, str, dict[str, int]]] = []
    inventory = None
    try:
        chain = open_chain(ROOT)
        row["root_before"] = chain[-1][2]
        inventory = Inventory(chain[-1][0], chain[-1][2])
        inventory.account(chain[-1][2], [inventory.total])
        try:
            inventory.walk(chain[-1][0], 0, [inventory.total])
        except WalkStopped:
            pass
        if not chain_unchanged(chain):
            inventory.issue("race", [inventory.total, *inventory.groups.values(), *inventory.tid.values()])
        row["root_after"] = identity(os.fstat(chain[-1][0]))
    except (OSError, ValueError):
        if inventory is not None:
            inventory.issue("error", [inventory.total, *inventory.groups.values(), *inventory.tid.values()])
        else:
            row["issues"]["error"] += 1
    finally:
        close_chain(chain)
        if inventory is not None:
            inventory.finish()
            row.update(inventory.total)
            row["entries_considered"] = inventory.entries_considered
            row["groups"] = list(inventory.groups.values())
            ranked = sorted(inventory.tid.values(), key=lambda x: (-x["observed_allocated_bytes"], x["name"]))
            row["tid_lab_groups"] = ranked[: LIMITS["emitted_tid_lab_groups"]]
            row["tid_lab_groups_omitted"] = max(0, len(ranked) - len(row["tid_lab_groups"]))
            row["status"] = "complete" if row["complete_allocated_bytes"] is not None else "partial"
        row["finished_utc"] = timestamp()
    return row


def home_metadata() -> dict[str, Any]:
    row: dict[str, Any] = {
        "parent_path": str(HOME_PARENT),
        "candidate_path": str(HOME_CANDIDATE),
        "status": "unavailable",
        "parent": None,
        "candidate": None,
        "candidate_exists": None,
        "native_quota": "unknown",
    }
    chain: list[tuple[int, str, dict[str, int]]] = []
    try:
        chain = open_chain(HOME_PARENT)
        row["parent"] = chain[-1][2]
        try:
            row["candidate"] = identity(
                os.stat(HOME_CANDIDATE.name, dir_fd=chain[-1][0], follow_symlinks=False)
            )
            row["candidate_exists"] = True
        except FileNotFoundError:
            row["candidate_exists"] = False
        row["status"] = "ok" if chain_unchanged(chain) else "race"
    except (OSError, ValueError):
        pass
    finally:
        close_chain(chain)
    return row


def trusted_tool(path: str) -> dict[str, Any]:
    row: dict[str, Any] = {"path": path, "resolved": None, "identity": None, "trusted": False}
    try:
        candidate = Path(path)
        resolved = candidate.resolve(strict=True)
        info = identity(resolved.stat())
        row.update(resolved=str(resolved), identity=info)
        row["trusted"] = (
            stat.S_ISREG(info["mode"])
            and bool(info["mode"] & 0o111)
            and all(
                p.stat().st_uid == 0 and not p.stat().st_mode & 0o022
                for p in dict.fromkeys((resolved, *resolved.parents, *candidate.parents))
            )
        )
    except (OSError, RuntimeError, ValueError):
        pass
    return row


def command(argv: list[str], seconds: int) -> dict[str, Any]:
    row: dict[str, Any] = {
        "argv": argv,
        "timeout_seconds": seconds,
        "status": "unavailable",
        "exit": None,
        "stdout": "",
        "stdout_sha256": digest(b""),
        "retained_bytes": 0,
        "started_utc": timestamp(),
        "finished_utc": "",
    }
    process = None
    output = bytearray()
    try:
        if not argv or not hasattr(os, "waitid") or not trusted_tool(argv[0])["trusted"]:
            return row
        process = subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "PYTHONDONTWRITEBYTECODE": "1"},
        )
        assert process.stdout is not None
        deadline = time.monotonic() + seconds
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    row["status"] = "timeout"
                    break
                if not selector.select(min(0.2, remaining)):
                    continue
                raw = os.read(
                    process.stdout.fileno(), min(4096, LIMITS["command_output_bytes"] + 1 - len(output))
                )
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
                if len(output) > LIMITS["command_output_bytes"]:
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
        raw = bytes(output[: LIMITS["command_output_bytes"]])
        try:
            text = raw.decode("utf-8")
            if any(ord(c) < 32 and c not in "\n\r\t" or ord(c) == 127 for c in text):
                raise ValueError("Invalid command text")
            row["stdout"] = text
        except (UnicodeError, ValueError):
            row["status"] = "invalid"
        row.update(
            stdout_sha256=digest(row["stdout"].encode()),
            retained_bytes=len(row["stdout"].encode()),
            finished_utc=timestamp(),
        )
    return row


def native_quota(root: dict[str, Any]) -> dict[str, Any]:
    tools = [trusted_tool(path) for path in LFS_CANDIDATES]
    selected = next((row["path"] for row in tools if row["trusted"]), None)
    before, after = root["root_before"], root["root_after"]
    gid = before["gid"] if before is not None and before == after else None
    row = {
        "tools": tools,
        "selected": selected,
        "root_gid": gid,
        "version": command([selected, "--version"] if selected else [], 5),
        "user": command([selected, "quota", "-u", str(UID), str(MOUNT)] if selected else [], 15),
        "root_group": command(
            [selected, "quota", "-g", str(gid), str(MOUNT)] if selected and gid is not None else [], 15
        ),
        "project_quota": "unknown",
        "pool_quota": "unknown",
        "all_applicable_limits_known": False,
    }
    return row


def own_jobs() -> dict[str, Any]:
    result = command([SQUEUE, *JOB_ARGS], 10)
    rows: list[dict[str, Any]] = []
    possible = None
    if result["status"] == "ok":
        for line in result["stdout"].splitlines():
            parts = line.strip().split("|")
            if (
                len(parts) != 3
                or re.fullmatch(r"[0-9][0-9_+\[\],%-]{0,99}", parts[0]) is None
                or parts[1] != str(UID)
                or re.fullmatch(r"[A-Z_]{1,40}", parts[2]) is None
                or len(rows) >= LIMITS["job_rows"]
            ):
                result.update(status="invalid", stdout="", stdout_sha256=digest(b""), retained_bytes=0)
                rows = []
                break
            rows.append({"job_id": parts[0], "uid": UID, "state": parts[2]})
        else:
            possible = any(
                row["state"]
                not in {
                    "COMPLETED",
                    "CANCELLED",
                    "FAILED",
                    "TIMEOUT",
                    "NODE_FAIL",
                    "OUT_OF_MEMORY",
                    "PREEMPTED",
                    "BOOT_FAIL",
                    "DEADLINE",
                }
                for row in rows
            )
    else:
        # Partial output cannot establish own-UID provenance for every row.
        result.update(stdout="", stdout_sha256=digest(b""), retained_bytes=0)
    return {"command": result, "rows": rows, "possible_active_consumers": possible, "scope_complete": False}


def collect() -> dict[str, Any]:
    if platform.system() != "Linux" or os.getuid() != UID or pwd.getpwuid(UID).pw_name != "fbrunner3":
        raise ValueError("Unexpected storage observation platform or identity")
    root = storage()
    return {
        "schema_version": 4,
        "mode": MODE,
        "observed_utc": timestamp(),
        "identity": {"hostname": platform.node(), "uid": UID, "principal": "fbrunner3"},
        "limits": LIMITS,
        "storage": root,
        "home": home_metadata(),
        "native_quota": native_quota(root),
        "own_jobs": own_jobs(),
        **dict.fromkeys(FLAGS, False),
    }


def main() -> None:
    def expired(signum: int, frame: Any) -> None:
        raise DeadlineExpired()

    signal.signal(signal.SIGALRM, expired)
    signal.alarm(LIMITS["hard_seconds"])
    try:
        encoded = json.dumps(collect())
        if len(encoded.encode()) > LIMITS["report_bytes"]:
            raise ValueError("Storage report exceeds bound")
        print("\n" + BEGIN, flush=True)
        print(encoded, flush=True)
        print(END, flush=True)
    except DeadlineExpired:
        os._exit(70)
    except (OSError, ValueError, TimeoutError, subprocess.TimeoutExpired):
        os._exit(71)
    finally:
        signal.alarm(0)


if __name__ == "__main__":
    main()
