"""Bootstrap extraction and inert installed-metadata inspection; no CLI or install.

The caller binds independently reviewed evidence, fresh task/allocation/quota
authority and an exclusively owned course tree. Deadlines are cooperative;
blocking I/O still requires a hard process supervisor. Allocation estimates here
cover bootstrap extraction, not pip's installation peak or an aggregate quota.
Partial extraction is retained and never reused, repaired or removed automatically.
"""

from __future__ import annotations

import email.policy
import hashlib
import json
import os
import re
import stat
import zipfile
from dataclasses import dataclass
from email.parser import BytesHeaderParser
from pathlib import Path

from scripts.slurm import pace_wheels as wheels

BOOTSTRAP_NAME = "pip-26.3-py3-none-any.whl"
METADATA_LIMIT = 2_000_000
METADATA_TOTAL_LIMIT = 20_000_000


def load_bootstrap(evidence: Path, dev_lock: Path, *, manifest_sha256: str) -> wheels.Wheel:
    """Bind the retained pip metadata to a separately reviewed manifest and lock."""
    raw = wheels._read(evidence / "SHA256SUMS")
    if hashlib.sha256(raw).hexdigest() != wheels._digest(manifest_sha256):
        raise ValueError("Bootstrap evidence binding mismatch")
    hashes = wheels._checksums(raw)
    if set(hashes) != {"observation.json", "EXPECTED_SHA256SUMS"}:
        raise ValueError("Unexpected bootstrap evidence members")
    files = {name: wheels._read(evidence / name) for name in hashes}
    if any(hashlib.sha256(files[name]).hexdigest() != digest for name, digest in hashes.items()):
        raise ValueError("Bootstrap evidence checksum mismatch")
    observed = json.loads(files["observation.json"])
    expected = wheels._checksums(files["EXPECTED_SHA256SUMS"])
    if (
        observed["package"] != "pip"
        or observed["version"] != "26.3"
        or observed["filename"] != BOOTSTRAP_NAME
        or observed["metadata_url"] != "https://pypi.org/pypi/pip/26.3/json"
        or observed["yanked"] is not False
        or observed["footer_bytes"] != 22
        or set(expected)
        != {BOOTSTRAP_NAME, BOOTSTRAP_NAME + ".central", BOOTSTRAP_NAME + ".footer", observed["metadata_url"]}
    ):
        raise ValueError("Unexpected bootstrap identity")
    lock = wheels._read(dev_lock).decode("ascii")
    pin = re.search(r"(?m)^pip==26\.3\s*\\\n((?:[ \t]+--hash=sha256:[a-f0-9]{64}[^\n]*\n)+)", lock)
    if len(re.findall(r"(?m)^pip==", lock)) != 1 or pin is None or expected[BOOTSTRAP_NAME] not in pin[1]:
        raise ValueError("Bootstrap does not match audited pip lock")
    result = wheels.Wheel(
        "pip",
        "26.3",
        BOOTSTRAP_NAME,
        observed["url"],
        expected[BOOTSTRAP_NAME],
        observed["compressed_bytes"],
        observed["entries"],
        observed["declared_member_bytes"],
        observed["largest_member_bytes"],
        observed["central_offset"],
        observed["central_bytes"],
        expected[BOOTSTRAP_NAME + ".central"],
        expected[BOOTSTRAP_NAME + ".footer"],
    )
    wheels._validate(result)
    return result


def _identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _owned_directory(fd: int) -> None:
    info = os.fstat(fd)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise ValueError("Unowned or writable metadata directory")


def _relative_directory(root: int, parts: tuple[str, ...]) -> int:
    if any(part in ("", ".", "..") or "/" in part or "\\" in part for part in parts):
        raise ValueError("Unsafe relative bootstrap path")
    fd = os.dup(root)
    try:
        for part in parts:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
            _owned_directory(fd)
        return fd
    except BaseException:
        os.close(fd)
        raise


def _extraction_layout(entries: list[zipfile.ZipInfo], block: int) -> tuple[set[tuple[str, ...]], int]:
    directories: set[tuple[str, ...]] = {()}
    files: list[zipfile.ZipInfo] = []
    children: dict[tuple[str, ...], set[str]] = {}
    names: dict[tuple[str, ...], bool] = {}
    for entry in entries:
        parts = tuple(entry.filename.rstrip("/").split("/"))
        mode = entry.external_attr >> 16
        kind = stat.S_IFMT(mode)
        if (
            entry.orig_filename != entry.filename
            or entry.filename.startswith("/")
            or "\\" in entry.filename
            or ":" in entry.filename
            or len(parts) > 32
            or any(ord(c) < 32 or ord(c) == 127 for c in entry.filename)
            or any(part in ("", ".", "..") or len(part.encode("utf-8")) > 255 for part in parts)
            or parts in names
            or entry.flag_bits & 1
            or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
            or kind not in (0, stat.S_IFREG, stat.S_IFDIR)
            or mode & 0o7000
            or (kind == stat.S_IFDIR and not entry.is_dir())
            or (kind == stat.S_IFREG and entry.is_dir())
            or (entry.is_dir() and entry.file_size != 0)
        ):
            raise ValueError("Unsupported bootstrap member")
        names[parts] = entry.is_dir()
        for n in range(1, len(parts) + (1 if entry.is_dir() else 0)):
            directories.add(parts[:n])
        for n in range(len(parts)):
            children.setdefault(parts[:n], set()).add(parts[n])
        if not entry.is_dir():
            files.append(entry)
    if any(names.get(path[:n]) is False for path in names for n in range(1, len(path))):
        raise ValueError("Bootstrap file/directory alias")
    # Reserve every implicit directory, rounded member, and generous directory
    # entry storage. Actual allocation is reconciled after extraction; these
    # bounds are not a claim about filesystem journal/project quota accounting.
    size = sum(((entry.file_size + block - 1) // block) * block for entry in files)
    size += sum(
        block
        + ((sum(len(name.encode("utf-8")) + 256 for name in children.get(path, ())) + block - 1) // block)
        * block
        for path in directories
    )
    return directories, size


def extract_bootstrap(
    source_path: Path, wheel: wheels.Wheel, destination: Path, *, deadline: float, max_allocated_bytes: int
) -> Path:
    """Verify and extract via one held descriptor; destination must not exist.

    The budget covers the entire destination parent tree, including its existing
    contents and one block of parent directory growth. No installed code runs.
    Only a reviewed ``load_bootstrap`` result may be supplied by the controller.
    """
    if (wheel.name, wheel.version, wheel.filename) != ("pip", "26.3", BOOTSTRAP_NAME):
        raise ValueError("Only the reviewed pip bootstrap may be extracted")
    if type(max_allocated_bytes) is not int or max_allocated_bytes <= 0:
        raise ValueError("Invalid bootstrap allocation budget")
    wheels._deadline(deadline)
    parent = wheels._directory(destination.parent, private=True)
    source_parent = -1
    root = -1
    try:
        source_parent = wheels._directory(source_path.parent, private=True)
        fd = os.open(source_path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=source_parent)
        with os.fdopen(fd, "rb") as source:
            before = os.fstat(source.fileno())
            if before.st_uid != os.getuid() or before.st_mode & 0o022:
                raise ValueError("Unowned or writable bootstrap")
            wheels._verify(source, wheel, deadline)
            filesystem = os.fstatvfs(parent)
            block = max(4096, filesystem.f_frsize or filesystem.f_bsize)
            with zipfile.ZipFile(source) as archive:
                entries = archive.infolist()
                if (
                    len(entries) != wheel.entries
                    or sum(entry.file_size for entry in entries) != wheel.unpacked_bytes
                    or max(entry.file_size for entry in entries) != wheel.largest_member_bytes
                ):
                    raise ValueError("Bootstrap reparsed expansion differs")
                directories, reserved = _extraction_layout(entries, block)
                if wheels._usage(parent, block) + reserved + block > max_allocated_bytes:
                    raise ValueError("Insufficient bootstrap allocation budget")
                wheels._deadline(deadline)
                os.mkdir(destination.name, mode=0o700, dir_fd=parent)
                root = os.open(destination.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                os.fchmod(root, 0o700)
                for parts in sorted(directories - {()}, key=lambda path: (len(path), path)):
                    wheels._deadline(deadline)
                    directory = _relative_directory(root, parts[:-1])
                    try:
                        os.mkdir(parts[-1], mode=0o700, dir_fd=directory)
                        child = _relative_directory(directory, (parts[-1],))
                        try:
                            os.fchmod(child, 0o700)
                        finally:
                            os.close(child)
                    finally:
                        os.close(directory)
                for entry in entries:
                    if entry.is_dir():
                        continue
                    wheels._deadline(deadline)
                    parts = tuple(entry.filename.split("/"))
                    directory = _relative_directory(root, parts[:-1])
                    try:
                        output = os.open(
                            parts[-1],
                            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                            0o600,
                            dir_fd=directory,
                        )
                        with os.fdopen(output, "wb", buffering=0) as target, archive.open(entry) as member:
                            remaining = entry.file_size
                            while remaining:
                                wheels._deadline(deadline)
                                chunk = member.read(min(wheels.CHUNK, remaining))
                                wheels._deadline(deadline)
                                if not chunk or len(chunk) > remaining or target.write(chunk) != len(chunk):
                                    raise ValueError("Bootstrap member size/write mismatch")
                                remaining -= len(chunk)
                            if member.read(1):
                                raise ValueError("Oversized bootstrap member")
                            os.fsync(target.fileno())
                    finally:
                        os.close(directory)
                if wheels._usage(parent, block) > max_allocated_bytes:
                    raise ValueError("Bootstrap allocation exceeds budget")
                if _identity(before) != _identity(os.fstat(source.fileno())):
                    raise ValueError("Bootstrap changed while extracting")
                if _identity(before) != _identity(
                    os.stat(source_path.name, dir_fd=source_parent, follow_symlinks=False)
                ):
                    raise ValueError("Bootstrap source path changed")
                held, named = os.fstat(root), os.stat(destination.name, dir_fd=parent, follow_symlinks=False)
                if (held.st_dev, held.st_ino) != (named.st_dev, named.st_ino):
                    raise ValueError("Bootstrap destination changed")
                os.fsync(root)
                os.fsync(parent)
                wheels._deadline(deadline)
        return destination
    finally:
        if root >= 0:
            os.close(root)
        if source_parent >= 0:
            os.close(source_parent)
        os.close(parent)


@dataclass(frozen=True)
class InstalledDistribution:
    name: str
    version: str
    metadata_sha256: str
    metadata_bytes: int
    requires_dist: tuple[str, ...]


def _metadata(directory: int, deadline: float) -> bytes:
    fd = os.open("METADATA", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as source:
        before = os.fstat(source.fileno())
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or before.st_uid != os.getuid()
            or before.st_mode & 0o022
            or before.st_size > METADATA_LIMIT
        ):
            raise ValueError("Unsupported installed metadata file")
        raw = bytearray()
        while len(raw) <= METADATA_LIMIT:
            wheels._deadline(deadline)
            chunk = source.read(min(wheels.CHUNK, METADATA_LIMIT + 1 - len(raw)))
            wheels._deadline(deadline)
            if not chunk:
                break
            raw.extend(chunk)
        if len(raw) > METADATA_LIMIT or len(raw) != before.st_size:
            raise ValueError("Installed metadata size mismatch")
        if _identity(before) != _identity(os.fstat(source.fileno())):
            raise ValueError("Installed metadata changed")
        if _identity(before) != _identity(os.stat("METADATA", dir_fd=directory, follow_symlinks=False)):
            raise ValueError("Installed metadata path changed")
        return bytes(raw)


def installed_inventory(
    site_packages: Path, lock_path: Path, *, lock_sha256: str, deadline: float
) -> tuple[InstalledDistribution, ...]:
    """Read explicit METADATA files, never .pth, installed imports or target Python.

    Proves exact distribution-name/version correspondence only. Requires-Dist is
    retained as untrusted data for later dependency review; ABI and runtime
    compatibility are not established by this inventory.
    """
    wheels._deadline(deadline)
    lock = wheels._read(lock_path)
    if hashlib.sha256(lock).hexdigest() != wheels._digest(lock_sha256):
        raise ValueError("Inventory lock binding mismatch")
    expected = {re.sub(r"[-_.]+", "-", name): pin[0] for name, pin in wheels._lock(lock).items()}
    if len(expected) != 198:
        raise ValueError("Ambiguous normalized lock names")
    root = wheels._directory(site_packages)
    found: dict[str, InstalledDistribution] = {}
    total = 0
    try:
        _owned_directory(root)
        names = os.listdir(root)
        if len(names) > 10_000:
            raise ValueError("Installed directory entry limit exceeded")
        for name in names:
            wheels._deadline(deadline)
            before = os.stat(name, dir_fd=root, follow_symlinks=False)
            if not (stat.S_ISREG(before.st_mode) or stat.S_ISDIR(before.st_mode)):
                raise ValueError("Unsupported installed directory entry")
            if name.lower().endswith((".egg-info", ".egg-link")):
                raise ValueError("Unexpected legacy distribution metadata")
            if name.lower().endswith(".dist-info") and not name.endswith(".dist-info"):
                raise ValueError("Unexpected distribution metadata suffix")
            if not name.endswith(".dist-info"):
                continue
            directory = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root)
            try:
                _owned_directory(directory)
                info = os.fstat(directory)
                if (before.st_dev, before.st_ino) != (info.st_dev, info.st_ino):
                    raise ValueError("Installed distribution changed")
                raw = _metadata(directory, deadline)
                total += len(raw)
                if total > METADATA_TOTAL_LIMIT:
                    raise ValueError("Installed metadata total limit exceeded")
                metadata = BytesHeaderParser(policy=email.policy.compat32).parsebytes(raw)
                project = metadata.get_all("Name", [])
                versions = metadata.get_all("Version", [])
                if metadata.defects or len(project) != 1 or len(versions) != 1:
                    raise ValueError("Missing or duplicate installed identity")
                if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", project[0]) or not re.fullmatch(
                    r"[A-Za-z0-9][A-Za-z0-9.+_-]*", versions[0]
                ):
                    raise ValueError("Malformed installed identity")
                canonical = re.sub(r"[-_.]+", "-", project[0]).lower()
                stem, separator, directory_version = name.removesuffix(".dist-info").rpartition("-")
                if (
                    not separator
                    or re.sub(r"[-_.]+", "-", stem).lower() != canonical
                    or directory_version != versions[0]
                    or canonical in found
                    or expected.get(canonical) != versions[0]
                ):
                    raise ValueError("Installed distributions differ from exact lock")
                requirements = tuple(metadata.get_all("Requires-Dist", []))
                if len(requirements) > 512 or any(len(value) > 8192 for value in requirements):
                    raise ValueError("Installed dependency metadata exceeds bound")
                found[canonical] = InstalledDistribution(
                    canonical, versions[0], hashlib.sha256(raw).hexdigest(), len(raw), requirements
                )
                named = os.stat(name, dir_fd=root, follow_symlinks=False)
                if (named.st_dev, named.st_ino) != (info.st_dev, info.st_ino):
                    raise ValueError("Installed distribution path changed")
            finally:
                os.close(directory)
        if set(found) != set(expected) or set(os.listdir(root)) != set(names):
            raise ValueError("Installed distributions are missing or changed")
        return tuple(found[name] for name in sorted(found))
    finally:
        os.close(root)
