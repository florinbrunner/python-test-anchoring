"""Finite reviewed implementation interfaces, shared by host and pinned image.

Eligibility is data, not run authorization. No source is imported or executed.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .permitted import validate_public_functions

REGISTRY_PATH = Path(__file__).resolve().parents[3] / "config/sandbox/implementation-registry.json"
REGISTRY_LIMIT = 262_144


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate registry or authorization key")
        result[key] = value
    return result


@dataclass(frozen=True)
class RegisteredImplementation:
    implementation_sha256: str
    public_functions: tuple[str, ...]
    registry_sha256: str


def parse_registry(raw: bytes) -> tuple[RegisteredImplementation, ...]:
    """Strict bounded inert data parsing; no wildcard, path, label or approval flag."""
    if type(raw) is not bytes or len(raw) > REGISTRY_LIMIT:
        raise ValueError("registry byte bound")
    value = json.loads(raw, object_pairs_hook=unique_object)
    if (
        type(value) is not dict
        or set(value) != {"version", "entries"}
        or type(value["version"]) is not int
        or value["version"] != 1
        or type(value["entries"]) is not list
        or not 1 <= len(value["entries"]) <= 4096
    ):
        raise ValueError("registry schema")
    digest = hashlib.sha256(raw).hexdigest()
    entries = []
    seen = set()
    for item in value["entries"]:
        if type(item) is not dict or set(item) != {"implementation_sha256", "public_functions"}:
            raise ValueError("registry entry schema")
        identity, names = item["implementation_sha256"], item["public_functions"]
        if (
            type(identity) is not str
            or re.fullmatch(r"[0-9a-f]{64}", identity) is None
            or identity in seen
            or type(names) is not list
            or len(json.dumps(names).encode("utf-8")) > 512
        ):
            raise ValueError("registry identity/interface bound")
        functions = tuple(names)
        validate_public_functions(functions)
        seen.add(identity)
        entries.append(RegisteredImplementation(identity, functions, digest))
    return tuple(entries)


def load_registry() -> tuple[RegisteredImplementation, ...]:
    root = Path(__file__).resolve().parents[3]
    if (
        REGISTRY_PATH.is_symlink()
        or not REGISTRY_PATH.is_file()
        or not REGISTRY_PATH.resolve().is_relative_to(root)
    ):
        raise ValueError("registry symlink forbidden")
    with REGISTRY_PATH.open("rb") as file:
        raw = file.read(REGISTRY_LIMIT + 1)
    return parse_registry(raw)


def implementation_entry(identity: str) -> RegisteredImplementation:
    """Look up one exact implementation in the fixed reviewed local registry."""
    for entry in load_registry():
        if entry.implementation_sha256 == identity:
            return entry
    raise ValueError("implementation absent from reviewed registry")
