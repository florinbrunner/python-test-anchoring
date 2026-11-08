"""Verify the immutable T037 preparation; never regenerate against an evolving registry."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.curation import prepare_reference_batch03 as preparation
from scripts.curation import validate_mbpp4 as common

ROOT = Path(__file__).resolve().parents[2]
RECORDS = preparation.RECORDS
MASTER = "sha256:baaa66863a256c70920a436d2e38a2c6c08a5b95955b62387beed188d00c514f"
BASE_REGISTRY = "records/curation/development-reference-batch-03-validation/registry-before.json"


def read(name: str) -> bytes:
    path = ROOT / name
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("ordinary in-checkout baseline file required")
    with path.open("rb") as stream:
        raw = stream.read(common.LIMIT + 1)
    if len(raw) > common.LIMIT:
        raise ValueError("baseline byte bound")
    return raw


def verified_master() -> tuple[dict[str, Any], dict[str, bytes]]:
    """Exact reviewed master hash anchors every retained path and declared source digest."""
    raw = read(f"{RECORDS}/plan.json")
    if common.digest(raw) != MASTER:
        raise ValueError("immutable master plan differs")
    plan = common.json_value(raw)
    expected = {f"{RECORDS}/plan.json": raw}
    identities = {
        f"{RECORDS}/historical-sources.json": "sha256:c13415be708efe8409ea368a4510c45458e27df5854f9d99783f223018a1513b",
        preparation.DRIVER: plan["driver_sha256"],
        BASE_REGISTRY: plan["current_registry_sha256"],
        f"{RECORDS}/proposed-registry.json": plan["proposed_registry_sha256"],
        f"{RECORDS}/pending-build-inputs.json": plan["pending_build_inputs_sha256"],
        **{f"{RECORDS}/sources/{name}": digest for name, digest in plan["source_sha256"].items()},
    }
    for item in plan["schedule"]:
        identities[item["suite_path"]] = item["suite_sha256"]
        identities[item["reference_path"]] = item["implementation_sha256"]
    for name, identity in identities.items():
        value = read(name)
        if common.digest(value) != identity:
            raise ValueError(f"immutable preparation bytes differ: {name}")
        expected[name] = value
    return plan, expected


def enrolled_registry() -> bytes:
    """Preserve the old entries and enroll exactly the two prepared public functions."""
    plan, artifacts = verified_master()
    raw = artifacts[f"{RECORDS}/proposed-registry.json"]
    registry = common.json_value(artifacts[BASE_REGISTRY])
    proposal = common.json_value(raw)
    additions = [
        {
            "implementation_sha256": common.digest(
                artifacts[f"{preparation.FIXTURES}/mbpp-{task}-reference.py.txt"]
            ).removeprefix("sha256:"),
            "public_functions": [public],
        }
        for task, public in ((554, "Split"), (11, "remove_Occ"))
    ]
    registry["entries"].extend(additions)
    if common.encoded(registry) != raw or proposal != registry:
        raise ValueError("exact two-reference registry required")
    if plan["proposed_registry_sha256"] != common.digest(raw):
        raise ValueError("prepared registry identity differs")
    return raw
