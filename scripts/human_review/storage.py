"""Private, durable local review storage with process and thread exclusion."""

from __future__ import annotations

import copy
import fcntl
import json
import os
import stat
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class StorageError(Exception):
    """A local record could not safely be read or persisted."""


class ConflictError(StorageError):
    """A submission identifier was reused for different content."""


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object key")
        result[key] = value
    return result


def _private_directory(path: Path) -> Path:
    path = Path(os.path.abspath(path.expanduser()))
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current /= part
        try:
            mode = current.lstat().st_mode
        except FileNotFoundError:
            current.mkdir(mode=0o700)
            mode = current.lstat().st_mode
        if not stat.S_ISDIR(mode):
            raise StorageError("Review storage paths must be real directories, without symlinks")
    os.chmod(path, 0o700)
    return path


class ReviewStore:
    """Hold an exclusive lifetime lock; atomically replace complete state on save.

    Submitted record objects are append-only. Saving a revision adds a new object;
    no API modifies or removes an earlier submission.
    """

    def __init__(self, directory: Path) -> None:
        self.directory = _private_directory(directory)
        self._mutex = threading.Lock()
        self._directory_fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        self._lock_fd: int | None = None
        self._closed = False
        try:
            self._lock_fd = self._open(".lock", os.O_CREAT | os.O_RDWR)
            try:
                fcntl.flock(self._lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise StorageError("Another review server already uses this data directory") from exc
            self._state = self._read()
        except BaseException:
            self.close()
            raise

    def _open(self, name: str, flags: int) -> int:
        fd = os.open(name, flags | os.O_NOFOLLOW, 0o600, dir_fd=self._directory_fd)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            os.close(fd)
            raise StorageError("Review storage files must be regular files without links")
        os.fchmod(fd, 0o600)
        return fd

    def _read(self) -> dict[str, Any]:
        try:
            fd = self._open("state.json", os.O_RDONLY)
        except FileNotFoundError:
            return {"version": 1, "drafts": {}, "records": []}
        with os.fdopen(fd, encoding="utf-8") as source:
            try:
                state = json.load(source, object_pairs_hook=unique_object)
            except (ValueError, UnicodeError) as exc:
                raise StorageError("Review storage is invalid; preserve it for manual recovery") from exc
        if (
            not isinstance(state, dict)
            or set(state) != {"version", "drafts", "records"}
            or state["version"] != 1
            or not isinstance(state["drafts"], dict)
            or not isinstance(state["records"], list)
            or any(not isinstance(value, dict) for value in state["drafts"].values())
            or any(
                not isinstance(record, dict)
                or not all(
                    isinstance(record.get(key), str) for key in ("reviewer", "packet_id", "submission_id")
                )
                for record in state["records"]
            )
        ):
            raise StorageError("Review storage schema is invalid; preserve it for manual recovery")
        return state

    def _persist(self, state: dict[str, Any]) -> None:
        # A symlink introduced after startup must fail, rather than be replaced.
        try:
            info = os.stat("state.json", dir_fd=self._directory_fd, follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise StorageError("Review state must be a regular file without links")
        except FileNotFoundError:
            pass
        name = f".state-{uuid.uuid4()}.tmp"
        try:
            fd = self._open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
            with os.fdopen(fd, "w", encoding="utf-8") as target:
                json.dump(state, target, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
                target.write("\n")
                target.flush()
                os.fsync(target.fileno())
            os.replace(name, "state.json", src_dir_fd=self._directory_fd, dst_dir_fd=self._directory_fd)
            # If directory fsync fails, disk state is uncertain but the replacement
            # already happened. Retain its identifiers for a safe retry.
            self._state = state
            os.fsync(self._directory_fd)
        finally:
            try:
                os.unlink(name, dir_fd=self._directory_fd)
            except FileNotFoundError:
                pass

    def save_draft(self, form: dict[str, Any]) -> str:
        with self._mutex:
            state = copy.deepcopy(self._state)
            saved_at = utc_now()
            state["drafts"].setdefault(form["reviewer"], {})[form["packet_id"]] = copy.deepcopy(form)
            self._persist(state)
            return saved_at

    def submit(self, form: dict[str, Any], provenance: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        with self._mutex:
            for record in self._state["records"]:
                if record["submission_id"] == form["submission_id"]:
                    previous = {key: record[key] for key in form}
                    if previous != form:
                        raise ConflictError("Submission identifier already exists with different content")
                    self._persist(copy.deepcopy(self._state))
                    return copy.deepcopy(record), True
            state = copy.deepcopy(self._state)
            record = {
                **copy.deepcopy(form),
                **copy.deepcopy(provenance),
                "record_id": str(uuid.uuid4()),
                "saved_at": utc_now(),
                "status": "human-entered-pending-lead-verification",
            }
            state["records"].append(record)
            self._persist(state)
            return copy.deepcopy(record), False

    def view(self, reviewer: str, reviewers: list[str], packets: list[str]) -> dict[str, Any]:
        with self._mutex:
            counts = {person: dict.fromkeys(packets, 0) for person in reviewers}
            for record in self._state["records"]:
                if record["reviewer"] in counts and record["packet_id"] in counts[record["reviewer"]]:
                    counts[record["reviewer"]][record["packet_id"]] += 1
            return {
                "drafts": copy.deepcopy(self._state["drafts"].get(reviewer, {})),
                "records": copy.deepcopy([r for r in self._state["records"] if r["reviewer"] == reviewer]),
                "counts": counts,
            }

    def close(self) -> None:
        if not self._closed:
            if self._lock_fd is not None:
                os.close(self._lock_fd)
            os.close(self._directory_fd)
            self._closed = True

    def __enter__(self) -> ReviewStore:
        return self

    def __exit__(self, *_args: Any) -> None:
        self.close()
