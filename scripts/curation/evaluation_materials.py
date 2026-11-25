"""Read retained T012 records as inert JSON and restore declared tuple layers."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

FIRST_TUPLE = frozenset({"Mbpp/394", "Mbpp/116", "Mbpp/740", "Mbpp/405", "Mbpp/720"})
BOTH_TUPLES = frozenset({"Mbpp/560", "Mbpp/616"})
FIRST_TUPLE_ROWS = frozenset({"Mbpp/94", "Mbpp/753", "Mbpp/64", "Mbpp/413", "Mbpp/75"})


def sha(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def encoded(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def read(root: Path, name: str) -> bytes:
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("ordinary repository-relative path required")
    path = root / relative
    if (
        any((root / parent).is_symlink() for parent in (relative, *relative.parents))
        or not path.is_file()
        or not path.resolve().is_relative_to(root.resolve())
    ):
        raise ValueError("ordinary in-checkout file required")
    with path.open("rb") as stream:
        raw = stream.read(4_000_001)
    if len(raw) > 4_000_000:
        raise ValueError("material metadata byte bound")
    return raw


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def decode(raw: bytes) -> Any:
    """Strictly decode exactly the captured UTF-8 JSON bytes used for identity."""

    def reject_constant(value: str) -> Any:
        raise ValueError(f"non-finite JSON constant: {value}")

    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=reject_constant)


def document(root: Path, name: str) -> Any:
    return decode(read(root, name))


def original_arguments(task_id: str, value: Any) -> Any:
    """Restore only interface-declared tuple layers, retaining all other types."""
    args = deepcopy(value)
    if type(args) is not list:
        raise ValueError("original argument vector must be a list")

    def outer_tuple(item: Any) -> Any:
        return tuple(item) if type(item) is list else item

    def tuple_rows(item: Any) -> Any:
        return [outer_tuple(row) for row in item] if type(item) is list else item

    if task_id in FIRST_TUPLE and args:
        args[0] = outer_tuple(args[0])
    elif task_id in BOTH_TUPLES:
        args = [outer_tuple(arg) for arg in args]
    elif task_id in FIRST_TUPLE_ROWS and args:
        args[0] = tuple_rows(args[0])
    elif task_id == "Mbpp/473":
        args = [tuple_rows(arg) for arg in args]
    elif task_id == "Mbpp/722" and args and type(args[0]) is dict:
        args[0] = {key: outer_tuple(item) for key, item in args[0].items()}
    return args
