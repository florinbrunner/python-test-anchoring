"""Minimal reviewed image context and immutable source-manifest checks; no builds."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from .docker_probe import ROOT

BASE_IMAGE = "python:3.12.16-slim@sha256:c61cffc3bacb94ed026ff8b45d5114b7693dd0420baca0a1ace0e3d0ce9035fd"
CACHED_DOCKERFILE = "config/sandbox/development-small-batch01.Dockerfile"
DEPENDENCY_BASE = {
    "image_id": "sha256:c49a3e52d4ec507474be9f06e2d093b10dfd4343176ac808fb2098f83bf1a009",
    "local_tag": "team18-development-small-batch01-dependencies:c49a3e52d4ec5074",
    "qualification_manifest_sha256": "sha256:80128032a453fd9f3446c197b540a65cadea567493a959b90579f3a4f35be2d2",
}
MODULES = (
    "__init__",
    "contract",
    "preparation",
    "framing",
    "permitted",
    "implementation_registry",
    "curation_diagnostics",
    "curation_types",
    "restricted_report",
    "restricted_runtime",
)
SOURCE_MAP = {
    CACHED_DOCKERFILE: "Dockerfile",
    "config/sandbox/restricted_entry.py": "restricted_entry.py",
    "config/sandbox/probe.py": "probe.py",
    "requirements/sandbox.txt": "requirements.txt",
    "config/sandbox/implementation-registry.json": "config/sandbox/implementation-registry.json",
    **{
        f"src/test_anchoring/data/{name}.py": f"src/test_anchoring/data/{name}.py"
        for name in ("__init__", "contracts", "domains")
    },
    **{
        name: name.replace("records/curation/", "config/")
        for name in (
            "records/curation/development-small-batch-01/schema-materials.json",
            "records/curation/development-small-batch-01/image-materials/mbpp-555-development.json",
            "records/curation/development-small-batch-01/image-materials/mbpp-77-development.json",
            "records/curation/development-small-batch-01/image-materials/mbpp-100-development.json",
        )
    },
    **{
        f"src/test_anchoring/execution/{name}.py": f"src/test_anchoring/execution/{name}.py"
        for name in MODULES
    },
}


HOST_INPUTS = {
    "scripts/curation/validate_mbpp4.py",
    "scripts/curation/supplement_mbpp4.py",
    "config/sandbox/reusable-build-02.json",
    "src/test_anchoring/execution/restricted_launcher.py",
    "src/test_anchoring/execution/restricted_image.py",
    "src/test_anchoring/execution/docker_probe.py",
    "src/test_anchoring/execution/preflight.py",
    "src/test_anchoring/execution/request_backend.py",
    "config/sandbox/restricted_suite.py.txt",
    "config/sandbox/toy_reference.py.txt",
    "config/sandbox/toy_bug.py.txt",
    "config/sandbox/restricted_parameterized.py.txt",
    "config/sandbox/restricted_over_limit.py.txt",
    "config/sandbox/restricted_malformed.py.txt",
    "config/sandbox/restricted_skipped.py.txt",
    "config/sandbox/restricted_plugin.py.txt",
    "config/sandbox/restricted_forgery.py.txt",
    "config/sandbox/restricted_output_limit.py.txt",
    "config/sandbox/restricted_report_limit.py.txt",
    "config/sandbox/restricted_report_nodes.py.txt",
    "config/sandbox/restricted_deadline.py.txt",
    "config/sandbox/restricted_deadline_sum.py.txt",
}


def host_hashes() -> dict[str, str]:
    return {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in HOST_INPUTS}


def source_snapshot() -> dict[str, bytes]:
    """Read only the fixed transitive source set; refuse links outside the checkout."""
    snapshot = {}
    for relative in SOURCE_MAP:
        path = ROOT / relative
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve()):
            raise ValueError("image source escapes checkout")
        snapshot[relative] = path.read_bytes()
    return snapshot


def prepare_context(destination: Path) -> dict[str, str]:
    """Copy fixed bytes to an empty owned temporary directory; never invoke Docker."""
    if destination.is_symlink() or not destination.is_dir() or any(destination.iterdir()):
        raise ValueError("empty owned context directory required")
    snapshot = source_snapshot()
    for source, target in SOURCE_MAP.items():
        path = destination / target
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            output.write(snapshot[source])
    return {path: hashlib.sha256(raw).hexdigest() for path, raw in snapshot.items()}


def verify_inputs(manifest: dict[str, Any]) -> str:
    """Pin source, base, profile and local image; not a runtime proof by itself."""
    expected = {path: hashlib.sha256(raw).hexdigest() for path, raw in source_snapshot().items()}
    if CACHED_DOCKERFILE in expected and manifest.get("dependency_base") != DEPENDENCY_BASE:
        raise ValueError(
            "restricted image/source identity mismatch: qualified cached dependency base differs"
        )
    identity = manifest["image_id"]
    if (
        type(identity) is not str
        or re.fullmatch(r"sha256:[0-9a-f]{64}", identity) is None
        or manifest["base_image"] != BASE_IMAGE
        or manifest["inputs_sha256"] != expected
        or manifest["host_inputs_sha256"] != host_hashes()
        or manifest["profile_sha256"]
        != hashlib.sha256((ROOT / "config/sandbox/seccomp.json").read_bytes()).hexdigest()
    ):
        raise ValueError("restricted image/source identity mismatch")
    return identity


def verify_manifest(manifest: dict[str, Any], image: dict[str, Any]) -> str:
    """Verify local exact sources before trusting the actual Docker image identity."""
    identity = verify_inputs(manifest)
    if (
        image["Id"] != identity
        or image["Architecture"] != "arm64"
        or image["Config"]["Labels"].get("org.gatech.team18.task") != "T002"
    ):
        raise ValueError("restricted image identity mismatch")
    return identity
