"""Read local Docker metadata only. This command never starts or modifies containers."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from typing import Any

DOCKER_ADVISORY = "https://docs.docker.com/security/security-announcements/#docker-desktop-4443-security-update-cve-2025-9074"
RUNC_ADVISORY = "https://github.com/opencontainers/runc/security/advisories/GHSA-cgrx-mc8f-2prm"


def version_tuple(value: str) -> tuple[int, int, int] | None:
    """Unknown or prerelease versions do not establish a patched stable runtime."""
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", value)
    if match is None:
        return None
    return int(match[1]), int(match[2]), int(match[3])


def assess(server: dict[str, Any], security_options: list[str]) -> dict[str, object]:
    """Identify known blockers; clearing these is never isolation verification.

    This is a dated negative check, not a complete vulnerability scanner. A later
    backend needs a fresh advisory review plus live isolation acceptance evidence.
    """
    platform_name = str(server.get("Platform", {}).get("Name", "unknown"))
    match = re.fullmatch(r"Docker Desktop (\d+\.\d+\.\d+)(?: \([^)]*\))?", platform_name)
    desktop = version_tuple(match[1]) if match else None
    components = server.get("Components", [])
    runc = next((str(c.get("Version")) for c in components if c.get("Name") == "runc"), "unknown")
    runc_version = version_tuple(runc)
    blockers = []
    if desktop is None:
        blockers.append("unrecognized_desktop_server_version")
    elif desktop < (4, 44, 3):
        blockers.append("Docker Desktop predates CVE-2025-9074 fix in 4.44.3")
    if runc_version is None:
        blockers.append("unrecognized_runc_version")
    elif runc_version < (1, 2, 8) or (1, 3, 0) <= runc_version < (1, 3, 3):
        blockers.append("runc predates CVE-2025-52881 fixes")
    if "name=seccomp,profile=unconfined" in security_options:
        blockers.append("daemon default seccomp is unconfined; explicit verified profile required")
    runtime_blockers = list(blockers)
    blockers.append("no implemented and independently verified execution backend")
    return {
        "execution_enabled": False,
        "evidence_type": "read-only metadata; not isolation verification",
        "server_platform": platform_name,
        "server_engine": str(server.get("Version", "unknown")),
        "runc": runc,
        "security_options": security_options,
        "blockers": blockers,
        "runtime_blockers": runtime_blockers,
        "advisories": [DOCKER_ADVISORY, RUNC_ADVISORY],
    }


def _read_json(arguments: list[str]) -> Any:
    result = subprocess.run(
        ["docker", "--context", "desktop-linux", *arguments],
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    if len(result.stdout) > 65_536:
        raise ValueError("Unexpectedly large runtime metadata")
    return json.loads(result.stdout)


def inspect_local_runtime() -> dict[str, object]:
    """Query only the explicit local Desktop context; refuse remote endpoints."""
    try:
        context = _read_json(["context", "inspect", "desktop-linux"])
        endpoint = context[0]["Endpoints"]["docker"]["Host"]
        if not isinstance(endpoint, str) or not endpoint.startswith("unix:///"):
            raise ValueError("Desktop context is not a local Unix socket")
        server = _read_json(["version", "--format", "{{json .Server}}"])
        security = _read_json(["info", "--format", "{{json .SecurityOptions}}"])
        if not isinstance(server, dict) or not isinstance(security, list):
            raise ValueError("Invalid runtime metadata shape")
        if not all(isinstance(option, str) for option in security):
            raise ValueError("Invalid security option")
        return assess(server, security)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, IndexError, AttributeError):
        # Do not echo daemon stderr or arbitrary local context data to callers.
        return {
            "execution_enabled": False,
            "evidence_type": "preflight unavailable",
            "blockers": ["runtime_metadata_unavailable_or_malformed"],
        }


def main() -> int:
    """Always exit nonzero until an actual verified backend exists."""
    print(json.dumps(inspect_local_runtime(), indent=2))
    return 1


if __name__ == "__main__":
    sys.exit(main())
