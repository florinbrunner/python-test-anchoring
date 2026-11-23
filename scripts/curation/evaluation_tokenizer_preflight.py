"""CPU-only candidate prompt measurements, never a panel freeze or generation route."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.metadata
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from scripts.curation.evaluation_materials import decode, document, read, sha
from src.test_anchoring.inference.manifest import CONDITIONS, SEEDS, make_manifest, public_bundle, sha_text
from src.test_anchoring.inference.secondary import _preparation
from src.test_anchoring.inference.vllm_backend import ChatTokenizer

ROOT = Path(__file__).resolve().parents[2]
PRIMARY = "records/curation/evaluation-v1/materials-v1.json"
PANEL = "records/secondary-panel/evaluation-v1/panel-v1.json"
APPROVED_CACHE = "records/pilot/development-envelope-check/inputs.json"
TOKENIZER_FILES = ("config.json", "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json")
_blocks, instructions = _preparation()._blocks, _preparation().instructions


def cached_tokenizer(root: Path, environment_path: Path) -> tuple[ChatTokenizer, dict[str, Any]]:
    """Read only the already approved snapshot; refuse before imports if unavailable."""
    approved = document(root, APPROVED_CACHE)
    models = document(root, "config/models.json")["approved_models"]
    if models.get(approved["model"]) != approved["revision"]:
        raise ValueError("approved model/tokenizer revision differs")
    snapshot = Path(approved["snapshot"])
    if not snapshot.is_absolute() or snapshot.name != approved["revision"] or not snapshot.is_dir():
        raise ValueError("approved existing tokenizer snapshot is inaccessible; no download or fallback")
    environment_raw = environment_path.read_bytes()
    environment = json.loads(environment_raw)
    if (
        hashlib.sha256(environment_raw).hexdigest() != approved["environment_sha256"]
        or Path(sys.prefix).resolve() != Path(environment["prefix"]).resolve()
    ):
        raise ValueError("CPU interpreter/environment differs from the retained approved freeze")
    files = {}
    contents = {}
    model_cache = snapshot.parent.parent.resolve()
    if {path.name for path in snapshot.iterdir()} != set(approved["upstream_files"]):
        raise ValueError("approved snapshot file inventory differs")
    for name in TOKENIZER_FILES:
        path = snapshot / name
        expected = approved["upstream_files"][name]
        before = path.stat()
        if not path.resolve().is_relative_to(model_cache) or before.st_size != expected["bytes"]:
            raise ValueError("tokenizer file escapes approved cache or has changed size")
        raw = path.read_bytes()
        identity = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        after = path.stat()
        if (
            expected["kind"] != "git"
            or identity != expected["upstream_oid"]
            or (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
            != (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
        ):
            raise ValueError("tokenizer file differs from approved upstream bytes")
        contents[name] = raw
        files[name] = {"bytes": len(raw), "sha256": sha(raw), "upstream_git_blob": identity}
    if any(path.suffix in {".py", ".jinja"} for path in snapshot.iterdir()):
        raise ValueError("unreviewed tokenizer code or template file")
    packages = {
        re.sub(r"[-_.]+", "-", distribution.metadata["Name"]).lower(): distribution.version
        for distribution in importlib.metadata.distributions()
    }
    if packages != environment["packages"]:
        raise ValueError("installed distributions differ from the approved environment")
    os.environ.update(
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        TOKENIZERS_PARALLELISM="false",
        DO_NOT_TRACK="1",
    )
    transformers = importlib.import_module("transformers")
    tokenizer = transformers.AutoTokenizer.from_pretrained(
        str(snapshot), local_files_only=True, trust_remote_code=False
    )
    if {path.name for path in snapshot.iterdir()} != set(approved["upstream_files"]) or any(
        (snapshot / name).read_bytes() != raw for name, raw in contents.items()
    ):
        raise ValueError("tokenizer files changed during loading")
    template = json.loads(contents["tokenizer_config.json"])["chat_template"]
    if type(template) is not str or tokenizer.chat_template != template:
        raise ValueError("effective chat template differs from approved tokenizer configuration")
    model = {
        "id": approved["model"],
        "revision": approved["revision"],
        "tokenizer_revision": approved["revision"],
        "chat_template_sha256": sha_text(template),
        "environment_sha256": approved["environment_sha256"],
    }
    return ChatTokenizer(tokenizer, model["chat_template_sha256"]), {
        "model": model,
        "snapshot": str(snapshot),
        "files": files,
        "environment": {"path": str(environment_path), "sha256": sha(environment_raw)},
    }


def measure(root: Path, tokenizer: Any, identity: dict[str, Any]) -> dict[str, Any]:
    """Use existing allowlists/rendering and limits; do not search donor assignments."""
    primary_raw, panel_raw = read(root, PRIMARY), read(root, PANEL)
    primary, panel = decode(primary_raw), decode(panel_raw)
    handoff = document(root, "records/curation/evaluation-v1/T064-handoff-v1.json")
    if len(primary["materials"]) != 100 or len(panel["authored_panel"]) != 12:
        raise ValueError("fixed hundred-task/twelve-candidate packet required")
    if panel["primary_inventory"] != {"path": PRIMARY, "sha256": sha(primary_raw)}:
        raise ValueError("panel/primary packet binding differs")
    if (
        handoff["primary_inventory"] != panel["primary_inventory"]
        or handoff["panel_inventory"] != {"path": PANEL, "sha256": sha(panel_raw)}
        or len({row["task_id"] for row in primary["materials"]}) != 100
        or len({row["task_id"] for row in panel["authored_panel"]}) != 12
    ):
        raise ValueError("exact released primary/panel handoff differs")
    rows: list[dict[str, Any]] = []
    tasks: dict[str, Any] = {}
    for material in primary["materials"]:
        name = material["record"]["path"]
        raw = read(root, name)
        if sha(raw) != material["record"]["sha256"]:
            raise ValueError("primary material bytes changed")
        task = decode(raw)
        if task["public"]["task_id"] != material["task_id"]:
            raise ValueError("primary task ID differs from inventory")
        tasks[material["task_id"]] = (task, material)
        bundles = []
        for condition in CONDITIONS:
            bundle = dict(task["public"])
            if condition in {"B", "D"}:
                bundle["implementation"] = task["evaluator"]["designated_bug"]["source"]
            bundles.append(
                {
                    "condition": condition,
                    "material_sha256": material["material_sha256"].removeprefix("sha256:"),
                    "bundle": bundle,
                }
            )
        value = make_manifest(
            run_id="T012-candidate-tokenizer-preflight",
            purpose="evaluation",
            model=identity["model"],
            bundles=bundles,
            instructions=instructions(),
            tokenizer=tokenizer,
        )
        rows.extend(
            {key: request[key] for key in ("task_id", "condition", "seed", "prompt_tokens", "prompt_sha256")}
            for request in value["requests"]
        )
    relevant = []
    for candidate in panel["authored_panel"]:
        name = candidate["B2_record"]["path"]
        raw = read(root, name)
        if sha(raw) != candidate["B2_record"]["sha256"]:
            raise ValueError("prepared B2 bytes changed")
        second = decode(raw)
        task_id = candidate["task_id"]
        if second["task_id"] != task_id or task_id not in tasks:
            raise ValueError("prepared B2 task ID differs from inventory")
        task, material = tasks[task_id]
        if any(second["primary_record"][key] != material["record"][key] for key in ("path", "sha256")):
            raise ValueError("prepared B2/primary binding differs")
        bodies = [task["evaluator"]["designated_bug"]["source"], second["B2"]["source"]]
        for order in ((0, 1), (1, 0)):
            bundle = dict(task["public"], implementation="\n\n".join(_blocks([bodies[i] for i in order])))
            public_bundle(bundle, "B", "evaluation")
            value = make_manifest(
                run_id="T012-relevant-pair-diagnostic",
                purpose="evaluation",
                model=identity["model"],
                bundles=[
                    {
                        "condition": "B",
                        "material_sha256": material["material_sha256"].removeprefix("sha256:"),
                        "bundle": bundle,
                    }
                ],
                instructions=instructions(),
                tokenizer=tokenizer,
            )
            relevant.append(
                {
                    "task_id": candidate["task_id"],
                    "canonical_order": list(order),
                    "prompt_tokens": value["requests"][0]["prompt_tokens"],
                    "prompt_sha256": value["requests"][0]["prompt_sha256"],
                    "isolated_block_tokens": [
                        len(tokenizer.encode(block)) for block in _blocks([bodies[i] for i in order])
                    ],
                }
            )
    expected_cells = Counter(
        (task_id, condition, seed) for task_id in tasks for condition in CONDITIONS for seed in SEEDS
    )
    if Counter((row["task_id"], row["condition"], row["seed"]) for row in rows) != expected_cells:
        raise ValueError("primary measurement coverage differs from intended unique cells")
    expected_orders = Counter(
        (candidate["task_id"], order) for candidate in panel["authored_panel"] for order in ((0, 1), (1, 0))
    )
    if Counter((row["task_id"], tuple(row["canonical_order"])) for row in relevant) != expected_orders:
        raise ValueError("prepared panel coverage differs from intended unique orders")
    return {
        "version": 1,
        "evidence_type": "CPU-only technical candidate prompt measurements; not generation or final panel matching",
        "identity": identity,
        "primary_inventory_sha256": sha(primary_raw),
        "prepared_panel_sha256": sha(panel_raw),
        "primary_seed_cells": rows,
        "relevant_pair_both_orders": relevant,
        "donor_assignment_search_performed": False,
        "actual_panel_eligible": False,
        "human_reviews_complete": False,
        "generation_authorized": False,
        "limitation": "Relevant-pair measurements do not establish unrelated/neutral exact matching, approved donor inventory, final assignments, counterbalanced schedule, exact reuse or the complete pre-output freeze. No reference, witness or hidden test enters a prompt. Failure produces no accepted measurement receipt; no truncation, padding, alternate tokenizer or retry.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        tokenizer, identity = cached_tokenizer(ROOT, args.environment)
        result = {**measure(ROOT, tokenizer, identity), "complete": True}
    except (OSError, ValueError, KeyError, TypeError, ImportError) as error:
        result = {
            "version": 1,
            "evidence_type": "CPU-only tokenizer preflight refusal; no accepted measurement receipt",
            "complete": False,
            "reason": f"{type(error).__name__}: {error}",
            "donor_assignment_search_performed": False,
            "actual_panel_eligible": False,
            "human_reviews_complete": False,
            "generation_authorized": False,
        }
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")
    return 0 if result["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
