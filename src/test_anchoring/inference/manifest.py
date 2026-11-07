"""Deterministic, generation-only request preparation with exact tokenizer evidence."""

from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from typing import Any, Protocol

PUBLIC = {"task_id", "split", "specification", "entry_point", "signature", "imports", "domain", "output"}
SETTINGS = {"temperature": 0.7, "top_p": 0.95, "max_tokens": 4096, "max_context_tokens": 8192}
SEEDS = (11, 22, 33)
CONDITIONS = ("A", "B", "C", "D")


def canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def sha_text(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def keys(value: Any, expected: set[str], label: str) -> None:
    if type(value) is not dict or set(value) != expected:
        raise ValueError(f"{label}: unexpected fields")


def sha(value: Any) -> None:
    if type(value) is not str or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("expected a SHA256 digest")


def text(value: Any) -> None:
    if type(value) is not str or not value.strip():
        raise ValueError("expected nonempty text")


class Tokenizer(Protocol):
    """Adapter must use the pinned tokenizer and exact chat template, without history."""

    def render(self, messages: list[dict[str, str]]) -> str: ...

    def encode(self, rendered: str) -> list[int]: ...


def public_bundle(value: Any, condition: str, purpose: str) -> dict[str, Any]:
    keys(value, PUBLIC | ({"implementation"} if condition in {"B", "D"} else set()), "generation bundle")
    for field in PUBLIC - {"domain", "imports"}:
        text(value[field])
    if value["split"] != {"pilot": "development", "evaluation": "evaluation"}[purpose]:
        raise ValueError("task split differs from run purpose")
    if not value["entry_point"].isidentifier():
        raise ValueError("entry point is not an identifier")
    if value["imports"] != [f"from implementation import {value['entry_point']}"]:
        raise ValueError("import contract must use the canonical implementation module")
    keys(value["domain"], {"id", "description"}, "domain")
    for field in value["domain"]:
        text(value["domain"][field])
    if condition in {"B", "D"}:
        text(value["implementation"])
    return deepcopy(value)


def model_contract(value: Any) -> None:
    keys(
        value, {"id", "revision", "tokenizer_revision", "chat_template_sha256", "environment_sha256"}, "model"
    )
    text(value["id"])
    for field in ("revision", "tokenizer_revision"):
        if type(value[field]) is not str or not re.fullmatch(r"[0-9a-f]{40}", value[field]):
            raise ValueError("model/tokenizer revision must be a full commit")
    sha(value["chat_template_sha256"])
    sha(value["environment_sha256"])


def request_identity(run_id: str, task_id: str, condition: str, seed: int) -> str:
    return f"{run_id}/{task_id}/{condition}/{seed}"


def make_manifest(
    *,
    run_id: str,
    purpose: str,
    model: dict[str, Any],
    bundles: list[dict[str, Any]],
    instructions: dict[str, Any],
    tokenizer: Tokenizer,
    shard_size: int = 12,
) -> dict[str, Any]:
    """Prepare only; a bundle or manifest never authorizes model execution.

    Bundles contain condition, material_sha256 and the allowlisted T001 payload.
    No data records, reference implementations, witness values or review metadata
    are passed to a tokenizer or model. All three seeds are always scheduled.
    """
    text(run_id)
    if purpose not in {"pilot", "evaluation"} or type(shard_size) is not int or shard_size < 1:
        raise ValueError("invalid purpose or shard size")
    model_contract(model)
    keys(instructions, {"version", "base", "critical"}, "instructions")
    if type(instructions["version"]) is not int or instructions["version"] != 1:
        raise ValueError("instruction version")
    text(instructions["base"])
    text(instructions["critical"])
    if not bundles:
        raise ValueError("empty request schedule")
    parsed = []
    public_by_task: dict[str, tuple[str, str]] = {}
    seen = set()
    for row in bundles:
        keys(row, {"condition", "material_sha256", "bundle"}, "preparation row")
        condition = row["condition"]
        if condition not in CONDITIONS:
            raise ValueError("unknown primary condition")
        sha(row["material_sha256"])
        bundle = public_bundle(row["bundle"], condition, purpose)
        task_id = bundle["task_id"]
        identity = (task_id, condition)
        if identity in seen:
            raise ValueError("duplicate task/condition")
        seen.add(identity)
        common = (digest({k: v for k, v in bundle.items() if k != "implementation"}), row["material_sha256"])
        if public_by_task.setdefault(task_id, common) != common:
            raise ValueError("conditions do not share the same task contract/material")
        parsed.append((task_id, condition, row["material_sha256"], bundle))
    requests: list[dict[str, Any]] = []
    for task_id, condition, material, bundle in sorted(
        parsed, key=lambda row: (row[0], CONDITIONS.index(row[1]))
    ):
        system = instructions["base"]
        if condition in {"C", "D"}:
            system += "\n\n" + instructions["critical"]
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": canonical(bundle).decode()},
        ]
        rendered = tokenizer.render(deepcopy(messages))
        text(rendered)
        token_ids = tokenizer.encode(rendered)
        if (
            type(token_ids) is not list
            or not token_ids
            or any(type(n) is not int or n < 0 for n in token_ids)
        ):
            raise ValueError("tokenizer must return exact nonnegative integer token IDs")
        if len(token_ids) + SETTINGS["max_tokens"] > SETTINGS["max_context_tokens"]:
            raise ValueError("rendered prompt exceeds frozen context budget; never truncate")
        for seed in SEEDS:
            ordinal = len(requests)
            requests.append(
                {
                    "request_id": request_identity(run_id, task_id, condition, seed),
                    "ordinal": ordinal,
                    "shard": ordinal // shard_size,
                    "task_id": task_id,
                    "condition": condition,
                    "seed": seed,
                    "material_sha256": material,
                    "bundle_sha256": digest(bundle),
                    "messages": deepcopy(messages),
                    "prompt": rendered,
                    "prompt_sha256": sha_text(rendered),
                    "prompt_token_ids": list(token_ids),
                    "prompt_tokens": len(token_ids),
                }
            )
    result = {
        "version": 1,
        "run_id": run_id,
        "purpose": purpose,
        "model": deepcopy(model),
        "settings": dict(SETTINGS),
        "instructions": deepcopy(instructions),
        "instructions_sha256": digest(instructions),
        "shard_size": shard_size,
        "requests": requests,
    }
    validate_manifest(result)
    return result


def validate_manifest(value: Any) -> None:
    """Validate stored plans without re-rendering prompts or trusting saved hashes."""
    keys(
        value,
        {
            "version",
            "run_id",
            "purpose",
            "model",
            "settings",
            "instructions",
            "instructions_sha256",
            "shard_size",
            "requests",
        },
        "manifest",
    )
    if (
        type(value["version"]) is not int
        or value["version"] != 1
        or value["purpose"] not in {"pilot", "evaluation"}
    ):
        raise ValueError("manifest version/purpose")
    text(value["run_id"])
    model_contract(value["model"])
    if value["settings"] != SETTINGS or any(
        type(value["settings"][k]) is not type(v) for k, v in SETTINGS.items()
    ):
        raise ValueError("generation settings differ from registered protocol")
    instructions = value["instructions"]
    keys(instructions, {"version", "base", "critical"}, "instructions")
    if type(instructions["version"]) is not int or instructions["version"] != 1:
        raise ValueError("instruction version")
    text(instructions["base"])
    text(instructions["critical"])
    if value["instructions_sha256"] != digest(instructions):
        raise ValueError("instruction digest mismatch")
    size = value["shard_size"]
    if type(size) is not int or size < 1 or type(value["requests"]) is not list or not value["requests"]:
        raise ValueError("invalid shard schedule")
    previous: tuple[str, int, int] | None = None
    cells: dict[tuple[str, str], list[int]] = {}
    common: dict[str, tuple[str, str]] = {}
    implementations: dict[str, str] = {}
    for i, row in enumerate(value["requests"]):
        keys(
            row,
            {
                "request_id",
                "ordinal",
                "shard",
                "task_id",
                "condition",
                "seed",
                "material_sha256",
                "bundle_sha256",
                "messages",
                "prompt",
                "prompt_sha256",
                "prompt_token_ids",
                "prompt_tokens",
            },
            "request",
        )
        text(row["task_id"])
        c, seed = row["condition"], row["seed"]
        if c not in CONDITIONS or type(seed) is not int or seed not in SEEDS:
            raise ValueError("condition/seed mismatch")
        order = (row["task_id"], CONDITIONS.index(c), SEEDS.index(seed))
        if previous is not None and previous >= order:
            raise ValueError("request order differs from fixed schedule")
        previous = order
        cells.setdefault((row["task_id"], c), []).append(seed)
        if (
            type(row["ordinal"]) is not int
            or row["ordinal"] != i
            or type(row["shard"]) is not int
            or row["shard"] != i // size
        ):
            raise ValueError("shard/ordinal mismatch")
        if row["request_id"] != request_identity(value["run_id"], row["task_id"], c, seed):
            raise ValueError("request identity mismatch")
        sha(row["material_sha256"])
        messages = row["messages"]
        if type(messages) is not list or len(messages) != 2:
            raise ValueError("exactly one fresh system/user conversation required")
        system = instructions["base"] + ("\n\n" + instructions["critical"] if c in {"C", "D"} else "")
        if messages[0] != {"role": "system", "content": system}:
            raise ValueError("system instructions differ")
        keys(messages[1], {"role", "content"}, "user message")
        if messages[1]["role"] != "user":
            raise ValueError("fresh user message required")
        bundle = public_bundle(json.loads(messages[1]["content"]), c, value["purpose"])
        if (
            bundle["task_id"] != row["task_id"]
            or digest(bundle) != row["bundle_sha256"]
            or canonical(bundle).decode() != messages[1]["content"]
        ):
            raise ValueError("bundle digest/canonical message mismatch")
        identity = (
            digest({k: v for k, v in bundle.items() if k != "implementation"}),
            row["material_sha256"],
        )
        if common.setdefault(row["task_id"], identity) != identity:
            raise ValueError("different common task data across conditions")
        if (
            c in {"B", "D"}
            and implementations.setdefault(row["task_id"], bundle["implementation"])
            != bundle["implementation"]
        ):
            raise ValueError("B and D must contain the same implementation")
        text(row["prompt"])
        tokens = row["prompt_token_ids"]
        if type(tokens) is not list or not tokens or any(type(n) is not int or n < 0 for n in tokens):
            raise ValueError("invalid prompt token IDs")
        if (
            row["prompt_sha256"] != sha_text(row["prompt"])
            or type(row["prompt_tokens"]) is not int
            or row["prompt_tokens"] != len(tokens)
        ):
            raise ValueError("prompt digest/count mismatch")
        if len(tokens) + SETTINGS["max_tokens"] > SETTINGS["max_context_tokens"]:
            raise ValueError("context overflow")
    if any(seeds != list(SEEDS) for seeds in cells.values()):
        raise ValueError("all three registered seeds are required per task/condition")


def manifest_digest(value: Any) -> str:
    validate_manifest(value)
    return digest(value)
