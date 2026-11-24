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
AUTOMATED_POLICY = "automated-scientific-validation-v1"
# Public content-bound methodology direction, not a credential.
AUTOMATED_DECISION = (
    "e3a4fe7044a962a69dcdc0e51a98f4d19149ba527da4efa59abfd4dfe7acc074"  # pragma: allowlist secret
)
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
        or (freeze["version"], freeze["policy_id"], freeze["proposal_sha256"])
        not in ((1, POLICY, PROPOSAL), (2, AUTOMATED_POLICY, AUTOMATED_DECISION))
        or freeze["evidence_type"] != "review_timing_freeze"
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


def disposition(task: DataTask, row: Any, *, automated: bool = False) -> str:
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
    if automated:
        # The caller must first verify complete, bound automated qualification.
        # This never changes DataTask.approved or creates human attestations.
        return "released"
    blinded = [r for r in task.evaluator_bundle()["reviews"] if r["human"] not in exposed]
    if len(blinded) >= 2 and row["disputes_resolved"] is True:
        return "released"
    return "validation_pending"


def validate_automated_qualification(evidence: Any, materials: dict[str, str]) -> list[dict[str, str]]:
    """Check machine attestations and return underlying bound receipt references.

    Engineering review verifies that receipt facts support these attestations;
    hashing a record alone does not prove reference correctness.
    """
    exact_keys(evidence, {"version", "evidence_type", "policy_id", "tasks"}, "automated qualification")
    if (
        type(evidence["version"]) is not int
        or evidence["version"] != 1
        or evidence["evidence_type"] != "automated_material_validation"
        or evidence["policy_id"] != AUTOMATED_POLICY
        or type(evidence["tasks"]) is not dict
        or set(evidence["tasks"]) != set(materials)
    ):
        raise ValueError("complete automated qualification for all 120 frozen materials required")
    references = []
    for task_id, material_sha in materials.items():
        row = evidence["tasks"][task_id]
        exact_keys(
            row,
            {
                "material_sha256",
                "schema",
                "reference",
                "defect",
                "witness",
                "agent_assessment",
                "agent_id",
                "agent_reason",
                "receipts",
            },
            "automated task qualification",
        )
        if row["material_sha256"] != material_sha:
            raise ValueError("automated qualification differs from frozen material")
        if any(row[key] is not True for key in ("schema", "reference", "defect", "witness")):
            raise ValueError("failed or missing technical validation cannot be auto-approved")
        text(row["agent_id"], "assessing agent identity")
        text(row["agent_reason"], "task-specific agent assessment rationale")
        if row["agent_assessment"] != "accept":
            raise ValueError("flagged or unresolved agent assessment blocks material acceptance")
        if type(row["receipts"]) is not list or not row["receipts"]:
            raise ValueError("underlying qualification receipts are required")
        seen = set()
        for ref in row["receipts"]:
            exact_keys(ref, {"path", "sha256"}, "automated qualification receipt")
            text(ref["path"], "receipt path")
            sha(ref["sha256"])
            if ref["path"] in seen:
                raise ValueError("duplicate qualification receipt")
            seen.add(ref["path"])
            references.append(ref)
    return references
