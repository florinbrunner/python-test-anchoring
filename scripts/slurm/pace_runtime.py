"""Bounded supervision and allocation snapshots for reviewed installer commands.

This is not hostile-code isolation: a child that escapes its process group is not
contained. The caller establishes current authority and exclusive course ownership.
No command is retried and no partial filesystem output is removed. Tree inspection
is a cooperative snapshot, not a peak reservation, user quota or hard storage cap.
"""

from __future__ import annotations

import math
import os
import selectors
import signal
import stat
import subprocess
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from scripts.slurm import pace_wheels as wheels

ENVIRONMENT_KEYS = frozenset(
    {
        "PATH",
        "LC_ALL",
        "LANG",
        "TZ",
        "HOME",
        "XDG_CACHE_HOME",
        "HF_HOME",
        "TMPDIR",
        "TORCHINDUCTOR_CACHE_DIR",
        "TRITON_CACHE_DIR",
        "VLLM_CACHE_ROOT",
        "PYTHONDONTWRITEBYTECODE",
        "PYTHONNOUSERSITE",
        "PIP_CONFIG_FILE",
        "SLURM_JOB_ID",
        "SLURM_JOB_NAME",
        "SLURM_CLUSTER_NAME",
    }
)
EXPECTED_LINK = ("venvs", "inference", "lib64")
KILL_GRACE_SECONDS = 2.0


@dataclass(frozen=True)
class CommandResult:
    status: str
    returncode: int | None
    output: bytes
    group_cleanup_signalled: bool
    direct_child_reaped: bool
    pid: int | None


def _stop(process: subprocess.Popen[bytes]) -> tuple[bool, bool]:
    # Do not poll/reap before signalling: the unreaped direct child reserves the
    # process-group ID even if it exited while descendants retained the pipe.
    signalled = True
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except OSError:
        signalled = False
    reaped = True
    try:
        process.wait(timeout=KILL_GRACE_SECONDS)
    except (subprocess.TimeoutExpired, OSError):
        reaped = False
    return signalled, reaped


def _wait_for_exit(process: subprocess.Popen[bytes], deadline: float) -> bool:
    # Linux/PACE supports waitid with WNOWAIT. Keep the child unreaped so a
    # successful exit cannot race group cleanup against reuse of its PID.
    waitid: Callable[[int, int, int], object] | None = getattr(os, "waitid", None)
    if waitid is None:
        raise ValueError("Non-reaping exit observation unavailable")
    while waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        time.sleep(min(0.01, remaining))
    return True


def run_command(
    argv: list[str], *, env: Mapping[str, str], cwd: Path, deadline: float, max_output_bytes: int
) -> CommandResult:
    """Run one reviewed command with explicit environment and combined output.

    Requires Linux-style waitid(WNOWAIT); unsupported hosts fail before spawn.
    SIGKILL and a finite reap grace target only the owned process group. The
    direct child is never reaped before that signal, avoiding reuse of its group
    identity. After output EOF, a non-reaping wait observes actual exit or deadline before
    cleanup, preserving successful exit codes. Descendants retaining a pipe cannot
    extend the deadline.
    The result records group signalling and direct-child reaping separately; it
    does not prove descendants exited or reap non-child descendants. The caller
    retains partial files and stops on incomplete cleanup. No automatic retry.
    """
    if (
        os.name != "posix"
        or not hasattr(os, "waitid")
        or signal.getsignal(signal.SIGCHLD) != signal.SIG_DFL
        or not argv
        or not Path(argv[0]).is_absolute()
        or any(not isinstance(arg, str) or "\0" in arg for arg in argv)
        or type(max_output_bytes) is not int
        or not 1 <= max_output_bytes <= 10_000_000
        or not math.isfinite(deadline)
        or deadline <= time.monotonic()
        or not set(env) <= ENVIRONMENT_KEYS
        or any(not isinstance(v, str) or "\0" in v for v in env.values())
    ):
        raise ValueError("Invalid bounded installer command")
    directory = wheels._directory(cwd, private=True)
    process: subprocess.Popen[bytes] | None = None
    output = bytearray()
    status = "error"
    signalled = reaped = True
    try:
        process = subprocess.Popen(
            argv,
            cwd=cwd,
            env=dict(env),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            close_fds=True,
        )
        assert process.stdout is not None
        os.set_blocking(process.stdout.fileno(), False)
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    status = "timeout"
                    break
                if not selector.select(min(0.1, remaining)):
                    continue
                chunk = os.read(process.stdout.fileno(), min(65_536, max_output_bytes + 1 - len(output)))
                if not chunk:
                    status = "exited" if _wait_for_exit(process, deadline) else "timeout"
                    break
                output.extend(chunk)
                if len(output) > max_output_bytes:
                    status = "output_limit"
                    break
    except OSError:
        # Do not echo command, environment or exception text into diagnostics.
        status = "error"
    finally:
        if process is not None:
            signalled, reaped = _stop(process)
            if process.stdout is not None:
                process.stdout.close()
        os.close(directory)
    code = process.returncode if process is not None else None
    if not (signalled and reaped):
        status = "cleanup_incomplete"
    elif status == "exited":
        status = "ok" if code == 0 else "nonzero"
    return CommandResult(
        status, code, bytes(output[:max_output_bytes]), signalled, reaped, process.pid if process else None
    )


@dataclass(frozen=True)
class AllocationSnapshot:
    bytes: int
    entries: int
    allocation_unit: int
    expected_venv_link: bool


def _identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def course_allocation(
    root: Path, *, deadline: float, max_allocated_bytes: int = 20_000_000_000, max_entries: int = 200_000
) -> AllocationSnapshot:
    """Measure an exclusively owned tree, never following its one allowed link.

    Count max(st_blocks * 512, rounded logical size) separately for each entry,
    including directories and the exact ``venvs/inference/lib64 -> lib`` link.
    The sibling lib must be a real owned directory. Refuse mounts, unsafe modes,
    special files, hardlinks, all other symlinks and observed concurrent changes.
    Blocking filesystem calls still require an outer hard supervisor.
    """
    if (
        type(max_allocated_bytes) is not int
        or max_allocated_bytes <= 0
        or type(max_entries) is not int
        or max_entries <= 0
    ):
        raise ValueError("Invalid course allocation limits")
    fd = wheels._directory(root, private=True)
    try:
        device = os.fstat(fd).st_dev
        fs = os.fstatvfs(fd)
        block = max(4096, fs.f_frsize or fs.f_bsize)
        total = 0
        count = 0
        has_link = False

        def charge(info: os.stat_result) -> None:
            nonlocal total, count
            wheels._deadline(deadline)
            count += 1
            total += wheels._entry_bytes(info, block)
            if total > max_allocated_bytes or count > max_entries:
                raise ValueError("Course allocation limit exceeded")

        def owned(info: os.stat_result, *, symlink: bool = False) -> None:
            if info.st_uid != os.getuid() or info.st_dev != device or (not symlink and info.st_mode & 0o022):
                raise ValueError("Unsafe course ownership, mount or permissions")

        def walk(directory: int, parts: tuple[str, ...]) -> None:
            nonlocal has_link
            before_directory = os.fstat(directory)
            owned(before_directory)
            charge(before_directory)
            if len(parts) > 32:
                raise ValueError("Course tree too deep")
            with os.scandir(directory) as items:
                for entry in items:
                    wheels._deadline(deadline)
                    before = os.stat(entry.name, dir_fd=directory, follow_symlinks=False)
                    path = (*parts, entry.name)
                    owned(before, symlink=stat.S_ISLNK(before.st_mode))
                    if stat.S_ISLNK(before.st_mode):
                        if (
                            path != EXPECTED_LINK
                            or os.readlink(entry.name, dir_fd=directory) != "lib"
                            or before.st_nlink != 1
                        ):
                            raise ValueError("Unexpected course symlink")
                        sibling = os.stat("lib", dir_fd=directory, follow_symlinks=False)
                        owned(sibling)
                        if not stat.S_ISDIR(sibling.st_mode):
                            raise ValueError("Expected venv lib directory")
                        charge(before)
                        has_link = True
                        if _identity(before) != _identity(
                            os.stat(entry.name, dir_fd=directory, follow_symlinks=False)
                        ):
                            raise ValueError("Course link changed during inspection")
                        continue
                    if not (stat.S_ISDIR(before.st_mode) or stat.S_ISREG(before.st_mode)):
                        raise ValueError("Unsupported course content")
                    child = os.open(entry.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
                    try:
                        info = os.fstat(child)
                        owned(info)
                        if _identity(info) != _identity(before):
                            raise ValueError("Course entry changed during inspection")
                        if stat.S_ISDIR(info.st_mode):
                            walk(child, path)
                        elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                            charge(info)
                        else:
                            raise ValueError("Unsupported course hardlink or content")
                        if _identity(info) != _identity(os.fstat(child)) or _identity(info) != _identity(
                            os.stat(entry.name, dir_fd=directory, follow_symlinks=False)
                        ):
                            raise ValueError("Course entry changed during inspection")
                    finally:
                        os.close(child)
            if _identity(before_directory) != _identity(os.fstat(directory)):
                raise ValueError("Course directory changed during inspection")

        walk(fd, ())
        if _identity(os.fstat(fd)) != _identity(os.stat(root, follow_symlinks=False)):
            raise ValueError("Course root changed during inspection")
        return AllocationSnapshot(total, count, block, has_link)
    finally:
        os.close(fd)
