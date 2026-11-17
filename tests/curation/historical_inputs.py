"""Test-only fixed T032/T035/T036/T037 inputs; production identity checks stay strict."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch

from scripts.curation import development_small_batch01 as small
from scripts.curation import prepare_development_references as early
from scripts.curation import prepare_reference_batch02 as later
from scripts.curation import prepare_reference_batch03 as batch03
from scripts.curation import reference_batch02_baseline as baseline
from scripts.curation import reference_batch03_baseline as batch03_baseline
from scripts.curation import reference_batch04_admission as batch04_baseline
from scripts.curation import validate_development_references as execution
from scripts.curation import validate_reference_batch02 as batch02_execution
from scripts.curation import validate_reference_batch03 as batch03_execution
from src.test_anchoring.execution import restricted_image

ARCHIVE = "records/curation/development-reference-batch-02-validation"
BATCH03_HISTORY = "records/curation/development-reference-batch-03/historical-sources.json"
BATCH03_HISTORY_SHA256 = "sha256:c13415be708efe8409ea368a4510c45458e27df5854f9d99783f223018a1513b"


def baseline_inputs() -> dict[str, bytes]:
    master, files = baseline.verified_master()
    image = baseline.read(f"{ARCHIVE}/reusable-image-before.json")
    pending = later.common.json_value(files[f"{later.RECORDS}/pending-build-inputs.json"])
    if later.common.digest(image) != pending["current_reusable_image_manifest_sha256"]:
        raise ValueError("historical image fixture differs")
    builder = baseline.read(f"{ARCHIVE}/build-supplement-before.py.txt")
    previous = later.common.json_value(baseline.read(f"{early.RECORDS}/execution-plan.json"))
    if later.common.digest(builder) != previous["build_operator_sha256"]:
        raise ValueError("historical builder fixture differs")
    return {
        "config/sandbox/implementation-registry.json": files[baseline.BASE_REGISTRY],
        "config/sandbox/reusable-image.json": image,
        "scripts/curation/build_supplement.py": builder,
    }


def batch03_snapshot() -> dict[str, bytes]:
    """Reconstruct the T036 image's exact source inputs without changing its manifest."""
    values = preparation03_snapshot()
    raw = baseline.read(BATCH03_HISTORY)
    if later.common.digest(raw) != BATCH03_HISTORY_SHA256:
        raise ValueError("historical batch03 archive differs")
    archive = later.common.json_value(raw)
    if (
        archive["version"] != 1
        or archive["task"] != "T037"
        or archive["source_commit"] != "git:e8e03c0cd2d302fec435392b0d83517e938e8174"
        or set(archive["sources"]) != {"src/test_anchoring/execution/curation_types.py"}
    ):
        raise ValueError("historical batch03 archive metadata differs")
    values.update({name: source.encode() for name, source in archive["sources"].items()})
    image = later.common.json_value(baseline.read(f"{ARCHIVE}/image.json"))
    if {name: hashlib.sha256(raw).hexdigest() for name, raw in values.items()} != image["inputs_sha256"]:
        raise ValueError("historical batch03 source snapshot differs")
    return values


def batch02_snapshot() -> dict[str, bytes]:
    values = batch03_snapshot()
    values["config/sandbox/implementation-registry.json"] = baseline_inputs()[
        "config/sandbox/implementation-registry.json"
    ]
    pending = later.common.json_value(baseline.read(f"{later.RECORDS}/pending-build-inputs.json"))
    if {name: "sha256:" + hashlib.sha256(raw).hexdigest() for name, raw in values.items()} != pending[
        "current_source_inputs_sha256"
    ]:
        raise ValueError("historical source snapshot differs")
    return {name: values[name] for name in pending["current_source_inputs_sha256"]}


@contextmanager
def retained_inputs() -> Iterator[None]:
    fixed = baseline_inputs()
    with ExitStack() as stack:
        stack.enter_context(small.historical_verification())
        for module in (early, later, execution, batch02_execution):
            if hasattr(module, "host_hashes"):
                stack.enter_context(patch.object(module, "host_hashes", side_effect=small.prior_host_hashes))
        for module in (early, later):
            original = module.read
            stack.enter_context(
                patch.object(
                    module,
                    "read",
                    side_effect=lambda name, original=original: (
                        fixed[name] if name in fixed else original(name)
                    ),
                )
            )
        stack.enter_context(patch.object(later, "source_snapshot", side_effect=batch02_snapshot))
        stack.enter_context(patch.object(execution, "source_snapshot", side_effect=batch02_snapshot))
        yield


def batch03_prior_inputs() -> dict[str, bytes]:
    """Exact pre-enrollment registry and operator from the retained T036/T037 plans."""
    plan, artifacts = batch03_baseline.verified_master()
    registry = artifacts[batch03_baseline.BASE_REGISTRY]
    archive = "records/curation/development-reference-batch-03-validation"
    builder = baseline.read(f"{archive}/build-supplement-before.py.txt")
    executed = later.common.json_value(baseline.read(f"{ARCHIVE}/execution-plan.json"))
    if later.common.digest(builder) != executed["build_operator_sha256"]:
        raise ValueError("historical batch03 builder differs")
    if later.common.digest(registry) != plan["current_registry_sha256"]:
        raise ValueError("historical batch03 registry differs")
    image = baseline.read(f"{archive}/reusable-image-before.json")
    pending = later.common.json_value(artifacts[f"{batch03.RECORDS}/pending-build-inputs.json"])
    if later.common.digest(image) != pending["current_reusable_image_manifest_sha256"]:
        raise ValueError("historical batch03 image differs")
    return {
        "config/sandbox/implementation-registry.json": registry,
        "scripts/curation/build_supplement.py": builder,
        "config/sandbox/reusable-image.json": image,
    }


def preparation03_snapshot() -> dict[str, bytes]:
    """Reconstruct all T037 source inputs, checking every entry against its fixed manifest."""
    values = small.prior_source_snapshot()
    values["src/test_anchoring/execution/curation_types.py"] = batch04_prior_inputs()[
        "src/test_anchoring/execution/curation_types.py"
    ]
    values["config/sandbox/implementation-registry.json"] = batch03_prior_inputs()[
        "config/sandbox/implementation-registry.json"
    ]
    pending = later.common.json_value(baseline.read(f"{batch03.RECORDS}/pending-build-inputs.json"))
    if {name: later.common.digest(raw) for name, raw in values.items()} != pending[
        "current_source_inputs_sha256"
    ]:
        raise ValueError("historical batch03 preparation source snapshot differs")
    return {name: values[name] for name in pending["current_source_inputs_sha256"]}


@contextmanager
def retained_batch03_inputs() -> Iterator[None]:
    fixed = batch03_prior_inputs()
    with ExitStack() as stack:
        stack.enter_context(small.historical_verification())
        for module in (batch03, batch02_execution, batch03_execution):
            stack.enter_context(patch.object(module, "host_hashes", side_effect=small.prior_host_hashes))
        for module in (batch03, baseline):
            original = module.read
            stack.enter_context(
                patch.object(
                    module,
                    "read",
                    side_effect=lambda name, original=original: (
                        fixed.get(name) if name in fixed else original(name)
                    ),
                )
            )
        stack.enter_context(patch.object(batch03, "source_snapshot", side_effect=preparation03_snapshot))
        stack.enter_context(patch.object(batch02_execution, "source_snapshot", side_effect=batch03_snapshot))
        yield


def batch04_prior_inputs() -> dict[str, bytes]:
    """Exact T038/T054 source history; archives are bytes, never imported."""
    mapping = {
        "src/test_anchoring/execution/curation_types.py": "curation-types-before.py.txt",
        "config/sandbox/implementation-registry.json": "registry-before.json",
        "config/sandbox/reusable-image.json": "reusable-image-before.json",
        "scripts/curation/build_supplement.py": "build-supplement-before.py.txt",
    }
    values = {}
    for path, archive in mapping.items():
        raw = batch04_baseline.read(f"{batch04_baseline.RECORDS}/{archive}")
        if batch04_baseline.preparation.digest(raw) != batch04_baseline.HISTORY[archive]:
            raise ValueError("historical batch04 prior source differs")
        values[path] = raw
    return values


def batch04_prior_snapshot() -> dict[str, bytes]:
    values = small.prior_source_snapshot()
    fixed = batch04_prior_inputs()
    values.update({name: raw for name, raw in fixed.items() if name in values})
    image = batch04_baseline.value(fixed["config/sandbox/reusable-image.json"])
    if {name: hashlib.sha256(raw).hexdigest() for name, raw in values.items()} != image["inputs_sha256"]:
        raise ValueError("historical T038 image sources differ")
    return values


@contextmanager
def retained_batch04_prior_inputs() -> Iterator[None]:
    """Historical test reconstruction only; production verify_inputs stays strict."""
    fixed = batch04_prior_inputs()
    original = batch03_baseline.read
    with ExitStack() as stack:
        stack.enter_context(small.historical_verification())
        stack.enter_context(
            patch.object(batch03_execution, "host_hashes", side_effect=small.prior_host_hashes)
        )
        ordinary = batch03_execution.builder.ordinary_bytes
        stack.enter_context(
            patch.object(
                batch03_execution.builder,
                "ordinary_bytes",
                side_effect=lambda path: (
                    fixed["scripts/curation/build_supplement.py"]
                    if path == Path(batch03_execution.builder.__file__)
                    else ordinary(path)
                ),
            )
        )
        stack.enter_context(
            patch.object(
                batch03_baseline,
                "read",
                side_effect=lambda name: fixed[name] if name in fixed else original(name),
            )
        )
        stack.enter_context(
            patch.object(batch03_execution, "source_snapshot", side_effect=batch04_prior_snapshot)
        )
        stack.enter_context(
            patch.object(restricted_image, "source_snapshot", side_effect=batch04_prior_snapshot)
        )
        yield
