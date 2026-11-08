"""Version 2 read-only admission observations; standalone isolated Python payload.

This records selected policy evidence, never admission or execution authority.
No imports of site, course, model, installed packages or generated test code.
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

BEGIN = "TEAM18_PACE_ADMISSION_BEGIN_v2"
END = "TEAM18_PACE_ADMISSION_END_v2"
COURSE = Path("/storage/ice1/6/2/fbrunner3/python-test-anchoring")
PARENT = COURSE.parent
EXPECTED_UID = 3030262
INPUT_LIMIT = 65_536
OUTPUT_LIMIT = 16_384
REPORT_LIMIT = 131_072
COMMAND_SECONDS = 12
TOTAL_SECONDS = 150
HARD_SECONDS = 155
SLURM = Path("/opt/slurm/26.05.4/bin")
ASSOCIATION_FIELDS = (
    "Cluster",
    "Account",
    "User",
    "Partition",
    "QOS",
    "DefaultQOS",
    "MaxTRES",
    "MaxTRESPerNode",
    "MaxWall",
    "GrpTRES",
    "GrpJobs",
    "GrpSubmit",
)
QOS_FIELDS = (
    "Name",
    "Flags",
    "MaxTRESPerJob",
    "MaxTRESPerUser",
    "MaxTRESPerAccount",
    "MinTRESPerJob",
    "MaxWall",
    "GrpTRES",
    "MaxJobsPerUser",
    "MaxSubmitJobsPerUser",
)
PARTITION_FIELDS = (
    "PartitionName",
    "State",
    "AllowAccounts",
    "DenyAccounts",
    "AllowQos",
    "DenyQos",
    "QoS",
    "DefaultTime",
    "MaxTime",
    "MinNodes",
    "MaxNodes",
    "MaxCPUsPerNode",
    "MaxCPUsPerSocket",
    "DefMemPerCPU",
    "DefMemPerNode",
    "MaxMemPerCPU",
    "MaxMemPerNode",
    "OverSubscribe",
    "PreemptMode",
    "OverTimeLimit",
    "TotalCPUs",
    "TotalNodes",
)
CONFIG_FIELDS = (
    "ClusterName",
    "SLURM_VERSION",
    "ProctrackType",
    "TaskPlugin",
    "TaskPluginParam",
    "SelectType",
    "SelectTypeParameters",
    "KillWait",
    "OverTimeLimit",
    "UnkillableStepTimeout",
    "JobAcctGatherType",
    "JobAcctGatherParams",
    "SLURM_CONF",
)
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
MOUNT_FIELDS = ("mount_id", "major_minor", "root", "mountpoint", "filesystem_type", "source")
COMMANDS = {
    "quota": ["/opt/pace-common/bin/pace-quota"],
    "association": [
        str(SLURM / "sacctmgr"),
        "-r",
        "-nP",
        "show",
        "assoc",
        "where",
        "cluster=ice-slurm",
        "account=coc",
        "user=fbrunner3",
        "format=" + ",".join(ASSOCIATION_FIELDS),
    ],
    "qos": [
        str(SLURM / "sacctmgr"),
        "-r",
        "-nP",
        "show",
        "qos",
        "where",
        "name=coc-ice,coc-cpu",
        "format=" + ",".join(QOS_FIELDS),
    ],
    "partition": [str(SLURM / "scontrol"), "-o", "show", "partition", "coc-cpu"],
    "config": [str(SLURM / "scontrol"), "show", "config"],
}
PROJECTIONS = {name: "complete-stdout" for name in COMMANDS}
PROJECTIONS.update(config="allowlisted-exact-lines", partition="allowlisted-exact-tokens")


class ObservationDeadline(Exception):
    """Abort the whole payload instead of becoming an ordinary observation error."""


def timestamp() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()  # noqa: UP017 - Python 3.7+ payload


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def clean_text(text: str) -> bool:
    return not any(ord(char) < 32 and char not in "\n\r\t" for char in text)


def project_settings(text: str, names: tuple[str, ...]) -> str:
    """Retain exact selected lines, including duplicates for explicit rejection."""
    return "".join(line for line in text.splitlines(keepends=True) if line.partition("=")[0].strip() in names)


def project_output(name: str, text: str) -> str:
    if name == "config":
        return project_settings(text, CONFIG_FIELDS)
    if name == "partition":
        return "".join(
            " ".join(token for token in line.split() if token.partition("=")[0] in PARTITION_FIELDS) + "\n"
            for line in text.splitlines()
            if any(token.partition("=")[0] in PARTITION_FIELDS for token in line.split())
        )
    return text


def parse_settings(text: str, names: tuple[str, ...], status: str) -> dict[str, str | None]:
    result: dict[str, str | None] = dict.fromkeys(names)
    if status != "ok" or not clean_text(text):
        return result
    seen: set[str] = set()
    for line in text.splitlines():
        key, separator, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if key in result:
            # Comments/Includes are not interpreted as effective configuration.
            result[key] = value if separator and value and key not in seen and "#" not in value else None
            seen.add(key)
    return result


def parse_fields(name: str, text: str, status: str) -> dict[str, Any]:
    if name == "quota":
        return {}
    if name == "config":
        return parse_settings(text, CONFIG_FIELDS, status)
    if name == "partition":
        result = parse_settings("\n".join(text.split()), PARTITION_FIELDS, status)
        if len(text.splitlines()) != 1 or result["PartitionName"] != "coc-cpu":
            return dict.fromkeys(PARTITION_FIELDS)
        return result
    fields = ASSOCIATION_FIELDS if name == "association" else QOS_FIELDS
    if status != "ok" or not clean_text(text) or not text.endswith("\n"):
        return {"rows": None}
    rows: list[dict[str, str | None]] = []
    identities: set[tuple[str | None, ...]] = set()
    for line in text.splitlines():
        values = line.split("|")
        # sacctmgr -P has no extra trailing delimiter. A final empty value is
        # the last requested column and must participate in the arity check.
        if len(values) != len(fields) or any(value != value.strip() for value in values):
            return {"rows": None}
        row = {key: values[index] or None for index, key in enumerate(fields)}
        identity = tuple(row[key] for key in (ASSOCIATION_FIELDS[:4] if name == "association" else ("Name",)))
        if identity in identities:
            return {"rows": None}
        if name == "association" and identity[:3] != ("ice-slurm", "coc", "fbrunner3"):
            return {"rows": None}
        if name == "qos" and row["Name"] not in {"coc-ice", "coc-cpu"}:
            return {"rows": None}
        identities.add(identity)
        rows.append(row)
    if not rows or (name == "qos" and {row["Name"] for row in rows} != {"coc-ice", "coc-cpu"}):
        return {"rows": None}
    return {"rows": rows}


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


def run_command(name: str, deadline: float) -> dict[str, Any]:
    """Bound input while retaining only the reviewed projection, never config dumps."""
    argv = COMMANDS[name]
    row: dict[str, Any] = {
        "argv": argv,
        "started_utc": timestamp(),
        "finished_utc": "",
        "status": "unavailable",
        "exit": None,
        "stdout": "",
        "stdout_sha256": digest(b""),
        "observed_bytes": 0,
        "observed_sha256": digest(b""),
        "projection": PROJECTIONS[name],
        "fields": {},
    }
    selected = bytearray()
    pending = bytearray()
    observed = hashlib.sha256()
    process = None
    limit = INPUT_LIMIT if name in {"config", "partition"} else OUTPUT_LIMIT

    def retain(raw: bytes) -> None:
        text = raw.decode("utf-8")
        # A raw newline is retained; a final unterminated line is invalid.
        if not text.endswith("\n"):
            raise ValueError("Unterminated observation line")
        selected.extend(project_output(name, text).encode())
        if len(selected) > OUTPUT_LIMIT:
            raise OverflowError("Selected observation exceeds bound")

    try:
        if time.monotonic() >= deadline or not hasattr(os, "waitid") or not trusted_executable(Path(argv[0])):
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
        row["status"] = "error"
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    row["status"] = "timeout"
                    break
                if not selector.select(min(remaining, 0.2)):
                    continue
                raw = os.read(process.stdout.fileno(), min(4096, limit + 1 - row["observed_bytes"]))
                if not raw:
                    if pending:
                        retain(bytes(pending))
                    # Keep the direct child unreaped until its owned group is
                    # signalled, so its process-group ID cannot be reused.
                    while True:
                        observed_exit = os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                        if observed_exit is not None:
                            row["status"] = (
                                "ok"
                                if observed_exit.si_code == os.CLD_EXITED and observed_exit.si_status == 0
                                else "nonzero"
                            )
                            break
                        if time.monotonic() >= deadline:
                            row["status"] = "timeout"
                            break
                        time.sleep(0.01)
                    break
                remaining_bytes = max(0, limit - row["observed_bytes"])
                observed.update(raw[:remaining_bytes])
                row["observed_bytes"] += min(len(raw), remaining_bytes)
                if len(raw) > remaining_bytes:
                    row["status"] = "output_limit"
                    break
                pending.extend(raw)
                while b"\n" in pending:
                    line, _, rest = pending.partition(b"\n")
                    pending = bytearray(rest)
                    retain(bytes(line) + b"\n")
    except (ValueError, UnicodeError):
        row["status"] = "invalid"
    except OverflowError:
        row["status"] = "output_limit"
    except subprocess.TimeoutExpired:
        row["status"] = "timeout"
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
        if len(selected) > OUTPUT_LIMIT:
            selected.clear()
        row["stdout"] = bytes(selected).decode("utf-8")
        row["stdout_sha256"] = digest(bytes(selected))
        row["observed_sha256"] = observed.hexdigest()
        row["finished_utc"] = timestamp()
        row["fields"] = parse_fields(name, row["stdout"], row["status"])
    return row


def metadata(path: Path) -> dict[str, Any]:
    row: dict[str, Any] = {"path": str(path), "exists": False}
    try:
        info = path.lstat()
        row.update(
            exists=True,
            symlink=stat.S_ISLNK(info.st_mode),
            directory=stat.S_ISDIR(info.st_mode),
            uid=info.st_uid,
            gid=info.st_gid,
            mode=oct(stat.S_IMODE(info.st_mode)),
            realpath=os.path.realpath(str(path)),
        )
    except FileNotFoundError:
        pass
    except OSError as error:
        row["error"] = type(error).__name__
    return row


def course_metadata() -> dict[str, Any]:
    rows = [metadata(path) for path in reversed((COURSE, *COURSE.parents))]
    safe = all(row.get("exists") and not row.get("symlink") and row.get("directory") for row in rows[:-1])
    safe = safe and rows[-2].get("uid") == EXPECTED_UID and not rows[-1]["exists"] and "error" not in rows[-1]
    return {"components": rows, "fresh_root_candidate": safe, "existing_root_refused": rows[-1]["exists"]}


def open_directory(path: Path, *, trusted: bool = False) -> int:
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Noncanonical observation path")
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
            info = os.fstat(fd)
            if trusted and (info.st_uid != 0 or info.st_mode & 0o022):
                raise ValueError("Untrusted configuration directory")
        return fd
    except BaseException:
        os.close(fd)
        raise


def parse_mountinfo(text: str, parent: Path) -> dict[str, str] | None:
    matches = []
    if not text.endswith("\n") or not clean_text(text):
        return None
    for line in text.splitlines():
        left, separator, right = line.partition(" - ")
        before, after = left.split(), right.split()
        if (
            not separator
            or len(before) < 6
            or len(after) != 3
            or not before[0].isdigit()
            or not re.fullmatch(r"[0-9]+:[0-9]+", before[2])
        ):
            return None
        point = before[4]
        if "\\" in point or not point.startswith("/"):
            return None
        if parent == Path(point) or Path(point) in parent.parents:
            values = (before[0], before[2], before[3], point, after[0], after[1])
            matches.append({key: values[index] for index, key in enumerate(MOUNT_FIELDS)})
    if not matches:
        return None
    longest = max(len(row["mountpoint"]) for row in matches)
    candidates = [row for row in matches if len(row["mountpoint"]) == longest]
    return candidates[0] if len(candidates) == 1 else None


def filesystem_metadata() -> dict[str, Any]:
    mountinfo: dict[str, Any] = {
        "status": "unavailable",
        "observed_bytes": 0,
        "observed_sha256": digest(b""),
        "selected_line": "",
        "mount": None,
    }
    row: dict[str, Any] = {
        "path": str(PARENT),
        "status": "unavailable",
        "observed_utc": timestamp(),
        "st_dev": None,
        "statvfs": None,
        "mountinfo": mountinfo,
    }
    try:
        fd = open_directory(PARENT)
        try:
            row["st_dev"] = os.fstat(fd).st_dev
            values = os.fstatvfs(fd)
            row["statvfs"] = {key: getattr(values, key) for key in STATVFS_FIELDS}
            row["status"] = "ok"
        finally:
            os.close(fd)
        with open("/proc/self/mountinfo", "rb") as source:
            raw = source.read(INPUT_LIMIT + 1)
        mountinfo.update(observed_bytes=min(len(raw), INPUT_LIMIT), observed_sha256=digest(raw[:INPUT_LIMIT]))
        if len(raw) > INPUT_LIMIT:
            mountinfo["status"] = "output_limit"
        else:
            text = raw.decode("utf-8")
            mount = parse_mountinfo(text, PARENT)
            mountinfo["status"] = "ok" if mount is not None else "invalid"
            mountinfo["mount"] = mount
            if mount is not None:
                mountinfo["selected_line"] = next(
                    line + "\n" for line in text.splitlines() if line.split()[0] == mount["mount_id"]
                )
    except FileNotFoundError:
        pass
    except (ValueError, UnicodeError):
        row["status"] = "invalid"
    except OSError:
        row["status"] = "error"
    return row


def cgroup_path(config: dict[str, Any]) -> Path | None:
    value = config.get("SLURM_CONF")
    if not isinstance(value, str):
        return None
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts or path.name != "slurm.conf" or str(path) != value:
        return None
    return path.parent / "cgroup.conf"


def cgroup_metadata(config: dict[str, Any]) -> dict[str, Any]:
    path = cgroup_path(config)
    row: dict[str, Any] = {
        "path": str(path) if path else None,
        "observed_utc": timestamp(),
        "status": "unavailable",
        "stdout": "",
        "stdout_sha256": digest(b""),
        "observed_bytes": 0,
        "observed_sha256": digest(b""),
        "fields": dict.fromkeys(CGROUP_FIELDS),
        "identity": None,
    }
    if path is None:
        return row
    try:
        parent = open_directory(path.parent, trusted=True)
        try:
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
            with os.fdopen(fd, "rb") as source:
                info = os.fstat(source.fileno())
                if (
                    not stat.S_ISREG(info.st_mode)
                    or info.st_uid != 0
                    or info.st_mode & 0o022
                    or info.st_nlink != 1
                ):
                    raise ValueError("Untrusted configuration file")
                row["identity"] = {
                    "uid": info.st_uid,
                    "gid": info.st_gid,
                    "mode": info.st_mode,
                    "device": info.st_dev,
                    "inode": info.st_ino,
                    "size": info.st_size,
                }
                raw = source.read(INPUT_LIMIT + 1)
                after = os.fstat(source.fileno())
                if (info.st_size, info.st_mtime_ns, info.st_ctime_ns) != (
                    after.st_size,
                    after.st_mtime_ns,
                    after.st_ctime_ns,
                ):
                    raise ValueError("Configuration changed while reading")
            row.update(observed_bytes=min(len(raw), INPUT_LIMIT), observed_sha256=digest(raw[:INPUT_LIMIT]))
            if len(raw) > INPUT_LIMIT:
                row["status"] = "output_limit"
            else:
                text = raw.decode("utf-8")
                selected = project_settings(text, CGROUP_FIELDS)
                if len(selected.encode()) > OUTPUT_LIMIT:
                    row["status"] = "output_limit"
                elif not text.endswith("\n") or not clean_text(selected):
                    row["status"] = "invalid"
                else:
                    row.update(
                        status="ok",
                        stdout=selected,
                        stdout_sha256=digest(selected.encode()),
                        fields=parse_settings(selected, CGROUP_FIELDS, "ok"),
                    )
        finally:
            os.close(parent)
    except FileNotFoundError:
        pass
    except (ValueError, UnicodeError):
        row["status"] = "invalid"
    except OSError:
        row["status"] = "error"
    return row


def collect() -> dict[str, Any]:
    deadline = time.monotonic() + TOTAL_SECONDS
    result: dict[str, Any] = {
        "schema_version": 2,
        "mode": "read-only-admission",
        "observed_utc": timestamp(),
        "identity": {
            "hostname": platform.node(),
            "uid": os.getuid(),
            "principal": pwd.getpwuid(os.getuid()).pw_name,
        },
        "course_root": course_metadata(),
        "filesystem": filesystem_metadata(),
        "commands": {},
        "launch_authorized": False,
        "provisioning_authorized": False,
        "runtime_verified": False,
        "allocation_bound_verified": False,
        "containment_verified": False,
    }
    for name in COMMANDS:
        result["commands"][name] = run_command(name, min(deadline, time.monotonic() + COMMAND_SECONDS))
    result["cgroup_config"] = cgroup_metadata(result["commands"]["config"]["fields"])
    return result


def main() -> None:
    def expired(signum: int, frame: Any) -> None:
        raise ObservationDeadline("Admission observation deadline")

    signal.signal(signal.SIGALRM, expired)
    signal.alarm(HARD_SECONDS)
    try:
        result = collect()
        encoded = json.dumps(result)
        if len(encoded.encode()) > REPORT_LIMIT:
            raise ValueError("Admission report exceeds bound")
    except (OSError, ValueError, ObservationDeadline):
        raise SystemExit("Read-only admission observation incomplete") from None
    finally:
        signal.alarm(0)
    print("\n" + BEGIN, flush=True)
    print(encoded, flush=True)
    print(END, flush=True)


if __name__ == "__main__":
    main()
