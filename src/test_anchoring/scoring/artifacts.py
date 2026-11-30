"""Read-only joins of reviewed artifact snapshots; never executes stored Python.

The operator must obtain the plan/snapshot hashes from an independently reviewed
index. Hashes and JSON flags bind that review; they do not authenticate a runner,
human, or scientific approval. This module cannot establish those external facts.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path, PurePosixPath
from typing import Any

from ..analysis.paired import (
    PRIMARY_MODEL,
    PRIMARY_SEEDS,
    AnalysisManifest,
    IncompleteAnalysis,
    analyze_primary,
)
from ..execution.contract import ExecutionEvidence as RunnerEvidence
from ..inference.adapter import MANIFEST_LIMIT, completed, unique_object
from ..inference.manifest import CONDITIONS, digest, keys, sha, validate_manifest
from ..inference.response_envelope import _context
from ..inference.response_envelope import verify as verify_admission
from ..inference.secondary import (
    _primary_reuse,
    _reject_excluded_primary,
    _reject_recorded_primary_exclusion,
    validate_secondary_manifest,
)
from .records import EvaluationRecord, ExecutionEvidence, score_suite

LIMIT = 4 * 1024 * 1024
PRIMARY_AB = {"A", "B"}


def ordinary(root: Path, name: str, *, directory: bool = False) -> Path:
    """Refuse escaping paths and every symlink component, even internal links."""
    if type(name) is not str:
        raise ValueError("artifact path must be text")
    relative = PurePosixPath(name)
    if relative.is_absolute() or not relative.parts or any(p in {"", ".", ".."} for p in name.split("/")):
        raise ValueError("artifact path must be a normalized relative path")
    path = root.resolve()
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError("symlinked artifact")
    if not (path.is_dir() if directory else path.is_file()):
        raise ValueError("artifact is missing or not an ordinary file/directory")
    return path


def pinned(root: Path, reference: Any, *, limit: int = LIMIT) -> tuple[Any, str]:
    keys(reference, {"path", "sha256"}, "artifact reference")
    sha(reference["sha256"])
    path = ordinary(root, reference["path"])
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    identity = hashlib.sha256(raw).hexdigest()
    if len(raw) > limit or identity != reference["sha256"]:
        raise ValueError("artifact size/hash mismatch")
    value = json.loads(raw, object_pairs_hook=unique_object, parse_constant=_nonfinite)
    return value, identity


def _nonfinite(value: str) -> None:
    raise ValueError(f"nonfinite JSON number: {value}")


def _index(rows: Any, field: str, expected: set[str]) -> dict[str, dict[str, Any]]:
    if type(rows) is not list:
        raise ValueError("artifact index must be a list")
    result = {}
    for row in rows:
        if type(row) is not dict or type(row.get(field)) is not str:
            raise ValueError("artifact index row identity")
        identity = row[field]
        if identity not in expected or identity in result:
            raise ValueError("foreign or duplicate artifact index row")
        result[identity] = row
    return result


def _implementations(rows: Any, tasks: set[str]) -> dict[str, dict[str, Any]]:
    implementations = _index(rows, "task_id", tasks)
    if set(implementations) != tasks:
        raise ValueError("every expected task needs pinned implementations")
    for item in implementations.values():
        keys(item, {"task_id", "material_sha256", "reference_sha256", "defect_sha256"}, "implementations")
        for field in ("material_sha256", "reference_sha256", "defect_sha256"):
            sha(item[field])
        if item["reference_sha256"] == item["defect_sha256"]:
            raise ValueError("reference and designated defect must differ")
    return implementations


def _execution(
    root: Path,
    reference: Any,
    suite: str,
    implementation: str,
    expected_authority: dict[str, str] | None = None,
    expected_image: str | None = None,
) -> ExecutionEvidence | None:
    if reference is None:
        return None
    receipt, identity = pinned(root, reference)
    if type(receipt) is not dict or type(receipt.get("outcome")) is not dict:
        raise ValueError("retained outer receipt required")
    if expected_image is not None and (
        receipt.get("image_id") != expected_image or expected_authority is None
    ):
        raise ValueError("Mistral execution must bind its exact independently qualified image and authority")
    if expected_authority is not None:
        authority = receipt.get("authorization")
        if not isinstance(authority, dict):
            raise ValueError("execution authority: unexpected fields")
        keys(
            authority,
            expected_authority.keys() - {"request_id"} | {"authorized_request_ids"},
            "execution authority",
        )
        request_ids = authority["authorized_request_ids"]
        if (
            type(request_ids) is not list
            or expected_authority["request_id"] not in request_ids
            or any(
                authority[key] != value for key, value in expected_authority.items() if key != "request_id"
            )
        ):
            raise ValueError("execution receipt is outside its original allocation authority")
    outcome = RunnerEvidence(**receipt["outcome"])
    if outcome.suite_sha256 != suite or outcome.implementation_sha256 != implementation:
        raise ValueError("execution belongs to another suite/implementation")
    if outcome.status != "infrastructure_error":
        request, probe = receipt.get("request", {}), receipt.get("probe", {})
        if (
            type(request) is not dict
            or type(probe) is not dict
            or receipt.get("complete") is not True
            or receipt.get("execution_authorized") is not True
            or request.get("outcome") != receipt["outcome"]
            or any(
                item.get(flag) is not True
                for item in (request, probe)
                for flag in ("boundary_verified", "cleanup_confirmed")
            )
        ):
            raise ValueError("outer verification/cleanup evidence missing")
    value = outcome.to_dict()
    value["runtime_provenance"] = dict(outcome.runtime_provenance) | {
        "retained_receipt": reference["path"],
        "retained_receipt_sha256": identity,
    }
    return ExecutionEvidence.from_dict(value)


def collect(
    root: Path,
    plan_path: str,
    plan_sha256: str,
    snapshot_path: str,
    snapshot_sha256: str,
    *,
    primary_ab_only: bool = False,
    primary_successor: bool = False,
    primary_cd_only: bool = False,
    execution_bindings: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Inspect an externally reviewed snapshot, including absent expected cells.

    Review must establish receipt provenance and any scientific attribution. The
    snapshot selects evidence under the frozen retry policy; this reader never
    searches for a preferred attempt or treats a partial snapshot as a final run.
    """
    plan, _ = pinned(root, {"path": plan_path, "sha256": plan_sha256})
    version = plan.get("version") if type(plan) is dict else None
    mediated = version in {2, 3, 4}
    fields = {"version", "evidence_kind", "manifest", "implementations"}
    if mediated:
        fields |= {"response_context", "primary_response_context"}
    if version == 3:
        fields.add("review_timing")
    if version == 4:
        fields.add("mistral")
    keys(plan, fields, "scoring plan")
    if type(version) is not int or version not in {1, 2, 3, 4}:
        raise ValueError("unsupported scoring plan version")
    if plan["evidence_kind"] not in {"fixture", "development", "heldout"}:
        raise ValueError("unrecognized evidence kind")
    manifest, _ = pinned(root, plan["manifest"], limit=MANIFEST_LIMIT)
    from ..data.review_timing import AUTOMATED_RUN_PREFIX
    from ..inference import mistral_replication
    from ..inference.primary_successor import CD_ARMS, CD_RUN_ID, assessment_material
    from ..inference.primary_successor import RUN_ID as SUCCESSOR_RUN_ID
    from ..inference.primary_successor import TASK_ID as SUCCESSOR_TASK

    run_id = manifest.get("run_id") if type(manifest) is dict else None
    mistral = run_id == mistral_replication.RUN_ID
    if mistral != (version == 4) or (
        mistral and (plan["evidence_kind"] != "heldout" or plan["primary_response_context"] is not None)
    ):
        raise ValueError("Mistral requires its own version-4 held-out scoring plan")
    successor = run_id in {SUCCESSOR_RUN_ID, CD_RUN_ID}
    automated_run = successor or str(run_id).startswith(AUTOMATED_RUN_PREFIX)
    if primary_ab_only and primary_cd_only:
        raise ValueError("A/B and C/D scoring scopes are mutually exclusive")
    if successor != primary_successor or (
        successor and not (primary_cd_only if run_id == CD_RUN_ID else primary_ab_only)
    ):
        if run_id == CD_RUN_ID:
            raise ValueError("Mbpp/56 C/D successor requires its reviewed C/D scoring scope")
        raise ValueError("Mbpp/56 successor may only be collected in the primary A/B replay")
    if automated_run and (version != 3 or plan["evidence_kind"] != "heldout"):
        raise ValueError("registered prospective run requires its automated-review scoring plan")
    secondary = "method_id" in manifest
    if (primary_ab_only or primary_cd_only) and (
        version != 3 or plan["evidence_kind"] != "heldout" or secondary
    ):
        raise ValueError("condition-scoped scoring requires a version-3 held-out primary plan")
    if secondary:
        validate_secondary_manifest(manifest)
        if manifest["version"] == 2:
            if version not in {2, 3} or plan["primary_response_context"] is not None:
                raise ValueError("fresh panel requires its own prospective response context only")
            verified, _ = _context(root, plan["response_context"])
            if verified != manifest:
                raise ValueError("fresh panel response context differs from scoring manifest")
            originals = {}
        else:
            reference = {k: manifest["primary_manifest"][k] for k in ("path", "sha256")}
            primary, primary_file_sha = pinned(root, reference, limit=MANIFEST_LIMIT)
            _reject_recorded_primary_exclusion(root, primary, primary_file_sha)
            _primary_reuse(manifest, primary)
            originals = {r["request_id"]: r for r in primary["requests"]}
    else:
        validate_manifest(manifest)
        primary, originals = {}, {}
    if plan["evidence_kind"] != "fixture" and (
        (plan["evidence_kind"] == "development") != (manifest["purpose"] == "pilot")
    ):
        raise ValueError("evidence label differs from manifest purpose")
    if mediated and plan["response_context"]["manifest"] != plan["manifest"]:
        raise ValueError("response policy differs from scoring manifest")
    manifest_sha = digest(manifest)
    requests = {r["request_id"]: r for r in manifest["requests"]}
    tasks = {r["task_id"] for r in requests.values()}
    if (
        (primary_ab_only or primary_cd_only)
        and not successor
        and (
            manifest["model"]["id"] != PRIMARY_MODEL
            or len(tasks) != 100
            or len(requests) != 100 * len(CONDITIONS) * len(PRIMARY_SEEDS)
            or {r["seed"] for r in requests.values()} != set(PRIMARY_SEEDS)
        )
    ):
        # The manifest validator enforces unique cells and all seeds for each task/condition.
        raise ValueError("primary A/B-only scoring requires the full 1,200-cell held-out Llama manifest")
    implementations = _implementations(plan["implementations"], tasks)
    if successor and implementations[SUCCESSOR_TASK] != assessment_material(root)[0]:
        raise ValueError("assessment does not bind the repaired Mbpp/56 reference and B1")
    snapshot, _ = pinned(root, {"path": snapshot_path, "sha256": snapshot_sha256})
    keys(snapshot, {"version", "plan_sha256", "generations", "assessments"}, "reviewed snapshot")
    if (
        type(snapshot["version"]) is not int
        or snapshot["version"] != 1
        or snapshot["plan_sha256"] != plan_sha256
    ):
        raise ValueError("snapshot is not bound to this plan")
    statuses: dict[str, str] = {}
    automated_batches_for_run = []
    if version == 3:
        from ..data.review_timing import automated, cd_review
        from ..inference.review_timing import automated_batches, bound, verify

        keys(plan["review_timing"], {"freeze", "state"}, "scoring review timing")
        statuses, _ = verify(root, manifest, plan["review_timing"]["freeze"], plan["review_timing"]["state"])
        statuses = {task_id: status for task_id, status in statuses.items() if task_id in tasks}
        freeze = bound(root, plan["review_timing"]["freeze"])
        if cd_review(freeze) != primary_cd_only:
            raise ValueError("scoring plan and C/D condition scope differ")
        if (successor or automated(freeze)) != automated_run:
            raise ValueError("automation is reserved for its registered prospective run")
        if automated_run:
            automated_batches_for_run = automated_batches(freeze, manifest, root=root)
    generations = _index(snapshot["generations"], "request_id", set(requests))
    assessments = _index(snapshot["assessments"], "request_id", set(requests))
    expected_image = None
    mistral_shards = None
    mistral_authority = None
    mistral_job = None
    if mistral:
        from scripts.evaluation import mistral_release

        scope = plan["mistral"]
        keys(scope, {"image_scope", "output_release", "materials"}, "Mistral assessment plan")
        verified, mistral_authority = _context(root, plan["response_context"])
        if verified != manifest:
            raise ValueError("Mistral response context differs from its scoring manifest")
        mistral_job, released_generations = mistral_release.verify(
            root, scope["output_release"], manifest, mistral_authority
        )
        expected, scope_image = mistral_release.assessment_materials(
            root, scope["materials"], manifest, scope["image_scope"]
        )
        if plan["implementations"] != expected:
            raise ValueError("Mistral scoring implementation plan no longer matches the reviewed material")
        scoped = {
            k: value
            for k, value in released_generations.items()
            if mistral_release.image_scope(requests[k]) == scope["image_scope"]
        }
        if (
            not scoped
            or {k: {f: v for f, v in r.items() if f != "admission"} for k, r in generations.items()} != scoped
        ):
            raise ValueError("Mistral scoring snapshot lacks the complete released image scope")
        mistral_shards = mistral_authority["review_timing"]["shards"]
        expected_image = scope_image["image_id"]
        if (
            execution_bindings is not None
            and execution_bindings.get("registry_sha256") != scope_image["registry"]["sha256"]
        ):
            raise ValueError("Mistral execution registry differs from the exact image scope")
    if primary_cd_only:
        verified, authority = _context(root, plan["response_context"])
        if verified != manifest or "cd_budget" not in authority:
            raise ValueError("C/D assessment requires exact independent generation authority")
        shards = authority["review_timing"]["shards"]
        scope = {
            request_id
            for request_id, row in requests.items()
            if row["shard"] in shards and row["condition"] in CD_ARMS
        }
        if (set(generations) | set(assessments)) - scope:
            raise ValueError("C/D snapshot contains a mixed or foreign allocation")
    if not set(assessments) <= set(generations):
        raise ValueError("assessment has no retained generation")
    cells, records = [], []
    attempted_cells = 0
    for request_id, request in requests.items():
        impl = implementations[request["task_id"]]
        if impl["material_sha256"] != request["material_sha256"]:
            raise ValueError("implementation plan differs from generation material")
        if (primary_ab_only and request["condition"] not in PRIMARY_AB) or (
            primary_cd_only and request["condition"] not in CD_ARMS
        ):
            continue
        cell: dict[str, Any] = {
            "request_id": request_id,
            "task_id": request["task_id"],
            "condition": request["condition"],
            "seed": request["seed"],
            "status": "invalidated"
            if statuses.get(request["task_id"]) == "invalidated"
            else "generation_missing",
            "score": None,
        }
        cells.append(cell)
        if request_id not in generations:
            continue
        attempted_cells += 1
        row = generations[request_id]
        generation_fields = {"request_id", "directory", "receipt_sha256"}
        if mediated:
            generation_fields |= {"attempt_sha256", "admission"}
        keys(row, generation_fields, "generation artifact")
        source_request, source_manifest_sha = request, manifest_sha
        if secondary and request["reuse"] is not None:
            source_request = originals[request["reuse"]["request_id"]]
            source_manifest_sha = digest(primary)
        directory = ordinary(root, row["directory"], directory=True)
        attempt_path = ordinary(root, f"{row['directory']}/attempt.json")
        if attempt_path.stat().st_size > MANIFEST_LIMIT:
            raise ValueError("generation artifact size bound")
        attempt, _ = (
            pinned(root, {"path": f"{row['directory']}/attempt.json", "sha256": row["attempt_sha256"]})
            if mediated
            else (json.loads(attempt_path.read_text()), "")
        )
        attempt_authority = attempt.get("authority", {})
        if secondary and request["reuse"] is not None:
            _reject_excluded_primary(attempt_authority)
        timing = attempt_authority.get("review_timing")
        if (
            version == 3
            and (type(timing) is not dict or timing.get("freeze") != plan["review_timing"]["freeze"])
        ) or (version in {1, 2} and timing is not None):
            raise ValueError("prospective timing must bind original attempt and scoring plan")
        if mistral and attempt_authority != mistral_authority:
            raise ValueError("Mistral scoring must retain original allocation authority")
        if automated_batches_for_run:
            from ..inference.review_timing import released_batch

            shards = timing.get("shards")
            released = released_batch(manifest, automated_batches_for_run, shards, statuses)
            if request["shard"] not in shards:
                raise ValueError("attempt is outside its frozen automated-review batch")
            if not released:
                status = statuses[request["task_id"]]
                cell.update(status="validation_pending" if status == "released" else status)
                continue
            verified, exact_authority = _context(root, plan["response_context"])
            if verified != manifest or attempt_authority != exact_authority:
                raise ValueError(
                    "automated-review attempt differs from its original allocation authorization"
                )
        # Bound and reject symlinks before the existing exact completion reader.
        for name in ("receipt.json", "backend-output.json"):
            file = ordinary(root, f"{row['directory']}/{name}")
            if file.stat().st_size > MANIFEST_LIMIT:
                raise ValueError("generation artifact size bound")
        sha(row["receipt_sha256"])
        saved, _ = pinned(root, {"path": f"{row['directory']}/receipt.json", "sha256": row["receipt_sha256"]})
        if saved.get("status") == "completed":
            suite_file = ordinary(root, f"{row['directory']}/suite.py")
            if suite_file.stat().st_size > LIMIT:
                raise ValueError("raw suite size bound")
        receipt = completed(
            directory, source_request, source_manifest_sha, receipt_sha256=row["receipt_sha256"]
        )
        cell.update(
            generation_request_id=source_request["request_id"],
            generation_receipt=row,
            generation_status=receipt["status"],
            status="generation_infrastructure_error"
            if receipt["status"] != "completed"
            else "assessment_missing",
        )
        if (
            version == 3
            and not automated_batches_for_run
            and any(status != "released" for status in statuses.values())
        ):
            status = statuses[request["task_id"]]
            cell.update(status="validation_pending" if status == "released" else status, score=None)
            continue
        if receipt["status"] != "completed":
            if request_id in assessments:
                raise ValueError("infrastructure generation cannot have a model assessment")
            continue
        suite = receipt["suite_sha256"]
        admission = None
        if mediated:
            cell.update(
                raw_suite_sha256=suite,
                response_context=plan["response_context"],
                primary_response_context=plan["primary_response_context"],
                admission=row["admission"],
            )
            if row["admission"] is None:
                if request_id in assessments:
                    raise ValueError("assessment has no verified admission")
                cell["status"] = "admission_missing"
                continue
            admission = verify_admission(
                root,
                plan["response_context"],
                request_id,
                {k: row[k] for k in ("directory", "receipt_sha256", "attempt_sha256")},
                row["admission"],
                source_context=plan["primary_response_context"]
                if secondary and request["reuse"] is not None
                else None,
            )
            cell.update(
                raw_suite=admission["raw_suite"],
                body=admission["body"],
                response_form=admission["form"],
                response_disposition=admission["disposition"],
                body_start=admission["start"],
                body_end=admission["end"],
            )
            if admission["disposition"] == "accepted":
                suite = admission["suite_sha256"]
        record = EvaluationRecord(
            manifest["run_id"],
            request["task_id"],
            request["condition"],
            request["seed"],
            suite,
            f"{row['directory']}/receipt.json",
        )
        if admission is not None and admission["disposition"] == "rejected":
            if request_id in assessments:
                raise ValueError("rejected envelope cannot claim execution/assessment")
            record = EvaluationRecord(
                record.run_id,
                record.task_id,
                record.condition,
                record.seed,
                suite,
                record.generation_record,
                permitted=False,
                invalid_reason=admission["reason"],
            )
            cell.update(status="scored", score=0, reason=admission["reason"])
        elif request_id in assessments:
            assessment_ref = assessments[request_id]
            keys(assessment_ref, {"request_id", "artifact"}, "assessment reference")
            assessment, _ = pinned(root, assessment_ref["artifact"])
            assessment_fields = {
                "version",
                "request_id",
                "manifest_sha256",
                "suite_sha256",
                "permitted",
                "invalid_reason",
                "reference",
                "defect",
                "attribution",
            }
            if mediated:
                assessment_fields.add("admission")
            keys(assessment, assessment_fields, "assessment")
            if mediated and assessment["admission"] != row["admission"]:
                raise ValueError("assessment admission mismatch")
            if mistral and (assessment["reference"] is None or assessment["defect"] is None):
                raise ValueError("an admitted Mistral suite requires both isolated role receipts")
            if (
                type(assessment["version"]) is not int
                or assessment["version"] != (2 if mediated else 1)
                or assessment["request_id"] != request_id
                or assessment["manifest_sha256"] != manifest_sha
                or assessment["suite_sha256"] != suite
            ):
                raise ValueError("assessment identity mismatch")
            attribution, attribution_path = None, None
            if assessment["attribution"] is not None:
                value, _ = pinned(root, assessment["attribution"])
                keys(
                    value,
                    {"request_id", "suite_sha256", "implementation_sha256", "verdict", "reason"},
                    "attribution",
                )
                if (
                    value["request_id"] != request_id
                    or value["suite_sha256"] != suite
                    or value["implementation_sha256"] != impl["defect_sha256"]
                    or type(value["reason"]) is not str
                    or not value["reason"].strip()
                ):
                    raise ValueError("attribution identity/reason mismatch")
                attribution, attribution_path = value["verdict"], assessment["attribution"]["path"]
            expected_authority = (
                execution_bindings | {"purpose": "evaluation", "request_id": request_id}
                if execution_bindings is not None
                else None
            )
            record = EvaluationRecord(
                record.run_id,
                record.task_id,
                record.condition,
                record.seed,
                suite,
                record.generation_record,
                permitted=assessment["permitted"],
                invalid_reason=assessment["invalid_reason"],
                reference=_execution(
                    root,
                    assessment["reference"],
                    suite,
                    impl["reference_sha256"],
                    expected_authority,
                    expected_image,
                ),
                defect=_execution(
                    root,
                    assessment["defect"],
                    suite,
                    impl["defect_sha256"],
                    expected_authority,
                    expected_image,
                ),
                attribution=attribution,
                attribution_evidence=attribution_path,
            )
            score = score_suite(record)
            cell.update(
                status="scored" if score.value is not None else "assessment_unresolved",
                score=score.value,
                reason=score.reason,
                assessment=assessment_ref["artifact"],
            )
        records.append(asdict(record))
    result = {
        "version": version,
        "evidence_kind": plan["evidence_kind"],
        "run_id": manifest["run_id"],
        "manifest_sha256": manifest_sha,
        "plan_sha256": plan_sha256,
        "reviewed_snapshot_sha256": snapshot_sha256,
        "expected_cells": len(cells),
        "scored_cells": sum(c["status"] == "scored" for c in cells),
        "complete": all(c["status"] == "scored" for c in cells),
        "review_timing": plan.get("review_timing"),
        "planned_tasks": len(tasks),
        "attempted_cells": attempted_cells,
        "cells": cells,
        "records": records,
    }
    if primary_ab_only:
        result.update(scoring_scope="primary_ab", manifest_expected_cells=len(requests))
    elif primary_cd_only:
        result.update(scoring_scope="primary_cd", manifest_expected_cells=len(requests))
    elif mistral:
        result.update(
            scoring_scope="mistral_ab",
            allocation=mistral_shards,
            job_id=mistral_job,
            image_scope=plan["mistral"]["image_scope"],
        )
    return result


def primary_estimate(
    root: Path,
    plan_path: str,
    plan_sha256: str,
    snapshot_path: str,
    snapshot_sha256: str,
    *,
    primary_ab_only: bool = False,
) -> dict[str, Any]:
    """Estimate only a complete required scope, without pooling secondary/model runs."""
    result = collect(
        root, plan_path, plan_sha256, snapshot_path, snapshot_sha256, primary_ab_only=primary_ab_only
    )
    missing = [(c["task_id"], c["condition"], c["seed"]) for c in result["cells"] if c["status"] != "scored"]
    if missing:
        raise IncompleteAnalysis(missing, {})
    plan, _ = pinned(root, {"path": plan_path, "sha256": plan_sha256})
    manifest, _ = pinned(root, plan["manifest"], limit=MANIFEST_LIMIT)
    if "method_id" in manifest:
        raise ValueError("secondary panel is not a primary estimate")
    if plan["version"] == 3 and plan["evidence_kind"] == "heldout":
        from ..inference.review_timing import verify

        verify(root, manifest, plan["review_timing"]["freeze"], plan["review_timing"]["state"], final=True)
    evidence_kind = "heldout_primary" if result["evidence_kind"] == "heldout" else result["evidence_kind"]
    analysis = AnalysisManifest(
        manifest["run_id"],
        evidence_kind,
        manifest["model"]["id"],
        tuple(sorted({r["task_id"] for r in manifest["requests"]})),
        tuple(sorted({r["seed"] for r in manifest["requests"]})),
        plan_path,
    )
    records = [EvaluationRecord.from_dict(r) for r in result["records"] if r["condition"] in PRIMARY_AB]
    headline = {
        "plan_sha256": plan_sha256,
        "reviewed_snapshot_sha256": snapshot_sha256,
        "estimate": asdict(analyze_primary(analysis, records)),
    }
    if primary_ab_only:
        headline.update(
            scoring_scope=result["scoring_scope"],
            manifest_sha256=result["manifest_sha256"],
            manifest_expected_cells=result["manifest_expected_cells"],
        )
    return headline
