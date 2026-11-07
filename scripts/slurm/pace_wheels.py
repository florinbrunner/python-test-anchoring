"""Bounded wheel staging primitives; no CLI, installation or execution.

The caller must first establish live task authority, CPU allocation, a private
course-owned destination, fresh course-wide quota and a reviewed archive digest.
These functions do not grant that authority or impose an aggregate filesystem
quota. A process supervisor must bound blocking filesystem/network operations;
the deadline here is cooperative, with at most a ten-second socket timeout.
Failed files remain for explicit reconciliation and are never reused or deleted.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import stat
import struct
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO

MAX_RECORD = 5_000_000
MAX_INDEX = 8_000_000
CHUNK = 65_536
ARCHIVE_FILES = {
    "INPUT_SHA256SUMS",
    "METADATA_SHA256SUMS",
    "RANGE_SHA256SUMS",
    "WHEEL_SHA256SUMS",
    "index-sizes.json",
    "observation.json",
    "selection.json",
    "size-probe.py.txt",
}


@dataclass(frozen=True)
class Wheel:
    name: str
    version: str
    filename: str
    url: str
    sha256: str
    size: int
    entries: int
    unpacked_bytes: int
    largest_member_bytes: int
    central_offset: int
    central_bytes: int
    central_sha256: str
    footer_sha256: str


def _digest(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("Invalid SHA-256")
    return value


def _deadline(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if not math.isfinite(remaining) or remaining <= 0:
        raise ValueError("Wheel deadline expired")
    return min(10.0, remaining)


def _directory(path: Path, *, private: bool = False) -> int:
    """Open every absolute path component without following symlinks."""
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Expected absolute directory")
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        info = os.fstat(fd)
        if private and (info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700):
            raise ValueError("Staging directory must be owned and private")
        return fd
    except BaseException:
        os.close(fd)
        raise


def _read(path: Path, limit: int = MAX_RECORD) -> bytes:
    parent = _directory(path.parent)
    try:
        before = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > limit:
            raise ValueError("Invalid evidence file")
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(source.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or info.st_size > limit
                or (info.st_dev, info.st_ino) != (before.st_dev, before.st_ino)
            ):
                raise ValueError("Invalid evidence file")
            data = source.read(limit + 1)
            if len(data) > limit:
                raise ValueError("Evidence file too large")
            return data
    finally:
        os.close(parent)


def _checksums(data: bytes) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in data.decode("ascii").splitlines():
        digest, separator, name = line.partition("  ")
        if not separator or not name or name in result or any(ord(c) < 32 for c in name):
            raise ValueError("Invalid checksum manifest")
        result[name] = _digest(digest)
    return result


def _lock(data: bytes) -> dict[str, tuple[str, set[str]]]:
    result: dict[str, tuple[str, set[str]]] = {}
    current = ""
    for raw in data.decode("ascii").splitlines():
        line = raw.strip().removesuffix("\\").strip()
        if not line or line.startswith("#"):
            continue
        pin = re.fullmatch(r"([a-z0-9][a-z0-9.-]*)==([A-Za-z0-9.+_-]+)", line)
        digest = re.fullmatch(r"--hash=sha256:([a-f0-9]{64})", line)
        if pin and pin[1] not in result:
            current = pin[1]
            result[current] = (pin[2], set())
        elif digest and current:
            result[current][1].add(digest[1])
        else:
            raise ValueError("Invalid pinned lock")
    if len(result) != 198 or any(not row[1] for row in result.values()):
        raise ValueError("Incomplete pinned lock")
    return result


def _validate(wheel: Wheel) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_.+-]+\.whl", wheel.filename):
        raise ValueError("Invalid wheel filename")
    prefix = r"https://files\.pythonhosted\.org/packages/[a-f0-9]{2}/[a-f0-9]{2}/[a-f0-9]+/"
    if not re.fullmatch(prefix + re.escape(wheel.filename), wheel.url):
        raise ValueError("Unapproved wheel URL")
    for digest in (wheel.sha256, wheel.central_sha256, wheel.footer_sha256):
        _digest(digest)
    if any(
        type(n) is not int or n <= 0
        for n in (
            wheel.size,
            wheel.entries,
            wheel.unpacked_bytes,
            wheel.largest_member_bytes,
            wheel.central_offset,
            wheel.central_bytes,
        )
    ):
        raise ValueError("Invalid wheel dimensions")
    if (
        wheel.size >= 2**32
        or wheel.entries >= 65535
        or wheel.central_bytes > MAX_INDEX
        or wheel.central_offset + wheel.central_bytes != wheel.size - 22
        or wheel.largest_member_bytes > wheel.unpacked_bytes
    ):
        raise ValueError("Unsupported wheel dimensions")


def load_inventory(evidence_dir: Path, lock_path: Path, *, manifest_sha256: str) -> tuple[Wheel, ...]:
    """Load the exact reviewed archive, anchored by a separately reviewed digest."""
    manifest = _read(evidence_dir / "SHA256SUMS")
    if hashlib.sha256(manifest).hexdigest() != _digest(manifest_sha256):
        raise ValueError("Evidence binding mismatch")
    checksums = _checksums(manifest)
    if set(checksums) != ARCHIVE_FILES:
        raise ValueError("Unexpected evidence members")
    files = {name: _read(evidence_dir / name) for name in checksums}
    if any(hashlib.sha256(files[name]).hexdigest() != digest for name, digest in checksums.items()):
        raise ValueError("Evidence checksum mismatch")
    lock = _read(lock_path)
    if (
        hashlib.sha256(lock).hexdigest()
        != _checksums(files["INPUT_SHA256SUMS"])["requirements/inference.txt"]
    ):
        raise ValueError("Lock binding mismatch")
    pins = _lock(lock)
    selection = json.loads(files["selection.json"])
    indices = json.loads(files["index-sizes.json"])
    if (
        selection["selected_count"] != 198
        or len(selection["packages"]) != 198
        or len(indices["wheels"]) != 198
        or indices["unresolved"] != 0
        or selection["target"]["python"] != "3.11.9"
        or selection["target"]["platform_baseline"] != "x86_64-manylinux_2_31"
    ):
        raise ValueError("Unexpected reviewed target or count")
    sizes = {row["filename"]: row for row in indices["wheels"]}
    hashes = _checksums(files["WHEEL_SHA256SUMS"])
    ranges = _checksums(files["RANGE_SHA256SUMS"])
    if len(sizes) != 198 or len(hashes) != 198 or len(ranges) != 396:
        raise ValueError("Incomplete wheel evidence")
    wheels = []
    for package in selection["packages"]:
        selected = package["selected"]
        filename = selected["filename"]
        row = sizes[filename]
        wheel = Wheel(
            package["name"],
            package["version"],
            filename,
            selected["url"],
            hashes[filename],
            selected["size"],
            row["entries"],
            row["uncompressed_member_bytes"],
            row["largest_member_bytes"],
            row["central_offset"],
            row["central_bytes"],
            ranges[filename + ".central"],
            ranges[filename + ".footer"],
        )
        _validate(wheel)
        if (
            row["status"] != "ok"
            or row["footer_bytes"] != 22
            or row["name"] != wheel.name
            or row["compressed_wheel_bytes"] != wheel.size
            or selected["yanked"] is not False
            or pins[wheel.name][0] != wheel.version
            or wheel.sha256 not in pins[wheel.name][1]
        ):
            raise ValueError("Wheel does not match reviewed lock/index")
        wheels.append(wheel)
    if (
        {w.name for w in wheels} != set(pins)
        or {w.filename for w in wheels} != set(hashes)
        or sum(w.size for w in wheels) != selection["compressed_wheel_bytes"]
    ):
        raise ValueError("Incomplete inventory correspondence")
    return tuple(wheels)


def _entry_bytes(info: os.stat_result, block: int) -> int:
    logical = ((info.st_size + block - 1) // block) * block
    if stat.S_ISDIR(info.st_mode):
        logical = max(block, logical)
    return max(info.st_blocks * 512, logical)


def _usage(fd: int, block: int) -> int:
    info = os.fstat(fd)
    total = _entry_bytes(info, block)
    for name in os.listdir(fd):
        before = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if not (stat.S_ISDIR(before.st_mode) or stat.S_ISREG(before.st_mode)):
            raise ValueError("Unsupported staging content")
        child = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            item = os.fstat(child)
            if (
                item.st_uid != os.getuid()
                or item.st_dev != info.st_dev
                or (item.st_dev, item.st_ino) != (before.st_dev, before.st_ino)
            ):
                raise ValueError("Unowned staging content")
            if stat.S_ISDIR(item.st_mode):
                size = _usage(child, block)
            elif stat.S_ISREG(item.st_mode) and item.st_nlink == 1:
                size = _entry_bytes(item, block)
            else:
                raise ValueError("Unsupported staging content")
            total += size
        finally:
            os.close(child)
    return total


def allocated_bytes(directory: Path) -> int:
    """Conservatively count allocation and rounded lengths, rejecting links.

    The caller must keep this private tree exclusively owned during the operation.
    st_blocks alone can undercount delayed allocation; count the larger view.
    """
    fd = _directory(directory, private=True)
    try:
        fs = os.fstatvfs(fd)
        return _usage(fd, max(4096, fs.f_frsize or fs.f_bsize))
    finally:
        os.close(fd)


def _members(central: bytes, footer: bytes, wheel: Wheel) -> None:
    with zipfile.ZipFile(io.BytesIO(central + footer)) as archive:
        entries = archive.infolist()
        names: dict[str, bool] = {}
        for entry in entries:
            name = entry.filename[:-1] if entry.is_dir() else entry.filename
            if (
                entry.orig_filename != entry.filename
                or not name
                or name.startswith("/")
                or "\\" in name
                or ":" in name
                or any(ord(c) < 32 or ord(c) == 127 for c in name)
                or any(part in ("", ".", "..") for part in name.split("/"))
                or name in names
            ):
                raise ValueError("Unsafe or duplicate ZIP path")
            mode = entry.external_attr >> 16
            kind = stat.S_IFMT(mode)
            if (
                entry.flag_bits & 1
                or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                or kind not in (0, stat.S_IFREG, stat.S_IFDIR)
                or mode & 0o7000
                or (kind == stat.S_IFDIR and not entry.is_dir())
                or (kind == stat.S_IFREG and entry.is_dir())
                or (entry.is_dir() and entry.file_size != 0)
            ):
                raise ValueError("Unsupported ZIP member")
            names[name] = entry.is_dir()
        for name in names:
            parts = name.split("/")
            if any(names.get("/".join(parts[:n])) is False for n in range(1, len(parts))):
                raise ValueError("ZIP file/directory alias")
        if (
            len(entries) != wheel.entries
            or sum(x.file_size for x in entries) != wheel.unpacked_bytes
            or max(x.file_size for x in entries) != wheel.largest_member_bytes
        ):
            raise ValueError("ZIP expansion mismatch")


def _verify(source: BinaryIO, wheel: Wheel, deadline: float) -> None:
    _validate(wheel)
    info = os.fstat(source.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != wheel.size:
        raise ValueError("Wheel file size/type mismatch")
    source.seek(0)
    digest = hashlib.sha256()
    remaining = wheel.size
    while remaining:
        _deadline(deadline)
        data = source.read(min(CHUNK, remaining))
        if not data:
            raise ValueError("Short wheel file")
        digest.update(data)
        remaining -= len(data)
    if source.read(1) or digest.hexdigest() != wheel.sha256:
        raise ValueError("Whole-wheel hash mismatch")
    source.seek(-22, os.SEEK_END)
    footer = source.read(22)
    expected = (
        b"PK\x05\x06",
        0,
        0,
        wheel.entries,
        wheel.entries,
        wheel.central_bytes,
        wheel.central_offset,
        0,
    )
    if struct.unpack("<4s4H2LH", footer) != expected:
        raise ValueError("Unsupported ZIP layout")
    source.seek(wheel.central_offset)
    central = source.read(wheel.central_bytes)
    if (
        hashlib.sha256(central).hexdigest() != wheel.central_sha256
        or hashlib.sha256(footer).hexdigest() != wheel.footer_sha256
    ):
        raise ValueError("ZIP index identity mismatch")
    _members(central, footer, wheel)
    _deadline(deadline)


def verify_wheel(path: Path, wheel: Wheel, *, deadline: float) -> None:
    """Verify full file and admitted ZIP metadata without extracting any member."""
    parent = _directory(path.parent, private=True)
    try:
        before = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise ValueError("Invalid wheel file")
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as source:
            current = os.fstat(source.fileno())
            if (current.st_dev, current.st_ino) != (before.st_dev, before.st_ino):
                raise ValueError("Wheel identity changed")
            _verify(source, wheel, deadline)
    finally:
        os.close(parent)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        raise ValueError("Wheel redirect refused")


def _opener() -> urllib.request.OpenerDirector:
    # Ignore inherited proxy configuration/credentials; only the pinned HTTPS host.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def stage_wheel(wheel: Wheel, directory: Path, *, deadline: float, max_allocated_bytes: int) -> Path:
    """Download one exact wheel, then verify it; retain failures for reconciliation.

    max_allocated_bytes is the caller's remaining course-wide staging allowance,
    including current contents. It is not a filesystem quota. Budget estimates use
    block-rounded lengths plus one block for directory growth before any writes.
    """
    _validate(wheel)
    _deadline(deadline)
    if type(max_allocated_bytes) is not int or max_allocated_bytes <= 0:
        raise ValueError("Invalid staging budget")
    parent = _directory(directory, private=True)
    try:
        fs = os.fstatvfs(parent)
        block = max(4096, fs.f_frsize or fs.f_bsize)
        initial_usage = _usage(parent, block)
        existing_entries = initial_usage - _entry_bytes(os.fstat(parent), block)
        reserved = ((wheel.size + block - 1) // block + 1) * block
        if initial_usage + reserved > max_allocated_bytes:
            raise ValueError("Insufficient staging budget")
        fd = os.open(wheel.filename, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
        with os.fdopen(fd, "w+b", buffering=0) as target:
            request = urllib.request.Request(wheel.url, headers={"Accept-Encoding": "identity"})
            with _opener().open(request, timeout=_deadline(deadline)) as response:
                if (
                    response.status != 200
                    or response.geturl() != wheel.url
                    or response.headers.get("Content-Length") != str(wheel.size)
                    or response.headers.get("Content-Encoding", "identity") != "identity"
                    or response.headers.get("Transfer-Encoding") is not None
                ):
                    raise ValueError("Unexpected wheel response")
                remaining = wheel.size
                while remaining:
                    _deadline(deadline)
                    data = response.read(min(CHUNK, remaining))
                    _deadline(deadline)
                    if not data or len(data) > remaining:
                        raise ValueError("Wheel response size mismatch")
                    # The caller owns this tree exclusively. Snapshot old files
                    # once; check only our file and parent growth per chunk, then
                    # reconcile the full tree after the download. Sum per-entry
                    # maxima so preallocation cannot hide delayed allocation.
                    used = (
                        existing_entries
                        + _entry_bytes(os.fstat(parent), block)
                        + _entry_bytes(os.fstat(target.fileno()), block)
                    )
                    if used + ((remaining + block - 1) // block) * block > max_allocated_bytes:
                        raise ValueError("Staging budget changed")
                    if target.write(data) != len(data):
                        raise ValueError("Short wheel write")
                    remaining -= len(data)
                _deadline(deadline)
                if response.read(1):
                    raise ValueError("Oversized wheel response")
                _deadline(deadline)
            os.fsync(target.fileno())
            if _usage(parent, block) > max_allocated_bytes:
                raise ValueError("Staging allocation exceeded estimate")
            _verify(target, wheel, deadline)
            current = os.stat(wheel.filename, dir_fd=parent, follow_symlinks=False)
            held = os.fstat(target.fileno())
            if (current.st_dev, current.st_ino) != (held.st_dev, held.st_ino):
                raise ValueError("Staged wheel identity changed")
        return directory / wheel.filename
    finally:
        os.close(parent)
