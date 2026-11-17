"""Fixed material bytes, registry and historical verification; no host source parsing."""

from __future__ import annotations

import hashlib
import io
import tarfile
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.curation import validate_mbpp4 as common
from src.test_anchoring.data.contracts import digest as material_digest
from src.test_anchoring.execution.preparation import ExecutionRequest

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "records/curation/development-small-batch-01"
MATERIALS_SHA256 = "sha256:3b488c932118faaed0acef049a13541cae2fc37c6f6ae228adfa2e10e630dd7d"
HISTORY_SHA256 = "sha256:af8bf3799ab6c0796849bab4163547391edeb2ed9992507e715feb170ef1373f"
_HISTORICAL_ACTIVE = False
TASKS = ("Mbpp/555", "Mbpp/77", "Mbpp/100")
PRIOR_FILES = (
    "config/sandbox/implementation-registry.json",
    "config/sandbox/reusable-image.json",
    "config/sandbox/restricted_entry.py",
    "src/test_anchoring/execution/restricted_image.py",
    "scripts/curation/build_supplement.py",
)


def read(name: str, root: Path = ROOT) -> bytes:
    relative = Path(name)
    path = root / relative
    if (
        relative.is_absolute()
        or any((root / part).is_symlink() for part in (relative, *relative.parents))
        or not path.is_file()
        or not path.resolve().is_relative_to(root.resolve())
    ):
        raise ValueError("ordinary bounded in-checkout file required")
    with path.open("rb") as stream:
        raw = stream.read(4 * 1024 * 1024 + 1)
    if len(raw) > 4 * 1024 * 1024:
        raise ValueError("curation byte bound")
    return raw


def prior_tooling() -> dict[str, bytes]:
    raw = read(f"{RECORDS}/prior-tooling.tar.gz")
    if common.digest(raw) != HISTORY_SHA256:
        raise ValueError("historical tooling archive differs")
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
        members = archive.getmembers()
        if [item.name for item in members] != list(PRIOR_FILES) or any(
            not item.isfile() or item.size > 262144 for item in members
        ):
            raise ValueError("historical tooling members differ")
        values = {}
        for item in members:
            stream = archive.extractfile(item)
            if stream is None:
                raise ValueError("missing historical tooling bytes")
            values[item.name] = stream.read(262145)
    metadata = common.json_value(read(f"{RECORDS}/prior-tooling.json"))
    if metadata["archive_sha256"] != HISTORY_SHA256 or metadata["files"] != {
        name: common.digest(raw) for name, raw in values.items()
    }:
        raise ValueError("historical tooling inventory differs")
    return values


def prior_source_snapshot() -> dict[str, bytes]:
    prior = prior_tooling()
    image = common.json_value(prior["config/sandbox/reusable-image.json"])
    values = {name: prior[name] if name in prior else read(name) for name in image["inputs_sha256"]}
    if {name: hashlib.sha256(raw).hexdigest() for name, raw in values.items()} != image["inputs_sha256"]:
        raise ValueError("historical image source reconstruction differs")
    return values


def prior_host_hashes() -> dict[str, str]:
    prior = prior_tooling()
    image = common.json_value(prior["config/sandbox/reusable-image.json"])
    values = {
        name: hashlib.sha256(prior[name] if name in prior else read(name)).hexdigest()
        for name in image["host_inputs_sha256"]
    }
    if values != image["host_inputs_sha256"]:
        raise ValueError("historical host source reconstruction differs")
    return values


@contextmanager
def historical_verification() -> Iterator[None]:
    """Quality/tests only: replay old byte identities, never authorize build or execution."""
    global _HISTORICAL_ACTIVE
    if _HISTORICAL_ACTIVE:
        yield
        return
    from scripts.curation import qualify_reference_batch04 as qualification
    from src.test_anchoring.execution import implementation_registry, restricted_image

    prior = prior_tooling()
    ordinary_read = qualification.baseline.read
    ordinary_bytes = qualification.builder.ordinary_bytes
    with ExitStack() as stack:
        stack.enter_context(
            patch.object(
                qualification.baseline,
                "read",
                side_effect=lambda name: prior[name] if name in prior else ordinary_read(name),
            )
        )
        stack.enter_context(
            patch.object(
                qualification.builder,
                "ordinary_bytes",
                side_effect=lambda path: (
                    prior["scripts/curation/build_supplement.py"]
                    if path == Path(qualification.builder.__file__)
                    else ordinary_bytes(path)
                ),
            )
        )
        for module in (qualification, restricted_image):
            stack.enter_context(patch.object(module, "source_snapshot", side_effect=prior_source_snapshot))
            stack.enter_context(patch.object(module, "host_hashes", side_effect=prior_host_hashes))
        stack.enter_context(
            patch.object(
                implementation_registry,
                "load_registry",
                return_value=implementation_registry.parse_registry(
                    prior["config/sandbox/implementation-registry.json"]
                ),
            )
        )
        _HISTORICAL_ACTIVE = True
        try:
            yield
        finally:
            _HISTORICAL_ACTIVE = False


def materials() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    raw = read(f"{RECORDS}/materials.json")
    if common.digest(raw) != MATERIALS_SHA256:
        raise ValueError("fixed three-task materials manifest differs")
    manifest = common.json_value(raw)
    if tuple(row["task_id"] for row in manifest["materials"]) != TASKS:
        raise ValueError("fixed task order differs")
    records = []
    for row in manifest["materials"]:
        raw = read(row["path"])
        record = common.json_value(raw)
        normalized = common.encoded({**record, "reviews": []})
        if (
            common.digest(normalized) != row["record_sha256"]
            or read(f"{RECORDS}/image-materials/" + Path(row["path"]).name) != normalized
        ):
            raise ValueError("fixed source/readonly material equality differs")
        if (
            record["public"]["task_id"] != row["task_id"]
            or "sha256:" + material_digest({key: value for key, value in record.items() if key != "reviews"})
            != row["material_sha256"]
        ):
            raise ValueError("fixed material identity differs")
        records.append(record)
    return manifest, records


def enrolled_registry() -> bytes:
    _, records = materials()
    registry = common.json_value(prior_tooling()["config/sandbox/implementation-registry.json"])
    for record in records:
        entry = record["public"]["entry_point"]
        reference = hashlib.sha256(record["evaluator"]["reference"].encode()).hexdigest()
        if {"implementation_sha256": reference, "public_functions": [entry]} not in registry["entries"]:
            raise ValueError("original reference enrollment differs")
        registry["entries"].append(
            {
                "implementation_sha256": hashlib.sha256(
                    record["evaluator"]["designated_bug"]["source"].encode()
                ).hexdigest(),
                "public_functions": [entry],
            }
        )
    return common.encoded(registry)


def schedule() -> tuple[list[dict[str, Any]], list[ExecutionRequest]]:
    manifest, records = materials()
    rows: list[dict[str, Any]] = []
    requests: list[ExecutionRequest] = []
    for material, record in zip(manifest["materials"], records, strict=True):
        public, evaluator = record["public"], record["evaluator"]
        witness = evaluator["witness"]
        operator = "is" if type(witness["expected"]) is bool else "=="
        suite = (
            f"from implementation import {public['entry_point']}\n\ndef test_witness():\n    assert {public['entry_point']}({witness['args'][0]!r}) {operator} {witness['expected']!r}\n"
        ).encode()
        for role, source, expected in (
            ("reference_witness", evaluator["reference"], ["passed", 1, 1, 0]),
            ("designated_bug_witness", evaluator["designated_bug"]["source"], ["failed", 1, 0, 1]),
        ):
            request = ExecutionRequest(suite, source.encode())
            rows.append(
                {
                    "request_index": len(rows),
                    "task_id": public["task_id"],
                    "role": role,
                    "material_sha256": material["material_sha256"],
                    "record_sha256": material["record_sha256"],
                    "suite_sha256": common.digest(suite),
                    "implementation_sha256": common.digest(request.implementation),
                    "case_count": 1,
                    "expected_outcome": expected,
                }
            )
            requests.append(request)
    return rows, requests
