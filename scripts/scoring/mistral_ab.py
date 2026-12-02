"""Replay the independently reviewed Mistral A/B campaign without running Python suites."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from scripts.evaluation import mistral_release
from src.test_anchoring.analysis.paired import (
    PRIMARY_SEEDS,
    AnalysisManifest,
    IncompleteAnalysis,
    analyze_primary,
)
from src.test_anchoring.inference import mistral_replication as mistral
from src.test_anchoring.inference.adapter import MANIFEST_LIMIT
from src.test_anchoring.inference.manifest import keys
from src.test_anchoring.scoring.artifacts import _index, collect, ordinary, pinned
from src.test_anchoring.scoring.batches import _execution_bindings
from src.test_anchoring.scoring.records import EvaluationRecord


def replay(root: Path, campaign_ref: dict[str, str]) -> dict[str, Any]:
    from src.test_anchoring.inference import mistral_standby

    campaign, campaign_sha = pinned(root, campaign_ref)
    standby = campaign.get("version") == 2
    fields = {"version", "run_id", "manifest", "allocations"}
    keys(campaign, fields | ({"standby_shards"} if standby else set()), "reviewed Mistral allocation index")
    if (
        type(campaign["version"]) is not int
        or campaign["version"] not in {1, 2}
        or campaign["run_id"] != mistral.RUN_ID
    ):
        raise ValueError("Mistral replay requires a separately reviewed campaign index")
    manifest, manifest_sha = pinned(root, campaign["manifest"], limit=MANIFEST_LIMIT)
    identity = mistral.verify_manifest(manifest)
    requests = {r["request_id"]: r for r in manifest["requests"]}
    allocations = mistral.ALLOCATIONS
    standby_shards = None
    if standby:
        standby_shards = campaign["standby_shards"]
        prefixes = [
            i
            for i in range(5, len(mistral.ALLOCATIONS))
            if standby_shards == [s for group in mistral.ALLOCATIONS[i:] for s in group]
        ]
        if len(prefixes) != 1:
            raise ValueError("standby campaign must use one exact original allocation suffix")
        allocations = mistral.ALLOCATIONS[: prefixes[0]] + [standby_shards]
    expected = {
        (tuple(shards), scope)
        for shards in allocations
        for scope in {mistral_release.image_scope(r) for r in requests.values() if r["shard"] in shards}
    }
    seen: set[tuple[tuple[int, ...], str]] = set()
    checkouts: set[Path] = set()
    seen_requests: set[str] = set()
    unresolved: dict[tuple[str, str, int], str] = {}
    records: list[EvaluationRecord] = []
    scored = {"A": 0, "B": 0}
    job_by_shards: dict[tuple[int, ...], tuple[str, str]] = {}
    shards_by_job: dict[str, tuple[int, ...]] = {}
    for row in campaign["allocations"]:
        keys(
            row,
            {"checkout", "shards", "image_scope", "plan", "snapshot", "execution"},
            "Mistral assessment checkout",
        )
        scope = (tuple(row["shards"]), row["image_scope"])
        checkout = ordinary(root, row["checkout"], directory=True)
        if scope not in expected or scope in seen or checkout in checkouts:
            raise ValueError("Mistral replay received a duplicate or foreign allocation/image scope")
        seen.add(scope)
        checkouts.add(checkout)
        plan, _ = pinned(checkout, row["plan"])
        snapshot, _ = pinned(checkout, row["snapshot"])
        evidence = plan["mistral"]
        if (
            plan["manifest"] != {"path": mistral.MANIFEST, "sha256": manifest_sha}
            or evidence["image_scope"] != row["image_scope"]
        ):
            raise ValueError("Mistral replay plans differ in manifest or image scope")
        implementations, image = mistral_release.assessment_materials(
            checkout, evidence["materials"], manifest, scope[1]
        )
        by_task = {r["task_id"]: r for r in implementations}
        selected = {
            request_id: r
            for request_id, r in requests.items()
            if r["shard"] in scope[0] and mistral_release.image_scope(r) == scope[1]
        }
        generations = _index(snapshot["generations"], "request_id", set(selected))
        assessments = _index(snapshot["assessments"], "request_id", set(selected))
        if selected.keys() != generations.keys() or set(selected) & seen_requests:
            raise ValueError("Mistral replay requires every exact generation once")
        seen_requests.update(selected)
        pairs = {
            request_id: {by_task[r["task_id"]]["reference_sha256"], by_task[r["task_id"]]["defect_sha256"]}
            for request_id, r in selected.items()
        }
        execution = row["execution"]
        if execution is not None:
            approval, _ = pinned(checkout, execution["authorization"])
            if (
                approval["image_manifest_sha256"] != image["image"]["sha256"]
                or plan["response_context"]["authorization"] not in approval["evidence"]
                or image["qualification"] not in approval["evidence"]
            ):
                raise ValueError(
                    "Mistral replay execution authority differs from its qualified generation scope"
                )
        binding = _execution_bindings(checkout, execution, set(assessments), generations, pairs)
        outcome = collect(
            checkout,
            row["plan"]["path"],
            row["plan"]["sha256"],
            row["snapshot"]["path"],
            row["snapshot"]["sha256"],
            execution_bindings=binding,
        )
        if outcome["manifest_sha256"] != identity or outcome["allocation"] != row["shards"]:
            raise ValueError("Mistral replay outcome belongs to a foreign allocation")
        job_id = outcome["job_id"]
        release, release_sha = pinned(checkout, evidence["output_release"])
        is_standby = release["evidence_type"] == "reviewed_mistral_standby_allocation_output_release"
        if is_standby != (row["shards"] == standby_shards):
            raise ValueError("Mistral campaign must separate the actual standby and original releases")
        if standby and not is_standby:
            original_job = mistral_standby.ORIGINAL_JOBS[mistral.ALLOCATIONS.index(row["shards"])]
            if job_id != original_job:
                raise ValueError("Mistral standby replay differs from the original submitted jobs")
        if (
            job_by_shards.setdefault(scope[0], (job_id, release_sha)) != (job_id, release_sha)
            or shards_by_job.setdefault(job_id, scope[0]) != scope[0]
        ):
            raise ValueError("Mistral replay must retain one terminal job and release per allocation")
        for cell in outcome["cells"]:
            if cell["request_id"] not in selected:
                continue
            if cell["status"] != "scored":
                unresolved[cell["task_id"], cell["condition"], cell["seed"]] = cell["status"]
            else:
                scored[cell["condition"]] += cell["score"]
        records.extend(EvaluationRecord.from_dict(record) for record in outcome["records"])
    remaining = requests.keys() - seen_requests
    if seen != expected or remaining or unresolved:
        missing = sorted(
            (requests[k]["task_id"], requests[k]["condition"], requests[k]["seed"]) for k in remaining
        )
        raise IncompleteAnalysis(missing, unresolved)
    # Reuse the registered estimator's neutral adapter for arithmetic only. The
    # replication has its own evidence label and does not reinterpret Llama's decision.
    analysis = AnalysisManifest(
        mistral.RUN_ID,
        "fixture",
        mistral.MODEL,
        tuple(sorted({r["task_id"] for r in requests.values()})),
        PRIMARY_SEEDS,
        campaign_sha,
    )
    estimate = analyze_primary(analysis, records)
    return {
        "run_id": mistral.RUN_ID,
        "evidence_kind": "heldout_mistral_ab_replication",
        "model": mistral.MODEL,
        "manifest_sha256": identity,
        "reviewed_campaign_sha256": campaign_sha,
        "outcomes_per_arm": estimate.denominator_per_condition,
        "detections": scored,
        "rates": {"A": estimate.bdr_a, "B": estimate.bdr_b},
        "delta_pp": estimate.delta_pp,
        "ci_95_pp": [estimate.ci_lower_pp, estimate.ci_upper_pp],
        "score_reasons": estimate.score_reasons,
        "bootstrap_resamples": estimate.bootstrap_resamples,
        "bootstrap_seed": estimate.bootstrap_seed,
        "bootstrap_unit": estimate.bootstrap_unit,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("reviewed_campaign")
    parser.add_argument("reviewed_sha256")
    args = parser.parse_args()
    try:
        result = replay(args.root, {"path": args.reviewed_campaign, "sha256": args.reviewed_sha256})
    except IncompleteAnalysis as exc:
        parser.exit(2, f"{exc}\n")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        parser.exit(2, f"Invalid retained Mistral evidence: {exc}\n")
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
