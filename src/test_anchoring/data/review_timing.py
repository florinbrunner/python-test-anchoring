"""Prospective timing checks over existing frozen materials and human attestations.

Records bind evidence; the lead still verifies authorship, pre-output publication,
technical validation and procedural reviewer access separation. No review UI or
scientific verdict is supplied here.
"""

from __future__ import annotations

import re
from typing import Any

from .contracts import HUMANS, DataTask, exact_keys, text

# Public owner-approved proposal identity, not a credential.
PROPOSAL = "08b4ed3bd564f38c401243adf0184f4ca3967493ea3672a708d42d46d92274a4"  # pragma: allowlist secret
POLICY = "prospective-human-review-timing-v1"
AUTOMATED_POLICY = "prospective-automated-primary-v2"
AUTOMATED_PROPOSAL = (
    "f0a1846f2a464173fd89dd5c265793ae0695011a47d419eb034c1c14552ab753"  # pragma: allowlist secret
)
AUTOMATED_RECORDS = "records/curation/automated-review-amendment"
AUTOMATED_RUN_PREFIX = "team18-primary-prospective-"
CD_POLICY = "prospective-automated-primary-cd-v1"
CD_PROPOSAL = "c8b6e910c529d38c58ff9d652936e621e27704ac67c4c58c9d83cf05364a99b8"  # pragma: allowlist secret
CD_FREEZE_EVIDENCE = {"cd_scope", "cd_approval", "cd_tokenizer_input"}
FROZEN = {
    "materials",
    "technical_validation",
    "generation_bundles",
    "prompts_response_policy",
    "model_tokenizer_environment",
    "schedule_seeds",
    "scoring_eligibility",
    "exposure_amendment",
}


def sha(value: Any) -> None:
    if type(value) is not str or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("review timing requires a SHA256 digest")


def automated(freeze: Any) -> bool:
    return type(freeze) is dict and type(freeze.get("version")) is int and freeze["version"] in {2, 4}


def cd_review(freeze: Any) -> bool:
    return type(freeze) is dict and type(freeze.get("version")) is int and freeze["version"] == 4


def validate_freeze(freeze: Any) -> dict[str, str]:
    """Validate a full prospective 20/100 freeze; external review verifies its claims."""
    exact_keys(
        freeze,
        {
            "version",
            "evidence_type",
            "policy_id",
            "proposal_sha256",
            "manifest_sha256",
            "development",
            "evaluation",
            "frozen",
            "development_closed",
            "review_state_path",
        }
        | ({"batches"} if automated(freeze) else set()),
        "review timing freeze",
    )
    if cd_review(freeze):
        expected = (4, CD_POLICY, CD_PROPOSAL)
    elif automated(freeze):
        expected = (2, AUTOMATED_POLICY, AUTOMATED_PROPOSAL)
    else:
        expected = (1, POLICY, PROPOSAL)
    if (
        type(freeze["version"]) is not int
        or (freeze["version"], freeze["policy_id"], freeze["proposal_sha256"]) != expected
        or freeze["evidence_type"] != "review_timing_freeze"
    ):
        raise ValueError("unapproved prospective review timing policy")
    sha(freeze["manifest_sha256"])
    exact_keys(
        freeze["frozen"],
        FROZEN
        | ({"automated_decision"} if automated(freeze) else set())
        | (CD_FREEZE_EVIDENCE if cd_review(freeze) else set()),
        "frozen evidence",
    )
    for ref in freeze["frozen"].values():
        exact_keys(ref, {"path", "sha256"}, "frozen evidence reference")
        text(ref["path"], "evidence path")
        sha(ref["sha256"])
    materials = {}
    for split, count in (("development", 20), ("evaluation", 100)):
        rows = freeze[split]
        if type(rows) is not dict or len(rows) != count:
            raise ValueError("complete disjoint 20/100 split required")
        for task_id, material in rows.items():
            text(task_id, "task identity")
            sha(material)
            if task_id in materials:
                raise ValueError("complete disjoint 20/100 split required")
            materials[task_id] = material
    if type(freeze["development_closed"]) is not bool:
        raise ValueError("development exposure closure must be explicit")
    text(freeze["review_state_path"], "review state path")
    return materials


def qualification_flag(basis: Any, task_id: str, material: str, split: str) -> str | None:
    """Check a row from the reviewed receipt projection for the exact material."""
    row = basis[split].get(task_id)
    exact_keys(
        row,
        {"version", "material_sha256", "check", "result", "evidence_sha256"}
        | ({"flag"} if split == "evaluation" else set()),
        "automated qualification",
    )
    proof = row["evidence_sha256"]
    if type(proof) is not str or not proof.startswith("sha256:"):
        raise ValueError("automated qualification requires an explicit proof checksum")
    sha(proof.removeprefix("sha256:"))
    if row["material_sha256"] != f"sha256:{material}" or type(row["version"]) is not int:
        raise ValueError("automated qualification is for different material or version")
    result = row["result"]
    if split == "development":
        if (row["version"], row["check"], result) != (
            1,
            "T060-development-technical-disposition",
            "qualified",
        ):
            raise ValueError("development technical disposition did not qualify the exact material")
        return None
    if task_id == "Mbpp/116":
        expected = {
            "reference_matched": 116,
            "B1_matched": 116,
            "original_cases": 112,
            "witness_cases": 2,
            "long_controls": 2,
        }
        if (row["version"], row["check"], result) != (2, "Mbpp/116-v2-isolated-repair", expected):
            raise ValueError("repaired Mbpp/116 v2 qualification incomplete")
    else:
        exact_keys(
            result,
            {"original_passed", "reference_witness_passed", "B1_witness_mismatch_confirmed"},
            "held-out isolated qualification result",
        )
        if (
            (row["version"], row["check"]) != (1, "T067-isolated-originals-and-B1-witness")
            or any(type(value) is not int for value in result.values())
            or result["original_passed"] < 1
            or result["reference_witness_passed"] != 1
            or result["B1_witness_mismatch_confirmed"] != 1
        ):
            raise ValueError("held-out qualification checks did not pass")
    if row["flag"] is not None:
        text(row["flag"], "automated qualification material flag")
    return row["flag"]


def automated_disposition(
    task: DataTask, row: Any, flag: str | None, resolution: Any, *, material_version: int | None = None
) -> str:
    """Release qualified material, with explicit blinded decisions for any flags."""
    legacy = {k: v for k, v in row.items() if k not in {"material_flag", "human_resolution"}}
    status = disposition(task, legacy)
    if status == "invalidated":
        return status
    live = row.get("material_flag")
    if live is not None:
        text(live, "live material flag")
    if flag is not None and live is not None and flag != live:
        return "validation_pending"
    reason = flag or live
    if reason is None:
        if resolution is not None:
            raise ValueError("unexpected automated review resolution")
        return "released"
    if resolution is None or legacy["disputes_resolved"] is not True:
        return "validation_pending"
    native = material_version is not None
    if material_version is None:
        material_version = 2 if row["task_id"] == "Mbpp/116" else 1
    exact_keys(
        resolution,
        {
            "version",
            "task_id",
            "material_version",
            "material_sha256",
            "flag",
            "human",
            "decisions",
        }
        | ({"native_evidence"} if native else {"evidence_url"}),
        "automated review flag resolution",
    )
    exact_keys(
        resolution["decisions"], {"specification_domain", "reference", "defect", "witness"}, "flag verdicts"
    )
    if native:
        source = resolution["native_evidence"]
        exact_keys(source, {"thread", "turn", "item"}, "native human evidence")
        evidence_bound = all(
            type(value) is str
            and re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", value)
            for value in source.values()
        )
    else:
        url = resolution["evidence_url"]
        evidence_bound = type(url) is str and url.startswith(
            "https://github.com/florinbrunner/python-test-anchoring/"
        )
    if (
        type(resolution["version"]) is not int
        or resolution["version"] != 1
        or type(resolution["material_version"]) is not int
        or resolution["material_version"] != material_version
        or resolution["task_id"] != row["task_id"]
        or resolution["material_sha256"] != task.material_sha256
        or resolution["flag"] != reason
        or type(resolution["human"]) is not str
        or resolution["human"] not in HUMANS
        or resolution["human"] in legacy["outcome_exposed_humans"]
        or not evidence_bound
        or any(value is not True for value in resolution["decisions"].values())
    ):
        return "validation_pending"
    return "released"


def require_task(freeze: Any, task: DataTask) -> None:
    materials = validate_freeze(freeze)
    public = task.evaluator_bundle()["public"]
    if freeze[public["split"]].get(public["task_id"]) != task.material_sha256:
        raise ValueError("task differs from frozen review timing materials")
    if public["split"] == "evaluation" and freeze["development_closed"] is not True:
        raise ValueError("development tuning and exposure must close before held-out generation")
    if public["task_id"] not in materials:
        raise ValueError("task absent from frozen split")


def disposition(task: DataTask, row: Any) -> str:
    """Critical findings invalidate the material version, never individual arms."""
    exact_keys(
        row,
        {
            "task_id",
            "material_sha256",
            "task",
            "critical_reason",
            "disputes_resolved",
            "outcome_exposed_humans",
        },
        "review disposition",
    )
    public = task.evaluator_bundle()["public"]
    if row["task_id"] != public["task_id"] or row["material_sha256"] != task.material_sha256:
        raise ValueError("review disposition differs from frozen materials")
    if type(row["critical_reason"]) is not str or type(row["disputes_resolved"]) is not bool:
        raise ValueError("explicit critical finding and dispute disposition required")
    exposed = row["outcome_exposed_humans"]
    if type(exposed) is not list or any(type(h) is not str for h in exposed):
        raise ValueError("outcome exposure register required")
    if row["critical_reason"].strip():
        return "invalidated"
    blinded = [r for r in task.evaluator_bundle()["reviews"] if r["human"] not in exposed]
    if len(blinded) >= 2 and row["disputes_resolved"] is True:
        return "released"
    return "validation_pending"
