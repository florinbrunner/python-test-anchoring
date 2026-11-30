"""The exact 600-cell prospective native Mistral A/B input scope."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .manifest import SEEDS, digest, sha, validate_manifest
from .native_mistral_backend import MODEL, REVISION, TOKENIZER_VERSION

RUN_ID = "team18-mistral-mbpp-ab-20261130"
ARMS = ("A", "B")
EXPECTED_TASKS = 100
ROWS_PER_TASK = len(ARMS) * len(SEEDS)


def native_prompt_contract(tokenizer_sha256: str) -> str:
    """Identify the native tokenizer protocol used in place of a text Jinja template."""
    sha(tokenizer_sha256)
    return digest(
        {
            "version": 1,
            "algorithm": "mistral-common native ChatCompletionRequest with KEEP rendering",
            "roles": ["system", "user"],
            "checkpoint": REVISION,
            "mistral_common": TOKENIZER_VERSION,
            "tokenizer_sha256": tokenizer_sha256,
        }
    )


def verify_manifest(manifest: dict[str, Any]) -> str:
    """Require the distinct run, six cells per task, and native token range."""
    validate_manifest(manifest)
    model = manifest["model"]
    rows = manifest["requests"]
    tasks = {r["task_id"] for r in rows}
    if (
        manifest["run_id"] != RUN_ID
        or manifest["purpose"] != "evaluation"
        or (model["id"], model["revision"], model["tokenizer_revision"]) != (MODEL, REVISION, REVISION)
        or manifest["shard_size"] != ROWS_PER_TASK
        or len(tasks) != EXPECTED_TASKS
        or len(rows) != EXPECTED_TASKS * ROWS_PER_TASK
        or {(r["task_id"], r["condition"], r["seed"]) for r in rows}
        != {(task, arm, seed) for task in tasks for arm in ARMS for seed in SEEDS}
        or any(token >= 32768 for r in rows for token in r["prompt_token_ids"])
    ):
        raise ValueError("Mistral replication requires the exact 600 native A/B cells")
    return digest(manifest)


def verify_comparator(manifest: dict[str, Any], released_ab_rows: Iterable[dict[str, Any]]) -> None:
    """Compare inputs with already verified Llama A/B rows, including the adopted successor."""
    verify_manifest(manifest)
    expected: dict[tuple[str, str, int], tuple[Any, ...]] = {}
    for row in released_ab_rows:
        cell = (row["task_id"], row["condition"], row["seed"])
        if cell in expected or row["condition"] not in ARMS:
            raise ValueError("Llama A/B comparison inputs must identify each logical cell once")
        expected[cell] = (row["material_sha256"], row["bundle_sha256"], row["messages"])
    actual = {
        (row["task_id"], row["condition"], row["seed"]): (
            row["material_sha256"],
            row["bundle_sha256"],
            row["messages"],
        )
        for row in manifest["requests"]
    }
    if actual != expected:
        raise ValueError("Mistral inputs differ from the released exact Llama comparator scope")
