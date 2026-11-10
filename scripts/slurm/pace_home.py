"""Fixed home-parent observations only; no writes, walks or admission decision."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import pwd
import signal
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from scripts.slurm import pace_followup as followup
    from scripts.slurm import pace_storage as base
elif "_team18_storage_base" in sys.modules and "_team18_home_followup" in sys.modules:
    base = sys.modules["_team18_storage_base"]
    followup = sys.modules["_team18_home_followup"]
else:
    from scripts.slurm import pace_followup as followup
    from scripts.slurm import pace_storage as base

MODE = "home-assessment-v1"
BEGIN = "TEAM18_PACE_HOME_BEGIN_v1"
END = "TEAM18_PACE_HOME_END_v1"
PARENT = base.HOME_PARENT
CANDIDATE = base.HOME_CANDIDATE
QUOTA_CANDIDATES = ("/usr/bin/quota", "/bin/quota")
STATVFS_FIELDS = (
    "f_bsize",
    "f_frsize",
    "f_blocks",
    "f_bfree",
    "f_bavail",
    "f_files",
    "f_ffree",
    "f_favail",
    "f_flag",
    "f_namemax",
)
LIMITS = {
    "hard_seconds": 155,
    "report_bytes": 131072,
    "native_quota_seconds": 15,
    "version_seconds": 5,
    "mount_bytes": followup.MOUNT_LIMIT,
    "mount_lines": followup.MOUNT_LINES,
    "mount_line_bytes": followup.LINE_LIMIT,
    "fdinfo_bytes": 4096,
    "command_output_bytes": base.LIMITS["command_output_bytes"],
}
FLAGS = (*base.FLAGS, "home_root_approved", "capacity_verified")


def fdinfo(fd: int) -> dict[str, Any]:
    """Bounded kernel descriptor provenance, never home file contents."""
    with open("/proc/self/fdinfo/" + str(fd), "rb") as source:
        raw = source.read(LIMITS["fdinfo_bytes"] + 1)
    if len(raw) > LIMITS["fdinfo_bytes"]:
        raise ValueError("Descriptor metadata exceeded bound")
    text = raw.decode("utf-8")
    mount = followup.mount_id(text)
    if mount is None:
        raise ValueError("Descriptor mount unavailable")
    return {"text": text, "bytes": len(raw), "sha256": base.digest(raw), "mount_id": mount}


def mount_for_fd(fd: int) -> dict[str, Any]:
    """Bind one complete, bounded mountinfo scan to the held parent descriptor."""
    row: dict[str, Any] = {
        "status": "error",
        "fdinfo_before": None,
        "fdinfo_after": None,
        "observed_bytes": 0,
        "observed_lines": 0,
        "observed_sha256": base.digest(b""),
        "selected_line": "",
        "record": None,
        "mount_options": None,
        "super_options": None,
        "failure": None,
    }
    hashed = hashlib.sha256()
    stage = "fdinfo_before"
    try:
        row["fdinfo_before"] = fdinfo(fd)
        wanted = row["fdinfo_before"]["mount_id"]
        selected = []
        stage = "mountinfo"
        with open("/proc/self/mountinfo", "rb") as source:
            while True:
                if (
                    row["observed_bytes"] >= LIMITS["mount_bytes"]
                    or row["observed_lines"] >= LIMITS["mount_lines"]
                ):
                    row["status"] = "output_limit"
                    raise ValueError("Mount stream exceeds bound")
                bound = min(LIMITS["mount_line_bytes"], LIMITS["mount_bytes"] - row["observed_bytes"])
                raw = source.readline(bound)
                if not raw:
                    break
                hashed.update(raw)
                row["observed_bytes"] += len(raw)
                row["observed_lines"] += 1
                if len(raw) == bound and not raw.endswith(b"\n"):
                    row["status"] = "output_limit"
                    raise ValueError("Mount line exceeds bound")
                line = raw.decode("utf-8")
                parsed = followup.mount_record(line)
                if parsed is None:
                    raise ValueError("Malformed mount metadata")
                if parsed["mount_id"] == wanted:
                    selected.append((line, parsed))
        stage = "fdinfo_after"
        row["fdinfo_after"] = fdinfo(fd)
        stage = "match_mount"
        if row["fdinfo_after"]["mount_id"] != wanted:
            row["status"] = "race"
            raise ValueError("Mount binding changed")
        if len(selected) != 1:
            raise ValueError("Mount binding is ambiguous")
        line, parsed = selected[0]
        if parsed["major_minor"] != followup.linux_device(os.fstat(fd).st_dev):
            raise ValueError("Mount device differs")
        left, _, right = line.partition(" - ")
        row.update(
            status="ok",
            selected_line=line,
            record=parsed,
            mount_options=left.split()[5],
            super_options=right.split()[2],
        )
    except OSError as error:
        row["failure"] = {"stage": stage, "errno": error.errno}
    except (ValueError, UnicodeError):
        if row["status"] == "error":
            row["status"] = "invalid"
        row["failure"] = {"stage": stage, "errno": None}
    finally:
        row["observed_sha256"] = hashed.hexdigest()
    return row


def candidate_identity(fd: int) -> dict[str, int] | None:
    try:
        return base.identity(os.stat(CANDIDATE.name, dir_fd=fd, follow_symlinks=False))
    except FileNotFoundError:
        return None


def quota_mount(mount: dict[str, Any] | None) -> str | None:
    """Use only the exact observed mount containing the fixed home parent."""
    if not mount or mount["status"] != "ok":
        return None
    point = mount["record"]["mountpoint"]
    # Do not interpolate proc escapes or arbitrary paths into a tool invocation.
    if "\\" in point or any(ord(c) < 33 or ord(c) == 127 for c in point):
        return None
    if Path(point) not in (PARENT, *PARENT.parents) or point == "/":
        return None
    return point


def quotas(mount: dict[str, Any] | None) -> dict[str, Any]:
    tools = [base.trusted_tool(path) for path in QUOTA_CANDIDATES]
    selected = next((tool["path"] for tool in tools if tool["trusted"]), None)
    filesystem = quota_mount(mount)
    version = base.command(
        [selected, "--version"] if selected and filesystem else [], LIMITS["version_seconds"]
    )
    native = base.command(
        [selected, "-u", "-v", "-w", "-f", "--", filesystem] if selected and filesystem else [],
        LIMITS["native_quota_seconds"],
    )
    after = [base.trusted_tool(path) for path in QUOTA_CANDIDATES]
    return {
        "tools_before": tools,
        "tools_after": after,
        "selected": selected,
        "tool_identity_stable": tools == after,
        "filesystem": filesystem,
        "version": version,
        "native_user": native,
        # Preserve the unscaled native text, including unit headers. No format,
        # version, filesystem quota support or applicable limits are inferred.
        "units": "unknown",
        "user_limits": "unknown",
        "group_limits": "unknown",
        "project_limits": "unknown",
        "pool_limits": "unknown",
        "all_applicable_limits_known": False,
        "stderr_capture": "discarded",
        "network_behavior": "native quota may issue read-only RPC",
    }


def home() -> tuple[dict[str, Any], dict[str, Any]]:
    row: dict[str, Any] = {
        "parent_path": str(PARENT),
        "candidate_path": str(CANDIDATE),
        "status": "unavailable",
        "started_utc": base.timestamp(),
        "finished_utc": "",
        "failure": None,
        "parent_before": None,
        "parent_after": None,
        "parent_path_after": None,
        "parent_path_fdinfo_after": None,
        "candidate_path_after": None,
        "candidate_path_mount_after": None,
        "snapshot_atomic": False,
        "candidate_exists": None,
        "candidate_before": None,
        "candidate_after": None,
        "candidate_mount_before": None,
        "candidate_mount_after": None,
        "chain_unchanged": None,
        "statvfs": None,
        "mount_before": None,
        "mount_after": None,
    }
    chain: list[tuple[int, str, dict[str, int]]] = []
    candidate_fd = None
    candidate_flags = 0
    quota = None
    stage = "open_parent"
    try:
        chain = base.open_chain(PARENT)
        fd = chain[-1][0]
        row["parent_before"] = base.identity(os.fstat(fd))
        stage = "candidate_before"
        row["candidate_before"] = candidate_identity(fd)
        row["candidate_exists"] = row["candidate_before"] is not None
        if row["candidate_exists"]:
            if not hasattr(os, "O_PATH"):
                raise ValueError("Metadata-only candidate descriptor unavailable")
            candidate_flags = os.O_PATH | os.O_NOFOLLOW
            candidate_fd = os.open(CANDIDATE.name, candidate_flags, dir_fd=fd)
            if base.identity(os.fstat(candidate_fd)) != row["candidate_before"]:
                row["status"] = "race"
                raise ValueError("Candidate changed before observation")
            row["candidate_mount_before"] = base.mount_id(candidate_fd)
        stage = "statvfs"
        values = os.fstatvfs(fd)
        row["statvfs"] = {field: getattr(values, field) for field in STATVFS_FIELDS}
        row["statvfs"].update(
            available_bytes=values.f_bavail * values.f_frsize,
            available_inodes=(
                None
                if values.f_files in {0, -1, 2**64 - 1} or values.f_favail in {-1, 2**64 - 1}
                else values.f_favail
            ),
        )
        stage = "mount_before"
        row["mount_before"] = mount_for_fd(fd)
        stage = "quota"
        quota = quotas(row["mount_before"])
        stage = "mount_after"
        row["mount_after"] = mount_for_fd(fd)
        stage = "recheck"
        row["candidate_after"] = candidate_identity(fd)
        row["parent_after"] = base.identity(os.fstat(fd))
        row["chain_unchanged"] = base.chain_unchanged(chain)
        stable = (
            row["chain_unchanged"]
            and row["parent_before"] == row["parent_after"]
            and row["candidate_before"] == row["candidate_after"]
        )
        if candidate_fd is not None:
            row["candidate_mount_after"] = base.mount_id(candidate_fd)
            stable = (
                stable
                and base.identity(os.fstat(candidate_fd)) == row["candidate_after"]
                and row["candidate_mount_before"] == row["candidate_mount_after"]
            )
        # Reopen exact no-follow paths as well as rechecking held descriptors.
        # An intervening same-inode bind mount can preserve stat identity while
        # changing the mount reached by the pathname used by native quota.
        fresh = base.open_chain(PARENT)
        try:
            reopened = fresh[-1][0]
            row["parent_path_after"] = base.identity(os.fstat(reopened))
            row["parent_path_fdinfo_after"] = fdinfo(reopened)
            row["candidate_path_after"] = candidate_identity(reopened)
            stable = (
                stable
                and base.chain_unchanged(fresh)
                and row["parent_path_after"] == row["parent_before"]
                and row["candidate_path_after"] == row["candidate_before"]
            )
            if candidate_fd is not None and row["candidate_path_after"] is not None:
                rebound = os.open(CANDIDATE.name, candidate_flags, dir_fd=reopened)
                try:
                    row["candidate_path_mount_after"] = base.mount_id(rebound)
                    stable = (
                        stable
                        and base.identity(os.fstat(rebound)) == row["candidate_before"]
                        and row["candidate_path_mount_after"] == row["candidate_mount_before"]
                    )
                finally:
                    os.close(rebound)
        finally:
            base.close_chain(fresh)
        before, after = row["mount_before"], row["mount_after"]
        if before["status"] == "ok":
            stable = stable and row["parent_path_fdinfo_after"]["mount_id"] == before["record"]["mount_id"]
        if (
            not stable
            or before["status"] == "race"
            or after["status"] == "race"
            or (
                before["status"] == after["status"] == "ok"
                and before["selected_line"] != after["selected_line"]
            )
            or not quota["tool_identity_stable"]
        ):
            row["status"] = "race"
            raise ValueError("Observation changed")
        if before["status"] != "ok" or after["status"] != "ok":
            raise ValueError("Mount observation unavailable")
        row["status"] = "ok"
    except OSError as error:
        row["failure"] = {"stage": stage, "errno": error.errno}
    except (ValueError, UnicodeError):
        row["failure"] = {"stage": stage, "errno": None}
    finally:
        if candidate_fd is not None:
            os.close(candidate_fd)
        base.close_chain(chain)
        row["finished_utc"] = base.timestamp()
    if quota is None:
        # No filesystem operand means no native quota observation can run.
        quota = quotas(None)
    return row, quota


def collect() -> dict[str, Any]:
    if (
        platform.system() != "Linux"
        or os.getuid() != base.UID
        or pwd.getpwuid(base.UID).pw_name != "fbrunner3"
    ):
        raise ValueError("Unexpected home observation principal or platform")
    observed, quota = home()
    return {
        "schema_version": 1,
        "mode": MODE,
        "observed_utc": base.timestamp(),
        "identity": {"hostname": platform.node(), "uid": base.UID, "principal": "fbrunner3"},
        "limits": LIMITS,
        "home": observed,
        "quota": quota,
        "access_acl": "unknown",
        "default_acl": "unknown",
        "permission_suitability": "unknown",
        "allocation_charging": "unknown",
        "installed_peak": "unknown",
        "verified_user_headroom_bytes": None,
        "statvfs_is_user_quota": False,
        **dict.fromkeys(FLAGS, False),
    }


def main() -> None:
    def expired(signum: int, frame: Any) -> None:
        raise base.DeadlineExpired()

    signal.signal(signal.SIGALRM, expired)
    signal.alarm(LIMITS["hard_seconds"])
    try:
        encoded = json.dumps(collect())
        if len(encoded.encode()) > LIMITS["report_bytes"]:
            raise ValueError("Home report exceeds bound")
        print("\n" + BEGIN, flush=True)
        print(encoded, flush=True)
        print(END, flush=True)
    except base.DeadlineExpired:
        os._exit(70)
    except (OSError, ValueError, TimeoutError, subprocess.TimeoutExpired):
        os._exit(71)
    finally:
        signal.alarm(0)


if __name__ == "__main__":
    main()
