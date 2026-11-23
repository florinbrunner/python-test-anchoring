"""Bounded inert JSON readers extracted from the retained T012 preparation source.

Only the byte/hash/path helpers are adopted here. This module supplies no material
qualification, inventory acceptance, candidate parser or execution authority.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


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
