"""Prepare and hand off one released prospective allocation in its original checkout."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.evaluation import mistral_release
from scripts.evaluation.prepare_assessment import ADOPTION, BINDINGS, REGISTRY
from scripts.evaluation.prepare_assessment import prepare as prepare_image
from scripts.pilot.assess_amended import isolated, record
from src.test_anchoring.data.evaluation_contracts import EvaluationDataTask
from src.test_anchoring.data.review_timing import AUTOMATED_RUN_PREFIX, automated, cd_review
from src.test_anchoring.execution import request_backend, restricted_image
from src.test_anchoring.execution.preparation import MAX_INPUT_BYTES, ExecutionRequest
from src.test_anchoring.inference import response_envelope as envelope
from src.test_anchoring.inference.manifest import digest, keys, sha
from src.test_anchoring.inference.primary_successor import (
    ASSESSMENT_REGISTRY_SHA256,
    CD_RUN_ID,
    MATERIAL,
    assessment_material,
)
from src.test_anchoring.inference.primary_successor import (
    QUALIFICATION as MATERIAL_QUALIFICATION,
)
from src.test_anchoring.inference.primary_successor import (
    RUN_ID as SUCCESSOR_RUN_ID,
)
from src.test_anchoring.inference.primary_successor import (
    TASK_ID as SUCCESSOR_TASK,
)
from src.test_anchoring.inference.review_timing import automated_batches, bound, released_batch, verify
from src.test_anchoring.scoring.artifacts import _index, collect, ordinary, pinned

ROOT = Path(__file__).resolve().parents[2]
GATE = "config/freeze"
RUNS = "records/runs"
BASE = f"{RUNS}/private-assessment"
PREPARED = f"{BASE}/prepared.json"
SCHEDULE = f"{GATE}/execution-schedule.json"
INPUTS = f"{RUNS}/execution-inputs.json"
IMAGE = f"{GATE}/sandbox-image.json"
APPROVAL = f"{GATE}/execution-authorization.json"
ROLES = ("reference", "defect")


@dataclass(frozen=True)
class Scope:
    selection: dict[str, Any]
    requests: dict[str, dict[str, Any]]
    generations: dict[str, dict[str, Any]]
    statuses: dict[str, str]
    implementations: list[dict[str, str]]
    sources: dict[str, dict[str, bytes]]
    registry_sha256: str
    image_id: str
    live_state: dict[str, str]
    successor: bool
    cd: bool = False
    mistral: dict[str, Any] | None = None


def _root(path: Path) -> Path:
    root = path.resolve()
    if root != ROOT or root != request_backend.ROOT.resolve() or root != restricted_image.ROOT.resolve():
        raise ValueError("assessment must use the execution backend's actual owned worktree")
    isolated(root)
    return root


def _raw(root: Path, name: str, limit: int) -> bytes:
    with ordinary(root, name).open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("assessment input exceeds byte bound")
    return raw


def _bytes_sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _present(root: Path, path: str) -> bool:
    return (root / path).exists() or (root / path).is_symlink()


def _runtime(
    root: Path,
    evidence: Any,
    manifest: dict[str, Any],
    requests: dict[str, dict[str, Any]],
    *,
    mistral_standard: bool = False,
) -> tuple[list[dict[str, str]], dict[str, dict[str, bytes]], str, str]:
    if manifest["run_id"] in {SUCCESSOR_RUN_ID, CD_RUN_ID}:
        return _successor_runtime(root, evidence, requests)
    keys(evidence, {"preparation", "projection", "image", "qualification"}, "T083 runtime evidence")
    if evidence["image"]["path"] != IMAGE:
        raise ValueError("assessment must use the execution gate image manifest")
    preparation, _ = pinned(root, evidence["preparation"])
    projection, projection_sha = pinned(root, evidence["projection"])
    image, image_sha = pinned(root, evidence["image"])
    qualification, qualification_sha = pinned(root, evidence["qualification"])
    if (
        evidence["qualification"]["path"] == IMAGE
        or qualification_sha == image_sha
        or not isinstance(qualification, dict)
        or qualification.get("image_id") != image["image_id"]
    ):
        raise ValueError("assessment requires distinct qualification evidence for the exact image")
    bindings, bindings_sha = pinned(
        root, {"path": BINDINGS, "sha256": preparation["materials"]["bindings_sha256"]}
    )
    adoption_sha = bindings["ordered_primary_adoption_sha256"].removeprefix("sha256:")
    adoption, _ = pinned(root, {"path": ADOPTION, "sha256": adoption_sha})
    registry_sha = _bytes_sha(_raw(root, REGISTRY, 4 * 1024 * 1024))
    materials = preparation["materials"]
    if (
        preparation["evidence_type"] != "inactive-held-out-assessment-preparation"
        or preparation["version"] != 1
        or preparation["image_id"] is not None
        or registry_sha != bindings["projected_registry_sha256"].removeprefix("sha256:")
        or registry_sha != materials["implementation_registry_sha256"]
        or projection_sha != bindings["projection_sha256"].removeprefix("sha256:")
        or projection_sha != materials["projection_sha256"]
        or materials["bindings_sha256"] != bindings_sha
        or materials["adoption_sha256"] != adoption_sha
        or adoption["task"] != "T076"
        or adoption["version"] != 1
        or image["inputs_sha256"] != preparation["image_inputs_sha256"]
        or image["inputs_sha256"].get(REGISTRY) != registry_sha
        or any(
            image[k] != preparation[k]
            for k in ("base_image", "dependency_base", "host_inputs_sha256", "profile_sha256")
        )
    ):
        raise ValueError("T083 source, image or projected registry binding differs")
    image_id = restricted_image.verify_inputs(image)

    pairs = projection["tasks"]
    expected = {r["task_id"]: r["material_sha256"] for r in manifest["requests"]}
    if len(expected) != 100 or set(pairs) != set(expected):
        raise ValueError("assessment requires the full 100-task implementation plan")
    if mistral_standard:
        # The standard registry keeps v1 as historical evidence. All v2 requests
        # are assessed in a separate checkout under the successor registry.
        if any(r["task_id"] == SUCCESSOR_TASK for r in requests.values()):
            raise ValueError("Mbpp/56 v2 cannot enter the standard evaluator scope")
        expected[SUCCESSOR_TASK] = pairs[SUCCESSOR_TASK]["material_sha256"]
    adopted = _index(adoption["materials"], "task_id", set(expected))
    if set(adopted) != set(expected):
        raise ValueError("assessment task roster differs from T076")
    selected = {r["task_id"] for r in requests.values()}
    implementations: list[dict[str, str]] = []
    sources: dict[str, dict[str, bytes]] = {}
    for task_id in sorted(expected):
        pair, source = pairs[task_id], adopted[task_id]
        lookup = source["record"]
        material_sha = expected[task_id]
        if (
            pair["material_sha256"] != material_sha
            or source["review_material_sha256"] != f"sha256:{material_sha}"
            or type(source["material_version"]) is not int
            or type(pair["material_version"]) is not int
            or source["material_version"] != pair["material_version"]
            or lookup["sha256"] != f"sha256:{pair['record_sha256']}"
        ):
            raise ValueError("T083 pair differs from the frozen task/version")
        row = {
            "task_id": task_id,
            "material_sha256": material_sha,
            "reference_sha256": pair["reference_sha256"],
            "defect_sha256": pair["designated_bug_sha256"],
        }
        for role in ROLES:
            sha(row[f"{role}_sha256"])
        if row["reference_sha256"] == row["defect_sha256"]:
            raise ValueError("reference and B1 must be distinct")
        implementations.append(row)
        if task_id in selected:
            value, _ = pinned(root, {"path": lookup["path"], "sha256": pair["record_sha256"]})
            task = EvaluationDataTask(value)
            if task.material_sha256 != material_sha or value["public"]["task_id"] != task_id:
                raise ValueError("assessment source differs from the frozen material")
            evaluator = task.evaluator_bundle()["evaluator"]
            bodies = {
                "reference": evaluator["reference"].encode(),
                "defect": evaluator["designated_bug"]["source"].encode(),
            }
            if any(
                len(bodies[role]) > MAX_INPUT_BYTES or _bytes_sha(bodies[role]) != row[f"{role}_sha256"]
                for role in ROLES
            ):
                raise ValueError("reference/B1 differs from its T083 bytes or bound")
            sources[task_id] = bodies
    return implementations, sources, registry_sha, image_id


def _successor_runtime(
    root: Path, evidence: Any, requests: dict[str, dict[str, Any]]
) -> tuple[list[dict[str, str]], dict[str, dict[str, bytes]], str, str]:
    keys(evidence, {"preparation", "image", "qualification"}, "successor assessment evidence")
    if evidence["image"]["path"] != IMAGE:
        raise ValueError("successor assessment requires the execution gate image")
    preparation, _ = pinned(root, evidence["preparation"])
    image, image_sha = pinned(root, evidence["image"])
    qualification, qualification_sha = pinned(root, evidence["qualification"])
    material, bodies = assessment_material(root)
    registry_sha = _bytes_sha(_raw(root, REGISTRY, 4 * 1024 * 1024))
    if (
        len(requests) != 6
        or {r["task_id"]: r["material_sha256"] for r in requests.values()}
        != {SUCCESSOR_TASK: material["material_sha256"]}
        or any(len(body) > MAX_INPUT_BYTES for body in bodies.values())
        or preparation["evidence_type"] != "inactive-mbpp56-successor-assessment-preparation"
        or preparation["image_id"] is not None
        or preparation["material"] != MATERIAL
        or preparation["material_qualification"] != MATERIAL_QUALIFICATION
        or registry_sha != ASSESSMENT_REGISTRY_SHA256
        or image["inputs_sha256"].get(REGISTRY) != registry_sha
        or any(
            image[k] != preparation[k]
            for k in (
                "base_image",
                "dependency_base",
                "inputs_sha256",
                "host_inputs_sha256",
                "profile_sha256",
            )
        )
        or qualification_sha == image_sha
        or not isinstance(qualification, dict)
        or qualification.get("image_id") != image["image_id"]
        or qualification.get("material") != MATERIAL
        or qualification.get("status") != "qualified"
    ):
        raise ValueError(
            "successor assessment requires reviewed exact registry, material and image qualification"
        )
    return [material], {SUCCESSOR_TASK: bodies}, registry_sha, restricted_image.verify_inputs(image)


def prepare_successor_image(root: Path, destination: Path) -> dict[str, Any]:
    """Prepare an inert copy of the assessment context with just the two v2 listings added."""
    if root.resolve() != ROOT:
        raise ValueError("successor image preparation requires this owned source checkout")
    value = prepare_image(destination)
    registry_path = destination / "context" / restricted_image.SOURCE_MAP[REGISTRY]
    registry = json.loads(registry_path.read_bytes())
    material, _ = assessment_material(root)
    task, _ = pinned(root, MATERIAL)
    registry["entries"].extend(
        {
            "implementation_sha256": material[f"{role}_sha256"],
            "public_functions": [task["public"]["entry_point"]],
        }
        for role in ROLES
    )
    raw = (json.dumps(registry, indent=2, sort_keys=True) + "\n").encode()
    if _bytes_sha(raw) != ASSESSMENT_REGISTRY_SHA256:
        raise ValueError("successor registry differs from the reviewed addition")
    registry_path.write_bytes(raw)
    inputs = value.pop("image_inputs_sha256")
    inputs[REGISTRY] = ASSESSMENT_REGISTRY_SHA256
    value.update(
        evidence_type="inactive-mbpp56-successor-assessment-preparation",
        material=MATERIAL,
        material_qualification=MATERIAL_QUALIFICATION,
        inputs_sha256=inputs,
    )
    (destination / "preparation.json").write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return value


def _preflight(root: Path, reference: dict[str, str]) -> Scope:
    selection, _ = pinned(root, reference)
    if type(selection.get("version")) is int and selection["version"] == 2:
        return _mistral_preflight(root, selection)
    keys(
        selection,
        {"version", "response_context", "review_timing", "shards", "generations", "runtime"},
        "reviewed assessment selection",
    )
    if type(selection["version"]) is not int or selection["version"] != 1:
        raise ValueError("unsupported assessment selection")
    context, timing, shards = selection["response_context"], selection["review_timing"], selection["shards"]
    keys(timing, {"freeze", "state"}, "assessment review timing")
    if (
        context["manifest"]["path"] != f"{GATE}/generation-manifest.json"
        or context["authorization"]["path"] != f"{GATE}/generation-authorization.json"
    ):
        raise ValueError("assessment must use the original generation gate")
    manifest, authority = envelope._context(root, context)
    successor = manifest["run_id"] in {SUCCESSOR_RUN_ID, CD_RUN_ID}
    if (
        "method_id" in manifest
        or not (manifest["run_id"].startswith(AUTOMATED_RUN_PREFIX) or successor)
        or authority.get("review_timing") != {"freeze": timing["freeze"], "shards": shards}
    ):
        raise ValueError("assessment scope differs from the original prospective allocation")
    freeze = bound(root, timing["freeze"])
    if not (automated(freeze) or successor):
        raise ValueError("assessment requires the prospective automated review freeze")
    disposition, _ = verify(root, manifest, timing["freeze"], timing["state"])
    if not released_batch(manifest, automated_batches(freeze, manifest, root=root), shards, disposition):
        raise ValueError("assessment allocation remains on hold")

    requests = {r["request_id"]: r for r in manifest["requests"] if r["shard"] in shards}
    generations = _index(selection["generations"], "request_id", set(requests))
    manifest_sha = digest(manifest)
    statuses: dict[str, str] = {}
    for request_id, generation in generations.items():
        keys(
            generation, {"request_id", "directory", "attempt_sha256", "receipt_sha256"}, "original generation"
        )
        request = requests[request_id]
        path = f"{RUNS}/generations/{manifest_sha}/{request['ordinal']:08d}"
        if generation["directory"] != path:
            raise ValueError("generation is outside the original allocation directory")
        attempt, _ = pinned(root, {"path": f"{path}/attempt.json", "sha256": generation["attempt_sha256"]})
        receipt, _ = pinned(root, {"path": f"{path}/receipt.json", "sha256": generation["receipt_sha256"]})
        if (
            attempt.get("request") != request
            or attempt.get("authority") != authority
            or type(receipt.get("version")) is not int
            or receipt.get("version") != 1
            or receipt.get("request_id") != request_id
            or receipt.get("request_sha256") != digest(request)
            or receipt.get("manifest_sha256") != manifest_sha
            or receipt.get("status") not in {"completed", "infrastructure_error"}
        ):
            raise ValueError("retained attempt/receipt differs from the frozen request or authority")
        sha(receipt["backend_output_sha256"])
        if receipt["status"] == "completed":
            sha(receipt["suite_sha256"])
        statuses[request_id] = receipt["status"]
    implementations, sources, registry, image_id = _runtime(root, selection["runtime"], manifest, requests)
    live_state = {"path": freeze["review_state_path"], "sha256": timing["state"]["sha256"]}
    bound(root, live_state)
    return Scope(
        selection,
        requests,
        generations,
        statuses,
        implementations,
        sources,
        registry,
        image_id,
        live_state,
        successor,
        cd_review(freeze),
    )


def _mistral_preflight(root: Path, selection: dict[str, Any]) -> Scope:
    keys(selection, {"version", "response_context", "mistral", "runtime"}, "Mistral assessment selection")
    manifest, authority = envelope._context(root, selection["response_context"])
    scope = selection["mistral"]
    keys(scope, {"image_scope", "output_release", "materials"}, "Mistral assessment scope")
    _, generations = mistral_release.verify(root, scope["output_release"], manifest, authority)
    requests = {
        r["request_id"]: r
        for r in manifest["requests"]
        if r["request_id"] in generations and mistral_release.image_scope(r) == scope["image_scope"]
    }
    if not requests:
        raise ValueError("Mistral assessment scope is empty for this allocation")
    implementations, image = mistral_release.assessment_materials(
        root, scope["materials"], manifest, scope["image_scope"]
    )
    evidence = selection["runtime"]
    if evidence["image"] != image["image"] or evidence["qualification"] != image["qualification"]:
        raise ValueError("Mistral assessment requires the exact qualified image for these materials")
    if scope["image_scope"] == "mbpp56-v2":
        selected, sources, registry, image_id = _successor_runtime(root, evidence, requests)
    else:
        selected, sources, registry, image_id = _runtime(
            root, evidence, manifest, requests, mistral_standard=True
        )
    by_task = {row["task_id"]: row for row in selected}
    selected_tasks = {row["task_id"] for row in requests.values()}
    if (
        image_id != image["image_id"]
        or registry != image["registry"]["sha256"]
        or any(
            row != by_task.get(row["task_id"]) for row in implementations if row["task_id"] in selected_tasks
        )
    ):
        raise ValueError("Mistral assessment materials do not match the qualified listings and image")
    return Scope(
        selection=selection | {"shards": authority["review_timing"]["shards"]},
        requests=requests,
        generations={request_id: generations[request_id] for request_id in requests},
        statuses=dict.fromkeys(requests, "completed"),
        implementations=implementations,
        sources=sources,
        registry_sha256=registry,
        image_id=image_id,
        live_state=scope["output_release"],
        successor=False,
        mistral=scope,
    )


def _plan(scope: Scope) -> dict[str, Any]:
    return {
        "version": 4 if scope.mistral is not None else 3,
        "evidence_kind": "heldout",
        "manifest": scope.selection["response_context"]["manifest"],
        "response_context": scope.selection["response_context"],
        "primary_response_context": None,
        "implementations": scope.implementations,
    } | (
        {"mistral": scope.mistral}
        if scope.mistral is not None
        else {"review_timing": scope.selection["review_timing"]}
    )


def _schedule(scope: Scope) -> dict[str, Any]:
    return {
        "version": 1,
        "requests": [
            {
                "request_id": request_id,
                "implementation_sha256s": [_bytes_sha(scope.sources[r["task_id"]][role]) for role in ROLES],
            }
            for request_id, r in scope.requests.items()
        ],
    }


def _admissions(
    root: Path, scope: Scope, existing: list[dict[str, Any]] | None
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Use the reviewed selection only after every attempt passed metadata preflight."""
    context = scope.selection["response_context"]
    prior = _index(existing, "request_id", set(scope.generations)) if existing is not None else None
    if prior is not None and (
        set(prior) != set(scope.generations)
        or any(
            {k: v for k, v in row.items() if k != "admission"} != scope.generations[request_id]
            for request_id, row in prior.items()
        )
    ):
        raise ValueError("prepared retained-generation inventory changed")
    rows: list[dict[str, Any]] = []
    accepted: dict[str, dict[str, Any]] = {}
    for request_id, request in scope.requests.items():
        if request_id not in scope.generations:
            continue
        generation = scope.generations[request_id]
        locator = {k: generation[k] for k in ("directory", "attempt_sha256", "receipt_sha256")}
        sidecar = None
        if scope.statuses[request_id] == "completed":
            bound(root, scope.live_state)
            destination = f"{BASE}/admissions/{request['ordinal']:08d}"
            sidecar = (
                envelope.prepare(root, context, request_id, locator, destination)
                if prior is None
                else prior[request_id]["admission"]
            )
            if sidecar["path"] != f"{destination}/response-admission.json":
                raise ValueError("response admission is outside its original request directory")
            admission = envelope.verify(root, context, request_id, locator, sidecar)
            if admission["disposition"] == "accepted":
                accepted[request_id] = admission
        rows.append(generation | {"admission": sidecar})
    if existing is not None and rows != existing:
        raise ValueError("prepared generation or admission mapping changed")
    return rows, accepted


def _inputs(rows: list[dict[str, Any]], accepted: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {
        "version": 1,
        "inputs": [
            envelope.execution_input(accepted[row["request_id"]], row["admission"])
            for row in rows
            if row["request_id"] in accepted
        ],
    }


def prepare(root: Path, selection_path: str, selection_sha256: str) -> dict[str, str]:
    """Prepare inert assessment artifacts; existing activation records are refused."""
    root = _root(root)
    selection = {"path": selection_path, "sha256": selection_sha256}
    scope = _preflight(root, selection)
    if any(_present(root, path) for path in (BASE, SCHEDULE, INPUTS, APPROVAL)):
        raise ValueError("assessment preparation will not overwrite retained artifacts or gates")
    ordinary(root, "records", directory=True)
    (root / RUNS).mkdir(mode=0o700, exist_ok=True)
    ordinary(root, RUNS, directory=True)
    (root / BASE).mkdir(mode=0o700)
    (root / BASE / "admissions").mkdir(mode=0o700)
    generations, accepted = _admissions(root, scope, None)
    return record(
        root,
        PREPARED,
        {
            "version": 1,
            "selection": selection,
            "plan": record(root, f"{BASE}/plan.json", _plan(scope)),
            "schedule": record(root, SCHEDULE, _schedule(scope)),
            "inputs": record(root, INPUTS, _inputs(generations, accepted)),
            "generations": generations,
        },
    )


def _prepared(root: Path, prepared_sha256: str) -> tuple[dict[str, Any], Scope]:
    value, _ = pinned(root, {"path": PREPARED, "sha256": prepared_sha256})
    keys(value, {"version", "selection", "plan", "schedule", "inputs", "generations"}, "prepared assessment")
    scope = _preflight(root, value["selection"])
    if (
        type(value["version"]) is not int
        or value["version"] != 1
        or value["plan"]["path"] != f"{BASE}/plan.json"
        or value["schedule"]["path"] != SCHEDULE
        or value["inputs"]["path"] != INPUTS
        or pinned(root, value["plan"])[0] != _plan(scope)
        or pinned(root, value["schedule"])[0] != _schedule(scope)
    ):
        raise ValueError("prepared plan, schedule or inputs no longer bind the assessor checkout")
    pinned(root, value["inputs"])
    return value, scope


def _accepted(root: Path, prepared: dict[str, Any], scope: Scope) -> dict[str, dict[str, Any]]:
    rows, accepted = _admissions(root, scope, prepared["generations"])
    if pinned(root, prepared["inputs"])[0] != _inputs(rows, accepted):
        raise ValueError("execution inputs no longer match the reviewed response admissions")
    return accepted


def _execution_scope(
    root: Path, prepared: dict[str, Any], scope: Scope, prepared_sha256: str, execution_sha256: str
) -> dict[str, str]:
    approval, _ = pinned(root, {"path": APPROVAL, "sha256": execution_sha256})
    keys(
        approval,
        {
            "version",
            "purpose",
            "image_manifest_sha256",
            "registry_sha256",
            "research_sha256",
            "schedule_sha256",
            "evidence",
        },
        "reviewed assessment execution authority",
    )
    if (
        type(approval["version"]) is not int
        or approval["version"] != 1
        or approval["purpose"] != "evaluation"
        or type(approval["evidence"]) is not list
        or approval["image_manifest_sha256"] != scope.selection["runtime"]["image"]["sha256"]
        or approval["registry_sha256"] != scope.registry_sha256
        or approval["schedule_sha256"] != prepared["schedule"]["sha256"]
        or {"path": PREPARED, "sha256": prepared_sha256} not in approval["evidence"]
        or scope.selection["response_context"]["authorization"] not in approval["evidence"]
        or scope.selection["runtime"]["qualification"] not in approval["evidence"]
    ):
        raise ValueError("execution authority does not bind this prepared assessment and generation")
    pinned(root, {"path": "config/research.json", "sha256": approval["research_sha256"]})
    pinned(root, prepared["schedule"])
    pinned(root, prepared["inputs"])
    pinned(root, scope.selection["runtime"]["image"])
    for reference in approval["evidence"]:
        pinned(root, reference)
    return {
        "authorization_sha256": execution_sha256,
        "input_index_sha256": prepared["inputs"]["sha256"],
        "registry_sha256": scope.registry_sha256,
    }


def _same_execution(authority: Any, binding: dict[str, str], request_id: str) -> bool:
    return (
        isinstance(authority, dict)
        and authority.get("purpose") == "evaluation"
        and isinstance(authority.get("authorized_request_ids"), list)
        and request_id in authority["authorized_request_ids"]
        and all(authority.get(k) == v for k, v in binding.items())
    )


def execute(root: Path, prepared_sha256: str, reviewed_execution_sha256: str) -> dict[str, str]:
    """Retain actual restricted backend receipts under an independently approved existing gate."""
    root = _root(root)
    prepared, scope = _prepared(root, prepared_sha256)
    binding = _execution_scope(root, prepared, scope, prepared_sha256, reviewed_execution_sha256)
    directory = f"{BASE}/execution"
    if _present(root, directory):
        raise FileExistsError("retained assessment execution already exists")
    accepted = _accepted(root, prepared, scope)
    if not accepted:
        raise ValueError("allocation has no admitted execution inputs")
    (root / directory).mkdir(mode=0o700)
    retained: list[dict[str, Any]] = []
    try:
        for request_id, admission in accepted.items():
            task = scope.requests[request_id]
            _execution_scope(root, prepared, scope, prepared_sha256, reviewed_execution_sha256)
            bound(root, scope.live_state)
            body = _raw(root, admission["body"]["path"], MAX_INPUT_BYTES)
            if _bytes_sha(body) != admission["suite_sha256"]:
                raise ValueError("admitted BODY bytes changed before backend call")
            for role in ROLES:
                _execution_scope(root, prepared, scope, prepared_sha256, reviewed_execution_sha256)
                bound(root, scope.live_state)
                request = ExecutionRequest(body, scope.sources[task["task_id"]][role])
                image, authority = request_backend.authorize(request, "evaluation")
                if image.get("image_id") != scope.image_id or not _same_execution(
                    authority, binding, request_id
                ):
                    raise ValueError("backend authorization does not match the original allocation")
                receipt = request_backend.run_request(request, purpose="evaluation")
                retained.append(
                    {
                        "request_id": request_id,
                        "role": role,
                        "receipt": record(root, f"{directory}/{task['ordinal']:08d}-{role}.json", receipt),
                    }
                )
                outcome = receipt.get("outcome")
                if (
                    receipt.get("complete") is not True
                    or receipt.get("execution_authorized") is not True
                    or receipt.get("image_id") != scope.image_id
                    or not isinstance(outcome, dict)
                    or outcome.get("suite_sha256") != admission["suite_sha256"]
                    or outcome.get("implementation_sha256") != _bytes_sha(request.implementation)
                    or receipt.get("request", {}).get("outcome") != outcome
                    or not _same_execution(receipt.get("authorization"), binding, request_id)
                    or any(
                        receipt.get(part, {}).get(flag) is not True
                        for part in ("request", "probe")
                        for flag in ("boundary_verified", "cleanup_confirmed")
                    )
                ):
                    raise ValueError(
                        "restricted execution did not establish authority, isolation and cleanup"
                    )
    finally:
        result = record(
            root,
            f"{directory}/index.json",
            {"version": 1, "prepared_sha256": prepared_sha256, "execution": binding, "pairs": retained},
        )
    return result


def snapshot(
    root: Path, prepared_sha256: str, review_path: str, reviewed_assessment_sha256: str
) -> dict[str, Any]:
    """Publish a scoring handoff only from independently reviewed receipt/attribution evidence."""
    root = _root(root)
    prepared, scope = _prepared(root, prepared_sha256)
    review, _ = pinned(root, {"path": review_path, "sha256": reviewed_assessment_sha256})
    keys(review, {"version", "prepared_sha256", "receipt_index", "assessments"}, "reviewed assessment index")
    if (
        type(review["version"]) is not int
        or review["version"] != 1
        or review["prepared_sha256"] != prepared_sha256
    ):
        raise ValueError("reviewed assessment index differs from preparation")
    accepted = _accepted(root, prepared, scope)
    assessments = _index(review["assessments"], "request_id", set(accepted))
    execution: dict[str, dict[str, str]] | None = None
    binding: dict[str, str] | None = None
    if assessments or review["receipt_index"] is not None:
        receipt_ref = review["receipt_index"]
        if not isinstance(receipt_ref, dict) or receipt_ref.get("path") != f"{BASE}/execution/index.json":
            raise ValueError("assessment requires its original restricted execution receipt index")
        receipts, _ = pinned(root, receipt_ref)
        keys(
            receipts, {"version", "prepared_sha256", "execution", "pairs"}, "retained execution receipt index"
        )
        if (
            type(receipts["version"]) is not int
            or receipts["version"] != 1
            or receipts["prepared_sha256"] != prepared_sha256
        ):
            raise ValueError("restricted execution receipts differ from preparation")
        execution_sha = receipts["execution"]["authorization_sha256"]
        binding = _execution_scope(root, prepared, scope, prepared_sha256, execution_sha)
        if receipts["execution"] != binding:
            raise ValueError("retained execution receipt index belongs to another gate")
        locators = {}
        for row in receipts["pairs"]:
            keys(row, {"request_id", "role", "receipt"}, "retained receipt row")
            request_id, role = row["request_id"], row["role"]
            if request_id not in accepted or role not in ROLES or (request_id, role) in locators:
                raise ValueError("duplicate or foreign restricted execution receipt")
            locators[request_id, role] = row["receipt"]
        for request_id, row in assessments.items():
            value, _ = pinned(root, row["artifact"])
            if any(
                value[role] is not None and value[role] != locators.get((request_id, role)) for role in ROLES
            ):
                raise ValueError("assessment references a receipt outside the original execution")
        execution = {
            "authorization": {"path": APPROVAL, "sha256": execution_sha},
            "inputs": prepared["inputs"],
        }

    value = {
        "version": 1,
        "plan_sha256": prepared["plan"]["sha256"],
        "generations": prepared["generations"],
        "assessments": review["assessments"],
    }
    with tempfile.TemporaryDirectory(prefix=".snapshot-", dir=root / BASE) as directory:
        reference = record(root, f"{Path(directory).relative_to(root).as_posix()}/snapshot.json", value)
        collect(
            root,
            prepared["plan"]["path"],
            prepared["plan"]["sha256"],
            reference["path"],
            reference["sha256"],
            primary_ab_only=not scope.cd and scope.mistral is None,
            primary_successor=scope.successor,
            primary_cd_only=scope.cd,
            execution_bindings=binding,
        )
    return {
        "shards": scope.selection["shards"],
        "plan": prepared["plan"],
        "snapshot": record(root, f"{BASE}/snapshot.json", value),
        "execution": execution,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="action", required=True)
    build = commands.add_parser("prepare")
    build.add_argument("selection")
    build.add_argument("reviewed_selection_sha256")
    image = commands.add_parser("prepare-successor-image")
    image.add_argument("destination", type=Path)
    run = commands.add_parser("execute")
    run.add_argument("prepared_sha256")
    run.add_argument("reviewed_execution_sha256")
    handoff = commands.add_parser("snapshot")
    handoff.add_argument("prepared_sha256")
    handoff.add_argument("review")
    handoff.add_argument("reviewed_assessment_sha256")
    args = parser.parse_args()
    if args.action == "prepare":
        result = prepare(args.root, args.selection, args.reviewed_selection_sha256)
    elif args.action == "prepare-successor-image":
        result = prepare_successor_image(args.root, args.destination)
    elif args.action == "execute":
        result = execute(args.root, args.prepared_sha256, args.reviewed_execution_sha256)
    else:
        result = snapshot(args.root, args.prepared_sha256, args.review, args.reviewed_assessment_sha256)
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
