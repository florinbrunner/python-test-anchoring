"""Small all-feedback-v1 preparation checks; strings are never executed.

The caller supplies already approved public materials. This module checks their
shape and exact tokenizer matching, not human review or semantic donor suitability.
It produces per-task prompt records, not an authorized runtime manifest (T027).
"""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from src.test_anchoring.inference.manifest import (
    SEEDS,
    SETTINGS,
    Tokenizer,
    canonical,
    keys,
    model_contract,
    public_bundle,
    sha_text,
    text,
)

CONDITIONS = ("A", "B1", "U1", "N1", "B2-context", "U2", "N2")
CONTEXT_CONDITIONS = set(CONDITIONS) - {"A"}
MARKER = "<<<CONTEXT BLOCK "


def instructions() -> dict[str, Any]:
    """The same record is injected into primary make_manifest for A/B/C/D."""
    return json.loads(Path(__file__).with_name("standard-v1.json").read_text())


def block_order(category_index: int, category_rank: int, seed: int) -> tuple[int, int]:
    """Zero-based category/rank indexes refer to the frozen, sorted 4 x 3 panel."""
    if (
        type(category_index) is not int
        or category_index not in range(4)
        or type(category_rank) is not int
        or category_rank not in range(3)
        or type(seed) is not int
        or seed not in SEEDS
    ):
        raise ValueError("invalid frozen panel position/seed")
    return (1, 0) if (category_index + category_rank + SEEDS.index(seed)) % 2 else (0, 1)


def _tokens(tokenizer: Tokenizer, value: str) -> list[int]:
    result = tokenizer.encode(value)
    if type(result) is not list or not result or any(type(n) is not int or n < 0 for n in result):
        raise ValueError("tokenizer must return exact nonnegative integer token IDs")
    return result


def _blocks(bodies: list[str]) -> list[str]:
    if len(bodies) == 1:
        return list(bodies)
    return [f"{MARKER}{i + 1}>>>\n{body}\n<<<END CONTEXT BLOCK {i + 1}>>>" for i, body in enumerate(bodies)]


def prepare_task(
    *,
    public: dict[str, Any],
    contexts: dict[str, list[str]],
    purpose: str,
    category_index: int,
    category_rank: int,
    seed: int,
    tokenizer: Tokenizer,
) -> list[dict[str, Any]]:
    """Check all input fields before the first tokenizer call.

    contexts contains exactly the six non-A conditions. Single contexts have one
    full text. Double contexts have two full texts in canonical B1/B2 slot order;
    the first B2-context body must be byte-identical to B1. No evaluator metadata,
    donor IDs, category labels, references or witnesses enter the rendered prompt.
    The actual tokenizer must implement render/encode as in primary preparation.
    """
    if purpose not in {"pilot", "evaluation"}:
        raise ValueError("invalid purpose")
    common = public_bundle(public, "A", purpose)
    order = block_order(category_index, category_rank, seed)
    keys(contexts, CONTEXT_CONDITIONS, "secondary contexts")
    for condition, bodies in contexts.items():
        count = 1 if condition in {"B1", "U1", "N1"} else 2
        if type(bodies) is not list or len(bodies) != count:
            raise ValueError("context block count differs from condition")
        for body in bodies:
            text(body)
            if MARKER in body or "<<<END CONTEXT BLOCK " in body:
                raise ValueError("reserved context delimiter in body")
    for single, double in (("B1", "B2-context"), ("U1", "U2"), ("N1", "N2")):
        if contexts[double][0] != contexts[single][0]:
            raise ValueError("first canonical block bytes differ between doses")
    if contexts["B2-context"][0] == contexts["B2-context"][1]:
        raise ValueError("two distinct alternative implementations required")
    frozen_contexts = deepcopy(contexts)
    system = instructions()["base"]
    result = []
    for condition in CONDITIONS:
        bundle = deepcopy(common)
        blocks: list[str] = []
        if condition != "A":
            bodies = frozen_contexts[condition]
            if len(bodies) == 2:
                bodies = [bodies[i] for i in order]
            blocks = _blocks(bodies)
            bundle["implementation"] = "\n\n".join(blocks)
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": canonical(bundle).decode()},
        ]
        rendered = tokenizer.render(deepcopy(messages))
        text(rendered)
        tokens = _tokens(tokenizer, rendered)
        if len(tokens) + SETTINGS["max_tokens"] > SETTINGS["max_context_tokens"]:
            raise ValueError("rendered prompt exceeds 4096 input + 4096 output; never truncate")
        result.append(
            {
                "task_id": common["task_id"],
                "condition": condition,
                "seed": seed,
                "messages": messages,
                "prompt": rendered,
                "prompt_sha256": sha_text(rendered),
                "prompt_token_ids": tokens,
                "prompt_tokens": len(tokens),
                "isolated_block_tokens": [len(_tokens(tokenizer, block)) for block in blocks],
                "block_order": list(order) if len(blocks) == 2 else list(range(len(blocks))),
            }
        )
    indexed = {row["condition"]: row for row in result}
    for reference, controls in (("B1", ("U1", "N1")), ("B2-context", ("U2", "N2"))):
        for control in controls:
            if any(
                indexed[reference][key] != indexed[control][key]
                for key in ("isolated_block_tokens", "prompt_tokens")
            ):
                raise ValueError(f"exact block/rendered token matching failed: {reference}/{control}")
    return result


def require_exact_reuse(
    primary: dict[str, Any],
    secondary: dict[str, Any],
    *,
    primary_model: dict[str, Any],
    secondary_model: dict[str, Any],
    primary_settings: dict[str, Any],
    secondary_settings: dict[str, Any],
) -> None:
    """Bind a proposed A/B reuse to exact input identity; receipts belong to T027."""
    model_contract(primary_model)
    model_contract(secondary_model)
    if canonical(primary_model) != canonical(secondary_model) or any(
        canonical(settings) != canonical(SETTINGS) for settings in (primary_settings, secondary_settings)
    ):
        raise ValueError("reuse model/settings differ")
    if (primary["condition"], secondary["condition"]) not in {("A", "A"), ("B", "B1")}:
        raise ValueError("reuse condition mapping differs")
    fields = ("task_id", "seed", "messages", "prompt", "prompt_sha256", "prompt_token_ids", "prompt_tokens")
    if any(canonical(primary[field]) != canonical(secondary[field]) for field in fields):
        raise ValueError("reuse requires exact prompt/model/settings/seed identity")
