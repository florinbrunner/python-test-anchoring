"""Exclusive local preparation of the exact CPU controller inputs.

This creates a reviewable artifact, not a remote deployment or launcher. The
allocation record and its justification are bound as supplied evidence; their
truth and applicability require independent review. Transfer, current task
authority, current capacity and actual CPU-job/cgroup membership remain lead
launch obligations. No environment variable or digest establishes those facts.
Filesystem deadline checks are cooperative; a stalled filesystem needs external
process supervision. Only the local Git subprocesses have enforced timeouts.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from scripts.slurm import pace_provision as provision
from scripts.slurm import pace_wheels as wheels

MAX_SOURCE_BYTES = 16_000_000
MAX_EVIDENCE_BYTES = 65_536
MAX_MANIFEST_BYTES = 65_536


def _canonical(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _unit(value: int) -> None:
    if type(value) is not int or not 4096 <= value <= 65536 or value & (value - 1):
        raise ValueError("Unsupported allocation rounding estimate")


def _git(source: Path, args: list[str], deadline: float) -> bytes:
    # Local object inspection only: no credential environment, filters, hooks,
    # replacement objects, optional index writes or user/system configuration.
    result = subprocess.run(
        ["/usr/bin/git", "--no-pager", "-C", str(source), *args],
        env={
            "PATH": os.defpath,
            "HOME": "/nonexistent",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_NO_REPLACE_OBJECTS": "1",
            "GIT_OPTIONAL_LOCKS": "0",
            # Object reads in a partial clone may attempt a lazy fetch. An empty
            # allowlist blocks every transport, including repo-local overrides.
            "GIT_ALLOW_PROTOCOL": "",
        },
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=wheels._deadline(deadline),
        check=False,
    )
    if result.returncode or len(result.stdout) > MAX_MANIFEST_BYTES:
        raise ValueError("Local Git provenance unavailable")
    return result.stdout


def _source(source: Path, deadline: float) -> tuple[str, dict[str, bytes]]:
    fd = wheels._directory(source)
    os.close(fd)
    if _git(source, ["rev-parse", "--show-toplevel"], deadline).decode().strip() != str(source):
        raise ValueError("Source must be the checkout root")
    commit = _git(source, ["rev-parse", "--verify", "HEAD"], deadline).decode().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Unsupported source commit")
    # No recursive traversal: each fixed literal path must resolve to one blob.
    records = _git(source, ["ls-tree", "-z", commit, "--", *sorted(provision.FILES)], deadline)
    blobs: dict[str, str] = {}
    for entry in records.rstrip(b"\0").split(b"\0"):
        header, separator, name_bytes = entry.partition(b"\t")
        fields = header.decode("ascii").split()
        name = name_bytes.decode("utf-8")
        if (
            not separator
            or len(fields) != 3
            or fields[0:2] != ["100644", "blob"]
            or not re.fullmatch(r"[0-9a-f]{40}", fields[2])
            or name not in provision.FILES
            or name in blobs
        ):
            raise ValueError("Unexpected committed export entry")
        blobs[name] = fields[2]
    if set(blobs) != provision.FILES:
        raise ValueError("Incomplete committed input set")
    content: dict[str, bytes] = {}
    total = 0
    for name in sorted(provision.FILES):
        wheels._deadline(deadline)
        raw = wheels._read(source / name)
        total += len(raw)
        if total > MAX_SOURCE_BYTES:
            raise ValueError("Prepared inputs exceed local export bound")
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        if blob != blobs[name]:
            raise ValueError("Prepared input differs from the source commit")
        content[name] = raw
    return commit, content


def _write(root: int, name: str, raw: bytes) -> None:
    """Create one file exclusively through held no-follow directory descriptors."""
    parts = Path(name).parts
    parent = os.dup(root)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            os.close(parent)
            parent = child
        fd = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), 0o444)
    finally:
        os.close(parent)


def _directories(root: int, names: set[Path]) -> None:
    for name in sorted(names, key=lambda path: (len(path.parts), path.as_posix())):
        parent = os.dup(root)
        try:
            for part in name.parts[:-1]:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                os.close(parent)
                parent = child
            os.mkdir(name.name, 0o700, dir_fd=parent)
        finally:
            os.close(parent)


@dataclass(frozen=True)
class PreparedExport:
    bundle: Path
    source_commit: str
    inputs: provision.ReviewedInputs
    manifest_sha256: str


def export_prepared(
    source: Path,
    destination: Path,
    *,
    allocation_unit_upper_bound: int,
    allocation_evidence: Path,
    allocation_evidence_sha256: str,
    allocation_justification: str,
) -> PreparedExport:
    """Export exact committed bytes into a new bundle under an owned 0700 parent.

    Only ``bundle/course`` is the prepared remote tree. Operational records stay
    beside it. The canonical manifest binds every file and the allocation basis;
    it must be reviewed before its input digest is used with ``run_prepared``.
    Failures after exclusive creation leave their partial tree and a fixed,
    bounded failure record. Existing destinations are never reused or removed.
    """
    deadline = time.monotonic() + 30
    _unit(allocation_unit_upper_bound)
    if (
        not allocation_justification.strip()
        or len(allocation_justification.encode()) > 2048
        or any(ord(char) < 32 and char != "\n" for char in allocation_justification)
    ):
        raise ValueError("Explicit allocation estimate provenance required")
    if not destination.is_absolute() or ".." in destination.parts or not destination.name:
        raise ValueError("Expected a new absolute bundle path")
    if destination.is_relative_to(source) or source.is_relative_to(destination):
        raise ValueError("Source and export must be separate trees")
    evidence = wheels._read(allocation_evidence, MAX_EVIDENCE_BYTES)
    if not evidence or hashlib.sha256(evidence).hexdigest() != wheels._digest(allocation_evidence_sha256):
        raise ValueError("Allocation evidence binding mismatch")
    commit, content = _source(source, deadline)
    inputs = provision.ReviewedInputs(
        {name: hashlib.sha256(raw).hexdigest() for name, raw in content.items()},
        allocation_unit_upper_bound,
    )
    manifest = _canonical(
        {
            "schema_version": 1,
            "scope": "local prepared inputs; remote launch requires separate review",
            "source_commit": commit,
            "inputs": asdict(inputs),
            "inputs_sha256": inputs.digest(),
            "allocation_basis": {
                "evidence_sha256": allocation_evidence_sha256,
                "justification": allocation_justification,
            },
            "file_bytes": {name: len(raw) for name, raw in content.items()},
            "total_input_bytes": sum(map(len, content.values())),
        }
    )
    if len(manifest) > MAX_MANIFEST_BYTES:
        raise ValueError("Manifest exceeds export bound")
    parent = wheels._directory(destination.parent, private=True)
    root: int | None = None
    try:
        os.mkdir(destination.name, 0o700, dir_fd=parent)
        root = os.open(destination.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
        relative = {Path("course/checkouts/pilot") / name for name in provision.FILES}
        directories = {p for name in relative for p in name.parents} - {Path(".")}
        _directories(root, directories)
        for name, raw in content.items():
            wheels._deadline(deadline)
            _write(root, f"course/checkouts/pilot/{name}", raw)
        _write(root, "allocation-evidence", evidence)
        if _git(source, ["rev-parse", "--verify", "HEAD"], deadline).decode().strip() != commit:
            raise ValueError("Source commit changed during export")
        # Last write is the completion record. Absence means no completed export.
        _write(root, "manifest.json", manifest)
        os.fsync(root)
    except BaseException as error:
        if root is not None:
            try:
                _write(
                    root,
                    "failure.json",
                    _canonical({"status": "incomplete", "error_type": type(error).__name__}),
                )
            except OSError:
                pass
        raise
    finally:
        if root is not None:
            os.close(root)
        os.close(parent)
    return PreparedExport(destination, commit, inputs, hashlib.sha256(manifest).hexdigest())


def load_binding(bundle: Path, *, manifest_sha256: str) -> provision.ReviewedInputs:
    """Read a separately reviewed local binding; this does not execute the export."""
    fd = wheels._directory(bundle, private=True)
    try:
        if set(os.listdir(fd)) != {"course", "allocation-evidence", "manifest.json"}:
            raise ValueError("Incomplete or unexplained bundle")
    finally:
        os.close(fd)
    raw = wheels._read(bundle / "manifest.json", MAX_MANIFEST_BYTES)
    if hashlib.sha256(raw).hexdigest() != wheels._digest(manifest_sha256):
        raise ValueError("Export manifest changed")
    manifest = json.loads(raw)
    if raw != _canonical(manifest) or manifest["schema_version"] != 1:
        raise ValueError("Unsupported export manifest")
    inputs = provision.ReviewedInputs(**manifest["inputs"])
    _unit(inputs.allocation_unit_upper_bound)
    if set(inputs.files) != provision.FILES or inputs.digest() != manifest["inputs_sha256"]:
        raise ValueError("Export input binding mismatch")
    evidence = wheels._read(bundle / "allocation-evidence", MAX_EVIDENCE_BYTES)
    if hashlib.sha256(evidence).hexdigest() != manifest["allocation_basis"]["evidence_sha256"]:
        raise ValueError("Allocation evidence changed")
    files = {Path("checkouts/pilot") / name for name in provision.FILES}
    directories = {parent for path in files for parent in path.parents} - {Path(".")}
    expected = files | directories
    pending = [(bundle / "course", Path("."))]
    found: set[Path] = set()
    while pending:
        directory, relative = pending.pop()
        parent = wheels._directory(directory, private=True)
        try:
            for name in os.listdir(parent):
                child = relative / name
                if child not in expected or child in found:
                    raise ValueError("Unexplained prepared content")
                found.add(child)
                info = os.stat(name, dir_fd=parent, follow_symlinks=False)
                if child in directories and stat.S_ISDIR(info.st_mode):
                    pending.append((directory / name, child))
                elif child in files and stat.S_ISREG(info.st_mode):
                    key = child.relative_to("checkouts/pilot").as_posix()
                    data = wheels._read(directory / name)
                    if hashlib.sha256(data).hexdigest() != inputs.files.get(key):
                        raise ValueError("Prepared file changed")
                else:
                    raise ValueError("Prepared links or special files refused")
        finally:
            os.close(parent)
    if found != expected:
        raise ValueError("Incomplete prepared tree")
    return inputs
