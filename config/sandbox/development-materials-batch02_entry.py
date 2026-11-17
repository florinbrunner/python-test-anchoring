"""Fixed image entrypoint; the outer command accepts no program or path override."""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, "/opt/team18")

from src.test_anchoring.execution.restricted_runtime import main  # noqa: E402

MATERIALS = "config/development-small-batch-01/schema-materials.json"
MATERIALS_SHA256 = "sha256:c3fa55201a527d4bdfd8141f2c374355b8e8c315fd10188c084c5c89ae4a7a69"


def validate_fixed_materials() -> None:
    """Image-only schema check before receipt/admission; requests cannot bypass it."""
    root = Path("/opt/team18")
    if Path(__file__).resolve() != root / "restricted_entry.py":
        raise RuntimeError("material source validation is image-only")
    from src.test_anchoring.data.contracts import DataTask
    from src.test_anchoring.execution.implementation_registry import unique_object

    raw = (root / MATERIALS).read_bytes()
    if "sha256:" + hashlib.sha256(raw).hexdigest() != MATERIALS_SHA256:
        raise RuntimeError("fixed material manifest differs")
    manifest = json.loads(raw, object_pairs_hook=unique_object)
    if len(manifest["materials"]) != 3:
        raise RuntimeError("fixed material count differs")
    for row in manifest["materials"]:
        path = root / row["image_path"]
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise RuntimeError("material path escapes readonly image")
        raw = path.read_bytes()
        if "sha256:" + hashlib.sha256(raw).hexdigest() != row["record_sha256"]:
            raise RuntimeError("fixed material record differs")
        task = DataTask(json.loads(raw, object_pairs_hook=unique_object))
        if (
            "sha256:" + task.material_sha256 != row["material_sha256"]
            or task.evaluator_bundle()["public"]["task_id"] != row["task_id"]
        ):
            raise RuntimeError("fixed material schema identity differs")


REMAINING = "config/development-materials-batch-02/schema-materials.json"
REMAINING_SHA256 = "sha256:fb2856828ce6f1958d3ef56e41eb5f6cdc3e0ee5140f79f99e2a47d7417ae9de"


def validate_remaining_materials() -> None:
    """Image-only schema check before receipt/admission; requests cannot bypass it."""
    root = Path("/opt/team18")
    if Path(__file__).resolve() != root / "restricted_entry.py":
        raise RuntimeError("material source validation is image-only")
    from src.test_anchoring.data.contracts import DataTask
    from src.test_anchoring.execution.implementation_registry import unique_object

    raw = (root / REMAINING).read_bytes()
    if "sha256:" + hashlib.sha256(raw).hexdigest() != REMAINING_SHA256:
        raise RuntimeError("fixed material manifest differs")
    manifest = json.loads(raw, object_pairs_hook=unique_object)
    if len(manifest["materials"]) != 15:
        raise RuntimeError("fixed material count differs")
    for row in manifest["materials"]:
        path = root / row["image_path"]
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise RuntimeError("material path escapes readonly image")
        raw = path.read_bytes()
        if "sha256:" + hashlib.sha256(raw).hexdigest() != row["record_sha256"]:
            raise RuntimeError("fixed material record differs")
        task = DataTask(json.loads(raw, object_pairs_hook=unique_object))
        if (
            "sha256:" + task.material_sha256 != row["material_sha256"]
            or task.evaluator_bundle()["public"]["task_id"] != row["task_id"]
        ):
            raise RuntimeError("fixed material schema identity differs")


if __name__ == "__main__":
    validate_fixed_materials()
    validate_remaining_materials()
    raise SystemExit(main())
