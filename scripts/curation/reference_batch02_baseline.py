"""Verify the immutable T035 preparation; never regenerate against an evolving registry."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.curation import prepare_reference_batch02 as preparation
from scripts.curation import validate_mbpp4 as common

ROOT = Path(__file__).resolve().parents[2]
RECORDS = preparation.RECORDS
MASTER = "sha256:3cf876e34760255b1ae8589db9bd4684ec9dc92e932479c62d7b0988e2249e0b"
BASE_REGISTRY = "records/curation/development-reference-validation/proposed-registry.json"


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
        f"{RECORDS}/historical-sources.json": "sha256:499bdf5b445788893a47a1f55d48fc403632f1c90cc7848743e213ec64bf4040",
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


def subset_registry() -> bytes:
    """Only three exact additions to the retained registry; Mbpp/429 stays absent."""
    plan, artifacts = verified_master()
    registry = common.json_value(artifacts[BASE_REGISTRY])
    proposal = common.json_value(artifacts[f"{RECORDS}/proposed-registry.json"])
    selected = {item["implementation_sha256"].removeprefix("sha256:") for item in plan["schedule"][13:]}
    additions = [entry for entry in proposal["entries"] if entry["implementation_sha256"] in selected]
    if len(additions) != 3:
        raise ValueError("exact three-reference registry required")
    registry["entries"].extend(additions)
    return common.encoded(registry)
