"""Prospective timing checks over existing frozen materials and human attestations.

Records bind evidence; the lead still verifies authorship, pre-output publication,
technical validation and procedural reviewer access separation. No review UI or
scientific verdict is supplied here.
"""

from __future__ import annotations

from typing import Any

from .contracts import DataTask, exact_keys, text

# Public owner-approved proposal identity, not a credential.
PROPOSAL = "08b4ed3bd564f38c401243adf0184f4ca3967493ea3672a708d42d46d92274a4"  # pragma: allowlist secret
POLICY = "prospective-human-review-timing-v1"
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
        },
        "review timing freeze",
    )
    if (
        type(freeze["version"]) is not int
        or freeze["version"] != 1
        or freeze["evidence_type"] != "review_timing_freeze"
        or freeze["policy_id"] != POLICY
        or freeze["proposal_sha256"] != PROPOSAL
    ):
        raise ValueError("unapproved prospective review timing policy")
    sha(freeze["manifest_sha256"])
    exact_keys(freeze["frozen"], FROZEN, "frozen evidence")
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
