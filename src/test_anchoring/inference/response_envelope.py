"""Prospective, host-only byte admission; never parse or execute supplied Python.

External lead review must establish approval and pre-output freeze provenance.
Hashes bind original records, not human identities or trustworthy timestamps.
"""

from __future__ import annotations

import hashlib
import json
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import Any
from zipfile import BadZipFile, ZipFile

from .adapter import LIMIT, MANIFEST_LIMIT, _authorize_records, completed, unique_object, write_once
from .manifest import canonical, digest, keys, manifest_digest, sha
from .primary_successor import PARENT_MANIFEST_FILE_SHA256, PARENT_RUN_ID, PARENT_SCOPE_SHA256
from .secondary import (
    GATE,
    _primary_reuse,
    _reject_excluded_primary,
    _reject_recorded_primary_exclusion,
    _verify_fresh_human_approval,
    _verify_primary_exclusion,
    secondary_manifest_digest,
)

POLICY = "raw-or-single-fence-v1"
# Public approved proposal digest, independently checked in T052; not a credential.
PROPOSAL = "adf18198ef6a9828e264086c605631db988598899f739c37a8a6c3c9513865fb"  # pragma: allowlist secret
RAW_LIMIT = 131_072  # Existing execution input byte bound, applied BEFORE extraction.
CAMPAIGN_OWNER_SHA256 = (
    "657b6b88ab0525fb6b9d5a42e17f5d10cd9f6b4e871dee0d48585b07a7f7c172"  # pragma: allowlist secret
)
CAMPAIGN_PREFLIGHT = "records/freeze/campaign-compute-preflight.json"
CAMPAIGN_OWNER = "records/freeze/campaign-owner-approval.json"
CAMPAIGN_PROVENANCE = "records/runs/campaign-provenance"


def ordinary(root: Path, name: str, *, directory: bool = False) -> Path:
    """Resolve only normalized relative paths with no symlink components."""
    if type(name) is not str:
        raise ValueError("artifact path must be text")
    relative = PurePosixPath(name)
    if relative.is_absolute() or not relative.parts or any(p in {"", ".", ".."} for p in name.split("/")):
        raise ValueError("artifact path must be normalized and relative")
    path = root
    if path.is_symlink():
        raise ValueError("symlinked root")
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError("symlinked artifact")
    if not (path.is_dir() if directory else path.is_file()):
        raise ValueError("missing ordinary artifact")
    return path


def pinned(root: Path, ref: Any, *, limit: int = LIMIT) -> Any:
    keys(ref, {"path", "sha256"}, "artifact reference")
    sha(ref["sha256"])
    path = ordinary(root, ref["path"])
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit or hashlib.sha256(raw).hexdigest() != ref["sha256"]:
        raise ValueError("artifact size/hash mismatch")
    return json.loads(raw, object_pairs_hook=unique_object, parse_constant=_nonfinite)


def _nonfinite(value: str) -> None:
    raise ValueError(f"nonfinite JSON: {value}")


def extract(raw: bytes) -> dict[str, Any]:
    """Return byte offsets/form/disposition only; accepted does not mean valid Python."""
    if type(raw) is not bytes:
        raise ValueError("immutable bytes required")
    result: dict[str, Any] = {
        "form": "rejected",
        "disposition": "rejected",
        "reason": "over_limit" if len(raw) > RAW_LIMIT else "malformed",
        "start": None,
        "end": None,
    }
    if len(raw) > RAW_LIMIT:
        return result
    pieces = raw.split(b"\n")
    lines = [piece + b"\n" for piece in pieces[:-1]]
    if pieces[-1]:
        lines.append(pieces[-1])
    # A later marker never selects a preferred block. Prefix prose and raw
    # docstrings/comments pass unchanged to the existing grammar gate.
    candidate = raw.removeprefix(b"\xef\xbb\xbf").lstrip(b" \t\r\n").startswith(b"```")
    if not candidate:
        return dict(form="raw", disposition="accepted", reason=None, start=0, end=len(raw))
    candidates = [line.rstrip(b"\r\n").lstrip(b" \t") for line in lines]
    if not lines or lines[0] not in {b"```python\n", b"```python\r\n", b"```\n", b"```\r\n"}:
        return result
    if len(lines) < 2 or lines[-1] not in {b"```", b"```\n", b"```\r\n"}:
        return result
    if any(line.startswith(b"```") for line in candidates[1:-1]):
        return result
    return dict(
        form="python_fence" if lines[0].startswith(b"```python") else "unlabelled_fence",
        disposition="accepted",
        reason=None,
        start=len(lines[0]),
        end=len(raw) - len(lines[-1]),
    )


def _validate_policy(policy: Any, manifest_ref: dict[str, str]) -> None:
    keys(
        policy,
        {"version", "evidence_type", "policy_id", "proposal_sha256", "manifest", "scope"},
        "response policy",
    )
    if (
        type(policy["version"]) is not int
        or policy["version"] != 1
        or policy["evidence_type"] != "response_policy_freeze"
        or policy["policy_id"] != POLICY
        or policy["proposal_sha256"] != PROPOSAL
        or policy["manifest"] != manifest_ref
        or policy["scope"] != "all_requests_conditions_seeds_models"
    ):
        raise ValueError("incompatible run-global response policy")


def _verify_original_campaign_policy(root: Path, context: Any, evidence: Any) -> None:
    """Recover the indirect pre-output binding without editing generation authority."""
    refs = {ref["path"]: ref for ref in evidence}
    owner_ref = {"path": CAMPAIGN_OWNER, "sha256": CAMPAIGN_OWNER_SHA256}
    if CAMPAIGN_PREFLIGHT not in refs or refs.get(CAMPAIGN_OWNER) != owner_ref:
        raise ValueError("exact original campaign approval evidence required")
    preflight = pinned(root, refs[CAMPAIGN_PREFLIGHT])
    owner = pinned(root, owner_ref)
    if (
        preflight.get("owner_approval_sha256") != CAMPAIGN_OWNER_SHA256
        or preflight.get("approval_proposal_sha256") != PARENT_SCOPE_SHA256
        or owner.get("approved") is not True
        or owner.get("proposal_sha256") != PARENT_SCOPE_SHA256
        or any(record.get("run_id") != PARENT_RUN_ID for record in (preflight, owner))
        or context["manifest"]["sha256"] != PARENT_MANIFEST_FILE_SHA256
        or context["policy"]["path"] != "config/freeze/response-policy.json"
    ):
        raise ValueError("original campaign approval does not bind this manifest and policy")
    proposal = pinned(
        root, {"path": f"{CAMPAIGN_PROVENANCE}/approval-proposal.json", "sha256": PARENT_SCOPE_SHA256}
    )
    if (
        proposal.get("run_id") != PARENT_RUN_ID
        or proposal.get("manifest", {}).get("file_sha256") != PARENT_MANIFEST_FILE_SHA256
    ):
        raise ValueError("original campaign proposal differs from the frozen manifest")
    archive_path = ordinary(root, f"{CAMPAIGN_PROVENANCE}/technical-freeze.zip")
    with archive_path.open("rb") as stream:
        archive = stream.read(LIMIT + 1)
    if (
        len(archive) > LIMIT
        or hashlib.sha256(archive).hexdigest() != proposal["technical_freeze_archive_sha256"]
    ):
        raise ValueError("original campaign technical freeze changed")
    try:
        with ZipFile(BytesIO(archive)) as bundle:
            name = context["policy"]["path"]
            members = [member for member in bundle.infolist() if member.filename == name]
            if len(members) != 1 or members[0].file_size > LIMIT:
                raise ValueError("original campaign policy member is missing or ambiguous")
            archived_policy = bundle.read(members[0])
    except BadZipFile as error:
        raise ValueError("invalid original campaign technical freeze") from error
    if hashlib.sha256(archived_policy).hexdigest() != context["policy"]["sha256"]:
        raise ValueError("response policy differs from pre-output campaign archive")


def _context(root: Path, context: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    keys(context, {"manifest", "policy", "authorization"}, "response context")
    manifest = pinned(root, context["manifest"], limit=MANIFEST_LIMIT)
    policy = pinned(root, context["policy"])
    _validate_policy(policy, context["manifest"])
    approval = pinned(root, context["authorization"])
    gate = str(PurePosixPath(context["authorization"]["path"]).parent)
    if (
        context["authorization"]["path"] != f"{gate}/generation-authorization.json"
        or context["manifest"]["path"] != f"{gate}/generation-manifest.json"
    ):
        raise ValueError("original generation gate required")
    from . import mistral_replication, one_block_pilot

    mistral = manifest["run_id"] == mistral_replication.RUN_ID
    if mistral != (gate == mistral_replication.GATE):
        raise ValueError("Mistral response must use its distinct generation authorization")
    # Only the two exact native evidence inputs may exceed the ordinary bound.
    for ref in approval["evidence"]:
        large_native = mistral and ref["path"] in {
            mistral_replication.COMPARATOR,
            mistral_replication.NATIVE_REVIEW,
        }
        pinned(root, ref, limit=MANIFEST_LIMIT if large_native else LIMIT)
    for name in ("config/research.json", "config/models.json"):
        ordinary(root, name)
    one_block = manifest["run_id"] == one_block_pilot.RUN_ID
    if one_block != (gate == one_block_pilot.GATE):
        raise ValueError("Mbpp/135 response must use its distinct generation authorization")
    if one_block:
        verified, authority = one_block_pilot.authorize_once(root)
    elif mistral:
        verified, authority = mistral_replication.authorize(root)
    else:
        identify = secondary_manifest_digest if "method_id" in manifest else manifest_digest
        verified, authority = _authorize_records(root, manifest["purpose"], gate, identify)
    if verified != manifest or authority["authorization_sha256"] != context["authorization"]["sha256"]:
        raise ValueError("original authorization changed")
    if "cd_budget" in authority:
        cd_policy = next(
            (ref for ref in approval["evidence"] if ref["path"] == f"{gate}/response-policy.json"), None
        )
        if context["policy"] != cd_policy:
            raise ValueError("C/D response context must bind the canonical allocation policy")
    if mistral:
        policy = next(
            (ref for ref in approval["evidence"] if ref["path"] == mistral_replication.POLICY), None
        )
        if context["policy"] != policy:
            raise ValueError("Mistral response context must bind the original allocation policy")
    if context["policy"] not in approval["evidence"]:
        if manifest["run_id"] != PARENT_RUN_ID or gate != "config/freeze" or "method_id" in manifest:
            raise ValueError("policy absent from original generation authorization")
        _verify_original_campaign_policy(root, context, approval["evidence"])
    if "method_id" in manifest and not one_block:
        if manifest["version"] == 2:
            if gate != GATE:
                raise ValueError("fresh panel response must use its separate generation gate")
            _verify_fresh_human_approval(root, authority)
            _verify_primary_exclusion(root, manifest, authority)
        else:
            reference = {k: manifest["primary_manifest"][k] for k in ("path", "sha256")}
            primary = pinned(root, reference, limit=MANIFEST_LIMIT)
            _reject_recorded_primary_exclusion(root, primary, reference["sha256"])
            _primary_reuse(manifest, primary)
    return manifest, authority


def _derive(
    root: Path,
    context: Any,
    request_id: str,
    generation: Any,
    body_path: str,
    source_context: Any = None,
) -> tuple[dict[str, Any], bytes | None]:
    manifest, authority = _context(root, context)
    requests = {r["request_id"]: r for r in manifest["requests"]}
    if request_id not in requests:
        raise ValueError("foreign logical request")
    request = requests[request_id]
    if ("cd_budget" in authority or "mistral_owner" in authority) and (
        request["shard"] not in authority["review_timing"]["shards"]
    ):
        raise ValueError("response request is outside the reviewed allocation")
    source = request
    original_context = context
    if request.get("reuse") is not None:
        if source_context is None:
            raise ValueError("original primary prospective policy required")
        primary, authority = _context(root, source_context)
        _reject_excluded_primary(authority)
        if {k: manifest["primary_manifest"][k] for k in ("path", "sha256")} != source_context["manifest"]:
            raise ValueError("primary manifest reference mismatch")
        _primary_reuse(manifest, primary)
        source = primary["requests"][request["reuse"]["ordinal"]]
        original_context = source_context
    elif source_context is not None:
        raise ValueError("unexpected source context")
    keys(generation, {"directory", "receipt_sha256", "attempt_sha256"}, "original generation")
    directory = ordinary(root, generation["directory"], directory=True)
    attempt_ref = {"path": f"{generation['directory']}/attempt.json", "sha256": generation["attempt_sha256"]}
    attempt = pinned(root, attempt_ref)
    if attempt.get("authority") != authority:
        raise ValueError("original attempt authority differs from complete authorization")
    receipt_ref = {"path": f"{generation['directory']}/receipt.json", "sha256": generation["receipt_sha256"]}
    pinned(root, receipt_ref)
    output_path = ordinary(root, f"{generation['directory']}/backend-output.json")
    if output_path.stat().st_size > LIMIT:
        raise ValueError("backend output size bound")
    suite_path = ordinary(root, f"{generation['directory']}/suite.py")
    if suite_path.stat().st_size > LIMIT:
        raise ValueError("raw suite size bound")
    receipt = completed(
        directory, source, authority["manifest_sha256"], receipt_sha256=generation["receipt_sha256"]
    )
    if receipt["status"] != "completed":
        raise ValueError("no completed raw response")
    raw = suite_path.read_bytes()
    extraction = extract(raw)
    body = raw[extraction["start"] : extraction["end"]] if extraction["disposition"] == "accepted" else None
    result = {
        "version": 1,
        "evidence_type": "DERIVED_response_admission",
        "extractor": POLICY,
        "request_id": request_id,
        "raw_generation_request_id": source["request_id"],
        "context": context,
        "source_context": source_context,
        "generation": generation,
        "original_attempt": attempt_ref,
        "original_receipt": receipt_ref,
        "raw_suite": {"path": f"{generation['directory']}/suite.py", "sha256": receipt["suite_sha256"]},
        "backend_output": {
            "path": f"{generation['directory']}/backend-output.json",
            "sha256": receipt["backend_output_sha256"],
        },
        "original_authorization": original_context["authorization"],
        "manifest_sha256": digest(manifest),
        "raw_bytes": len(raw),
        **extraction,
        "suite_sha256": hashlib.sha256(body).hexdigest() if body is not None else None,
        "body": {"path": body_path, "sha256": hashlib.sha256(body).hexdigest()} if body is not None else None,
    }
    return result, body


def prepare(
    root: Path,
    context: Any,
    request_id: str,
    generation: Any,
    destination: str,
    *,
    source_context: Any = None,
) -> dict[str, Any]:
    """Publish an inert write-once directory; partial publication requires review.

    Returns a pinned sidecar, not execution authority. Never retries/repairs an
    existing destination. A lead decision must review the entire prepared index.
    """
    parent = str(PurePosixPath(destination).parent)
    ordinary(root, parent, directory=True) if parent != "." else None
    # Validate final component too, before any mkdir or publication.
    if (
        type(destination) is not str
        or any(p in {"", ".", ".."} for p in destination.split("/"))
        or PurePosixPath(destination).is_absolute()
    ):
        raise ValueError("normalized destination required")
    if PurePosixPath(destination).is_relative_to(PurePosixPath(generation["directory"])):
        raise ValueError("derived artifacts must be outside original generation")
    sidecar, body = _derive(
        root, context, request_id, generation, f"{destination}/executable-body.py", source_context
    )
    target = root / destination
    target.mkdir()  # exclusive reservation; even interrupted publication cannot overwrite
    if body is not None:
        write_once(target / "executable-body.py", body)
    raw = canonical(sidecar)
    write_once(target / "response-admission.json", raw)
    return {"path": f"{destination}/response-admission.json", "sha256": hashlib.sha256(raw).hexdigest()}


def verify(
    root: Path,
    context: Any,
    request_id: str,
    generation: Any,
    admission: Any,
    *,
    source_context: Any = None,
) -> dict[str, Any]:
    """Independently recompute the full original-to-derived chain, read-only."""
    actual = pinned(root, admission)
    destination = str(PurePosixPath(admission["path"]).parent)
    if PurePosixPath(destination).is_relative_to(PurePosixPath(generation["directory"])):
        raise ValueError("derived artifacts must be outside original generation")
    if admission["path"] != f"{destination}/response-admission.json":
        raise ValueError("noncanonical sidecar path")
    expected, body = _derive(
        root, context, request_id, generation, f"{destination}/executable-body.py", source_context
    )
    if actual != expected:
        raise ValueError("derived admission differs from original bytes/authority")
    directory = ordinary(root, destination, directory=True)
    if {p.name for p in directory.iterdir()} != (
        {"response-admission.json", "executable-body.py"} if body is not None else {"response-admission.json"}
    ):
        raise ValueError("partial or unexpected derived artifacts")
    if body is not None:
        path = ordinary(root, expected["body"]["path"])
        with path.open("rb") as stream:
            if stream.read(RAW_LIMIT + 1) != body:
                raise ValueError("derived body changed")
    return expected


def execution_input(admission: dict[str, Any], reference: dict[str, str]) -> dict[str, Any] | None:
    """Compose v1 inputs only from verify()'s result; this is not authorization."""
    if admission["disposition"] != "accepted":
        return None
    return {
        "request_id": admission["request_id"],
        "suite_sha256": admission["suite_sha256"],
        "generation_receipt": reference,
    }
