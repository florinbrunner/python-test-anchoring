"""All-feedback-v1 freeze and separately authorized exact primary-output reuse.

Preparation consumes public T009 inputs only. It does not authorize generation or
require outputs that do not exist until after the pre-output freeze.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Callable
from copy import deepcopy
from functools import lru_cache
from pathlib import Path, PurePosixPath
from types import ModuleType
from typing import Any

from .adapter import (
    MANIFEST_LIMIT,
    Backend,
    _authorize_records,
    _run_shard,
    completed,
    read_record,
)
from .manifest import (
    SEEDS,
    SETTINGS,
    Tokenizer,
    canonical,
    digest,
    keys,
    model_contract,
    request_identity,
    sha,
    sha_text,
    text,
    validate_manifest,
)

METHOD = "all-feedback-v1"
GATE = "config/freeze/secondary"
PRIMARY_PATH = "config/freeze/generation-manifest.json"
INDEX_PATH = f"{GATE}/reuse-receipts.json"
CONDITIONS = ("A", "B1", "U1", "N1", "B2-context", "U2", "N2")
PREPARED_FIELDS = {
    "task_id",
    "condition",
    "seed",
    "messages",
    "prompt",
    "prompt_sha256",
    "prompt_token_ids",
    "prompt_tokens",
    "isolated_block_tokens",
    "block_order",
}


@lru_cache(maxsize=1)
def _preparation() -> ModuleType:
    # The repository's test discovery also has a package named prompts. Loading
    # the exact owned contract avoids shadowing and a package initialization cycle.
    path = Path(__file__).resolve().parents[3] / "prompts/secondary.py"
    spec = importlib.util.spec_from_file_location("_secondary_preparation_v1", path)
    if spec is None or spec.loader is None:
        raise ValueError("missing versioned secondary preparation")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _StructureTokenizer:
    """Reconstruct T009 message structure without loading or claiming a tokenizer."""

    def render(self, messages: list[dict[str, str]]) -> str:
        return canonical(messages).decode()

    def encode(self, rendered: str) -> list[int]:
        return [0]


def _panel_rows(panel: Any, tokenizer: Tokenizer) -> list[dict[str, Any]]:
    # Deferred import preserves direct import of prompts.secondary through the package.
    prepare_task = _preparation().prepare_task

    if type(panel) is not list or len(panel) != 12:
        raise ValueError("secondary panel requires exactly 12 tasks")
    positions = set()
    tasks = set()
    # Validate every input before calling the caller's tokenizer, including later tasks.
    for item in panel:
        keys(item, {"public", "contexts", "category_index", "category_rank", "material_sha256"}, "panel task")
        sha(item["material_sha256"])
        prepare_task(
            **{k: item[k] for k in ("public", "contexts", "category_index", "category_rank")},
            purpose="evaluation",
            seed=11,
            tokenizer=_StructureTokenizer(),
        )
        task_id = item["public"]["task_id"]
        position = (item["category_index"], item["category_rank"])
        if task_id in tasks or position in positions:
            raise ValueError("duplicate secondary task or panel position")
        tasks.add(task_id)
        positions.add(position)
    for category in range(4):
        group = sorted(
            (p for p in panel if p["category_index"] == category), key=lambda p: p["public"]["task_id"]
        )
        if [p["category_rank"] for p in group] != [0, 1, 2]:
            raise ValueError("panel must have three sorted tasks in each of four categories")
    result = []
    for item in sorted(panel, key=lambda p: p["public"]["task_id"]):
        rows = []
        for seed in SEEDS:
            rows.extend(
                prepare_task(
                    **{k: item[k] for k in ("public", "contexts", "category_index", "category_rank")},
                    purpose="evaluation",
                    seed=seed,
                    tokenizer=tokenizer,
                )
            )
        for row in sorted(rows, key=lambda r: (CONDITIONS.index(r["condition"]), SEEDS.index(r["seed"]))):
            result.append(row | {"material_sha256": item["material_sha256"]})
    return result


def _primary_reuse(manifest: dict[str, Any], primary: dict[str, Any]) -> None:
    require_exact_reuse = _preparation().require_exact_reuse

    validate_manifest(primary)
    if (
        primary["purpose"] != "evaluation"
        or digest(primary) != manifest["primary_manifest"]["manifest_sha256"]
    ):
        raise ValueError("secondary reuse requires the frozen primary evaluation manifest")
    source = {r["request_id"]: r for r in primary["requests"]}
    seen = set()
    for row in manifest["requests"]:
        reuse = row["reuse"]
        if reuse is None:
            continue
        keys(reuse, {"request_id", "ordinal"}, "reuse mapping")
        original = source.get(reuse["request_id"])
        if original is None or type(reuse["ordinal"]) is not int or original["ordinal"] != reuse["ordinal"]:
            raise ValueError("reuse source absent or ordinal differs")
        if original["request_id"] in seen:
            raise ValueError("primary generation cannot count twice in the secondary panel")
        seen.add(original["request_id"])
        if original["material_sha256"] != row["material_sha256"]:
            raise ValueError("reuse material provenance differs")
        require_exact_reuse(
            original,
            row,
            primary_model=primary["model"],
            secondary_model=manifest["model"],
            primary_settings=primary["settings"],
            secondary_settings=manifest["settings"],
        )
    if len(seen) != 72:
        raise ValueError("secondary schedule requires 72 exact primary reuses")


def make_secondary_manifest(
    *,
    run_id: str,
    model: dict[str, Any],
    panel: list[dict[str, Any]],
    tokenizer: Tokenizer,
    primary_manifest: dict[str, Any],
    primary_manifest_file_sha256: str,
    shard_size: int = 21,
) -> dict[str, Any]:
    """Freeze all 252 cells before outputs; receipt hashes are a later launch record."""
    instructions = _preparation().instructions

    text(run_id)
    model_contract(model)
    validate_manifest(primary_manifest)
    sha(primary_manifest_file_sha256)
    if type(shard_size) is not int or shard_size < 1:
        raise ValueError("invalid secondary shard size")
    source = {(r["task_id"], r["condition"], r["seed"]): r for r in primary_manifest["requests"]}
    requests = []
    for ordinal, row in enumerate(_panel_rows(panel, tokenizer)):
        reuse = None
        if row["condition"] in {"A", "B1"}:
            original = source.get((row["task_id"], "A" if row["condition"] == "A" else "B", row["seed"]))
            if original is None:
                raise ValueError("missing frozen primary A/B request")
            reuse = {"request_id": original["request_id"], "ordinal": original["ordinal"]}
        requests.append(
            row
            | {
                "request_id": request_identity(run_id, row["task_id"], row["condition"], row["seed"]),
                "ordinal": ordinal,
                "shard": ordinal // shard_size,
                "reuse": reuse,
            }
        )
    value = {
        "version": 1,
        "method_id": METHOD,
        "purpose": "evaluation",
        "run_id": run_id,
        "model": deepcopy(model),
        "settings": dict(SETTINGS),
        "instructions": instructions(),
        "panel": deepcopy(panel),
        "shard_size": shard_size,
        "requests": requests,
        "primary_manifest": {
            "path": PRIMARY_PATH,
            "sha256": primary_manifest_file_sha256,
            "manifest_sha256": digest(primary_manifest),
        },
    }
    validate_secondary_manifest(value)
    _primary_reuse(value, primary_manifest)
    return value


def validate_secondary_manifest(value: Any) -> None:
    """Validate the separate frozen panel; never broaden the primary A–D validator."""
    instructions = _preparation().instructions

    keys(
        value,
        {
            "version",
            "method_id",
            "purpose",
            "run_id",
            "model",
            "settings",
            "instructions",
            "panel",
            "shard_size",
            "requests",
            "primary_manifest",
        },
        "secondary manifest",
    )
    if (
        type(value["version"]) is not int
        or value["version"] != 1
        or value["method_id"] != METHOD
        or value["purpose"] != "evaluation"
    ):
        raise ValueError("secondary version/method/purpose differs")
    text(value["run_id"])
    model_contract(value["model"])
    if canonical(value["settings"]) != canonical(SETTINGS) or value["instructions"] != instructions():
        raise ValueError("secondary settings/instructions differ from versioned preparation")
    keys(value["primary_manifest"], {"path", "sha256", "manifest_sha256"}, "primary manifest reference")
    if value["primary_manifest"]["path"] != PRIMARY_PATH:
        raise ValueError("primary source must use the fixed evaluation freeze path")
    sha(value["primary_manifest"]["sha256"])
    sha(value["primary_manifest"]["manifest_sha256"])
    size = value["shard_size"]
    if (
        type(size) is not int
        or size < 1
        or type(value["requests"]) is not list
        or len(value["requests"]) != 252
    ):
        raise ValueError("secondary schedule requires 252 fixed cells")
    expected = _panel_rows(value["panel"], _StructureTokenizer())
    matching: dict[tuple[str, int, int], tuple[list[int], int]] = {}
    for ordinal, (row, structure) in enumerate(zip(value["requests"], expected, strict=True)):
        keys(
            row,
            PREPARED_FIELDS | {"material_sha256", "request_id", "ordinal", "shard", "reuse"},
            "secondary request",
        )
        for field in ("task_id", "condition", "seed", "messages", "block_order", "material_sha256"):
            if canonical(row[field]) != canonical(structure[field]):
                raise ValueError(f"secondary {field} differs from frozen preparation")
        if (
            type(row["ordinal"]) is not int
            or row["ordinal"] != ordinal
            or type(row["shard"]) is not int
            or row["shard"] != ordinal // size
        ):
            raise ValueError("secondary ordinal/shard differs")
        if row["request_id"] != request_identity(
            value["run_id"], row["task_id"], row["condition"], row["seed"]
        ):
            raise ValueError("secondary request identity differs")
        reuse = row["reuse"]
        if row["condition"] in {"A", "B1"}:
            keys(reuse, {"request_id", "ordinal"}, "required A/B reuse")
            text(reuse["request_id"])
            if type(reuse["ordinal"]) is not int or reuse["ordinal"] < 0:
                raise ValueError("invalid primary reuse ordinal")
        elif reuse is not None:
            raise ValueError("all 180 non-A/B cells require explicit new calls")
        text(row["prompt"])
        tokens = row["prompt_token_ids"]
        if type(tokens) is not list or not tokens or any(type(n) is not int or n < 0 for n in tokens):
            raise ValueError("invalid secondary token IDs")
        if (
            row["prompt_sha256"] != sha_text(row["prompt"])
            or type(row["prompt_tokens"]) is not int
            or row["prompt_tokens"] != len(tokens)
        ):
            raise ValueError("secondary prompt hash/token count differs")
        if len(tokens) + SETTINGS["max_tokens"] > SETTINGS["max_context_tokens"]:
            raise ValueError("secondary context overflow; never truncate")
        blocks = row["isolated_block_tokens"]
        if (
            type(blocks) is not list
            or len(blocks) != len(structure["isolated_block_tokens"])
            or any(type(n) is not int or n < 1 for n in blocks)
        ):
            raise ValueError("invalid isolated block evidence")
        if blocks:
            key = (row["task_id"], row["seed"], len(blocks))
            counts = (blocks, row["prompt_tokens"])
            if matching.setdefault(key, counts) != counts:
                raise ValueError("secondary exact block/rendered matching differs")


def secondary_manifest_digest(value: Any) -> str:
    validate_secondary_manifest(value)
    return digest(value)


def _ordinary_path(root: Path, relative: str) -> None:
    """Reject aliases and every symlinked component, including in-repository ones."""
    path = PurePosixPath(relative)
    if type(relative) is not str or path.is_absolute() or ".." in path.parts or str(path) != relative:
        raise ValueError("noncanonical secondary evidence path")
    cursor = root
    for part in path.parts:
        cursor /= part
        if cursor.is_symlink():
            raise ValueError("symlinked secondary evidence path")


def _admit_secondary(root: Path) -> tuple[dict[str, Any], dict[str, Any], dict[int, dict[str, Any]]]:
    for path in (
        f"{GATE}/generation-authorization.json",
        f"{GATE}/generation-manifest.json",
        PRIMARY_PATH,
        INDEX_PATH,
    ):
        _ordinary_path(root, path)
    manifest, authority = _authorize_records(root, "evaluation", GATE, secondary_manifest_digest)
    research, research_sha = read_record(root, "config/research.json")
    if (
        research_sha != authority["research_sha256"]
        or manifest["model"]["id"] != research["primary"]["model"]
    ):
        raise ValueError("secondary panel must use the registered primary model")
    primary, primary_file_sha = read_record(root, PRIMARY_PATH, limit=MANIFEST_LIMIT)
    if primary_file_sha != manifest["primary_manifest"]["sha256"]:
        raise ValueError("frozen primary manifest bytes changed")
    _primary_reuse(manifest, primary)
    primary_identity = digest(primary)
    freeze = []
    references = {ref["path"]: ref["sha256"] for ref in authority["evidence"]}
    for path, expected_sha in references.items():
        _ordinary_path(root, path)
        evidence, actual_sha = read_record(root, path)
        if actual_sha != expected_sha:
            raise ValueError("secondary evidence changed during admission")
        if type(evidence) is dict and evidence.get("evidence_type") == "secondary_freeze":
            freeze.append(evidence)
    if (
        len(references) < 4
        or len(freeze) != 1
        or freeze[0].get("frozen") is not True
        or freeze[0].get("method_id") != METHOD
        or freeze[0].get("manifest_sha256") != authority["manifest_file_sha256"]
    ):
        raise ValueError(
            "reviewed actual secondary freeze, material/run evidence and compute preflight required"
        )
    index, index_sha = read_record(root, INDEX_PATH)
    if references.get(INDEX_PATH) != index_sha:
        raise ValueError("secondary authorization must bind the post-primary reuse receipt inventory")
    keys(
        index,
        {"version", "secondary_manifest_sha256", "primary_manifest_sha256", "receipts"},
        "reuse receipt inventory",
    )
    if (
        type(index["version"]) is not int
        or index["version"] != 1
        or index["secondary_manifest_sha256"] != authority["manifest_sha256"]
        or index["primary_manifest_sha256"] != primary_identity
    ):
        raise ValueError("reuse inventory belongs to different frozen manifests")
    if type(index["receipts"]) is not list or len(index["receipts"]) != 72:
        raise ValueError("reuse inventory requires exactly 72 completed source receipts")
    receipts = {}
    for ref in index["receipts"]:
        keys(ref, {"request_id", "receipt_sha256"}, "source receipt reference")
        text(ref["request_id"])
        sha(ref["receipt_sha256"])
        if ref["request_id"] in receipts:
            raise ValueError("duplicate primary receipt")
        receipts[ref["request_id"]] = ref["receipt_sha256"]
    reused = {}
    for request in manifest["requests"]:
        mapping = request["reuse"]
        if mapping is None:
            continue
        original = primary["requests"][mapping["ordinal"]]
        source_sha = receipts.pop(original["request_id"], None)
        if source_sha is None:
            raise ValueError("missing primary source receipt")
        relative = f"records/runs/generations/{primary_identity}/{original['ordinal']:08d}"
        _ordinary_path(root, relative)
        receipt = completed(root / relative, original, primary_identity, receipt_sha256=source_sha)
        if receipt["status"] != "completed":
            raise ValueError("primary infrastructure failure cannot be reused or resampled")
        reused[request["ordinal"]] = {
            "request_id": request["request_id"],
            "generation_request_id": original["request_id"],
            "status": "reused",
            "source_receipt": receipt,
            "source_receipt_sha256": source_sha,
        }
    if receipts:
        raise ValueError("unexpected primary source receipt")
    return manifest, authority, reused


def authorize_secondary(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Admission verifies every original completion before any panel backend call."""
    manifest, authority, _ = _admit_secondary(root)
    return manifest, authority


def run_secondary_shard(
    root: Path,
    *,
    shard: int,
    backend_factory: Callable[[dict[str, Any]], Backend],
) -> list[dict[str, Any]]:
    """Use the existing durable writer for new calls and original receipts for reuse."""
    return _run_shard(
        root, "evaluation", shard, backend_factory, lambda: _admit_secondary(root), "secondary-generations"
    )
