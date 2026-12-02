"""Read back one independently reviewed Mistral generation allocation."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.test_anchoring.inference import mistral_replication as mistral
from src.test_anchoring.inference.adapter import completed
from src.test_anchoring.inference.evaluation_runtime import BINDING, STARTUP, validate_job
from src.test_anchoring.inference.manifest import digest, keys
from src.test_anchoring.inference.primary_successor import TASK_ID as REPAIRED_TASK
from src.test_anchoring.scoring.artifacts import ordinary, pinned

MATERIAL_INDEX = f"{mistral.GATE}/assessment-materials.json"
MATERIAL_INDEX_SHA256 = (
    "6e355db8c5d28882e932c42785a96ff5b9a045c7f7ba59ab4e6a1c160df152fb"  # pragma: allowlist secret
)


def image_scope(request: dict[str, Any]) -> str:
    return "mbpp56-v2" if request["task_id"] == REPAIRED_TASK else "standard"


def assessment_materials(
    root: Path, reference: dict[str, str], manifest: dict[str, Any], scope: str
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    if reference != {"path": MATERIAL_INDEX, "sha256": MATERIAL_INDEX_SHA256}:
        raise ValueError("Mistral assessment requires the exact reviewed material and image inventory")
    value, _ = pinned(root, reference)
    if value["run_id"] != manifest["run_id"] or value["manifest_sha256"] != mistral.NATIVE_REVIEW_SHA256:
        raise ValueError("Mistral assessment material inventory belongs to another run")
    if scope not in {"standard", "mbpp56-v2"}:
        raise ValueError("Mistral assessment requires one independently qualified evaluator image")
    request_fields = (
        "request_id",
        "bundle_sha256",
        "condition",
        "material_sha256",
        "prompt_sha256",
        "seed",
        "task_id",
    )
    expected = [
        {k: row[k] for k in request_fields} | {"scope": image_scope(row)} for row in manifest["requests"]
    ]
    if value["requests"] != expected:
        raise ValueError("Mistral material inventory differs from the 600 exact requests")
    implementation_fields = ("task_id", "material_sha256", "reference_sha256", "defect_sha256")
    implementations = [
        {k: v[k] for k in implementation_fields} for _, v in sorted(value["implementations"].items())
    ]
    return implementations, value["scopes"][scope]


def _terminal(
    row: dict[str, Any], job: dict[str, Any], go: int, *, expires_at: int = mistral.INCLUSION
) -> tuple[float, float]:
    keys(
        row,
        {
            "Account",
            "AllocTRES",
            "Cluster",
            "ElapsedRaw",
            "End",
            "ExitCode",
            "JobIDRaw",
            "JobName",
            "Partition",
            "Start",
            "State",
            "Submit",
            "TimelimitRaw",
            "User",
        },
        "reviewed UTC allocation accounting",
    )
    expected = {
        "Account": job["account"],
        "Cluster": job["cluster"],
        "ExitCode": "0:0",
        "JobIDRaw": job["id"],
        "JobName": job["name"],
        "Partition": job["partition"],
        "State": "COMPLETED",
        "TimelimitRaw": str(job["seconds"] // 60),
        "User": job["principal"],
    }
    if any(row[field] != value for field, value in expected.items()):
        raise ValueError("Mistral release requires the exact successful allocation accounting")
    allocation = sorted(row["AllocTRES"].split(","))
    if allocation != sorted(("billing=8", "cpu=8", "gres/gpu:a100=1", "gres/gpu=1", "mem=32G", "node=1")):
        raise ValueError("Mistral release allocation resources differ")
    submit, start, end = (
        datetime.strptime(row[field], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC).timestamp()
        for field in ("Submit", "Start", "End")
    )
    elapsed = row["ElapsedRaw"]
    if (
        not elapsed.isascii()
        or not elapsed.isdecimal()
        or not 0 < int(elapsed) <= job["seconds"]
        or not go <= submit <= start <= end <= expires_at
    ):
        raise ValueError("Mistral release requires terminal UTC accounting within the allocation cap")
    if abs(end - start - int(elapsed)) > 1:
        raise ValueError("Mistral release elapsed time differs from the terminal accounting")
    return start, end


def verify(
    root: Path, release_ref: dict[str, str], manifest: dict[str, Any], authority: dict[str, Any]
) -> tuple[str, dict[str, dict[str, Any]]]:
    """Verify exact original custody from a separately reviewed terminal readback.

    The caller receives the release digest from independent review. The JSON and
    hashes do not independently authenticate Slurm or grant evaluator execution.
    """
    from src.test_anchoring.inference import mistral_standby

    release, _ = pinned(root, release_ref)
    standby = authority.get("mistral_standby")
    release_kind = (
        "reviewed_mistral_standby_allocation_output_release"
        if standby
        else "reviewed_mistral_allocation_output_release"
    )
    keys(
        release,
        {
            "version",
            "evidence_type",
            "allocation",
            "accounting",
            "reservation",
            "binding",
            "result",
            "generations",
        },
        "Mistral release",
    )
    if (
        type(release["version"]) is not int
        or release["version"] != 1
        or release["evidence_type"] != release_kind
        or manifest["run_id"] != mistral.RUN_ID
        or authority["review_timing"] != {"shards": release["allocation"]}
        or (not standby and release["allocation"] not in mistral.ALLOCATIONS)
        or release["binding"]["path"] != BINDING
    ):
        raise ValueError("Mistral release does not bind one authorized allocation")
    refs = {ref["path"]: ref for ref in authority["evidence"]}
    runtime_ref = refs[mistral.RUNTIME]
    runtime, runtime_sha = pinned(root, runtime_ref)
    binding, _ = pinned(root, release["binding"])
    job = binding["job"]
    if standby:
        mistral_standby.validate_job(job)
        if runtime["job"] != job or standby["job_id"] != job["id"]:
            raise ValueError("standby release does not bind its exact one-shot job")
    else:
        validate_job(job)
        if runtime["job"]["id"] != STARTUP or job["seconds"] != 3600:
            raise ValueError("original Mistral release needs its exact one-hour startup profile")
    route = mistral_standby.ROUTE if standby else mistral.ROUTE
    if (
        runtime["route"] != route
        or runtime["shards"] != release["allocation"]
        or runtime["job"] | {"id": job["id"]} != job
        or authority["manifest_sha256"] != digest(manifest)
        or binding
        != {
            "version": 1,
            "job": job,
            "runtime_sha256": runtime_sha,
            "manifest_sha256": authority["manifest_sha256"],
            "generation_authorization_sha256": authority["authorization_sha256"],
        }
    ):
        raise ValueError("Mistral release original runtime and startup binding differ")
    reservation, _ = pinned(root, release["reservation"])
    if reservation != {
        "version": 1,
        "job": job,
        "runtime_sha256": runtime_sha,
        "budget_sha256": runtime["budget"]["sha256"],
    }:
        raise ValueError("Mistral release does not bind its immutable reservation")
    accounting, _ = pinned(root, release["accounting"])
    preflight, _ = pinned(root, refs[mistral.PREFLIGHT])
    amendment = mistral.deadline_amendment(root, job["id"], authority["manifest_file_sha256"])
    if amendment != authority.get("mistral_deadline_amendment"):
        raise ValueError("Mistral terminal accounting must use the original allocation deadline authority")
    expires_at = mistral.INCLUSION if amendment is None else amendment["expires_at"]
    start, end = _terminal(accounting, job, preflight["approved_go_at"], expires_at=expires_at)

    selected = [r for r in manifest["requests"] if r["shard"] in release["allocation"]]
    rows = release["generations"]
    if type(rows) is not list or len(rows) != len(selected):
        raise ValueError("Mistral release requires one retained generation per allocation cell")
    receipts, generations = [], {}
    identity = authority["manifest_sha256"]
    for row, request in zip(rows, selected, strict=True):
        keys(
            row,
            {"request_id", "directory", "attempt_sha256", "receipt_sha256"},
            "Mistral original generation",
        )
        request_id = request["request_id"]
        directory = f"records/runs/{mistral.COLLECTION}/{identity}/{request['ordinal']:08d}"
        if row["request_id"] != request_id or row["directory"] != directory:
            raise ValueError("Mistral release contains a missing, repeated, or foreign request")
        attempt, _ = pinned(root, {"path": f"{directory}/attempt.json", "sha256": row["attempt_sha256"]})
        started = attempt.get("started_at_unix")
        if (
            attempt["authority"] != authority
            or type(started) not in {float, int}
            or not start <= started < end + 1
            or (amendment is not None and started >= expires_at)
        ):
            raise ValueError("Mistral retained attempt differs from original allocation authority or timing")
        for name in ("receipt.json", "backend-output.json", "suite.py"):
            if ordinary(root, f"{directory}/{name}").stat().st_size > 1024 * 1024:
                raise ValueError("Mistral retained generation exceeds the artifact limit")
        receipt = completed(
            ordinary(root, directory, directory=True), request, identity, receipt_sha256=row["receipt_sha256"]
        )
        if receipt.get("version") != 1 or receipt["status"] != "completed":
            raise ValueError("Mistral allocation needs a complete generation for every selected cell")
        receipts.append(receipt)
        generations[request_id] = row
    result, _ = pinned(root, release["result"])
    if result != {
        "version": 1,
        "runtime_sha256": runtime_sha,
        "route": route,
        "job": job,
        "charged_gpu_seconds": job["seconds"],
        "expected_cells": len(manifest["requests"]),
        "selected_cells": len(selected),
        "returned_cells": len(selected),
        "missing_cells": len(manifest["requests"]) - len(selected),
        "missing_selected_cells": 0,
        "reused_cells": 0,
        "completed_cells": len(selected),
        "infrastructure_errors": 0,
        "receipts": receipts,
    }:
        raise ValueError("Mistral readback differs from the original complete report")
    return job["id"], generations


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("reviewed_release")
    parser.add_argument("reviewed_sha256")
    args = parser.parse_args()
    manifest, authority = mistral.authorize(args.root)
    job_id, retained = verify(
        args.root, {"path": args.reviewed_release, "sha256": args.reviewed_sha256}, manifest, authority
    )
    print(
        json.dumps(
            {"run": manifest["run_id"], "job_id": job_id, "reviewed_generations": len(retained)},
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
