"""Fixed read-only PACE payload; compatible with isolated Python 3.7+ startup.

No imports of course, site, GPU, model or generated-test code. Run only through the
reviewed manual transport. Each command has bounded output and time.
"""

from __future__ import annotations

import datetime
import gzip
import json
import os
import platform
import selectors
import shutil
import signal
import stat
import subprocess
import time
from pathlib import Path
from typing import Any

BEGIN = "TEAM18_PACE_COMPATIBILITY_BEGIN_v1"
END = "TEAM18_PACE_COMPATIBILITY_END_v1"
COURSE = Path("/storage/ice1/6/2/fbrunner3/python-test-anchoring")
KNOWN_PYTHON = Path(
    "/storage/pace-apps/spack/packages/linux-rhel9-x86_64_v3/gcc-11.3.1/"
    "python-3.11.9-3hh2x6apwv7ofr5ymaux56q7df3a6e22/bin/python3.11"
)
OUTPUT_LIMIT = 16_384
COMMAND_SECONDS = 12
TOTAL_SECONDS = 150
TOOLS = ("sbatch", "scontrol", "scancel", "sinfo", "sacctmgr", "pace-quota")


def stop_child(process: subprocess.Popen[bytes]) -> None:
    """Only signal the new session created for this command, then reap its child."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait(timeout=2)


def bounded_command(argv: list[str], deadline: float) -> dict[str, Any]:
    result: dict[str, Any] = {"argv": argv, "exit": None, "status": "error", "stdout": ""}
    output = bytearray()
    process = None
    try:
        process = subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "PYTHONDONTWRITEBYTECODE": "1"},
        )
        assert process.stdout is not None
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    result["status"] = "timeout"
                    break
                if not selector.select(min(remaining, 0.2)):
                    continue
                chunk = os.read(process.stdout.fileno(), min(4096, OUTPUT_LIMIT + 1 - len(output)))
                if not chunk:
                    selector.unregister(process.stdout)
                    continue
                output.extend(chunk)
                if len(output) > OUTPUT_LIMIT:
                    result["status"] = "output_limit"
                    break
            else:
                try:
                    process.wait(timeout=max(0.001, deadline - time.monotonic()))
                    result["status"] = "ok" if process.returncode == 0 else "nonzero"
                except subprocess.TimeoutExpired:
                    result["status"] = "timeout"
    except OSError as exc:
        result["error"] = type(exc).__name__
    finally:
        if process is not None:
            stop_child(process)
            result["exit"] = process.returncode
            if process.stdout is not None:
                process.stdout.close()
    result["stdout"] = bytes(output[:OUTPUT_LIMIT]).decode("utf-8", errors="replace")
    return result


def metadata(path: Path) -> dict[str, Any]:
    row: dict[str, Any] = {"path": str(path), "exists": False}
    try:
        info = path.lstat()  # Includes dangling symlinks; never treats them as absent.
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
    except OSError as exc:
        row["error"] = type(exc).__name__
    return row


def trusted_executable(path: Path) -> bool:
    """Refuse user-owned or writable executable targets and directory ancestors."""
    try:
        resolved = path.resolve(strict=True)
        info = resolved.stat()
        if not stat.S_ISREG(info.st_mode) or not info.st_mode & 0o111:
            return False
        for component in dict.fromkeys((resolved, *resolved.parents, *path.parents)):
            item = component.stat()
            if item.st_uid == os.getuid() or item.st_mode & 0o022:
                return False
        return True
    except OSError:
        return False


def course_metadata() -> dict[str, Any]:
    components = [metadata(path) for path in reversed((COURSE, *COURSE.parents))]
    root = components[-1]
    parent = components[-2]
    safe = all(row.get("exists") and not row.get("symlink") for row in components[:-1])
    safe = safe and parent.get("directory") is True and parent.get("uid") == os.getuid()
    safe = safe and not root["exists"] and "error" not in root
    # An existing root is refused without enumerating or touching its contents.
    return {"components": components, "fresh_root_candidate": safe, "existing_root_refused": root["exists"]}


def local_nil_documentation(sbatch_path: str | None) -> dict[str, Any]:
    """Read bounded installed documentation, never invoke a pager or login shell."""
    candidates = [Path("/usr/share/man/man1/sbatch.1.gz")]
    if sbatch_path:
        candidates.append(Path(sbatch_path).resolve().parent.parent / "share/man/man1/sbatch.1.gz")
    rows = []
    for path in dict.fromkeys(candidates):
        row: dict[str, Any] = {"path": str(path), "status": "missing", "nil_excerpt": None}
        try:
            with gzip.open(path, "rb") as source:
                data = source.read(262_145)
            if len(data) > 262_144:
                row["status"] = "output_limit"
            else:
                text = data.decode("utf-8", errors="replace")
                position = text.find("NIL")
                row["status"] = "read"
                if position >= 0:
                    row["nil_excerpt"] = text[max(0, position - 160) : position + 640]
        except FileNotFoundError:
            pass
        except (OSError, EOFError) as exc:
            row["status"] = type(exc).__name__
        rows.append(row)
    return {"documents": rows, "support_verified": False}


def collect() -> dict[str, Any]:
    deadline = time.monotonic() + TOTAL_SECONDS
    result: dict[str, Any] = {
        "schema_version": 1,
        "observed_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),  # noqa: UP017 - Python 3.7+ bootstrap
        "identity": {"hostname": platform.node(), "uid": os.getuid(), "principal": ""},
        "platform": {
            "system": platform.system(),
            "architecture": platform.machine(),
            "libc": list(platform.libc_ver()),
        },
        "known_python": metadata(KNOWN_PYTHON),
        "course_root": course_metadata(),
        "tools": {},
        "commands": {},
        "launch_authorized": False,
        "runtime_verified": False,
    }
    import pwd

    result["identity"]["principal"] = pwd.getpwuid(os.getuid()).pw_name
    paths: dict[str, str] = {}
    for tool in TOOLS:
        path = shutil.which(tool)
        row = metadata(Path(path)) if path else {"path": None, "exists": False}
        result["tools"][tool] = row
        if path:
            resolved = Path(path).resolve()
            if trusted_executable(resolved):
                paths[tool] = str(resolved)
    checks = {
        "python_identity": [
            str(KNOWN_PYTHON.resolve()) if trusted_executable(KNOWN_PYTHON) else "",
            "-I",
            "-S",
            "-B",
            "-c",
            "import sys,sysconfig,json; print(json.dumps({'version':list(sys.version_info[:3]),'executable':sys.executable,'platform':sysconfig.get_platform(),'soabi':sysconfig.get_config_var('SOABI')}))",
        ],
        "quota": [paths.get("pace-quota", "")],
        "slurm_version": [paths.get("sbatch", ""), "--version"],
        "slurm_help": [paths.get("sbatch", ""), "--help"],
        "association": [
            paths.get("sacctmgr", ""),
            "-nP",
            "show",
            "assoc",
            "where",
            "user=fbrunner3",
            "format=Cluster,Account,Partition,QOS",
        ],
        "partitions": [paths.get("sinfo", ""), "-h", "-o", "%P|%a|%l|%c|%m|%G"],
        "partition_policy": [paths.get("scontrol", ""), "show", "partition"],
    }
    for name, argv in checks.items():
        if not argv[0] or time.monotonic() >= deadline:
            result["commands"][name] = {"argv": argv, "exit": None, "status": "unavailable", "stdout": ""}
        else:
            result["commands"][name] = bounded_command(
                argv, min(deadline, time.monotonic() + COMMAND_SECONDS)
            )
    result["nil_documentation"] = local_nil_documentation(paths.get("sbatch"))
    return result


def main() -> None:
    # Also bounds direct filesystem metadata calls. No report on interruption.
    def expired(signum: int, frame: Any) -> None:
        raise TimeoutError("metadata deadline")

    signal.signal(signal.SIGALRM, expired)
    signal.alarm(TOTAL_SECONDS + 5)
    try:
        result = collect()
    except (OSError, TimeoutError):
        raise SystemExit("Read-only metadata collection incomplete") from None
    finally:
        signal.alarm(0)
    # A terminal authentication prompt may not end in a newline. Keep BEGIN on
    # its own line so strict framing can discard that prompt without saving it.
    print("\n" + BEGIN, flush=True)
    print(json.dumps(result), flush=True)
    print(END, flush=True)


if __name__ == "__main__":
    main()
