"""Reviewed-record admission and immutable, single-attempt offline output capture."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

from .manifest import canonical, digest, keys, manifest_digest, sha_text

LIMIT = 4 * 1024 * 1024
MANIFEST_LIMIT = 128 * 1024 * 1024
GATES = {"pilot": "records/pilot", "evaluation": "config/freeze"}


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate JSON field")
        value[key] = item
    return value


def read_record(root: Path, relative: str, *, limit: int = LIMIT) -> tuple[Any, str]:
    parts = PurePosixPath(relative)
    if parts.is_absolute() or ".." in parts.parts or not parts.parts:
        raise ValueError("record path escapes repository")
    path = root / relative
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("record must be an ordinary repository file")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("record size bound")
    return json.loads(raw, object_pairs_hook=unique_object), hashlib.sha256(raw).hexdigest()


def authorize(root: Path, purpose: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Hashes bind reviewed records, not human identity; activation is a lead action.

    No activation records are shipped. T006/T013 must validate data with the
    default approval gate or the prospectively frozen human-review timing policy,
    review all inputs and publish these records beforehand.
    A completed preflight task or a no-go record cannot activate generation.
    """
    if purpose not in GATES:
        raise ValueError("unknown generation purpose")
    return _authorize_records(root, purpose, GATES[purpose], manifest_digest)


def _authorize_records(
    root: Path,
    purpose: str,
    gate: str,
    identify: Callable[[Any], str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Shared reviewed-record checks; callers fix their gate and strict validator."""
    if purpose not in GATES:
        raise ValueError("unknown generation purpose")
    approval, approval_sha = read_record(root, f"{gate}/generation-authorization.json")
    keys(approval, {"version", "purpose", "manifest_sha256", "research_sha256", "evidence"}, "authorization")
    if type(approval["version"]) is not int or approval["version"] != 1 or approval["purpose"] != purpose:
        raise ValueError("authorization version/purpose mismatch")
    research, research_sha = read_record(root, "config/research.json")
    if research_sha != approval["research_sha256"]:
        raise ValueError("research configuration changed")
    if purpose == "evaluation" and research.get("evaluation_enabled") is not True:
        raise ValueError("evaluation is not frozen and enabled")
    manifest, file_sha = read_record(root, f"{gate}/generation-manifest.json", limit=MANIFEST_LIMIT)
    identity = identify(manifest)
    if file_sha != approval["manifest_sha256"] or manifest["purpose"] != purpose:
        raise ValueError("frozen generation manifest mismatch")
    primary = research["primary"]
    if (
        primary["seeds"] != [11, 22, 33]
        or primary["temperature"] != manifest["settings"]["temperature"]
        or primary["top_p"] != manifest["settings"]["top_p"]
        or primary["max_output_tokens"] != manifest["settings"]["max_tokens"]
        or primary["max_context_tokens"] != manifest["settings"]["max_context_tokens"]
        or primary["dtype"] != "bfloat16"
        or primary["quantization"] is not None
    ):
        raise ValueError("research settings differ from generation contract")
    models, models_sha = read_record(root, "config/models.json")
    model = manifest["model"]
    if models["approved_models"].get(model["id"]) != model["revision"]:
        raise ValueError("unapproved model checkpoint")
    references = approval["evidence"]
    if type(references) is not list or len(references) < 2:
        raise ValueError("reviewed preflight and human/run evidence required")
    from .mistral_replication import COMPARATOR, NATIVE_REVIEW
    from .mistral_replication import GATE as MISTRAL_GATE

    seen = set()
    preflights = []
    timing = []
    for ref in references:
        keys(ref, {"path", "sha256"}, "evidence reference")
        if type(ref["path"]) is not str or not ref["path"].startswith(("records/", "config/freeze/")):
            raise ValueError("evidence outside fixed record scopes")
        if ref["path"] in seen:
            raise ValueError("duplicate evidence reference")
        seen.add(ref["path"])
        large_review = gate == MISTRAL_GATE and ref["path"] in {COMPARATOR, NATIVE_REVIEW}
        evidence, evidence_sha = read_record(
            root, ref["path"], limit=MANIFEST_LIMIT if large_review else LIMIT
        )
        if evidence_sha != ref["sha256"]:
            raise ValueError("reviewed evidence changed")
        if type(evidence) is dict and evidence.get("evidence_type") == "compute_preflight":
            preflights.append(evidence)
        if type(evidence) is dict and evidence.get("evidence_type") == "review_timing_freeze":
            timing.append(ref)
    if len(preflights) != 1 or preflights[0].get("launch_authorized") is not True:
        raise ValueError("exactly one reviewed affirmative compute preflight required")
    from ..data.review_timing import AUTOMATED_RUN_PREFIX, CD_PROPOSAL, automated, cd_review
    from .primary_successor import CD_RUN_ID, CD_SUCCESSOR_SHA256, PARENT_MANIFEST_FILE_SHA256, PARENT_RUN_ID
    from .primary_successor import RUN_ID as SUCCESSOR_RUN_ID

    successor = manifest["run_id"] in {SUCCESSOR_RUN_ID, CD_RUN_ID}
    automated_run = successor or manifest["run_id"].startswith(AUTOMATED_RUN_PREFIX)
    if successor and gate != GATES["evaluation"]:
        raise ValueError("Mbpp/56 successor requires its owned primary evaluation gate")
    if automated_run and len(timing) != 1:
        raise ValueError("registered prospective run requires its automated-review freeze")
    timing_authority: dict[str, Any] = {}
    if timing:
        from .review_timing import automated_batches, bound, released_batch, verify

        if len(timing) != 1:
            raise ValueError("exactly one prospective review timing freeze required")
        freeze = bound(root, timing[0])
        if (successor or automated(freeze)) != automated_run:
            raise ValueError("automation is reserved for its registered prospective run")
        statuses, _ = verify(root, manifest, timing[0])
        timing_authority = {"review_timing": {"freeze": timing[0]}}
        if cd_review(freeze):
            from .response_envelope import _validate_policy

            if preflights[0].get("task") != "T078" or preflights[0].get("scope_sha256") != CD_PROPOSAL:
                raise ValueError("C/D requires its own affirmative T078 compute preflight")
            target = manifest["run_id"]
            if {PARENT_RUN_ID: PARENT_MANIFEST_FILE_SHA256, CD_RUN_ID: CD_SUCCESSOR_SHA256}.get(
                target
            ) != file_sha:
                raise ValueError("C/D authorization requires exact immutable manifest bytes")
            policy = next((ref for ref in references if ref["path"] == f"{gate}/response-policy.json"), None)
            if policy is None:
                raise ValueError("C/D requires a directly bound response policy")
            _validate_policy(
                bound(root, policy), {"path": f"{gate}/generation-manifest.json", "sha256": file_sha}
            )
            records = freeze if target == CD_RUN_ID else freeze["frozen"]
            cd_owner = bound(root, records["cd_approval"])
            timing_authority.update(
                cd_budget=cd_owner["budget"], cd_pace_preflight=cd_owner["pace_preflight"]
            )
        if automated_run:
            from .secondary import PRIMARY_EXCLUSION_EVIDENCE, PRIMARY_EXCLUSION_PATH

            exclusion_ref = next((ref for ref in references if ref["path"] == PRIMARY_EXCLUSION_PATH), None)
            if exclusion_ref is None or bound(root, exclusion_ref) != {
                "version": 1,
                "evidence_type": PRIMARY_EXCLUSION_EVIDENCE,
                "run_id": manifest["run_id"],
                "manifest_sha256": identity,
            }:
                raise ValueError("automated primary generation requires exact panel reuse exclusion")
            runtime = next(
                (ref for ref in references if ref["path"] == "config/freeze/evaluation-runtime.json"), None
            )
            if runtime is None:
                raise ValueError("automated review requires an exact reviewed allocation")
            allocation = bound(root, runtime)
            batches = automated_batches(freeze, manifest, root=root)
            if (
                type(allocation) is not dict
                or allocation.get("route") != "primary"
                or allocation.get("approved") is not True
                or not released_batch(manifest, batches, allocation.get("shards"), statuses)
            ):
                raise ValueError("selected automated-review batch has unresolved material evidence")
            timing_authority["review_timing"]["shards"] = allocation["shards"]
            if cd_review(freeze):
                timing_authority["cd_allocation"] = (
                    8 if manifest["run_id"] == CD_RUN_ID else batches.index(allocation["shards"]) + 1
                )
        elif "invalidated" in statuses.values():
            raise ValueError("critical finding stops all remaining affected task-version calls")
    return manifest, {
        **timing_authority,
        "authorization_sha256": approval_sha,
        "manifest_file_sha256": file_sha,
        "manifest_sha256": identity,
        "research_sha256": research_sha,
        "models_sha256": models_sha,
        "evidence": references,
    }


@dataclass(frozen=True)
class GenerationInput:
    """Only this fresh prompt and settings cross into the inference backend."""

    request_id: str
    prompt: str
    prompt_token_ids: tuple[int, ...]
    messages: tuple[tuple[str, str], ...]
    seed: int
    temperature: float
    top_p: float
    max_tokens: int


@dataclass(frozen=True)
class BackendOutput:
    text: str
    token_ids: tuple[int, ...]
    finish_reason: str | None
    stop_reason: str | int | None


class BackendContractError(ValueError):
    """A backend returned data that must survive a failed contract check."""

    def __init__(self, message: str, returned: dict[str, Any]) -> None:
        super().__init__(message)
        self.returned = returned


class Backend(Protocol):
    def generate(self, request: GenerationInput) -> BackendOutput: ...


def sync_directory(path: Path) -> None:
    directory = os.open(path, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def write_once(path: Path, raw: bytes) -> None:
    """Atomic publication without replacing existing evidence, then directory fsync."""
    fd, temporary = tempfile.mkstemp(prefix=".publishing-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path, follow_symlinks=False)
        sync_directory(path.parent)
    finally:
        os.unlink(temporary)


def completed(
    directory: Path,
    request: dict[str, Any],
    manifest_sha: str,
    *,
    receipt_sha256: str | None = None,
) -> dict[str, Any]:
    """Interrupted or modified artifacts never cause automatic regeneration."""
    receipt, receipt_sha = read_record(directory, "receipt.json")
    if receipt_sha256 is not None and receipt_sha != receipt_sha256:
        raise ValueError("reviewed source receipt changed")
    attempt, _ = read_record(directory, "attempt.json")
    if (
        attempt.get("request") != request
        or attempt.get("authority", {}).get("manifest_sha256") != manifest_sha
    ):
        raise ValueError("saved attempt differs from frozen input")
    if receipt.get("request_sha256") != digest(request) or receipt.get("manifest_sha256") != manifest_sha:
        raise ValueError("saved request belongs to different manifest/input")
    if receipt.get("request_id") != request["request_id"] or receipt.get("status") not in {
        "completed",
        "infrastructure_error",
    }:
        raise ValueError("invalid retained receipt")
    raw, raw_sha = read_record(directory, "backend-output.json")
    if receipt.get("backend_output_sha256") != raw_sha:
        raise ValueError("backend output changed")
    if receipt["status"] == "completed":
        suite = directory / "suite.py"
        if suite.is_symlink() or not suite.is_file():
            raise ValueError("missing ordinary raw suite artifact")
        source = suite.read_bytes()
        if (
            hashlib.sha256(source).hexdigest() != receipt.get("suite_sha256")
            or source != raw["text"].encode()
        ):
            raise ValueError("raw suite changed")
    return receipt


def run_shard(
    root: Path,
    *,
    purpose: str,
    shard: int,
    backend_factory: Callable[[dict[str, Any]], Backend],
) -> list[dict[str, Any]]:
    """One authorized shard; completion replay does not invoke the backend again.

    The trusted run driver owns the separately enforced Slurm GPU/wall-time budget,
    local cached model construction and exact environment verification. The factory
    is not called before current reviewed-record checks pass. An unresolved attempt
    stops replay; failed attempts are retained and are never retried for quality.
    """

    def admit() -> tuple[dict[str, Any], dict[str, Any], dict[int, dict[str, Any]]]:
        manifest, authority = authorize(root, purpose)
        return manifest, authority, {}

    return _run_shard(root, purpose, shard, backend_factory, admit, "generations")


def _run_shard(
    root: Path,
    purpose: str,
    shard: int,
    backend_factory: Callable[[dict[str, Any]], Backend],
    admit: Callable[[], tuple[dict[str, Any], dict[str, Any], dict[int, dict[str, Any]]]],
    collection: str,
) -> list[dict[str, Any]]:
    """Shared durable writer; admission supplies verified, artifact-free reused cells."""
    manifest, authority, reused = admit()
    if type(shard) is not int or shard < 0:
        raise ValueError("invalid shard")
    timing = authority.get("review_timing", {})
    if "shards" in timing and shard not in timing["shards"]:
        raise ValueError("shard outside the reviewed automated allocation")
    requests = [row for row in manifest["requests"] if row["shard"] == shard]
    if not requests:
        raise ValueError("shard absent from manifest")
    identity = authority["manifest_sha256"]
    output_scope = "records/pilot" if purpose == "pilot" else "records/runs"
    output = root / output_scope / collection / identity
    # Check each component before creating anything; no write through an existing
    # symlink, even if it points back into the checkout.
    cursor = root
    for part in output.relative_to(root).parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ValueError("symlinked output directory")
        cursor.mkdir(exist_ok=True)
        sync_directory(cursor.parent)
    lock_path = output / ".writer.lock"
    if lock_path.is_symlink():
        raise ValueError("symlinked output lock")
    with lock_path.open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        retained: dict[int, dict[str, Any]] = dict(reused)
        for request in requests:
            directory = output / f"{request['ordinal']:08d}"
            if directory.exists():
                if request["ordinal"] in reused:
                    raise ValueError("reused cell must not have a new generation attempt")
                if directory.is_symlink():
                    raise ValueError("symlinked attempt")
                retained[request["ordinal"]] = completed(directory, request, identity)
        backend: Backend | None = None
        results = []
        for request in requests:
            ordinal = request["ordinal"]
            if ordinal in retained:
                receipt = retained[ordinal]
            else:
                # Recheck activation immediately before a new effect, including retries.
                current_manifest, current, current_reused = admit()
                if current != authority or current_manifest != manifest or current_reused != reused:
                    raise ValueError("authorization changed during shard")
                directory = output / f"{ordinal:08d}"
                directory.mkdir()
                sync_directory(output)
                attempt = {"request": request, "authority": authority, "started_at_unix": time.time()}
                write_once(directory / "attempt.json", canonical(attempt))
                started = time.monotonic()
                suite_sha: str | None = None
                status = "infrastructure_error"
                try:
                    if backend is None:
                        backend = backend_factory(manifest["model"].copy())
                    settings = manifest["settings"]
                    value = backend.generate(
                        GenerationInput(
                            request["request_id"],
                            request["prompt"],
                            tuple(request["prompt_token_ids"]),
                            tuple((m["role"], m["content"]) for m in request["messages"]),
                            request["seed"],
                            settings["temperature"],
                            settings["top_p"],
                            settings["max_tokens"],
                        )
                    )
                    raw: dict[str, Any] = {
                        "text": value.text,
                        "token_ids": list(value.token_ids),
                        "finish_reason": value.finish_reason,
                        "stop_reason": value.stop_reason,
                    }
                    # Preserve raw model output before interpreting validity. Empty or
                    # malformed test text is still a completed generation, never repaired.
                    write_once(directory / "backend-output.json", canonical(raw))
                    if (
                        type(value.text) is not str
                        or any(type(v) is not int or v < 0 for v in value.token_ids)
                        or len(value.token_ids) > settings["max_tokens"]
                    ):
                        raise ValueError("invalid backend output contract")
                    source = value.text.encode()
                    write_once(directory / "suite.py", source)
                    suite_sha = sha_text(value.text)
                    status = "completed"
                except Exception as exc:
                    if not (directory / "backend-output.json").exists():
                        failure_output: dict[str, Any] = {
                            "error_type": type(exc).__name__,
                            "message": str(exc),
                        }
                        if isinstance(exc, BackendContractError):
                            failure_output["returned"] = exc.returned
                        write_once(
                            directory / "backend-output.json",
                            canonical(failure_output),
                        )
                    write_once(
                        directory / "failure.json",
                        canonical({"error_type": type(exc).__name__, "message": str(exc)}),
                    )
                _, raw_sha = read_record(directory, "backend-output.json")
                receipt = {
                    "version": 1,
                    "request_id": request["request_id"],
                    "request_sha256": digest(request),
                    "manifest_sha256": identity,
                    "status": status,
                    "suite_sha256": suite_sha,
                    "backend_output_sha256": raw_sha,
                    "elapsed_seconds": time.monotonic() - started,
                }
                write_once(directory / "receipt.json", canonical(receipt))
            results.append(receipt)
            if receipt["status"] == "infrastructure_error":
                break
        return results
