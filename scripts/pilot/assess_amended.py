"""Exact job 7076654 inert admission and separately reviewed assessment handoff."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import subprocess
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

from scripts.repository_policy import WORK_BRANCH
from src.test_anchoring.inference.adapter import authorize as generation_authorize
from src.test_anchoring.inference.adapter import completed, unique_object, write_once
from src.test_anchoring.inference.manifest import canonical, digest, keys, sha, validate_manifest
from src.test_anchoring.scoring.artifacts import collect, ordinary, pinned

ROOT = Path(__file__).resolve().parents[2]
BASE = "records/pilot/amended-7076654"
GATE = "records/pilot"
MAX_BYTES = 32 * 1024 * 1024
MAX_FILES = 256
RUN = "team18-pilot-d31990eb2274"
CELLS = [(c, s) for c in ("A", "B") for s in (11, 22, 33)]
# These nonsecret byte digests were recomputed from the original T046 package,
# authorized owner record and accepted collector; implementation bytes and canonical
# Mbpp/4 material were independently recomputed too. Narrow scanner exemptions below
# preserve these reviewed exact identities; no outcome digest is supplied here.
BINDINGS = {
    "job_id": "7076654",
    "cluster": "ice-slurm",
    "principal": "fbrunner3",
    "run_id": RUN,
    "source_commit": "3a23a5add748113b507d6baf4e8d6fa825ab87ef",  # pragma: allowlist secret
    "source_archive_sha256": "16a73de45b0c258bd91dbad75b213961206e2b0f5c5e46ddb14be8f45a3c72d0",  # pragma: allowlist secret
    "source_inventory_sha256": "af025841f4bff493e9c70ff079744041ba3b6e3f5a1ba1854b830bde5aa77048",  # pragma: allowlist secret
    "inputs_sha256": "fb4b53c34407f0f09f8660463ea97ab343eea57006093f59b4da222c343ed3da",  # pragma: allowlist secret
    "prompt_sha256": "d431d2bf1de8f50ca0ec8b8e5d517f08e24e742d39fa2857b4710159d7b7787d",  # pragma: allowlist secret
    "environment_sha256": "91a3f0018cd061107711bf5a1e96d3a5af31554e0c78ab5e91c140cc044dafd0",  # pragma: allowlist secret
    "owner_approval_sha256": "2d296dc2d133e0ad06a5076e950191ef66cb419392a9d687a0fad41b204fb7c2",  # pragma: allowlist secret
    "collector_sha256": "a345ad2a5a29034cb2fe865d8ff324776fa2864b2c633d457e472543f05dc9f1",  # pragma: allowlist secret
    "material_sha256": "d17673f905dc3befce4ccf1db39023270bffa866a3992ab922cc9a6892d2e782",  # pragma: allowlist secret
}
IMPLEMENTATIONS = {
    "reference": "b0448e5c6abf3580b88718fc29dbd1f54615f3bf81d13efdb962d8ebb682583c",  # pragma: allowlist secret
    "defect": "1aab02958bdf122c0bcd2594b0855e54e46f97fd20bca941b7fd67af91cbbbed",  # pragma: allowlist secret
}
RUNTIME = {
    "config/sandbox/reusable-image.json": "80eeeb172778fd9fbfda0e08937bc235d94ba90da6830a165d6a5ba279653b48",  # pragma: allowlist secret
    "config/sandbox/implementation-registry.json": "7d430207534c2cff7a6f18660dd78c91568913f99c653540a89f38fd85281f0d",
    "config/research.json": "ef974e656b106329a0f51778ac5b8a3783a8c005f811770873d0322d921b67d3",  # pragma: allowlist secret
}


def identity(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def decode(raw: bytes) -> Any:
    return json.loads(raw, object_pairs_hook=unique_object)


def bounded(path: Path) -> bytes:
    ordinary(path.parent, path.name)
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("artifact byte bound")
    return raw


def isolated(root: Path) -> None:
    """The execution backend follows its own source checkout, never a --root alias."""
    from src.test_anchoring.execution.request_backend import ROOT as backend_root

    if (
        root != ROOT
        or root != backend_root.resolve()
        or not (root / ".git").is_file()
        or (root / ".git").is_symlink()
    ):
        raise ValueError("owned isolated implementation worktree required")
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=root, text=True).strip()
    match = WORK_BRANCH.fullmatch(branch)
    if match is None or match[1] != "florinbrunner":
        raise ValueError("owned worker task implementation branch required")


def publish(root: Path, name: str, raw: bytes) -> dict[str, str]:
    """Exclusive publication; even equal preexisting bytes are never overwritten."""
    path = root / name
    cursor = root
    for part in path.relative_to(root).parts[:-1]:
        cursor /= part
        if cursor.is_symlink():
            raise ValueError("symlinked publication directory")
        cursor.mkdir(exist_ok=True)
    write_once(path, raw)
    return {"path": name, "sha256": identity(raw)}


def record(root: Path, name: str, value: Any) -> dict[str, str]:
    return publish(root, name, canonical(value))


def archive_bytes(raw: bytes, review: dict[str, Any]) -> dict[str, bytes]:
    """Validate the entire bounded archive in memory before materializing any member."""
    if len(raw) > MAX_BYTES or identity(raw) != review["archive_sha256"]:
        raise ValueError("reviewed archive identity/size mismatch")
    # Bound the complete tar stream before tarfile can consume hidden PAX/GNU
    # metadata. Summing exposed member sizes alone does not bound decompression.
    with gzip.GzipFile(fileobj=io.BytesIO(raw), mode="rb") as compressed:
        expanded = compressed.read(MAX_BYTES + 1)
    if len(expanded) > MAX_BYTES:
        raise ValueError("expanded archive byte bound")
    expected = review["files"]
    if type(expected) is not dict or not 1 <= len(expected) <= MAX_FILES:
        raise ValueError("bounded reviewed file inventory required")
    result: dict[str, bytes] = {}
    seen: set[str] = set()
    total = 0
    with tarfile.open(fileobj=io.BytesIO(expanded), mode="r:") as archive:
        for member in archive:
            name = member.name.rstrip("/") if member.isdir() else member.name
            path = PurePosixPath(name)
            if (
                not name
                or path.is_absolute()
                or any(p in {"", ".", ".."} for p in name.split("/"))
                or name in seen
                or len(seen) >= MAX_FILES * 2
            ):
                raise ValueError("duplicate or escaping archive member")
            seen.add(name)
            if member.isdir():
                if not any(n.startswith(name + "/") for n in expected):
                    raise ValueError("foreign archive directory")
                continue
            if not member.isfile() or name not in expected or not 0 <= member.size <= MAX_BYTES:
                raise ValueError("foreign, nonregular or oversized archive member")
            total += member.size
            if total > MAX_BYTES:
                raise ValueError("expanded archive byte bound")
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError("missing member bytes")
            content = stream.read(member.size + 1)
            if (
                expected[name] != {"bytes": len(content), "sha256": identity(content)}
                or len(content) != member.size
            ):
                raise ValueError("reviewed member identity mismatch")
            result[name] = content
    if set(result) != set(expected):
        raise ValueError("archive inventory membership differs")
    return result


def generation_state(root: Path, manifest: dict[str, Any], prefix: str) -> tuple[list[Any], list[Any]]:
    generations, inputs = [], []
    for request in manifest["requests"]:
        directory = f"{prefix}/generations/{digest(manifest)}/{request['ordinal']:08d}"
        path = root / directory
        if not path.exists() or not (path / "receipt.json").exists():
            continue  # Retained attempt/partial bytes stay in collector custody, unresolved.
        receipt = completed(path, request, digest(manifest))
        receipt_ref = {
            "path": directory + "/receipt.json",
            "sha256": identity(bounded(path / "receipt.json")),
        }
        generations.append(
            {
                "request_id": request["request_id"],
                "directory": directory,
                "receipt_sha256": receipt_ref["sha256"],
            }
        )
        if receipt["status"] == "completed":
            inputs.append(
                {
                    "request_id": request["request_id"],
                    "suite_sha256": receipt["suite_sha256"],
                    "generation_receipt": receipt_ref,
                }
            )
    return generations, inputs


def collector_checks(data: dict[str, bytes], manifest: dict[str, Any]) -> None:
    """Keep one corroborated terminal-job absence distinct from a queue failure."""
    status = data["collection/status.txt"]
    if status == b"checksum_exit=0\naccounting_exit=0\nqueue_exit=0\n":
        return
    if (
        status != b"checksum_exit=0\naccounting_exit=0\nqueue_exit=1\n"
        or data.get("collection/queue.stderr") != b"slurm_load_jobs error: Invalid job id specified\n"
        or data.get("collection/queue.txt") != b"CLUSTER: ice-slurm\n"
        or data.get("collection/accounting.stderr") != b""
    ):
        raise ValueError("collector checks unresolved")
    fields = (
        "JobIDRaw|JobName|User|Cluster|State|ExitCode|ElapsedRaw|AllocCPUS|ReqMem|"
        "AllocTRES|Submit|Start|End|TimelimitRaw"
    ).split("|")
    lines = data["collection/accounting.txt"].decode("utf-8").splitlines()
    if not lines or lines[0].split("|") != fields:
        raise ValueError("terminal accounting schema mismatch")
    rows = [line.split("|") for line in lines[1:]]
    if any(len(row) != len(fields) for row in rows):
        raise ValueError("terminal accounting row mismatch")
    records = [dict(zip(fields, row, strict=True)) for row in rows]
    identities = [row["JobIDRaw"] for row in records]
    if (
        identities.count(BINDINGS["job_id"]) != 1
        or len(identities) != len(set(identities))
        or not set(identities) <= {"7076654", "7076654.batch", "7076654.extern"}
        or any(
            row["Cluster"] != BINDINGS["cluster"] or row["State"] != "COMPLETED" or row["ExitCode"] != "0:0"
            for row in records
        )
    ):
        raise ValueError("terminal parent accounting mismatch")
    parent = next(row for row in records if row["JobIDRaw"] == BINDINGS["job_id"])
    tres = [part.split("=", 1) for part in parent["AllocTRES"].split(",")]
    if any(len(part) != 2 for part in tres) or len({part[0] for part in tres}) != len(tres):
        raise ValueError("terminal allocation resources malformed")
    if (
        parent["JobName"] != RUN
        or parent["User"] != BINDINGS["principal"]
        or parent["AllocCPUS"] != "8"
        or parent["ReqMem"] != "32G"
        or parent["TimelimitRaw"] != "60"
        or not parent["ElapsedRaw"].isdecimal()
        or not 0 < int(parent["ElapsedRaw"]) <= 3600
        or dict(tres)
        != {"billing": "8", "cpu": "8", "gres/gpu:a100": "1", "gres/gpu": "1", "mem": "32G", "node": "1"}
    ):
        raise ValueError("terminal allocation identity mismatch")
    if any(
        any(row[field] != parent[field] for field in ("ElapsedRaw", "AllocCPUS", "Start", "End"))
        for row in records
    ):
        raise ValueError("terminal step accounting mismatch")
    submitted, started, ended = (
        datetime.strptime(parent[name], "%Y-%m-%dT%H:%M:%S") for name in ("Submit", "Start", "End")
    )
    if not submitted <= started < ended or (ended - started).total_seconds() != int(parent["ElapsedRaw"]):
        raise ValueError("terminal allocation timing mismatch")
    outcome = decode(data["records/pilot/pilot-outcome.json"])
    if (
        type(outcome) is not dict
        or outcome.get("run_id") != RUN
        or outcome.get("status") != "completed"
        or type(outcome.get("expected_requests")) is not int
        or outcome["expected_requests"] != 6
        or type(outcome.get("completed_requests")) is not int
        or outcome["completed_requests"] != 6
        or outcome.get("manifest_sha256") != digest(manifest)
        or type(outcome.get("receipts")) is not list
        or len(outcome["receipts"]) != 6
    ):
        raise ValueError("terminal generation outcome mismatch")
    for request, receipt in zip(manifest["requests"], outcome["receipts"], strict=True):
        name = f"{GATE}/generations/{digest(manifest)}/{request['ordinal']:08d}/receipt.json"
        if (
            type(receipt) is not dict
            or receipt.get("request_id") != request["request_id"]
            or receipt.get("status") != "completed"
            or name not in data
            or receipt != decode(data[name])
        ):
            raise ValueError("terminal generation receipt mismatch")


def validate_run(data: dict[str, bytes], review: dict[str, Any]) -> dict[str, Any]:
    """JSON and raw bytes only; external review establishes terminal/provenance facts."""
    for name, field in (
        ("public-inputs/inputs.json", "inputs_sha256"),
        ("public-inputs/environment.json", "environment_sha256"),
        ("source-files.json", "source_inventory_sha256"),
        ("records/pilot/owner-run-approval.json", "owner_approval_sha256"),
    ):
        if identity(data[name]) != BINDINGS[field]:
            raise ValueError("original source/input/owner binding mismatch")
    if data["SOURCE_COMMIT"] != (BINDINGS["source_commit"] + "\n").encode():
        raise ValueError("original source commit mismatch")
    for name in (
        "collection/accounting.txt",
        "collection/source-checksums.txt",
        "collection/missing.txt",
        "collection/queue.txt",
        "collection/run-state/pilot-allocation.json",
        "collection/run-state/pilot-launch-intent.json",
        "submission.txt",
        "launch-intent.json",
        "records/pilot/pilot-outcome.json",
    ):
        if name not in data:
            raise ValueError("missing reviewed collector provenance")
    start = decode(data["records/pilot/job-start.json"])
    if (
        start.get("job_id") != "7076654"
        or start.get("cluster") != "ice-slurm"
        or start.get("expected_requests") != 6
    ):
        raise ValueError("actual job binding mismatch")
    manifest_raw = data["records/pilot/generation-manifest.json"]
    if identity(manifest_raw) != review["manifest_sha256"]:
        raise ValueError("reviewed manifest identity mismatch")
    manifest = decode(manifest_raw)
    validate_manifest(manifest)
    inputs = decode(data["public-inputs/inputs.json"])
    model = manifest["model"]
    if (
        manifest["run_id"] != RUN
        or manifest["purpose"] != "pilot"
        or [(r["condition"], r["seed"]) for r in manifest["requests"]] != CELLS
        or any(
            r["task_id"] != "Mbpp/4" or r["material_sha256"] != BINDINGS["material_sha256"]
            for r in manifest["requests"]
        )
        or manifest["instructions"] != inputs["instructions"]
        or model["id"] != inputs["model"]
        or model["revision"] != inputs["revision"]
        or model["tokenizer_revision"] != inputs["revision"]
        or model["environment_sha256"] != BINDINGS["environment_sha256"]
        or model != review["model"]
    ):
        raise ValueError("exact amended six-cell model/prompt/material binding mismatch")
    for request in manifest["requests"]:
        original = next(b for b in inputs["bundles"] if b["condition"] == request["condition"])
        if request["bundle_sha256"] != digest(original["bundle"]):
            raise ValueError("original generation bundle changed")
    collector_checks(data, manifest)
    return manifest


def prepare(
    root: Path, archive: Path, review_path: Path, reviewed_sha256: str, reference: Path, defect: Path
) -> dict[str, Any]:
    root = root.resolve()
    isolated(root)
    sha(reviewed_sha256)
    review_raw = bounded(review_path)
    if identity(review_raw) != reviewed_sha256:
        raise ValueError("external collection review changed")
    review = decode(review_raw)
    keys(
        review,
        {
            "version",
            "bindings",
            "archive_sha256",
            "manifest_sha256",
            "model",
            "files",
            "final_snapshot",
            "provenance_reviewed",
        },
        "collection review",
    )
    if (
        review["version"] != 1
        or review["bindings"] != BINDINGS
        or review["final_snapshot"] is not True
        or review["provenance_reviewed"] is not True
    ):
        raise ValueError("affirmative exact-job external collection review required")
    sha(review["manifest_sha256"])
    raw = bounded(archive)
    data = archive_bytes(raw, review)
    manifest = validate_run(data, review)
    implementations = {"reference": bounded(reference), "defect": bounded(defect)}
    if {k: identity(v) for k, v in implementations.items()} != IMPLEMENTATIONS:
        raise ValueError("reference/designated-defect bytes changed")
    for name, expected in RUNTIME.items():
        if identity(bounded(ordinary(root, name))) != expected:
            raise ValueError("reviewed runtime input changed")
    allowed = {
        "SOURCE_COMMIT",
        "source-files.json",
        "public-inputs/inputs.json",
        "public-inputs/environment.json",
        "launch-intent.json",
        "submission.txt",
        "submission.stderr",
        "submission-exit.txt",
        "accounting.txt",
        "accounting.stderr",
        "stdout",
        "stderr",
    }
    allowed.update(
        "collection/" + n
        for n in (
            "collected-at.txt",
            "status.txt",
            "accounting.txt",
            "accounting.stderr",
            "queue.txt",
            "queue.stderr",
            "source-checksums.txt",
            "missing.txt",
            "run-state/pilot-allocation.json",
            "run-state/pilot-launch-intent.json",
        )
    )
    allowed.update(
        GATE + "/" + n
        for n in (
            "job-start.json",
            "pilot-outcome.json",
            "generation-manifest.json",
            "generation-authorization.json",
            "human-run-approval.json",
            "owner-run-approval.json",
            "compute-preflight.json",
            "runtime-authorization.json",
            "environment.json",
            "checkpoint-content.json",
            "scheduler.txt",
        )
    )
    allowed.add(f"{GATE}/generations/{digest(manifest)}/.writer.lock")
    for request in manifest["requests"]:
        allowed.update(
            f"{GATE}/generations/{digest(manifest)}/{request['ordinal']:08d}/{n}"
            for n in ("attempt.json", "receipt.json", "backend-output.json", "failure.json", "suite.py")
        )
    if not set(data) <= allowed:
        raise ValueError("foreign collector member")
    # Validate completion before creating either custody or pending gate records.
    with tempfile.TemporaryDirectory(prefix="team18-amended-admission-") as temporary:
        stage = Path(temporary)
        for name, content in data.items():
            publish(stage, name, content)
        for name in ("config/research.json", "config/models.json"):
            publish(stage, name, bounded(root / name))
        generation_authorize(stage, "pilot")
        generations, inputs = generation_state(stage, manifest, GATE)
    ordinary(root, GATE, directory=True)
    # No collector-controlled execution gates or arbitrary source enter the checkout.
    copy_names = {
        "generation-manifest.json",
        "generation-authorization.json",
        "human-run-approval.json",
        "owner-run-approval.json",
        "compute-preflight.json",
        "runtime-authorization.json",
        "environment.json",
    }
    selected = {
        n: v
        for n, v in data.items()
        if n.startswith(GATE + "/")
        and (n.removeprefix(GATE + "/") in copy_names or n.startswith(GATE + "/generations/"))
    }
    for name in selected:
        if (root / name).exists() or (root / name).is_symlink():
            raise ValueError("existing pilot evidence cannot be overwritten")
    future = [
        "execution-schedule.json",
        "execution-inputs.json",
        "execution-decision.json",
        "execution-authorization.json",
        "sandbox-image.json",
        "execution-implementations/reference.py.txt",
        "execution-implementations/defect.py.txt",
    ]
    if any((root / GATE / name).exists() or (root / GATE / name).is_symlink() for name in future):
        raise ValueError("existing execution evidence cannot be overwritten")
    (root / BASE).mkdir()  # Exclusive preparation reservation, retained on any interruption.
    publish(root, BASE + "/collector.tar.gz", raw)
    publish(root, BASE + "/collection-review.json", review_raw)
    for name, content in data.items():
        publish(root, BASE + "/collector/" + name, content)
    for name, content in selected.items():
        publish(root, name, content)
    for role, content in implementations.items():
        publish(root, GATE + f"/execution-implementations/{role}.py.txt", content)
    publish(root, GATE + "/sandbox-image.json", bounded(root / "config/sandbox/reusable-image.json"))
    schedule = record(
        root,
        GATE + "/execution-schedule.json",
        {
            "version": 1,
            "requests": [
                {"request_id": r["request_id"], "implementation_sha256s": list(IMPLEMENTATIONS.values())}
                for r in manifest["requests"]
            ],
        },
    )
    index = record(root, GATE + "/execution-inputs.json", {"version": 1, "inputs": inputs})
    plan = record(
        root,
        BASE + "/plan.json",
        {
            "version": 1,
            "evidence_kind": "development",
            "manifest": {"path": GATE + "/generation-manifest.json", "sha256": review["manifest_sha256"]},
            "implementations": [
                {
                    "task_id": "Mbpp/4",
                    "material_sha256": BINDINGS["material_sha256"],
                    "reference_sha256": IMPLEMENTATIONS["reference"],
                    "defect_sha256": IMPLEMENTATIONS["defect"],
                }
            ],
        },
    )
    result = {
        "version": 1,
        "bindings": BINDINGS,
        "collection_review_sha256": reviewed_sha256,
        "generation_authorization": {
            "path": GATE + "/generation-authorization.json",
            "sha256": identity(data[GATE + "/generation-authorization.json"]),
        },
        "owner_approval": {
            "path": GATE + "/owner-run-approval.json",
            "sha256": BINDINGS["owner_approval_sha256"],
        },
        "schedule": schedule,
        "inputs": index,
        "plan": plan,
        "generations": generations,
        "expected_cells": 6,
        "execution_authorized": False,
    }
    record(
        root,
        BASE + "/execution-decision.pending.json",
        {
            "version": 1,
            "evidence_type": "pending_amended_execution",
            "approved": False,
            "bindings": BINDINGS,
            "prepared_sha256": digest(result),
        },
    )
    record(
        root,
        BASE + "/execution-authorization.pending.json",
        {
            "execution_authorized": False,
            "schedule": schedule,
            "inputs": index,
            "requires": "distinct exact-head lead-reviewed execution decision",
        },
    )
    record(root, BASE + "/prepared.json", result)
    return result


def prepared(root: Path, expected: str) -> dict[str, Any]:
    value, _ = pinned(root, {"path": BASE + "/prepared.json", "sha256": expected})
    if value["bindings"] != BINDINGS or value["execution_authorized"] is not False:
        raise ValueError("prepared run binding mismatch")
    for field in ("schedule", "inputs", "plan", "generation_authorization", "owner_approval"):
        pinned(root, value[field])
    manifest, _ = pinned(
        root,
        {
            "path": GATE + "/generation-manifest.json",
            "sha256": pinned(root, value["plan"])[0]["manifest"]["sha256"],
        },
    )
    if generation_state(root, manifest, GATE) != (
        value["generations"],
        pinned(root, value["inputs"])[0]["inputs"],
    ):
        raise ValueError("prepared generation bytes changed")
    return value


def execute(root: Path, prepared_sha256: str, decision_path: Path, reviewed_decision_sha256: str) -> None:
    """Future distinct authority only; one attempt, outer receipts, no retry/fallback."""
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
            "bindings",
            "prepared_sha256",
            "source_head",
            "reviewer_session",
        },
        "execution decision",
    )
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=root):
        raise ValueError("reviewed implementation source has tracked changes")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    if (
        identity(decision_raw) != reviewed_decision_sha256
        or type(decision["version"]) is not int
        or decision["approved"] is not True
        or type(decision["reviewer_session"]) is not str
        or decision
        != {
            "version": 1,
            "evidence_type": "lead_reviewed_amended_execution",
            "approved": True,
            "bindings": BINDINGS,
            "prepared_sha256": prepared_sha256,
            "source_head": head,
            "reviewer_session": decision["reviewer_session"],
        }
        or not decision["reviewer_session"]
    ):
        raise ValueError("distinct affirmative exact-head lead execution decision required")
    # Exclusive attempt reservation precedes activation. A crash never permits retry.
    (root / BASE / "run-01").mkdir()
    decision_ref = publish(root, GATE + "/execution-decision.json", decision_raw)
    record(
        root,
        GATE + "/execution-authorization.json",
        {
            "version": 1,
            "purpose": "pilot",
            "image_manifest_sha256": RUNTIME["config/sandbox/reusable-image.json"],
            "registry_sha256": RUNTIME["config/sandbox/implementation-registry.json"],
            "research_sha256": RUNTIME["config/research.json"],
            "schedule_sha256": value["schedule"]["sha256"],
            "evidence": [
                decision_ref,
                {"path": GATE + "/owner-run-approval.json", "sha256": BINDINGS["owner_approval_sha256"]},
                {
                    "path": GATE + "/generation-authorization.json",
                    "sha256": value["generation_authorization"]["sha256"],
                },
            ],
        },
    )
    rows: list[dict[str, Any]] = []
    for generation in value["generations"]:
        receipt = decode(bounded(root / generation["directory"] / "receipt.json"))
        if receipt["status"] != "completed":
            continue
        for role, expected in IMPLEMENTATIONS.items():
            implementation = bounded(root / GATE / f"execution-implementations/{role}.py.txt")
            if identity(implementation) != expected:
                raise ValueError("implementation changed")
            pair = ExecutionRequest(bounded(root / generation["directory"] / "suite.py"), implementation)
            authorize(pair, "pilot")
            result = run_request(pair, purpose="pilot")
            ref = record(root, BASE + f"/run-01/{len(rows):02d}-{role}.json", result)
            rows.append({"request_id": generation["request_id"], "role": role, "receipt": ref})
            if result.get("complete") is not True:
                record(
                    root,
                    BASE + "/run-01/index.json",
                    {"version": 1, "prepared_sha256": prepared_sha256, "pairs": rows},
                )
                return
    record(
        root, BASE + "/run-01/index.json", {"version": 1, "prepared_sha256": prepared_sha256, "pairs": rows}
    )


def snapshot(root: Path, prepared_sha256: str, index_path: str, reviewed_index_sha256: str) -> dict[str, Any]:
    """Join only independently reviewed T042 assessments; never infer attribution."""
    root = root.resolve()
    isolated(root)
    value = prepared(root, prepared_sha256)
    index, _ = pinned(root, {"path": index_path, "sha256": reviewed_index_sha256})
    keys(index, {"version", "prepared_sha256", "assessments"}, "reviewed assessment index")
    if index["version"] != 1 or index["prepared_sha256"] != prepared_sha256:
        raise ValueError("assessment index is bound to another preparation")
    result = {
        "version": 1,
        "plan_sha256": value["plan"]["sha256"],
        "generations": value["generations"],
        "assessments": index["assessments"],
    }
    name = BASE + "/snapshot-01.json"
    # Validate a temporary JSON index in the same custody root, then publish once.
    with tempfile.TemporaryDirectory(prefix=".snapshot-", dir=root / BASE) as temporary:
        candidate = Path(temporary).relative_to(root).as_posix() + "/snapshot.json"
        record(root, candidate, result)
        collect(root, value["plan"]["path"], value["plan"]["sha256"], candidate, digest(result))
    return record(root, name, result)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    for flag in ("archive", "review", "reference", "defect"):
        prep.add_argument("--" + flag, type=Path, required=True)
    prep.add_argument("--reviewed-collection-sha256", required=True)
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
            ROOT, args.archive, args.review, args.reviewed_collection_sha256, args.reference, args.defect
        )
    elif args.command == "execute":
        execute(ROOT, args.prepared_sha256, args.decision, args.reviewed_decision_sha256)
        result = {"attempt": BASE + "/run-01"}
    else:
        result = snapshot(ROOT, args.prepared_sha256, args.index, args.reviewed_index_sha256)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
