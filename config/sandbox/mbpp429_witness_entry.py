"""Fixed two-pair image entrypoint and inert scoped host report selectors."""

from __future__ import annotations

import hashlib
import json
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, BinaryIO

IMAGE_ROOT = Path("/opt/team18")
IMAGE_CONFIG = "config/development-materials-mbpp429"
PROJECTION_NAME = "pair-admission-projection.json"
PROJECTION_SHA256 = "sha256:980770379bb07e3a298daedfc361cd190bcf036a40d9e619d1689992b71ae288"
RECORD_LIMIT = 131_072

if __name__ == "__main__":
    if Path(__file__).resolve() != IMAGE_ROOT / "restricted_entry.py":
        raise RuntimeError("Mbpp/429 witness entrypoint is image-only")
    sys.path.insert(0, str(IMAGE_ROOT))

from src.test_anchoring.execution import (  # noqa: E402
    curation_types,
    framing,
    implementation_registry,
    restricted_report,
)
from src.test_anchoring.execution.preparation import ExecutionRequest, prepare  # noqa: E402

_HISTORICAL_BATCH = curation_types.BATCH02_AUTHORIZATIONS
_ACTIVE = False


def digest(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def encoded(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def read(root: Path, name: str) -> bytes:
    """Bounded bytes from an ordinary fixed path, never candidate parsing."""
    root = root.resolve()
    path = root / name
    if path.resolve() != path or not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Mbpp/429 requires a fixed ordinary file")
    with path.open("rb") as stream:
        raw = stream.read(RECORD_LIMIT + 1)
    if len(raw) > RECORD_LIMIT:
        raise ValueError("Mbpp/429 record exceeds its byte bound")
    return raw


def verified_projection(raw: bytes) -> dict[str, Any]:
    if digest(raw) != PROJECTION_SHA256:
        raise ValueError("Mbpp/429 projection differs from reviewed bytes")
    result: dict[str, Any] = json.loads(raw, object_pairs_hook=implementation_registry.unique_object)
    return result


def projected_bytes(projection: dict[str, Any], item: str) -> bytes:
    raw = encoded(projection[item]["payload"])
    if digest(raw) != projection[item]["encoded_sha256"]:
        raise ValueError("Mbpp/429 projected payload differs")
    return raw


def require_pair(request: ExecutionRequest, projection: dict[str, Any]) -> None:
    prepared = prepare(request)
    pair = ("sha256:" + prepared.suite_sha256, "sha256:" + prepared.implementation_sha256)
    if not any(
        pair == (row["suite_sha256"], row["implementation_sha256"])
        for row in projection["admission"]["pairs"]
    ):
        raise ValueError("request is outside the exact Mbpp/429 witness pairs")


def read_pair(stream: BinaryIO, projection: dict[str, Any]) -> ExecutionRequest:
    """Bind the complete incoming frame before the runtime sees any candidate."""
    request = framing.read_frame(stream)
    require_pair(request, projection)
    return request


@contextmanager
def scoped_report(raw_projection: bytes) -> Iterator[None]:
    """Confine the matching registry and typed report selection to one process."""
    global _ACTIVE
    if (
        _ACTIVE
        or threading.current_thread() is not threading.main_thread()
        or threading.active_count() != 1
        or curation_types.BATCH02_AUTHORIZATIONS is not _HISTORICAL_BATCH
        or restricted_report.implementation_entry is not implementation_registry.implementation_entry
        or restricted_report.request_grammar is not curation_types.request_grammar
    ):
        raise ValueError("unexpected ambient or nested Mbpp/429 report scope")
    projection = verified_projection(raw_projection)
    registry = implementation_registry.parse_registry(projected_bytes(projection, "registry"))
    authorities = tuple(
        (
            row["implementation_sha256"].removeprefix("sha256:"),
            row["public_functions"][0],
            (row["suite_sha256"].removeprefix("sha256:"),),
        )
        for row in projection["admission"]["pairs"]
    )
    entries = {item.implementation_sha256: item for item in registry}
    if (
        len(authorities) != 2
        or len(entries) != 2
        or any(entries[identity].public_functions != (name,) for identity, name, _ in authorities)
    ):
        raise ValueError("Mbpp/429 registry and pair interface differ")

    def implementation(identity: str) -> implementation_registry.RegisteredImplementation:
        if identity not in entries:
            raise ValueError("implementation is outside the Mbpp/429 witness registry")
        return entries[identity]

    def grammar(request: ExecutionRequest) -> str:
        require_pair(request, projection)
        actual = curation_types.request_grammar(request)
        if actual != curation_types.BATCH02_GRAMMAR_VERSION:
            raise ValueError("Mbpp/429 witness did not route to its exact typed grammar")
        return actual

    try:
        _ACTIVE = True
        curation_types.BATCH02_AUTHORIZATIONS = authorities
        restricted_report.implementation_entry = implementation
        restricted_report.request_grammar = grammar
        yield
    finally:
        restricted_report.request_grammar = curation_types.request_grammar
        restricted_report.implementation_entry = implementation_registry.implementation_entry
        curation_types.BATCH02_AUTHORIZATIONS = _HISTORICAL_BATCH
        _ACTIVE = False


def main() -> int:
    if Path(__file__).resolve() != IMAGE_ROOT / "restricted_entry.py" or Path.cwd() != Path("/tmp"):
        raise RuntimeError("Mbpp/429 witness entrypoint is image-only")
    from src.test_anchoring.data.contracts import DataTask
    from src.test_anchoring.execution import restricted_runtime

    raw_projection = read(IMAGE_ROOT, f"{IMAGE_CONFIG}/{PROJECTION_NAME}")
    projection = verified_projection(raw_projection)
    for item in ("registry", "image_schema"):
        if read(IMAGE_ROOT, projection[item]["image_path"]) != projected_bytes(projection, item):
            raise ValueError("Mbpp/429 readonly image payload differs")
    (schema,) = projection["image_schema"]["payload"]["materials"]
    material = read(IMAGE_ROOT, schema["image_path"])
    if digest(material) != schema["record_sha256"]:
        raise ValueError("Mbpp/429 readonly material record differs")
    task = DataTask(json.loads(material, object_pairs_hook=implementation_registry.unique_object))
    if (
        "sha256:" + task.material_sha256 != schema["material_sha256"]
        or task.evaluator_bundle()["public"]["task_id"] != schema["task_id"]
        or task.evaluator_bundle()["reviews"] != []
    ):
        raise ValueError("Mbpp/429 image-only material identity differs")
    if restricted_runtime.read_frame is not framing.read_frame:
        raise ValueError("unexpected ambient Mbpp/429 frame reader")

    def bounded_frame(stream: BinaryIO) -> ExecutionRequest:
        return read_pair(stream, projection)

    with scoped_report(raw_projection):
        try:
            restricted_runtime.read_frame = bounded_frame
            return restricted_runtime.main()
        finally:
            restricted_runtime.read_frame = framing.read_frame


if __name__ == "__main__":
    raise SystemExit(main())
