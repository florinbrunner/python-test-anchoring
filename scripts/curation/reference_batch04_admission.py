"""Finite immutable batch04 identities; research Python remains inert host bytes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.curation import prepare_reference_batch04 as preparation

ROOT = Path(__file__).resolve().parents[2]
RECORDS = "records/curation/development-reference-batch-04-admission"
MASTER = "sha256:0ac3238122ddc7b528d2e92ad3d37802b16d8ae3866d89fbcabc123c9ac95b90"
PREPARATION_COMMIT = "git:4f480707aed07bc64d1d32c15ec14f370435b895"
HISTORICAL_RECORDS_SHA256 = "sha256:f3cbaeaafde1578ef349e7456720f4688b58c11631021acbd97e6eb338279800"
HISTORY = {
    "curation-types-before.py.txt": "sha256:882190d069f0b027d8a8d1f3d70fa79e8dc492cdff224db8b062d5111a32e872",
    "registry-before.json": "sha256:7d430207534c2cff7a6f18660dd78c91568913f99c653540a89f38fd85281f0d",
    "reusable-image-before.json": "sha256:80eeeb172778fd9fbfda0e08937bc235d94ba90da6830a165d6a5ba279653b48",
    "build-supplement-before.py.txt": "sha256:7b0a8a4a123becc4cf409166858533a57ebc16e04c2c8e2612333e70c66ef480",
}


def read(name: str) -> bytes:
    return preparation.read(name, ROOT)


def value(raw: bytes) -> dict[str, Any]:
    result = json.loads(raw, object_pairs_hook=preparation.unique_object)
    if type(result) is not dict:
        raise ValueError("JSON object required")
    return result


def verified_master() -> tuple[dict[str, Any], dict[str, bytes]]:
    """Hash-bind plans then suites, references and sources; no host Python parser."""
    master_path = f"{preparation.RECORDS}/plan.json"
    master_raw = read(master_path)
    if preparation.digest(master_raw) != MASTER:
        raise ValueError("immutable batch04 master differs")
    master = value(master_raw)
    artifacts = {master_path: master_raw}
    if [row["task_id"] for row in master["plans"]] != [f"Mbpp/{task}" for task in preparation.TASKS]:
        raise ValueError("fixed task order differs")
    for row in master["plans"]:
        raw = read(row["plan_path"])
        if preparation.digest(raw) != row["plan_sha256"]:
            raise ValueError("immutable task plan differs")
        artifacts[row["plan_path"]] = raw
        plan = value(raw)
        identities = {plan["reference_path"]: plan["reference_sha256"]}
        identities.update({item["suite_path"]: item["suite_sha256"] for item in plan["schedule"]})
        identities.update({p["retained_path"]: p["sha256"] for p in plan["provenance"].values()})
        for name, identity in identities.items():
            raw = read(name)
            if preparation.digest(raw) != identity:
                raise ValueError("immutable batch04 artifact differs")
            artifacts[name] = raw
    for name, identity in HISTORY.items():
        raw = read(f"{RECORDS}/{name}")
        if preparation.digest(raw) != identity:
            raise ValueError("historical source archive differs")
        artifacts[f"{RECORDS}/{name}"] = raw
    historical_path = f"{RECORDS}/historical-records.json"
    raw = read(historical_path)
    if preparation.digest(raw) != HISTORICAL_RECORDS_SHA256:
        raise ValueError("historical record inventory differs")
    artifacts[historical_path] = raw
    for name, identity in value(raw)["files"].items():
        retained = read(name)
        if preparation.digest(retained) != identity:
            raise ValueError("historical record differs")
        artifacts[name] = retained
    # Independently regenerate only trusted pure-data preparation, never parse Python.
    reproduced, expected = preparation.prepared(ROOT)
    if reproduced != master or any(artifacts.get(name) != raw for name, raw in expected.items()):
        raise ValueError("deterministic preparation differs")
    return master, artifacts


def schedule() -> list[dict[str, Any]]:
    master, files = verified_master()
    rows: list[dict[str, Any]] = []
    for task in master["plans"]:
        plan = value(files[task["plan_path"]])
        for item in plan["schedule"]:
            rows.append(
                {
                    "global_request_index": len(rows),
                    "task_id": plan["task_id"],
                    "entry_point": plan["entry_point"],
                    "reference_path": plan["reference_path"],
                    "implementation_sha256": plan["reference_sha256"],
                    **{
                        key: item[key]
                        for key in ("request_index", "role", "suite_path", "suite_sha256", "case_count")
                    },
                }
            )
    if len(rows) != 143 or sum(r["case_count"] for r in rows) != 972:
        raise ValueError("fixed pair count differs")
    return rows


def authorizations() -> tuple[tuple[str, str, tuple[str, ...]], ...]:
    rows = schedule()
    return tuple(
        (
            next(
                r["implementation_sha256"].removeprefix("sha256:")
                for r in rows
                if r["task_id"] == f"Mbpp/{task}"
            ),
            preparation.PUBLIC[task],
            tuple(r["suite_sha256"].removeprefix("sha256:") for r in rows if r["task_id"] == f"Mbpp/{task}"),
        )
        for task in preparation.TASKS
    )


def enrolled_registry() -> bytes:
    _, files = verified_master()
    registry = value(files[f"{RECORDS}/registry-before.json"])
    registry["entries"].extend(
        {"implementation_sha256": identity, "public_functions": [public]}
        for identity, public, _ in authorizations()
    )
    return preparation.encoded(registry)


def admission_plan() -> dict[str, Any]:
    return {
        "version": 1,
        "task": "T055",
        "preparation_commit": PREPARATION_COMMIT,
        "preparation_master_sha256": MASTER,
        "grammar_version": "restricted-curation-types-batch04-v1",
        "report_kind": "restricted_pytest_curation_types_batch04_v1",
        "research_approval": False,
        "full_validation_authorized": False,
        "original_input_count": 903,
        "proposed_domain_input_count": 896,
        "upstream_only_input_count": 7,
        "separate_control_count": 69,
        "request_count": 143,
        "history": HISTORY,
        "schedule": schedule(),
    }
