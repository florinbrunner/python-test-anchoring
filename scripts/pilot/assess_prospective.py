"""Exact job 7122602 byte admission; generated Python never runs on the host."""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from scripts.pilot.assess_amended import (
    CELLS,
    GATE,
    IMPLEMENTATIONS,
    archive_bytes,
    bounded,
    decode,
    identity,
    isolated,
    publish,
    record,
)
from src.test_anchoring.inference import response_envelope as envelope
from src.test_anchoring.inference.adapter import authorize as generation_authorize
from src.test_anchoring.inference.adapter import completed
from src.test_anchoring.inference.manifest import digest, keys, validate_manifest
from src.test_anchoring.scoring.artifacts import collect, ordinary, pinned

ROOT = Path(__file__).resolve().parents[2]
BASE = ".agent-state/T058/prospective-7122602-v2"
PUBLIC = "records/pilot/prospective-7122602-review"
ADMISSIONS = PUBLIC + "/private-admissions"
PREPARED_EVIDENCE = PUBLIC + "/private-prepared.json"
RUN = "team18-pilot-82dce4c991b8"
# Nonsecret identities independently recomputed from retained source and transfer.
ARCHIVE = "389363d147f51fdd96f3d255c75891487fd95918d0614a3b279bb5e6526d69ea"  # pragma: allowlist secret
MANIFEST = "e517581ac4bf08300d8f94ef85e1cf0ec6b725013cfe3fa1765f08030dc34d95"  # pragma: allowlist secret
IMAGE = "sha256:c49a3e52d4ec507474be9f06e2d093b10dfd4343176ac808fb2098f83bf1a009"  # pragma: allowlist secret
SOURCE = "87571db8c9dc1029841bedf2c18fbcc69f389184"  # pragma: allowlist secret
BINDINGS = {
    "public-inputs/inputs.json": "bb3927feed369e8f94bbd45713def7add4b41d1b3a5b7310513fe3e0a7c4da8a",  # pragma: allowlist secret
    "public-inputs/environment.json": "91a3f0018cd061107711bf5a1e96d3a5af31554e0c78ab5e91c140cc044dafd0",  # pragma: allowlist secret
    "source-files.json": "b488a8799ba9a5ca803fbe3a0ef672c56f89df29acf7095070cb762cf7eb3d9e",  # pragma: allowlist secret
    "records/pilot/owner-run-approval.json": "6a6d1302eb6539e7eaa15b269c7aa0119ddc3b73f2dce6564969d96dc3d31505",  # pragma: allowlist secret
}
MATERIAL = "d17673f905dc3befce4ccf1db39023270bffa866a3992ab922cc9a6892d2e782"  # pragma: allowlist secret
RUNTIME_PATHS = (
    "config/sandbox/reusable-image.json",
    "config/sandbox/implementation-registry.json",
    "config/research.json",
)


def collection(raw: bytes, inventory: dict[str, Any]) -> dict[str, bytes]:
    """Reuse complete bounded archive verification before publishing any bytes."""
    if len(raw) != 59071 or inventory["archive_bytes"] != 59071 or inventory["archive_sha256"] != ARCHIVE:
        raise ValueError("exact original archive required")
    files = {
        row["path"]: {"bytes": row["size"], "sha256": row["sha256"]}
        for row in inventory["members"]
        if row["kind"] == "file"
    }
    if len(files) != sum(row["kind"] == "file" for row in inventory["members"]):
        raise ValueError("duplicate inventory file")
    return archive_bytes(raw, {"archive_sha256": ARCHIVE, "files": files})


def validate_run(data: dict[str, bytes], package: dict[str, Any]) -> dict[str, Any]:
    """Bind original source, package, owner decision, actual manifest and accounting."""
    if any(identity(data[name]) != expected for name, expected in BINDINGS.items()):
        raise ValueError("source/input/owner identity changed")
    if data["SOURCE_COMMIT"] != (SOURCE + "\n").encode() or package["source_commit"] != SOURCE:
        raise ValueError("original source changed")
    inventory = decode(data["source-files.json"])
    package_members = {**inventory, "SOURCE_COMMIT": identity(data["SOURCE_COMMIT"])}
    package_members.update(
        {
            name: identity(data[name])
            for name in ("source-files.json", "public-inputs/inputs.json", "public-inputs/environment.json")
        }
    )
    if package_members != package["members"]:
        raise ValueError("original package inventory mismatch")
    owner = decode(data[f"{GATE}/owner-run-approval.json"])
    if (
        owner != dict(package["scope"], approved=True, decision_source=owner["decision_source"])
        or not owner["decision_source"]
    ):
        raise ValueError("original owner scope mismatch")
    manifest = decode(data[f"{GATE}/generation-manifest.json"])
    validate_manifest(manifest)
    inputs = decode(data["public-inputs/inputs.json"])
    if (
        identity(data[f"{GATE}/generation-manifest.json"]) != MANIFEST
        or manifest["run_id"] != RUN
        or manifest["purpose"] != "pilot"
        or [(r["condition"], r["seed"]) for r in manifest["requests"]] != CELLS
        or any(r["task_id"] != "Mbpp/4" or r["material_sha256"] != MATERIAL for r in manifest["requests"])
        or manifest["instructions"] != inputs["instructions"]
        or manifest["model"]["id"] != inputs["model"]
        or manifest["model"]["revision"] != inputs["revision"]
        or manifest["model"]["tokenizer_revision"] != inputs["revision"]
        or manifest["model"]["environment_sha256"] != BINDINGS["public-inputs/environment.json"]
    ):
        raise ValueError("exact prospective manifest mismatch")
    for request in manifest["requests"]:
        bundle = next(row for row in inputs["bundles"] if row["condition"] == request["condition"])
        if request["bundle_sha256"] != digest(bundle["bundle"]):
            raise ValueError("original public bundle changed")
    runtime = decode(data[f"{GATE}/runtime-authorization.json"])
    allocation = decode(data[f"{GATE}/course-state/pilot-allocation.json"])
    launch = decode(data["launch-intent.json"])
    if (
        allocation
        != {
            "version": 1,
            "budget": runtime["budget"],
            "job": runtime["job"],
            "runtime_sha256": identity(data[f"{GATE}/runtime-authorization.json"]),
        }
        or launch != decode(data[f"{GATE}/course-state/pilot-launch-intent.json"])
        or runtime["job"]["id"] != "7122602"
        or runtime["job"]["name"] != RUN
        or runtime["job"]["principal"] != "fbrunner3"
        or launch["source_commit"] != SOURCE
        or launch["inputs_sha256"] != BINDINGS["public-inputs/inputs.json"]
        or launch["reserved_gpu_seconds"] != 3600
        or data["submission.txt"] != b"7122602;ice-slurm\n"
        or data["submission-exit.txt"] != b"0\n"
        or data["submission.stderr"]
        or data["accounting.stderr"]
    ):
        raise ValueError("actual allocation/launch identity mismatch")
    rows = data["accounting.txt"].decode().splitlines()
    fields = "JobIDRaw|JobName|State|ExitCode|Elapsed|AllocTRES|Submit|Start|End".split("|")
    if not rows or rows[0].split("|") != fields:
        raise ValueError("accounting schema mismatch")
    records = [dict(zip(fields, row.split("|"), strict=True)) for row in rows[1:]]
    if (
        [r["JobIDRaw"] for r in records] != ["7122602", "7122602.batch", "7122602.extern"]
        or any(
            r["State"] != "COMPLETED" or r["ExitCode"] != "0:0" or r["Elapsed"] != "00:04:58" for r in records
        )
        or records[0]["JobName"] != RUN
        or records[0]["AllocTRES"] != "billing=8,cpu=8,gres/gpu:a100=1,gres/gpu=1,mem=32G,node=1"
    ):
        raise ValueError("terminal accounting mismatch")
    start, end = (datetime.fromisoformat(records[0][k]) for k in ("Start", "End"))
    if (end - start).total_seconds() != 298:
        raise ValueError("allocation duration mismatch")
    outcome = decode(data[f"{GATE}/pilot-outcome.json"])
    job = decode(data[f"{GATE}/job-start.json"])
    if (
        job["job_id"] != "7122602"
        or job["cluster"] != "ice-slurm"
        or job["expected_requests"] != 6
        or outcome["run_id"] != RUN
        or outcome["status"] != "completed"
        or outcome["manifest_sha256"] != MANIFEST
        or outcome["expected_requests"] != 6
        or outcome["completed_requests"] != 6
        or len(outcome["receipts"]) != 6
    ):
        raise ValueError("terminal generation outcome mismatch")
    for request, receipt in zip(manifest["requests"], outcome["receipts"], strict=True):
        name = f"{GATE}/generations/{MANIFEST}/{request['ordinal']:08d}/receipt.json"
        if (
            receipt != decode(data[name])
            or receipt["request_id"] != request["request_id"]
            or receipt["status"] != "completed"
        ):
            raise ValueError("terminal receipt mismatch")
    return manifest


def admission_rows(
    root: Path, manifest: dict[str, Any], context: dict[str, Any], *, prepare: bool
) -> tuple[list[Any], list[Any]]:
    generations, inputs = [], []
    parent = ADMISSIONS
    if prepare:
        (root / parent).mkdir()
    for request in manifest["requests"]:
        directory = f"{GATE}/generations/{digest(manifest)}/{request['ordinal']:08d}"
        completed(root / directory, request, digest(manifest))
        generation = {
            "directory": directory,
            **{
                field: identity(bounded(root / directory / name))
                for field, name in (("receipt_sha256", "receipt.json"), ("attempt_sha256", "attempt.json"))
            },
        }
        destination = f"{parent}/{request['ordinal']:08d}"
        sidecar = (
            envelope.prepare(root, context, request["request_id"], generation, destination)
            if prepare
            else {
                "path": destination + "/response-admission.json",
                "sha256": identity(bounded(root / destination / "response-admission.json")),
            }
        )
        verified = envelope.verify(root, context, request["request_id"], generation, sidecar)
        generations.append({"request_id": request["request_id"], **generation, "admission": sidecar})
        row = envelope.execution_input(verified, sidecar)
        if row is not None:
            inputs.append(row)
    return generations, inputs


def prepare(
    root: Path,
    archive: Path,
    inventory_path: Path,
    reviewed_inventory_sha256: str,
    reference: Path,
    defect: Path,
) -> dict[str, Any]:
    root = root.resolve()
    isolated(root)
    inventory_raw = bounded(inventory_path)
    if identity(inventory_raw) != reviewed_inventory_sha256:
        raise ValueError("external inventory changed")
    data = collection(bounded(archive), decode(inventory_raw))
    package = decode(bounded(root / "records/pilot/development-envelope-check/package.json"))
    manifest = validate_run(data, package)
    implementations = {"reference": bounded(reference), "defect": bounded(defect)}
    if {role: identity(content) for role, content in implementations.items()} != IMPLEMENTATIONS:
        raise ValueError("registered legacy implementation changed")
    image = decode(bounded(root / RUNTIME_PATHS[0]))
    if image["image_id"] != IMAGE:
        raise ValueError("qualified image changed")
    runtime = {name: identity(bounded(root / name)) for name in RUNTIME_PATHS}
    context = {
        field: {"path": f"{GATE}/{name}", "sha256": identity(data[f"{GATE}/{name}"])}
        for field, name in (
            ("manifest", "generation-manifest.json"),
            ("policy", "response-policy.json"),
            ("authorization", "generation-authorization.json"),
        )
    }
    selected = {
        name: content
        for name, content in data.items()
        if name.startswith(GATE + "/")
        and (
            name.split("/")[-1]
            in {
                "generation-manifest.json",
                "generation-authorization.json",
                "response-policy.json",
                "human-run-approval.json",
                "owner-run-approval.json",
                "compute-preflight.json",
                "runtime-authorization.json",
                "environment.json",
            }
            or name.startswith(GATE + "/generations/")
        )
    }
    # Validate original authority and byte admission before publishing in this checkout.
    with tempfile.TemporaryDirectory(prefix="team18-prospective-") as temporary:
        stage = Path(temporary)
        for name, content in selected.items():
            publish(stage, name, content)
        for name in ("config/research.json", "config/models.json"):
            publish(stage, name, bounded(root / name))
        generation_authorize(stage, "pilot")
        (stage / BASE).mkdir(parents=True)
        (stage / PUBLIC).mkdir(parents=True)
        admission_rows(stage, manifest, context, prepare=True)
    future = [
        f"{GATE}/{name}"
        for name in (
            "execution-schedule.json",
            "execution-inputs.json",
            "execution-authorization.json",
            "execution-decision.json",
            "sandbox-image.json",
        )
    ]
    future += [ADMISSIONS, PREPARED_EVIDENCE]
    future += list(selected) + [f"{GATE}/execution-implementations/{role}.py.txt" for role in implementations]
    if any((root / name).exists() or (root / name).is_symlink() for name in future):
        raise ValueError("existing evidence/gates cannot be overwritten")
    (root / BASE).mkdir(parents=True)  # exclusive; partial publication cannot retry
    publish(root, BASE + "/inventory.json", inventory_raw)
    for name, content in data.items():
        publish(root, BASE + "/collector/" + name, content)
    for name, content in selected.items():
        publish(root, name, content)
    for role, content in implementations.items():
        publish(root, f"{GATE}/execution-implementations/{role}.py.txt", content)
    publish(root, f"{GATE}/sandbox-image.json", bounded(root / RUNTIME_PATHS[0]))
    generations, inputs = admission_rows(root, manifest, context, prepare=True)
    schedule = record(
        root,
        f"{GATE}/execution-schedule.json",
        {
            "version": 1,
            "requests": [
                {"request_id": r["request_id"], "implementation_sha256s": list(IMPLEMENTATIONS.values())}
                for r in manifest["requests"]
            ],
        },
    )
    index = record(root, f"{GATE}/execution-inputs.json", {"version": 1, "inputs": inputs})
    plan = record(
        root,
        BASE + "/scoring-plan.json",
        {
            "version": 2,
            "evidence_kind": "development",
            "manifest": context["manifest"],
            "response_context": context,
            "primary_response_context": None,
            "implementations": [
                {
                    "task_id": "Mbpp/4",
                    "material_sha256": MATERIAL,
                    "reference_sha256": IMPLEMENTATIONS["reference"],
                    "defect_sha256": IMPLEMENTATIONS["defect"],
                }
            ],
        },
    )
    result = {
        "version": 1,
        "run_id": RUN,
        "archive_sha256": ARCHIVE,
        "inventory_sha256": reviewed_inventory_sha256,
        "runtime": runtime,
        "response_context": context,
        "schedule": schedule,
        "inputs": index,
        "plan": plan,
        "generations": generations,
        "expected_cells": 6,
        "accepted_cells": len(inputs),
        "execution_authorized": False,
    }
    record(
        root,
        BASE + "/execution-decision.pending.json",
        {
            "version": 1,
            "evidence_type": "pending_prospective_execution",
            "approved": False,
            "prepared_sha256": digest(result),
            "run_id": RUN,
        },
    )
    record(root, BASE + "/prepared.json", result)
    # Admissible backend evidence is an exact byte copy, never an activation.
    publish(root, PREPARED_EVIDENCE, bounded(root / BASE / "prepared.json"))
    return result


def prepared(root: Path, expected: str) -> dict[str, Any]:
    value, _ = pinned(root, {"path": BASE + "/prepared.json", "sha256": expected})
    pinned(root, {"path": PREPARED_EVIDENCE, "sha256": expected})
    if bounded(ordinary(root, PREPARED_EVIDENCE)) != bounded(root / BASE / "prepared.json"):
        raise ValueError("prepared backend evidence copy changed")
    if value["execution_authorized"] is not False or value["run_id"] != RUN or value["expected_cells"] != 6:
        raise ValueError("prepared binding mismatch")
    for name, expected_hash in value["runtime"].items():
        if name not in RUNTIME_PATHS or identity(bounded(ordinary(root, name))) != expected_hash:
            raise ValueError("runtime changed")
    if set(value["runtime"]) != set(RUNTIME_PATHS):
        raise ValueError("runtime binding incomplete")
    plan, _ = pinned(root, value["plan"])
    schedule, _ = pinned(root, value["schedule"])
    inputs, _ = pinned(root, value["inputs"])
    manifest, _ = pinned(root, value["response_context"]["manifest"])
    if admission_rows(root, manifest, value["response_context"], prepare=False) != (
        value["generations"],
        inputs["inputs"],
    ):
        raise ValueError("admission/input chain changed")
    if (
        len(value["generations"]) != 6
        or plan["response_context"] != value["response_context"]
        or schedule["requests"]
        != [
            {"request_id": r["request_id"], "implementation_sha256s": list(IMPLEMENTATIONS.values())}
            for r in manifest["requests"]
        ]
    ):
        raise ValueError("six-cell plan changed")
    return value


def execute(root: Path, prepared_sha256: str, decision_path: Path, reviewed_decision_sha256: str) -> None:
    """One activated attempt; existing backend freshly probes every serial request."""
    from src.test_anchoring.execution.preparation import ExecutionRequest
    from src.test_anchoring.execution.request_backend import authorize, run_request

    root = root.resolve()
    isolated(root)
    value = prepared(root, prepared_sha256)
    decision_raw = bounded(decision_path)
    decision = decode(decision_raw)
    keys(
        decision,
        {
            "version",
            "evidence_type",
            "approved",
            "run_id",
            "prepared_sha256",
            "source_head",
            "reviewer_session",
        },
        "execution decision",
    )
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    if (
        subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=root)
        or identity(decision_raw) != reviewed_decision_sha256
        or type(decision["version"]) is not int
        or decision["approved"] is not True
        or decision
        != {
            "version": 1,
            "evidence_type": "lead_reviewed_prospective_execution",
            "approved": True,
            "run_id": RUN,
            "prepared_sha256": prepared_sha256,
            "source_head": head,
            "reviewer_session": decision["reviewer_session"],
        }
        or type(decision["reviewer_session"]) is not str
        or not decision["reviewer_session"]
    ):
        raise ValueError("distinct affirmative exact-head execution decision required")
    (root / BASE / "run-01").mkdir()
    decision_ref = publish(root, f"{GATE}/execution-decision.json", decision_raw)
    record(
        root,
        f"{GATE}/execution-authorization.json",
        {
            "version": 1,
            "purpose": "pilot",
            "image_manifest_sha256": value["runtime"][RUNTIME_PATHS[0]],
            "registry_sha256": value["runtime"][RUNTIME_PATHS[1]],
            "research_sha256": value["runtime"][RUNTIME_PATHS[2]],
            "schedule_sha256": value["schedule"]["sha256"],
            "evidence": [
                decision_ref,
                {"path": PREPARED_EVIDENCE, "sha256": prepared_sha256},
                value["response_context"]["authorization"],
            ],
        },
    )
    rows: list[dict[str, Any]] = []
    try:
        for generation in value["generations"]:
            locator = {key: generation[key] for key in ("directory", "receipt_sha256", "attempt_sha256")}
            admitted = envelope.verify(
                root, value["response_context"], generation["request_id"], locator, generation["admission"]
            )
            if admitted["disposition"] != "accepted":
                continue
            for role, expected in IMPLEMENTATIONS.items():
                implementation = bounded(root / GATE / f"execution-implementations/{role}.py.txt")
                body = bounded(ordinary(root, admitted["body"]["path"]))
                if identity(implementation) != expected or identity(body) != admitted["suite_sha256"]:
                    raise ValueError("body/implementation changed")
                pair = ExecutionRequest(body, implementation)
                authorize(pair, "pilot")
                result = run_request(pair, purpose="pilot")
                ref = record(root, BASE + f"/run-01/{len(rows):02d}-{role}.json", result)
                rows.append({"request_id": generation["request_id"], "role": role, "receipt": ref})
                if result.get("complete") is not True:
                    return
    finally:
        record(
            root,
            BASE + "/run-01/index.json",
            {"version": 1, "prepared_sha256": prepared_sha256, "pairs": rows},
        )


def snapshot(root: Path, prepared_sha256: str, index_path: str, reviewed_index_sha256: str) -> dict[str, str]:
    """Independent outer-receipt/attribution review must supply scoring assessments."""
    value = prepared(root, prepared_sha256)
    index, _ = pinned(root, {"path": index_path, "sha256": reviewed_index_sha256})
    keys(index, {"version", "prepared_sha256", "assessments"}, "reviewed assessment index")
    if index["version"] != 2 or index["prepared_sha256"] != prepared_sha256:
        raise ValueError("assessment index differs from preparation")
    result = {
        "version": 1,
        "plan_sha256": value["plan"]["sha256"],
        "generations": value["generations"],
        "assessments": index["assessments"],
    }
    with tempfile.TemporaryDirectory(prefix=".snapshot-", dir=root / BASE) as temporary:
        candidate = Path(temporary).relative_to(root).as_posix() + "/snapshot.json"
        record(root, candidate, result)
        collect(root, value["plan"]["path"], value["plan"]["sha256"], candidate, digest(result))
    return record(root, BASE + "/snapshot-01.json", result)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    for name in ("archive", "inventory", "reference", "defect"):
        prep.add_argument("--" + name, type=Path, required=True)
    prep.add_argument("--reviewed-inventory-sha256", required=True)
    run = sub.add_parser("execute")
    run.add_argument("--prepared-sha256", required=True)
    run.add_argument("--decision", type=Path, required=True)
    run.add_argument("--reviewed-decision-sha256", required=True)
    snap = sub.add_parser("snapshot")
    snap.add_argument("--prepared-sha256", required=True)
    snap.add_argument("--index", required=True)
    snap.add_argument("--reviewed-index-sha256", required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        result = prepare(
            ROOT, args.archive, args.inventory, args.reviewed_inventory_sha256, args.reference, args.defect
        )
    elif args.command == "execute":
        execute(ROOT, args.prepared_sha256, args.decision, args.reviewed_decision_sha256)
        result = {"attempt": BASE + "/run-01"}
    else:
        result = snapshot(ROOT, args.prepared_sha256, args.index, args.reviewed_index_sha256)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
