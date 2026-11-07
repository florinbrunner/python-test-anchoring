"""Fixed trusted boundary probe. Never reads caller source or imports a test suite."""

import errno
import json
import os
import socket
import sys
from pathlib import Path


def observe() -> dict[str, object]:
    """Observe effective restrictions with only harmless bounded operations."""
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
    cgroup = Path("/sys/fs/cgroup")
    limits = {
        name: (cgroup / name).read_text().strip()
        for name in ("memory.max", "memory.swap.max", "pids.max", "cpu.max")
    }
    mounts = {}
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        fields = line.split()
        if fields[4] in {"/", "/tmp", "/dev", "/dev/shm", "/sys/fs/cgroup"}:
            mounts[fields[4]] = {"options": fields[5], "filesystem": fields[fields.index("-") + 1]}
    root_write_errno = None
    try:
        Path("/team18-probe-write").write_bytes(b"probe")
    except OSError as error:
        root_write_errno = error.errno
    socket_errno = None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM):
            pass
    except OSError as error:
        socket_errno = error.errno
    temporary = Path("/tmp/probe")
    fresh_tmp = not any(Path("/tmp").iterdir())
    temporary.write_bytes(b"trusted probe")
    tmp_roundtrip = temporary.read_bytes() == b"trusted probe"
    temporary.unlink()
    stat = os.statvfs("/tmp")
    evidence = {
        "kind": "trusted_boundary_probe_v1",
        "python": sys.version.split()[0],
        "uid": os.getuid(),
        "gid": os.getgid(),
        "cap_effective": status["CapEff"].strip(),
        "no_new_privileges": status["NoNewPrivs"].strip(),
        "seccomp": status["Seccomp"].strip(),
        "limits": limits,
        "mounts": mounts,
        "tmp_bytes": stat.f_blocks * stat.f_frsize,
        "fresh_tmp": fresh_tmp,
        "tmp_roundtrip": tmp_roundtrip,
        "root_write_denied": root_write_errno in {errno.EACCES, errno.EROFS},
        "socket_denied": socket_errno == errno.EPERM,
        "interfaces": sorted(p.name for p in Path("/sys/class/net").iterdir()),
        "active_nonloopback_interfaces": sorted(
            p.name
            for p in Path("/sys/class/net").iterdir()
            if p.name != "lo" and p.is_dir() and (p / "operstate").read_text().strip() == "up"
        ),
        "ipv4_routes": Path("/proc/net/route").read_text().splitlines()[1:],
        "dev_writable": os.access("/dev", os.W_OK),
        "environment": dict(os.environ),
        "host_paths_absent": not any(
            Path(p).exists() for p in ("/var/run/docker.sock", "/Users", "/workspace")
        ),
    }
    return evidence


def main() -> None:
    """Emit only the fixed trusted boundary observations."""
    print(json.dumps(observe(), sort_keys=True))


if __name__ == "__main__":
    main()
