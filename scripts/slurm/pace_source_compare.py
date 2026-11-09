"""Compare a private source snapshot with fixed Mac candidates without executing or extracting it."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import platform
import signal
import stat
import sys
import time
from pathlib import Path
from typing import Any

from scripts.slurm import pace_preflight as transport
from scripts.slurm import pace_source_snapshot as snapshot
from scripts.slurm import pace_source_snapshot_validation as validation
from scripts.slurm import pace_storage as base

CANDIDATES = {
    "soccer-twos-starter-main": (Path("/Users/florinbrunner/Documents/soccer-twos-starter-main"),),
    "soccer-twos-florin": (Path("/Users/florinbrunner/Documents/soccer-twos-florin"),),
    "soccer-twos-deprecated": (
        Path("/Users/florinbrunner/Documents/soccer-twos-starter-original"),
        Path("/Users/florinbrunner/Documents/soccer-twos-starter-v2"),
    ),
    "ray_results_deprecated": (),
}


class DarwinStatFS(ctypes.Structure):
    """64-bit Darwin ABI from the installed Apple SDK sys/mount.h.

    __DARWIN_STRUCT_STATFS64 uses fsid_t=int32_t[2] and PATH_MAX=1024.
    sys/cdefs.h selects the plain symbol on arm64 and $INODE64 on x86_64.
    Only descriptor-derived mount identities are retained, never path traversal.
    """

    _fields_ = [
        ("f_bsize", ctypes.c_uint32),
        ("f_iosize", ctypes.c_int32),
        ("f_blocks", ctypes.c_uint64),
        ("f_bfree", ctypes.c_uint64),
        ("f_bavail", ctypes.c_uint64),
        ("f_files", ctypes.c_uint64),
        ("f_ffree", ctypes.c_uint64),
        ("f_fsid", ctypes.c_int32 * 2),
        ("f_owner", ctypes.c_uint32),
        ("f_type", ctypes.c_uint32),
        ("f_flags", ctypes.c_uint32),
        ("f_fssubtype", ctypes.c_uint32),
        ("f_fstypename", ctypes.c_char * 16),
        ("f_mntonname", ctypes.c_char * 1024),
        ("f_mntfromname", ctypes.c_char * 1024),
        ("f_flags_ext", ctypes.c_uint32),
        ("f_reserved", ctypes.c_uint32 * 7),
    ]


def descriptor_mount(fd: int) -> tuple[Any, ...]:
    """Fail closed if the actual descriptor's mount identity is unavailable."""
    if sys.platform == "linux":
        return ("linux", base.mount_id(fd))
    if sys.platform != "darwin" or platform.machine() not in {"arm64", "x86_64"}:
        raise ValueError("Descriptor mount identity unsupported")
    if ctypes.sizeof(DarwinStatFS) != 2168 or ctypes.sizeof(ctypes.c_void_p) != 8:
        raise ValueError("Descriptor mount ABI unsupported")
    symbol = "fstatfs" if platform.machine() == "arm64" else "fstatfs$INODE64"
    try:
        library = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
        call = getattr(library, symbol)
    except (OSError, AttributeError):
        raise ValueError("Descriptor mount API unavailable") from None
    call.argtypes = [ctypes.c_int, ctypes.POINTER(DarwinStatFS)]
    call.restype = ctypes.c_int
    info = DarwinStatFS()
    if call(fd, ctypes.byref(info)) != 0:
        raise ValueError("Descriptor mount observation failed")
    names = (bytes(info.f_fstypename), bytes(info.f_mntonname), bytes(info.f_mntfromname))
    if any(not name or len(name) >= cap for name, cap in zip(names, (16, 1024, 1024), strict=True)):
        raise ValueError("Descriptor mount identity malformed")
    return ("darwin", tuple(info.f_fsid), info.f_type, *names)


def read_local(path: Path, maximum: int, *, private: bool = False, root: Path | None = None) -> bytes:
    """Keep and recheck no-follow ancestors, descriptor mounts and file identity."""
    if not path.is_absolute() or any(p in {".", ".."} for p in path.parts):
        raise ValueError("Invalid local path")
    boundary = path.parent if root is None else root
    if not boundary.is_absolute() or boundary not in path.parents:
        raise ValueError("Invalid local boundary")
    started = time.monotonic()
    device = None
    mount = None
    current = Path("/")
    fds: list[int] = []
    observations: list[tuple[int, str, dict[str, int]]] = []
    scoped_fds: list[int] = []
    try:
        fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        fds.append(fd)
        if boundary == current:
            device, mount = os.fstat(fd).st_dev, descriptor_mount(fd)
            scoped_fds.append(fd)
        for part in path.parts[1:-1]:
            current = current / part
            before = base.identity(os.stat(part, dir_fd=fd, follow_symlinks=False))
            if (
                not stat.S_ISDIR(before["mode"])
                or before["uid"] not in {0, os.getuid()}
                or before["mode"] & 0o022
            ):
                raise ValueError("Untrusted local ancestor")
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            fds.append(child)
            observations.append((fd, part, before))
            if base.identity(os.fstat(child)) != before:
                raise ValueError("Local ancestor changed")
            if current == boundary:
                device, mount = before["device"], descriptor_mount(child)
                if descriptor_mount(fd) != mount:
                    raise ValueError("Local root is a mounted alias")
            if mount is not None:
                if before["device"] != device or descriptor_mount(child) != mount:
                    raise ValueError("Local source crosses a mount")
                scoped_fds.append(child)
            fd = child
        if mount is None or descriptor_mount(fd) != mount:
            raise ValueError("Local boundary mount unavailable")
        name = path.name
        before = base.identity(os.stat(name, dir_fd=fd, follow_symlinks=False))
        if (
            not stat.S_ISREG(before["mode"])
            or before["uid"] != os.getuid()
            or before["nlink"] != 1
            or before["mode"] & (0o077 if private else 0o022)
            or before["size"] > maximum
        ):
            raise ValueError("Untrusted local file")
        if before["device"] != device:
            raise ValueError("Local source crosses a filesystem")
        child = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        fds.append(child)
        if base.identity(os.fstat(child)) != before or descriptor_mount(child) != mount:
            raise ValueError("Local file identity or mount changed")
        scoped_fds.append(child)
        data = bytearray()
        while len(data) <= maximum:
            if time.monotonic() - started > 30:
                raise ValueError("Local file read deadline")
            chunk = os.read(child, min(65536, maximum + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
        if (
            len(data) != before["size"]
            or base.identity(os.fstat(child)) != before
            or base.identity(os.stat(name, dir_fd=fd, follow_symlinks=False)) != before
        ):
            raise ValueError("Local file changed")
        for index, (parent, part, original) in enumerate(observations):
            if (
                base.identity(os.stat(part, dir_fd=parent, follow_symlinks=False)) != original
                or base.identity(os.fstat(fds[index + 1])) != original
            ):
                raise ValueError("Local ancestor changed")
        if any(descriptor_mount(observed) != mount for observed in scoped_fds):
            raise ValueError("Local source mount changed")
        return bytes(data)
    finally:
        for fd in reversed(fds):
            os.close(fd)


def load_report(path: Path) -> tuple[dict[str, Any], str]:
    raw = read_local(path, snapshot.LIMITS["report_bytes"] + 65536, private=True)
    try:
        document = json.loads(raw, object_pairs_hook=transport._unique_metadata)
    except (ValueError, UnicodeError):
        raise validation.CollectionError("Invalid private source report") from None
    fields = {
        "owner",
        "purpose",
        "review_by",
        "retention",
        "payload_sha256",
        "transport_sha256",
        "metadata",
        "validator_sha256",
        "payload_components_sha256",
        "helper_sha256",
    }
    if type(document) is not dict or set(document) != fields:
        raise validation.CollectionError("Unexpected private source report fields")
    source, components = transport.payload_source(snapshot.MODE)
    if (
        document["payload_sha256"] != hashlib.sha256(source.encode()).hexdigest()
        or document["payload_components_sha256"] != components
        or document["helper_sha256"] != transport.helper_hashes(snapshot.MODE)
        or document["transport_sha256"] != hashlib.sha256(Path(transport.__file__).read_bytes()).hexdigest()
        or document["validator_sha256"] != hashlib.sha256(Path(validation.__file__).read_bytes()).hexdigest()
    ):
        raise validation.CollectionError("Private source report requires its exact reviewed helpers")
    validation.validate_metadata(document["metadata"])
    return document["metadata"], hashlib.sha256(raw).hexdigest()


def compare(metadata: dict[str, Any], report_hash: str) -> dict[str, Any]:
    validation.validate_metadata(metadata)
    rows = []
    local_bytes = 0
    deadline = time.monotonic() + snapshot.LIMITS["traversal_seconds"]
    for root in metadata["directories"]:
        for item in root["files"]:
            candidates = []
            for candidate in CANDIDATES[Path(root["root"]).name] if item["kind"] == "source" else ():
                result: dict[str, Any] = {
                    "root": str(candidate),
                    "status": "unavailable",
                    "sha256": None,
                    "bytes": None,
                }
                try:
                    if local_bytes >= 2 * snapshot.LIMITS["source_bytes"] or time.monotonic() >= deadline:
                        raise ValueError("Local comparison limit")
                    raw = read_local(
                        candidate / item["path"],
                        min(snapshot.LIMITS["file_bytes"], 2 * snapshot.LIMITS["source_bytes"] - local_bytes),
                        root=candidate,
                    )
                    local_bytes += len(raw)
                    digest = hashlib.sha256(raw).hexdigest()
                    result.update(
                        status="match" if digest == item["sha256"] else "different",
                        sha256=digest,
                        bytes=len(raw),
                    )
                except FileNotFoundError:
                    result["status"] = "missing"
                except (OSError, ValueError):
                    pass
                candidates.append(result)
            rows.append(
                {
                    "root": root["root"],
                    "path": item["path"],
                    "kind": item["kind"],
                    "remote_sha256": item["sha256"],
                    "remote_bytes": item["bytes"],
                    "candidates": candidates,
                    "preserved_in_private_report": True,
                }
            )
    return {
        "mode": snapshot.MODE,
        "report_sha256": report_hash,
        "observed_utc": base.timestamp(),
        "root_status": {r["root"]: r["status"] for r in metadata["directories"]},
        "files": rows,
        "recreation_verified": False,
        "cleanup_authorized": False,
        "interpretation": "Exact selected bytes remain in the private report. Hash matches do not prove executable recipes, dependency closure or complete preservation of excluded/partial scopes.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--comparison", type=Path, required=True)
    args = parser.parse_args()

    def expired(signum: int, frame: Any) -> None:
        os._exit(70)

    signal.signal(signal.SIGALRM, expired)
    signal.alarm(snapshot.LIMITS["hard_seconds"])
    try:
        metadata, digest = load_report(args.report)
        result = compare(metadata, digest)
        directory = transport.report_directory(args.comparison)
        try:
            fd = os.open(
                args.comparison.name,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
                dir_fd=directory,
            )
            with os.fdopen(fd, "w") as out:
                json.dump(result, out, indent=2)
                out.write("\n")
                out.flush()
                os.fsync(out.fileno())
            os.fsync(directory)
        finally:
            os.close(directory)
        print("Private comparison saved; source contents were not extracted or displayed.")
    except (OSError, ValueError):
        raise SystemExit(
            "Comparison incomplete; no source was executed or extracted. Reconcile private files with the lead."
        ) from None
    finally:
        signal.alarm(0)


if __name__ == "__main__":
    main()
