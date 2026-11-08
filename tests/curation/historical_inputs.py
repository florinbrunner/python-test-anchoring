"""Test-only fixed T032/T035 inputs; no production identity checks are patched."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from unittest.mock import patch

from scripts.curation import prepare_development_references as early
from scripts.curation import prepare_reference_batch02 as later
from scripts.curation import reference_batch02_baseline as baseline
from scripts.curation import validate_development_references as execution
from src.test_anchoring.execution.restricted_image import source_snapshot

ARCHIVE = "records/curation/development-reference-batch-02-validation"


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


def batch02_snapshot() -> dict[str, bytes]:
    values = source_snapshot()
    values["config/sandbox/implementation-registry.json"] = baseline_inputs()[
        "config/sandbox/implementation-registry.json"
    ]
    pending = later.common.json_value(baseline.read(f"{later.RECORDS}/pending-build-inputs.json"))
    if {name: "sha256:" + hashlib.sha256(raw).hexdigest() for name, raw in values.items()} != pending[
        "current_source_inputs_sha256"
    ]:
        raise ValueError("historical source snapshot differs")
    return values


@contextmanager
def retained_inputs() -> Iterator[None]:
    fixed = baseline_inputs()
    with ExitStack() as stack:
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
