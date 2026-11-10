"""Read-only, conservative pip 26.3 wheel installation admission.

No wheel code or installed imports run. The caller binds the Linux Python 3.11
venv scheme, exclusively owns an empty target and supplies a reviewed
allocation rounding estimate. Add this estimate to measured whole-course usage and reserved
logs/results before pip; this is not a filesystem quota or a future runtime-cache
allowance. Blocking I/O still needs the outer process supervisor.
"""

from __future__ import annotations

import configparser
import csv
import io
import os
import re
import stat
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from scripts.slurm import pace_install as install
from scripts.slurm import pace_wheels as wheels

SITE = ("lib", "python3.11", "site-packages")
METADATA_LIMIT = 4_000_000
MAX_MEMBERS = 200_000
MAX_ENTRY_POINTS = 512
SCRIPT_BYTES = 16_384
RECORD_ROW_BYTES = 4096


@dataclass(frozen=True)
class InstallationLayout:
    additional_bytes: int
    additional_entries: int
    wheel_count: int
    member_count: int
    allocation_unit: int


def _parts(name: str) -> tuple[str, ...]:
    parts = tuple(name.rstrip("/").split("/"))
    if (
        len(parts) > 24
        or len(name.encode("utf-8")) > 1024
        or name.startswith("/")
        or "\\" in name
        or ":" in name
        or any(ord(c) < 32 or ord(c) == 127 for c in name)
        or any(p in ("", ".", "..") or len(p.encode("utf-8")) > 255 for p in parts)
    ):
        raise ValueError("Unsupported installation member path")
    return parts


def _text(archive: zipfile.ZipFile, name: str) -> str:
    member = archive.getinfo(name)
    if member.file_size > METADATA_LIMIT:
        raise ValueError("Wheel installation metadata exceeds bound")
    with archive.open(member) as stream:
        raw = stream.read(METADATA_LIMIT + 1)
    if len(raw) != member.file_size or len(raw) > METADATA_LIMIT:
        raise ValueError("Wheel metadata size mismatch")
    return raw.decode("utf-8")


class _EntryConfig(configparser.ConfigParser):
    def optionxform(self, optionstr: str) -> str:
        return optionstr


def _scripts(archive: zipfile.ZipFile, info_dir: str) -> tuple[set[str], set[str]]:
    name = info_dir + "/entry_points.txt"
    if name not in archive.namelist():
        return set(), set()
    parser = _EntryConfig(interpolation=None, strict=True)
    parser.read_string(_text(archive, name))
    originals: set[str] = set()
    generated: set[str] = set()
    for group in ("console_scripts", "gui_scripts"):
        if not parser.has_section(group):
            continue
        for entry, value in parser.items(group, raw=True):
            if (
                not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}", entry)
                or len(value) > 1024
                or not re.fullmatch(
                    r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\s*:\s*[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*(?:\s*\[[A-Za-z0-9_,. -]+\])?",
                    value,
                    flags=re.ASCII,
                )
                or entry in originals
            ):
                raise ValueError("Unsupported or colliding wheel entry point")
            originals.add(entry)
            generated.add(entry)
            if len(originals) > MAX_ENTRY_POINTS:
                raise ValueError("Too many wheel entry points")
        if group == "console_scripts":
            if "pip" in originals:
                generated.update(("pip3", "pip3.11"))
            if "easy_install" in originals:
                generated.add("easy_install-3.11")
    return originals, generated


def _existing(root: int, parts: tuple[str, ...], *, directory: bool) -> None:
    """Refuse an existing file destination or unsafe ancestor without following it."""
    fd = os.dup(root)
    try:
        for index, part in enumerate(parts):
            try:
                info = os.stat(part, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                return
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
                raise ValueError("Installation destination overlaps existing content")
            if index == len(parts) - 1 and not directory:
                raise ValueError("Installation destination is an existing directory")
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
    finally:
        os.close(fd)


def _mapped(parts: tuple[str, ...], name: str) -> tuple[str, ...]:
    if parts[0].endswith(".data"):
        if len(parts) < 3:
            raise ValueError("Unsupported wheel data scheme path")
        schemes = {
            "purelib": SITE,
            "platlib": SITE,
            "scripts": ("bin",),
            "data": (),
            "headers": ("include", "site", "python3.11", name),
        }
        if parts[1] not in schemes:
            raise ValueError("Unsupported wheel data scheme")
        return (*schemes[parts[1]], *parts[2:])
    return (*SITE, *parts)


def estimate_installation(
    staged: Sequence[tuple[Path, wheels.Wheel]],
    venv: Path,
    *,
    allocation_unit: int,
    deadline: float,
) -> InstallationLayout:
    """Bound additional files/directories for one empty-venv, wheel-only install.

    Requires no-deps/no-compile/no-cache, no index, no retries and one pip 26.3
    invocation under the reviewed Python 3.11 scheme. Existing whole-course bytes
    already include the staged wheels, bootstrap and empty venv. Directory storage
    is conservatively charged again here to cover growth. Generated metadata gets
    both a final-file and adjacent-temporary allowance, in addition to wheel bytes.
    The caller must refuse if this sum plus its other phase reserves exceeds 20 GB.
    """
    if (
        not 1 <= len(staged) <= 198
        or type(allocation_unit) is not int
        or not 4096 <= allocation_unit <= 1_048_576
        or allocation_unit & (allocation_unit - 1)
        or len(str(venv).encode("utf-8")) > 1024
    ):
        raise ValueError("Invalid installation layout inputs")
    wheels._deadline(deadline)
    root = wheels._directory(venv)
    try:
        install._owned_directory(root)
        site = install._relative_directory(root, SITE)
        try:
            with os.scandir(site) as existing_entries:
                if next(existing_entries, None) is not None:
                    raise ValueError("Target site-packages must be empty")
        finally:
            os.close(site)
        files: dict[tuple[str, ...], str] = {}
        directories: set[tuple[str, ...]] = {()}
        children: dict[tuple[str, ...], set[str]] = {}
        total = 0
        members = 0
        extra_nodes = 0
        names: set[str] = set()

        def rounded(size: int) -> int:
            return ((size + allocation_unit - 1) // allocation_unit) * allocation_unit

        def reserve(path: tuple[str, ...], size: int, owner: str, *, generated: bool = False) -> None:
            nonlocal total
            if (
                path in directories
                or path[:1] in (("lib64",), ("pyvenv.cfg",))
                or (
                    len(path) >= 2
                    and path[0] == "bin"
                    and (path[1].startswith("python") or path[1].startswith("activate"))
                )
                or (path in files and not (generated and files[path] == owner))
            ):
                raise ValueError("Colliding installation destinations")
            if any(path[:n] in files for n in range(1, len(path))):
                raise ValueError("Installation file/directory collision")
            _existing(root, path, directory=False)
            files[path] = owner
            total += rounded(size)
            for n in range(len(path)):
                parent = path[:n]
                directories.add(parent)
                children.setdefault(parent, set()).add(path[n])
            if len(files) + len(directories) > 400_000:
                raise ValueError("Installation layout entry limit exceeded")

        for path, wheel in staged:
            wheels._deadline(deadline)
            if wheel.name in names:
                raise ValueError("Duplicate installation distribution")
            names.add(wheel.name)
            parent = wheels._directory(path.parent, private=True)
            try:
                before = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
                fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
                with os.fdopen(fd, "rb") as source:
                    identity = os.fstat(source.fileno())
                    if (
                        install._identity(identity) != install._identity(before)
                        or identity.st_uid != os.getuid()
                        or identity.st_mode & 0o022
                    ):
                        raise ValueError("Unowned or changed staged wheel")
                    wheels._verify(source, wheel, deadline)
                    with zipfile.ZipFile(source) as archive:
                        entries = archive.infolist()
                        members += len(entries)
                        if members > MAX_MEMBERS:
                            raise ValueError("Too many installation members")
                        # Reparse with the stricter bounded path policy used for extraction.
                        install._extraction_layout(entries, allocation_unit)
                        info_dirs = {
                            e.filename.split("/", 1)[0]
                            for e in entries
                            if e.filename.split("/", 1)[0].endswith(".dist-info")
                        }
                        if len(info_dirs) != 1:
                            raise ValueError("Expected one wheel dist-info directory")
                        info_dir = next(iter(info_dirs))
                        if (
                            not info_dir.endswith(".dist-info")
                            or re.sub(r"[-_.]+", "-", info_dir[:-10].rsplit("-", 1)[0]).lower() != wheel.name
                        ):
                            raise ValueError("Unexpected wheel distribution directory")
                        wheel_text = _text(archive, info_dir + "/WHEEL")
                        if not re.search(r"(?m)^Wheel-Version: 1\.[0-9]+\r?$", wheel_text):
                            raise ValueError("Unsupported wheel format")
                        originals, scripts = _scripts(archive, info_dir)
                        archive_files = {e.filename for e in entries if not e.is_dir()}
                        rows = list(csv.reader(io.StringIO(_text(archive, info_dir + "/RECORD"))))
                        if len(rows) > len(entries) + 8 or any(
                            len(r) != 3
                            or r[0] not in archive_files
                            or len(r[1]) > 128
                            or (r[2] and not re.fullmatch(r"[0-9]{1,20}", r[2]))
                            for r in rows
                        ):
                            raise ValueError("Unbounded or external wheel RECORD row")
                        for entry in entries:
                            wheels._deadline(deadline)
                            parts = _parts(entry.filename)
                            if entry.is_dir():
                                continue
                            mapped = _mapped(parts, wheel.name)
                            if parts[0].endswith(".data") and parts[1] == "scripts":
                                base = mapped[-1]
                                match = (
                                    base[:-4]
                                    if base.lower().endswith(".exe")
                                    else base[:-10]
                                    if base.lower().endswith("-script.py")
                                    else base[:-4]
                                    if base.lower().endswith(".pya")
                                    else base
                                )
                                if match in originals:
                                    continue  # pip omits bundled entry-point wrappers.
                                # ScriptFile reads/replaces its first line; bound its possible buffer.
                                if entry.file_size > 16_000_000:
                                    raise ValueError("Wheel script member exceeds bound")
                                size = entry.file_size + SCRIPT_BYTES
                            else:
                                size = entry.file_size
                            reserve(mapped, size, wheel.name)
                        for script in scripts:
                            reserve(("bin", script), SCRIPT_BYTES, wheel.name)
                        metadata = {
                            "INSTALLER": 4,
                            "REQUESTED": 0,
                            "direct_url.json": SCRIPT_BYTES,
                            "RECORD": (len(rows) + len(entries) + len(scripts) + 8) * RECORD_ROW_BYTES,
                        }
                        for filename, size in metadata.items():
                            destination = (*SITE, info_dir, filename)
                            reserve(destination, size, wheel.name, generated=True)
                            total += rounded(size)  # adjacent temporary file may coexist
                            extra_nodes += 1
                            total += allocation_unit  # conservative temporary directory-entry growth
                    if install._identity(identity) != install._identity(
                        os.fstat(source.fileno())
                    ) or install._identity(identity) != install._identity(
                        os.stat(path.name, dir_fd=parent, follow_symlinks=False)
                    ):
                        raise ValueError("Staged wheel changed during admission")
            finally:
                os.close(parent)
        for directory in directories:
            wheels._deadline(deadline)
            _existing(root, directory, directory=True)
            total += allocation_unit + rounded(
                sum(len(n.encode("utf-8")) + 256 for n in children.get(directory, ()))
            )
        return InstallationLayout(
            total, len(files) + len(directories) + extra_nodes, len(staged), members, allocation_unit
        )
    finally:
        os.close(root)
