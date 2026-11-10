"""Fixed, bounded soccer recipe snapshot; never import inspected code or delete files."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import pwd
import signal
import stat
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from scripts.slurm import pace_storage as base
elif "_team18_storage_base" in sys.modules:
    base = sys.modules["_team18_storage_base"]
else:
    from scripts.slurm import pace_storage as base

MODE = "source-snapshot-v6"
BEGIN = "TEAM18_PACE_SOURCE_SNAPSHOT_BEGIN_v6"
END = "TEAM18_PACE_SOURCE_SNAPSHOT_END_v6"
ROOT_NAMES = (
    "soccer-twos-starter-main",
    "ray_results_deprecated",
    "soccer-twos-deprecated",
    "soccer-twos-florin",
)
ROOTS = tuple(base.ROOT / name for name in ROOT_NAMES)
SOURCE_DIRS = frozenset(
    (
        "FLORIN_AGENT",
        "FLORIN_AGENT_BEST",
        "FLORIN_AGENT_SUBMISSION",
        "FLORIN_AGENT_SIMPLE",
        "ceia_baseline_agent",
        "pace_project",
        "pace_scripts",
        "scripts",
        "configs",
        "tests",
        "test",
        "example_player_agent",
        "example_team_agent",
        "submission",
    )
)
EXCLUDED = frozenset(
    (
        ".git",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "__pycache__",
        ".cache",
        "cache",
        "caches",
        ".venv",
        "venv",
        "env",
        "envs",
        "environments",
        "logs",
        "log",
        "outputs",
        "output",
        "results",
        "report_artifacts",
        "corl_2026_template_cameraready",
    )
)
SOURCE_SUFFIXES = (".py", ".sh", ".sbatch", ".batch", ".yaml", ".yml", ".toml", ".ini", ".cfg")
LOCK_NAMES = frozenset(
    (
        "uv.lock",
        "poetry.lock",
        "Pipfile",
        "Pipfile.lock",
        "environment.txt",
        "conda-explicit.txt",
        "pip-freeze.txt",
        "pip_freeze.txt",
    )
)
LIMITS = {
    "entries": 40000,
    "depth": 16,
    "trial_depth": 6,
    "path_bytes": 512,
    "source_files": 1024,
    "trial_files": 128,
    "file_bytes": 262144,
    "source_bytes": 4194304,
    "trial_bytes": 1048576,
    "traversal_seconds": 90,
    "hard_seconds": 150,
    "report_bytes": 8388608,
    "stream_bytes": 12582912,
}
ISSUES = (
    "error",
    "race",
    "symlink",
    "mount",
    "owner",
    "special",
    "hardlink",
    "name",
    "depth",
    "entries",
    "time",
    "file_size",
    "file_count",
    "byte_budget",
)


def safe_path(path: str) -> bool:
    try:
        return (
            isinstance(path, str)
            and len(path.encode("utf-8")) <= LIMITS["path_bytes"]
            and all(base.safe_name(p) for p in path.split("/"))
        )
    except UnicodeError:
        return False


def excluded(name: str) -> bool:
    lowered = name.lower()
    return lowered in EXCLUDED or lowered.startswith(("checkpoint", "."))


def source_file(path: str) -> bool:
    parts = path.split("/")
    if (
        not safe_path(path)
        or len(parts) > LIMITS["depth"]
        or any(excluded(p) or p == "ray_results" for p in parts[:-1])
    ):
        return False
    if len(parts) > 1 and parts[0] not in SOURCE_DIRS:
        return False
    name = parts[-1]
    return (
        name.endswith(SOURCE_SUFFIXES)
        or name in LOCK_NAMES
        or name.startswith("requirements")
        and name.endswith((".txt", ".in", ".lock"))
        or "configs" in parts[:-1]
        and name.endswith(".json")
    ) and not excluded(name)


def trial_file(root: str, path: str) -> bool:
    parts = path.split("/")
    if not safe_path(path) or parts[-1] != "params.json" or len(parts) > LIMITS["trial_depth"]:
        return False
    if any(excluded(p) for p in parts[:-1]):
        return False
    return (
        root == "ray_results_deprecated"
        or parts[0] == "ray_results"
        or len(parts) > 2
        and parts[0] in SOURCE_DIRS
        and parts[1] == "ray_results"
    )


def directory_allowed(root: str, path: str) -> bool:
    parts = path.split("/")
    if not safe_path(path) or any(excluded(p) for p in parts):
        return False
    if root == "ray_results_deprecated":
        return True
    if parts[0] == "ray_results":
        return True
    if parts[0] not in SOURCE_DIRS:
        return False
    if "ray_results" in parts:
        return len(parts) > 1 and parts[1] == "ray_results"
    return True


def category(root: str, path: str) -> str | None:
    if trial_file(root, path):
        return "trial"
    if root != "ray_results_deprecated" and source_file(path):
        return "source"
    return None


def budget() -> dict[str, Any]:
    return {
        "deadline": time.monotonic() + LIMITS["traversal_seconds"],
        "entries": 0,
        "source_files": 0,
        "trial_files": 0,
        "source_bytes": 0,
        "trial_bytes": 0,
    }


class Snapshot:
    def __init__(
        self, name: str, shared: dict[str, Any], row: dict[str, Any], mount: int, device: int
    ) -> None:
        self.name, self.shared, self.row, self.mount, self.device = name, shared, row, mount, device

    def issue(self, name: str) -> None:
        self.row["issues"][name] += 1

    def check(self) -> None:
        if time.monotonic() >= self.shared["deadline"]:
            self.issue("time")
            raise base.WalkStopped()
        if self.shared["entries"] >= LIMITS["entries"]:
            self.issue("entries")
            raise base.WalkStopped()

    def read_file(self, fd: int, name: str, path: str, info: dict[str, int], kind: str) -> None:
        if info["nlink"] != 1:
            self.issue("hardlink")
            return
        if info["size"] > LIMITS["file_bytes"]:
            self.issue("file_size")
            return
        if self.shared[kind + "_files"] >= LIMITS[kind + "_files"]:
            self.issue("file_count")
            return
        if self.shared[kind + "_bytes"] + info["size"] > LIMITS[kind + "_bytes"]:
            self.issue("byte_budget")
            return
        child = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            if base.identity(os.fstat(child)) != info or base.mount_id(child) != self.mount:
                self.issue("race")
                return
            data = bytearray()
            while True:
                self.check()
                chunk = os.read(child, min(65536, LIMITS["file_bytes"] + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
                if len(data) > info["size"]:
                    self.issue("race")
                    return
            if (
                len(data) != info["size"]
                or base.identity(os.fstat(child)) != info
                or base.identity(os.stat(name, dir_fd=fd, follow_symlinks=False)) != info
            ):
                self.issue("race")
                return
            raw = bytes(data)
            self.row["files"].append(
                {
                    "path": path,
                    "kind": kind,
                    "identity": info,
                    "bytes": len(raw),
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "content_base64": base64.b64encode(raw).decode("ascii"),
                }
            )
            self.shared[kind + "_files"] += 1
            self.shared[kind + "_bytes"] += len(raw)
        finally:
            os.close(child)

    def walk(self, fd: int, prefix: str = "") -> None:
        before = base.identity(os.fstat(fd))
        with os.scandir(fd) as entries:
            while True:
                self.check()
                try:
                    entry = next(entries)
                except StopIteration:
                    break
                self.shared["entries"] += 1
                self.row["entries"] += 1
                path = prefix + entry.name
                if not safe_path(path):
                    self.issue("name")
                    continue
                kind = category(self.name, path)
                descend = directory_allowed(self.name, path)
                # Excluded objects are not opened, statted or followed.
                if kind is None and not descend:
                    self.row["excluded_entries"] += 1
                    continue
                try:
                    info = base.identity(os.stat(entry.name, dir_fd=fd, follow_symlinks=False))
                    if stat.S_ISLNK(info["mode"]):
                        self.issue("symlink")
                        continue
                    if not (stat.S_ISREG(info["mode"]) or stat.S_ISDIR(info["mode"])):
                        self.issue("special")
                        continue
                    if info["uid"] != base.UID or info["mode"] & 0o022:
                        self.issue("owner")
                        continue
                    if info["device"] != self.device:
                        self.issue("mount")
                        continue
                    if not hasattr(os, "O_PATH"):
                        raise ValueError("Metadata-only descriptor unavailable")
                    observed = os.open(entry.name, os.O_PATH | os.O_NOFOLLOW, dir_fd=fd)
                    try:
                        if base.identity(os.fstat(observed)) != info:
                            self.issue("race")
                            continue
                        if base.mount_id(observed) != self.mount:
                            self.issue("mount")
                            continue
                    finally:
                        os.close(observed)
                    if stat.S_ISREG(info["mode"]):
                        if kind is not None:
                            self.read_file(fd, entry.name, path, info, kind)
                    elif descend:
                        trial = self.name == "ray_results_deprecated" or "ray_results" in path.split("/")
                        if len(path.split("/")) >= LIMITS["trial_depth" if trial else "depth"]:
                            self.issue("depth")
                            continue
                        child = os.open(entry.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                        try:
                            if base.identity(os.fstat(child)) != info or base.mount_id(child) != self.mount:
                                self.issue("race")
                            else:
                                self.walk(child, path + "/")
                        finally:
                            os.close(child)
                    else:
                        self.issue("depth")
                except (OSError, ValueError):
                    self.issue("error")
        if base.identity(os.fstat(fd)) != before:
            self.issue("race")


def directory(root: Path, shared: dict[str, Any]) -> dict[str, Any]:
    row: dict[str, Any] = {
        "root": str(root),
        "status": "unavailable",
        "before": None,
        "after": None,
        "entries": 0,
        "excluded_entries": 0,
        "issues": dict.fromkeys(ISSUES, 0),
        "files": [],
    }
    chain: list[tuple[int, str, dict[str, int]]] = []
    try:
        chain = base.open_chain(root)
        fd, _, info = chain[-1]
        row["before"] = info
        mount = base.mount_id(fd)
        if info["device"] != chain[-2][2]["device"] or mount != base.mount_id(chain[-2][0]):
            row["issues"]["mount"] += 1
        else:
            Snapshot(root.name, shared, row, mount, info["device"]).walk(fd)
        row["after"] = base.identity(os.fstat(fd))
        if not base.chain_unchanged(chain):
            row["issues"]["race"] += 1
    except base.WalkStopped:
        pass
    except (OSError, ValueError):
        row["issues"]["error"] += 1
    finally:
        if chain and row["after"] is None:
            row["after"] = base.identity(os.fstat(chain[-1][0]))
        if chain and not base.chain_unchanged(chain):
            row["issues"]["race"] += 1
        base.close_chain(chain)
    if row["before"] is not None:
        row["status"] = "partial" if any(row["issues"].values()) else "complete"
    row["files"].sort(key=lambda x: x["path"])
    return row


def collect() -> dict[str, Any]:
    if (
        platform.system() != "Linux"
        or os.getuid() != base.UID
        or pwd.getpwuid(base.UID).pw_name != "fbrunner3"
    ):
        raise ValueError("Unexpected collection identity")
    shared = budget()
    return {
        "schema_version": 1,
        "mode": MODE,
        "observed_utc": base.timestamp(),
        "uid": base.UID,
        "limits": dict(LIMITS),
        "directories": [directory(root, shared) for root in ROOTS],
        "snapshot_atomic": False,
        "recreation_verified": False,
        "cleanup_authorized": False,
        **dict.fromkeys(base.FLAGS, False),
    }


def main() -> None:
    def expired(signum: int, frame: Any) -> None:
        # No unwinding: a blocked filesystem operation in finally must not
        # extend the hard deadline or flush a partial private frame.
        os._exit(70)

    signal.signal(signal.SIGALRM, expired)
    signal.alarm(LIMITS["hard_seconds"])
    try:
        encoded = json.dumps(collect())
        if len(encoded.encode()) > LIMITS["report_bytes"]:
            raise ValueError("Snapshot exceeds bound")
        print("\n" + BEGIN, flush=True)
        print(encoded, flush=True)
        print(END, flush=True)
    except base.DeadlineExpired:
        os._exit(70)
    except (OSError, ValueError):
        os._exit(71)
    finally:
        signal.alarm(0)


if __name__ == "__main__":
    main()
