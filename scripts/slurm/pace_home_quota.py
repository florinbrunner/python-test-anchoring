"""Native home quota interpretation for the fixed course root; no write authority.

The archived collector's unknown fields remain raw evidence. This adapter gives
only a fresh user-quota/shared-filesystem capacity observation, never a reserved
allocation, proof of every applicable limit, or permission to provision.
"""

from __future__ import annotations

import json
import re
import stat
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from scripts.slurm import pace_home as home
from scripts.slurm import pace_home_validation as validation
from scripts.slurm import pace_metadata as metadata
from scripts.slurm import pace_runtime as runtime

COURSE = home.CANDIDATE
PARENT = home.PARENT
UID = home.base.UID
SOURCE = "172.27.5.33:/ice/ice_home/6/2/fbrunner3"
VERSION = (
    "Quota utilities version 4.09.\n"
    "Compiled with: USE_LDAP_MAIL_LOOKUP EXT2_DIRECT RPC RPC_SETQUOTA BSD_BEHAVIOUR\n"
    "Bugs to jack@suse.cz\n"
)
RPC_MAXIMUM = 2**32 - 1


@dataclass(frozen=True)
class Capacity:
    nominal_user_bytes: int
    available_entries: int
    reported_used_entries: int
    reported_soft_entries: int
    reported_hard_entries: int
    entry_limit_semantics: str
    filesystem_free_bytes: int
    filesystem_free_entries: int


def native_headroom(text: str, *, version: str, source: str, uid: int) -> tuple[int, int, int, int]:
    """Parse the one unscaled 4.09 user row; ``blocks`` means 1024-byte kbytes."""
    banner = version.splitlines()
    if (
        len(version.encode()) > 4096
        or len(banner) != 3
        or banner[0] != "Quota utilities version 4.09."
        or re.fullmatch(r"Compiled with: [A-Z0-9_ ]+", banner[1]) is None
        or re.fullmatch(r"Bugs to [A-Za-z0-9_.+@-]+", banner[2]) is None
        or not source
        or len(source.encode()) > 4096
        or any(ord(char) < 33 or ord(char) == 127 for char in source)
        or type(uid) is not int
        or uid != UID
    ):
        raise ValueError("Native quota version, source or principal changed")
    if len(text.encode()) > home.LIMITS["command_output_bytes"] or any(
        ord(char) < 32 and char not in "\t\n\r" or ord(char) == 127 for char in text
    ):
        raise ValueError("Unexpected native quota output")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if (
        len(lines) != 3
        or lines[0] != f"Disk quotas for user fbrunner3 (uid {UID}):"
        or lines[1].split() != "Filesystem blocks quota limit grace files quota limit grace".split()
    ):
        raise ValueError("Ambiguous native quota header or rows")
    fields = lines[2].split()
    # Any exceeded marker, grace period, human-readable suffix or second row
    # fails this exact grammar. Zero limits are unknown/unlimited, not headroom.
    if (
        len(fields) != 7
        or fields[0] != source
        or any(re.fullmatch(r"[0-9]{1,20}", value) is None for value in fields[1:])
    ):
        raise ValueError("Ambiguous native quota values or grace state")
    used, soft, hard, files, file_soft, file_hard = map(int, fields[1:])
    if (
        not 0 < soft <= hard < 2**64
        or used >= soft
        or not 0 < file_soft <= file_hard <= RPC_MAXIMUM
        or files >= file_soft
    ):
        raise ValueError("Native quota limits are exceeded or unknown")
    return (soft - used) * 1024, files, file_soft, file_hard


def interpret(
    observation: dict[str, Any],
    *,
    required_bytes: int,
    required_entries: int,
    now: datetime | None = None,
) -> Capacity:
    """Admit a finite demand against fresh bound observations, without mutation."""
    if any(type(value) is not int or value < 0 for value in (required_bytes, required_entries)):
        raise ValueError("Invalid home capacity requirement")
    validation.validate_metadata(observation)
    observed = observation["home"]
    quota = observation["quota"]
    current = now or datetime.now(UTC)
    started = datetime.fromisoformat(observed["started_utc"])
    finished = datetime.fromisoformat(observed["finished_utc"])
    if not 0 <= (current - started).total_seconds() <= 900 or finished > current:
        raise ValueError("Home quota observation is stale or future-dated")
    parent = observed["parent_before"]
    mount = observed["mount_before"]
    if (
        observed["status"] != "ok"
        or parent is None
        or parent["uid"] != UID
        or not stat.S_ISDIR(parent["mode"])
        or parent["mode"] & 0o077
        or mount is None
        or mount["record"]["filesystem_type"] != "nfs4"
        or mount["record"]["mountpoint"] != str(PARENT)
        or mount["record"]["root"] != "/"
        or quota["filesystem"] != str(PARENT)
        or not quota["selected"]
        or quota["version"]["status"] != "ok"
        or quota["version"]["exit"] != 0
        or quota["native_user"]["status"] != "ok"
        or quota["native_user"]["exit"] != 0
    ):
        raise ValueError("Home parent, mount or native quota observation is not admitted")
    candidate = observed["candidate_before"]
    if candidate is not None and (
        candidate["uid"] != UID
        or not stat.S_ISDIR(candidate["mode"])
        or candidate["mode"] & 0o077
        or candidate["device"] != parent["device"]
        or observed["candidate_mount_before"] != int(mount["record"]["mount_id"])
    ):
        raise ValueError("Course root ownership or mount differs from home parent")
    free, used_entries, soft_entries, hard_entries = native_headroom(
        quota["native_user"]["stdout"],
        version=quota["version"]["stdout"],
        source=mount["record"]["source"],
        uid=observation["identity"]["uid"],
    )
    fs = observed["statvfs"]
    fs_entries = fs["available_inodes"]
    if type(fs_entries) is not int or fs_entries < 0:
        raise ValueError("Shared filesystem entry availability is unknown")
    # UINT32_MAX can be a native RPC ceiling. Retain that report, but do not
    # turn it into billions of supposedly available/reserved user entries.
    usable_limits = [limit for limit in (soft_entries, hard_entries) if limit < RPC_MAXIMUM]
    entries = min(fs_entries, min(usable_limits) - used_entries) if usable_limits else fs_entries
    semantics = "finite_reported_limit" if usable_limits else "reported_rpc_maximum_unresolved"
    if min(free, fs["available_bytes"]) < required_bytes or entries < required_entries:
        raise ValueError("Insufficient fresh native home quota or shared filesystem capacity")
    return Capacity(
        free, entries, used_entries, soft_entries, hard_entries, semantics, fs["available_bytes"], fs_entries
    )


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate home quota JSON key")
        result[key] = value
    return result


def from_text(text: str, *, required_bytes: int, required_entries: int) -> Capacity:
    """A runtime observation is bounded JSON, never legacy scratch quota text."""
    if len(text.encode()) > home.LIMITS["report_bytes"]:
        raise ValueError("Home quota evidence exceeds bound")
    return interpret(
        json.loads(text, object_pairs_hook=_unique_object),
        required_bytes=required_bytes,
        required_entries=required_entries,
    )


def observe(deadline: float) -> str:
    """Supervise the unchanged observer's real alarm under the caller deadline."""
    if time.monotonic() + 25 >= deadline:
        raise ValueError("Insufficient time for bounded native home quota observation")
    if not metadata.trusted_executable(metadata.KNOWN_PYTHON):
        raise ValueError("Untrusted native home observer interpreter")
    # Fixed reviewed checkout; no installed imports, shell, ambient Python path,
    # credential environment or caller-selectable destination. main installs the
    # advertised alarm; the supervisor bounds output/time, signals its process
    # group and confirms the direct child is reaped. This is not job containment.
    code = (
        "import sys; sys.path.insert(0, " + repr(str(COURSE / "checkouts/pilot")) + "); "
        "from scripts.slurm import pace_home; pace_home.main()"
    )
    result = runtime.run_command(
        [str(metadata.KNOWN_PYTHON), "-I", "-S", "-B", "-c", code],
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": "/nonexistent"},
        cwd=PARENT,
        deadline=min(deadline, time.monotonic() + home.LIMITS["hard_seconds"]),
        max_output_bytes=home.LIMITS["report_bytes"] + 128,
    )
    if (
        result.status != "ok"
        or result.returncode != 0
        or not result.group_cleanup_signalled
        or not result.direct_child_reaped
    ):
        raise ValueError("Native home observer did not complete cleanly")
    output = result.output.decode("utf-8")
    prefix, suffix = "\n" + home.BEGIN + "\n", "\n" + home.END + "\n"
    if not output.startswith(prefix) or not output.endswith(suffix):
        raise ValueError("Invalid native home observation frame")
    text = output[len(prefix) : -len(suffix)]
    if len(text.encode()) > home.LIMITS["report_bytes"]:
        raise ValueError("Home quota evidence exceeds bound")
    return text
