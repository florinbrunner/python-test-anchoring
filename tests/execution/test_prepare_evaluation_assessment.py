"""Inert, exact held-out context checks against the adopted evaluation inventory."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.evaluation import prepare_assessment as preparation
from src.test_anchoring.execution import restricted_image
from src.test_anchoring.execution.implementation_registry import parse_registry


class PrepareAssessmentTests(unittest.TestCase):
    def test_exact_context_has_no_admission(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "preparation"
            result = preparation.prepare(destination)
            self.assertEqual(result, json.loads((destination / "preparation.json").read_bytes()))
            image = destination / "context"
            for source, target in restricted_image.SOURCE_MAP.items():
                data = (image / target).read_bytes()
                if source != preparation.REGISTRY:
                    self.assertEqual(data, (restricted_image.ROOT / source).read_bytes())
                self.assertEqual(result["image_inputs_sha256"][source], hashlib.sha256(data).hexdigest())
            registry = parse_registry((image / preparation.REGISTRY).read_bytes())
            self.assertEqual(len(registry), 225)
            historical = json.loads((restricted_image.ROOT / preparation.REGISTRY).read_bytes())
            projected = json.loads((image / preparation.REGISTRY).read_bytes())
            self.assertEqual(projected["entries"][:25], historical["entries"])
            bindings = json.loads((restricted_image.ROOT / preparation.BINDINGS).read_bytes())
            self.assertEqual("sha256:" + registry[0].registry_sha256, bindings["projected_registry_sha256"])
            projection = (destination / "registry-projection.json").read_bytes()
            self.assertEqual(
                "sha256:" + hashlib.sha256(projection).hexdigest(), bindings["projection_sha256"]
            )
            self.assertEqual(result["materials"]["registered_task_count"], 100)
            held = result["materials"]["held"]["Mbpp/56"]
            self.assertEqual(held["material_version"], 1)
            self.assertIn(held["reference_sha256"], {entry.implementation_sha256 for entry in registry})
            self.assertEqual(
                result["execution"],
                {"authorization": None, "schedule": None, "inputs": None, "admitted_task_ids": []},
            )
            self.assertIsNone(result["image_id"])
            self.assertEqual(len(list(destination.rglob("execution-*.json"))), 0)
            with self.assertRaises(FileExistsError):
                preparation.prepare(destination)

    def test_rejects_changed_exact_material_before_writing(self):
        original = preparation._bytes

        def changed_material(root, path, *args):
            raw = original(root, path, *args)
            return raw + b"\n" if path.endswith("mbpp-101-task.json") else raw

        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "preparation"
            with patch.object(preparation, "_bytes", side_effect=changed_material):
                with self.assertRaisesRegex(ValueError, "altered adopted assessment material"):
                    preparation.prepare(destination)
            self.assertFalse(destination.exists())
