"""Fixed-root soccer disposal payload; only the separate manual runner invokes it.

No global consumer proof is possible here. Admission requires a cooperative quiet
window: scheduler-visible own jobs and this login host's own processes are checked.
Ad hoc processes on other hosts and a writer starting later remain outside that
observation. Descriptor checks detect changes; they are not atomic conditional
unlink operations. Never retry an interrupted invocation automatically.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import pwd
import signal
import stat
import sys
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from scripts.slurm import pace_source_snapshot as source
    from scripts.slurm import pace_storage as base
elif "_team18_cleanup_source" in sys.modules:
    source = sys.modules["_team18_cleanup_source"]
    base = sys.modules["_team18_storage_base"]
else:
    from scripts.slurm import pace_source_snapshot as source
    from scripts.slurm import pace_storage as base

ROOTS = source.ROOTS
# Verified artifact identities, published in PR110 comments 6745473423 and
# 6745347886 respectively; these are content digests, not credentials.
RECOVERY_SHA256 = (
    "26bf9a148288dbb131e8a311a5f536afee7abcaba028057fc5de152cfee4c7bc"  # pragma: allowlist secret
)
SNAPSHOT_SHA256 = (
    "f298f07bab471d53ab42c6b5b3052f7be04e28df1dd087c76bf20019b3959aac"  # pragma: allowlist secret
)
PREFIX = "TEAM18_SOCCER_CLEANUP_EVENT "
ATTESTED_MODE = "cleanup-owner-attested"
CONSUMER_PROBES = {"cmdline_read", "cwd_stat", "root_stat", "exe_stat", "fd_scan", "fd_stat", "maps_read"}
LIMITS = {
    "entries": 40000,
    "depth": 24,
    "path_bytes": 1024,
    "processes": 8192,
    "own_processes": 128,
    "fds": 8192,
    "maps_bytes": 1048576,
    "permission_denials": 64,
    "admission_seconds": 150,
    "hard_seconds": 360,
}
STABLE = ("device", "inode", "uid", "gid", "mode")


class Refused(ValueError):
    """An admission or mutation invariant did not hold."""


class ProcDenied(Refused):
    """A proc permission denial with bounded, non-content diagnostic context."""

    def __init__(
        self, probe: str, stage: str, pid: int, uid_classified: bool, error: PermissionError
    ) -> None:
        super().__init__("proc_permission_denied")
        self.context = {
            "probe": probe,
            "snapshot_stage": stage,
            "pid": pid,
            "errno": error.errno if type(error.errno) is int and 0 < error.errno < 4096 else 0,
            "uid_classified": uid_classified,
        }


@contextmanager
def proc_probe(probe: str, stage: str, pid: int, uid_classified: bool) -> Iterator[None]:
    try:
        yield
    except PermissionError as error:
        raise ProcDenied(probe, stage, pid, uid_classified, error) from None


def stable(info: dict[str, int]) -> tuple[int, ...]:
    return tuple(info[k] for k in STABLE)


def key(info: dict[str, int]) -> tuple[int, int]:
    return info["device"], info["inode"]


def validate_plan(plan: dict[str, Any]) -> None:
    attested = plan.get("mode") == ATTESTED_MODE
    fields = {"mode", "operation", "recovery_sha256", "snapshot_sha256", "roots"}
    if attested:
        fields.add("owner_attested_idle")
    if (
        set(plan) != fields
        or plan["mode"] not in {"cleanup", "diagnose", ATTESTED_MODE}
        or attested
        and plan.get("owner_attested_idle") is not True
        or str(uuid.UUID(plan["operation"])) != plan["operation"]
        or plan["recovery_sha256"] != RECOVERY_SHA256
        or plan["snapshot_sha256"] != SNAPSHOT_SHA256
        or [row["root"] for row in plan["roots"]] != [str(p) for p in ROOTS]
    ):
        raise Refused("plan_binding")
    for row in plan["roots"]:
        if set(row) != {"root", "identity", "sources"} or set(row["identity"]) != set(base.IDENTITY):
            raise Refused("root_binding")
        if row["identity"]["uid"] != base.UID or not stat.S_ISDIR(row["identity"]["mode"]):
            raise Refused("root_owner")
        if len(row["sources"]) > source.LIMITS["source_files"]:
            raise Refused("source_limit")
        for path, expected in row["sources"].items():
            if (
                source.category(Path(row["root"]).name, path) != "source"
                or set(expected) != {"sha256", "bytes"}
                or len(expected["sha256"]) != 64
                or any(c not in "0123456789abcdef" for c in expected["sha256"])
                or type(expected["bytes"]) is not int
                or not 0 <= expected["bytes"] <= source.LIMITS["file_bytes"]
            ):
                raise Refused("source_binding")


def queue_clear() -> dict[str, Any]:
    result = base.own_jobs()
    if result["command"]["status"] != "ok" or result["rows"]:
        raise Refused("own_queue_not_empty_or_unknown")
    return result["command"]


def read_proc(path: Path, maximum: int) -> bytes:
    with path.open("rb") as stream:
        raw = stream.read(maximum + 1)
    if len(raw) > maximum:
        raise Refused("proc_output_limit")
    return raw


def own_processes(check: Callable[[], None], stage: str = "before_snapshot") -> dict[int, bytes]:
    result = {}
    with proc_probe("proc_scan", stage, 0, False), os.scandir("/proc") as entries:
        for count, entry in enumerate(entries):
            check()
            if count >= LIMITS["processes"]:
                raise Refused("proc_entry_limit")
            if not entry.name.isdecimal():
                continue
            pid = int(entry.name)
            if not 0 < pid < 2147483648:
                raise Refused("proc_pid_invalid")
            if pid == os.getpid():
                continue  # This payload necessarily holds the admitted directories.
            path = Path("/proc") / entry.name
            try:
                with proc_probe("status_read", stage, pid, False):
                    status = read_proc(path / "status", 16384)
                ids = [line.split()[1:] for line in status.splitlines() if line.startswith(b"Uid:")]
                if len(ids) != 1 or len(ids[0]) != 4 or not all(x.isdigit() for x in ids[0]):
                    raise Refused("proc_uid_invalid")
                if str(base.UID).encode() not in ids[0]:
                    continue
                with proc_probe("stat_read", stage, pid, True):
                    raw = read_proc(path / "stat", 8192)
                fields = raw[raw.rfind(b") ") + 2 :].split()
                if len(fields) < 20 or not fields[19].isdigit():
                    raise Refused("proc_identity_invalid")
                result[pid] = fields[19]
                if len(result) > LIMITS["own_processes"]:
                    raise Refused("own_proc_limit")
            except FileNotFoundError:
                # A disappearing unrelated PID cannot hold a live descriptor.
                continue
    return result


def consumers_clear(
    inodes: set[tuple[int, int]],
    check: Callable[[], None],
    *,
    owner_attested_idle: bool = False,
    permission_denials: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    denials = permission_denials if permission_denials is not None else []
    if denials or type(owner_attested_idle) is not bool:
        raise Refused("consumer_policy_invalid")

    @contextmanager
    def observed(probe: str, pid: int) -> Iterator[None]:
        try:
            with proc_probe(probe, "consumers", pid, True):
                yield
        except ProcDenied as error:
            if not owner_attested_idle:
                raise
            if len(denials) >= LIMITS["permission_denials"]:
                raise Refused("proc_denial_limit") from None
            denials.append(error.context)

    before = own_processes(check)
    fds = 0
    for pid in before:
        check()
        path = Path("/proc") / str(pid)
        command = None
        with observed("cmdline_read", pid):
            command = read_proc(path / "cmdline", 65536)
        if command is not None and any(str(root).encode() in command for root in ROOTS):
            raise Refused("login_command_consumer")
        for name in ("cwd", "root", "exe"):
            info = None
            with observed(name + "_stat", pid):
                info = (path / name).stat()
            if info is not None and (info.st_dev, info.st_ino) in inodes:
                raise Refused("login_process_consumer")
        with observed("fd_scan", pid), os.scandir(path / "fd") as entries:
            for entry in entries:
                check()
                fds += 1
                if fds > LIMITS["fds"]:
                    raise Refused("proc_fd_limit")
                info = None
                with observed("fd_stat", pid):
                    info = entry.stat(follow_symlinks=True)
                if info is not None and (info.st_dev, info.st_ino) in inodes:
                    raise Refused("login_fd_consumer")
        mappings = None
        with observed("maps_read", pid):
            mappings = read_proc(path / "maps", LIMITS["maps_bytes"])
        for line in mappings.splitlines() if mappings is not None else []:
            fields = line.split(None, 5)
            if len(fields) < 5:
                raise Refused("proc_maps_invalid")
            device = fields[3].split(b":")
            if len(device) != 2 or not fields[4].isdigit():
                raise Refused("proc_maps_invalid")
            inode = int(fields[4])
            if inode and (os.makedev(int(device[0], 16), int(device[1], 16)), inode) in inodes:
                raise Refused("login_mapping_consumer")
    if own_processes(check, "after_snapshot") != before:
        raise Refused("proc_set_changed")
    result: dict[str, Any] = {"own_processes": len(before), "fds": fds, "scope": "execution_login_host_only"}
    if owner_attested_idle:
        result.update(
            status="incomplete" if denials else "complete",
            policy="owner_attested_idle",
            permission_denials=denials,
        )
    return result


class Cleanup:
    def __init__(self, plan: dict[str, Any], emit: Callable[[dict[str, Any]], None]) -> None:
        validate_plan(plan)
        self.plan, self.emit = plan, emit
        self.deadline = time.monotonic() + LIMITS["admission_seconds"]
        self.chains: list[list[tuple[int, str, dict[str, int]]]] = []
        self.trees: list[dict[str, dict[str, int]]] = []
        self.mounts: list[int] = []
        self.children: dict[int, dict[str, list[str]]] = {}
        self.entries = 0
        self.mutations = 0
        self.attempted = False
        self.phase = "admission"
        self.permission_denials: list[dict[str, Any]] = []
        self.active: list[tuple[int, str, int, dict[str, int]]] = []

    def check(self) -> None:
        if time.monotonic() >= self.deadline:
            raise Refused("phase_deadline")

    def observed(self, fd: int, name: str, mount: int) -> dict[str, int]:
        self.check()
        info = base.identity(os.stat(name, dir_fd=fd, follow_symlinks=False))
        if (
            info["uid"] != base.UID
            or info["mode"] & 0o022
            or not (stat.S_ISDIR(info["mode"]) or stat.S_ISREG(info["mode"]))
            or stat.S_ISREG(info["mode"])
            and info["nlink"] != 1
        ):
            raise Refused("unsafe_tree_object")
        if not hasattr(os, "O_PATH"):
            raise Refused("metadata_descriptor_unavailable")
        child = os.open(name, os.O_PATH | os.O_NOFOLLOW, dir_fd=fd)
        try:
            if base.identity(os.fstat(child)) != info or base.mount_id(child) != mount:
                raise Refused("object_identity_or_mount")
        finally:
            os.close(child)
        return info

    def hash_source(self, fd: int, name: str, info: dict[str, int], mount: int) -> dict[str, Any]:
        if info["size"] > source.LIMITS["file_bytes"]:
            raise Refused("source_size")
        child = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            if base.identity(os.fstat(child)) != info or base.mount_id(child) != mount:
                raise Refused("source_identity_or_mount")
            digest, count = hashlib.sha256(), 0
            while True:
                self.check()
                data = os.read(child, min(65536, info["size"] + 1 - count))
                if not data:
                    break
                count += len(data)
                if count > info["size"]:
                    raise Refused("source_grew")
                digest.update(data)
            if count != info["size"] or base.identity(os.fstat(child)) != info:
                raise Refused("source_changed")
            return {"sha256": digest.hexdigest(), "bytes": count}
        finally:
            os.close(child)

    def walk(
        self,
        fd: int,
        prefix: str,
        mount: int,
        tree: dict[str, dict[str, int]],
        sources: dict[str, dict[str, Any]],
        root: str,
    ) -> None:
        before = base.identity(os.fstat(fd))
        with os.scandir(fd) as entries:
            for entry in entries:
                self.check()
                self.entries += 1
                path = prefix + entry.name
                if (
                    self.entries > LIMITS["entries"]
                    or not base.safe_name(entry.name)
                    or len(path.encode()) > LIMITS["path_bytes"]
                    or len(path.split("/")) > LIMITS["depth"]
                ):
                    raise Refused("tree_limit_or_name")
                info = self.observed(fd, entry.name, mount)
                if info["device"] != before["device"]:
                    raise Refused("tree_device")
                tree[path] = info
                if stat.S_ISDIR(info["mode"]):
                    child = os.open(entry.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                    try:
                        if base.identity(os.fstat(child)) != info or base.mount_id(child) != mount:
                            raise Refused("directory_changed")
                        self.walk(child, path + "/", mount, tree, sources, root)
                    finally:
                        os.close(child)
                elif source.category(root, path) == "source":
                    sources[path] = self.hash_source(fd, entry.name, info, mount)
                if base.identity(os.stat(entry.name, dir_fd=fd, follow_symlinks=False)) != info:
                    raise Refused("tree_changed")
        if base.identity(os.fstat(fd)) != before:
            raise Refused("directory_changed")

    def chains_current(self, *, exact: bool) -> None:
        for chain in self.chains:
            for i, (fd, name, original) in enumerate(chain):
                current = base.identity(os.fstat(fd))
                if current != original if exact else stable(current) != stable(original):
                    raise Refused("ancestor_changed")
                if i:
                    named = base.identity(os.stat(name, dir_fd=chain[i - 1][0], follow_symlinks=False))
                    if named != original if exact else stable(named) != stable(original):
                        raise Refused("ancestor_replaced")
        for parent, name, fd, original in self.active:
            named = base.identity(os.stat(name, dir_fd=parent, follow_symlinks=False))
            if stable(named) != stable(original) or stable(base.identity(os.fstat(fd))) != stable(original):
                raise Refused("active_directory_replaced")

    def admit(self) -> None:
        queue_clear()
        for row in self.plan["roots"]:
            chain = base.open_chain(Path(row["root"]))
            self.chains.append(chain)
            fd, _, info = chain[-1]
            if info != row["identity"]:
                raise Refused("historical_root_changed")
            mount = base.mount_id(fd)
            if mount != base.mount_id(chain[-2][0]) or info["device"] != chain[-2][2]["device"]:
                raise Refused("root_mount")
            tree = {"": info}
            sources: dict[str, dict[str, Any]] = {}
            self.walk(fd, "", mount, tree, sources, Path(row["root"]).name)
            if sources != row["sources"]:
                raise Refused("source_manifest_changed")
            self.trees.append(tree)
            children: dict[str, list[str]] = {}
            for path in tree:
                if path:
                    children.setdefault(path.rpartition("/")[0], []).append(path)
            self.children[id(tree)] = children
            self.mounts.append(mount)
        self.chains_current(exact=True)
        quota = self.quota()
        self.emit({"event": "quota_before", "quota": quota})
        if any(quota[name]["status"] != "ok" for name in ("version", "user", "root_group")):
            raise Refused("before_quota_unknown")
        inodes = {key(info) for tree in self.trees for info in tree.values()}
        if self.plan["mode"] == ATTESTED_MODE:
            observation = consumers_clear(
                inodes, self.check, owner_attested_idle=True, permission_denials=self.permission_denials
            )
        else:
            observation = consumers_clear(inodes, self.check)
        self.emit({"event": "consumers", "observation": observation})
        queue_clear()
        self.chains_current(exact=True)
        self.emit({"event": "admitted", "entries": self.entries})

    def quota(self) -> dict[str, Any]:
        parent = self.chains[0][-2][0]
        info = base.identity(os.fstat(parent))
        return base.native_quota({"root_before": info, "root_after": info})

    def remove(self, fd: int, prefix: str, tree: dict[str, dict[str, int]], mount: int) -> None:
        children = self.children[id(tree)].get(prefix.rstrip("/"), [])
        for path in children:
            self.check()
            self.chains_current(exact=False)
            name = path.rsplit("/", 1)[-1]
            expected = tree[path]
            if self.observed(fd, name, mount) != expected:
                raise Refused("entry_changed_before_delete")
            if stat.S_ISDIR(expected["mode"]):
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                try:
                    if base.identity(os.fstat(child)) != expected or base.mount_id(child) != mount:
                        raise Refused("directory_changed_before_delete")
                    self.active.append((fd, name, child, expected))
                    self.remove(child, path + "/", tree, mount)
                    self.chains_current(exact=False)
                    if stable(self.observed(fd, name, mount)) != stable(expected):
                        raise Refused("directory_replaced_before_delete")
                    self.attempted = True
                    os.rmdir(name, dir_fd=fd)
                finally:
                    if self.active and self.active[-1][2] == child:
                        self.active.pop()
                    os.close(child)
            else:
                self.attempted = True
                os.unlink(name, dir_fd=fd)
            self.mutations += 1
            if self.mutations % 128 == 0:
                self.emit({"event": "progress", "mutations": self.mutations})

    def run(self) -> None:
        try:
            if self.plan["mode"] not in {"cleanup", ATTESTED_MODE}:
                raise Refused("execution_mode")
            self.admit()
            self.phase = "mutation"
            self.deadline = time.monotonic() + 180
            self.emit({"event": "mutation_started"})
            for index, row in enumerate(self.plan["roots"]):
                queue_clear()
                self.chains_current(exact=False)
                chain = self.chains[index]
                fd, name, info = chain[-1]
                if base.identity(os.fstat(fd)) != info:
                    raise Refused("root_changed_before_delete")
                self.emit({"event": "root_started", "root": row["root"]})
                self.remove(fd, "", self.trees[index], self.mounts[index])
                self.chains_current(exact=False)
                if stable(self.observed(chain[-2][0], name, self.mounts[index])) != stable(info):
                    raise Refused("root_replaced_before_delete")
                self.attempted = True
                os.rmdir(name, dir_fd=chain[-2][0])
                self.mutations += 1
                os.close(fd)
                chain.pop()  # Other roots share this parent, whose metadata now differs.
                self.emit({"event": "root_removed", "root": row["root"], "mutations": self.mutations})
            for root in ROOTS:
                try:
                    os.stat(root.name, dir_fd=self.chains[0][-1][0], follow_symlinks=False)
                except FileNotFoundError:
                    continue
                raise Refused("root_present_after_delete")
            self.phase = "postcheck"
            self.emit({"event": "roots_absent", "mutations": self.mutations})
            self.emit({"event": "quota_after", "quota": self.quota_after()})
            self.emit({"event": "final", "status": "removed", "mutations": self.mutations})
        except (OSError, ValueError) as error:
            self.refusal(error)
        finally:
            for chain in self.chains:
                base.close_chain(chain)

    def diagnose(self) -> None:
        """Run the complete admission checks and close descriptors without mutation."""
        try:
            if self.plan["mode"] != "diagnose":
                raise Refused("execution_mode")
            self.admit()
            self.emit(
                {
                    "event": "final",
                    "status": "admitted_read_only",
                    "mutations": 0,
                    "mutation_attempted": False,
                    "phase": self.phase,
                }
            )
        except (OSError, ValueError) as error:
            self.refusal(error)
        finally:
            for chain in self.chains:
                base.close_chain(chain)

    def refusal(self, error: OSError | ValueError) -> None:
        self.emit(
            {
                "event": "final",
                "status": "partial" if self.attempted else "refused",
                "mutations": self.mutations,
                "mutation_attempted": self.attempted,
                "phase": self.phase,
                "reason": str(error) if isinstance(error, Refused) else type(error).__name__,
                **({"proc_denial": error.context} if isinstance(error, ProcDenied) else {}),
                **(
                    {"incomplete_consumer_permission_denials": self.permission_denials}
                    if self.permission_denials
                    else {}
                ),
            }
        )

    def quota_after(self) -> dict[str, Any]:
        info = base.identity(os.fstat(self.chains[0][-1][0]))
        return base.native_quota({"root_before": info, "root_after": info})


def main(plan: dict[str, Any]) -> None:
    if (
        platform.system() != "Linux"
        or os.getuid() != base.UID
        or pwd.getpwuid(base.UID).pw_name != "fbrunner3"
    ):
        raise Refused("execution_identity")
    signal.signal(signal.SIGALRM, lambda signum, frame: os._exit(70))
    signal.alarm(LIMITS["hard_seconds"])
    sequence = 0

    def emit(event: dict[str, Any]) -> None:
        nonlocal sequence
        sequence += 1
        print(
            PREFIX
            + json.dumps(
                {
                    "operation": plan["operation"],
                    "mode": plan["mode"],
                    **({"owner_attested_idle": True} if plan["mode"] == ATTESTED_MODE else {}),
                    "sequence": sequence,
                    "observed_utc": base.timestamp(),
                    **event,
                }
            ),
            flush=True,
        )

    try:
        operation = Cleanup(plan, emit)
        if plan["mode"] == "diagnose":
            operation.diagnose()
        else:
            operation.run()
    finally:
        signal.alarm(0)
