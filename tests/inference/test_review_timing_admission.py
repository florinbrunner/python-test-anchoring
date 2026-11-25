"""Exercise held-out review timing with synthetic records and no model calls."""

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any

from src.test_anchoring.data.contracts import DataTask
from src.test_anchoring.data.evaluation_contracts import EvaluationDataTask
from src.test_anchoring.inference.adapter import authorize
from src.test_anchoring.inference.manifest import digest, make_manifest
from src.test_anchoring.inference.review_timing import verify
from tests.data.test_review_timing import TimingFixture, approvals, material
from tests.inference.test_inference import activate_fixture, fixtures, record


def held_out_material():
    entry = material(split="evaluation")
    entry["public"].update(
        specification="Return the integer incremented by one.",
        signature="identity(value: int) -> int",
        domain={"id": "evaluation_integer_to_integer_v1", "description": "An integer argument."},
        output="An integer.",
    )
    entry["evaluator"]["reference"] = "def identity(value):\n    return value + 1\n"
    entry["evaluator"]["designated_bug"].update(
        source="def identity(value):\n    return value\n",
        faulty_rule="Omits the increment.",
    )
    entry["evaluator"]["witness"].update(
        args=[1], expected=2, buggy_expected=1, independent_reason="Incrementing one gives two."
    )
    return entry


class HeldOutReviewTimingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.f = TimingFixture(self.root, split="evaluation")
        self.f.task_record = held_out_material()
        self.f.task = EvaluationDataTask(self.f.task_record)

        args = fixtures(purpose="evaluation")
        for row in args["bundles"]:
            row["material_sha256"] = self.f.task.material_sha256
            row["bundle"] = self.f.task.generation_bundle(row["condition"], preparation=True)
        self.f.manifest = make_manifest(**args)
        activate_fixture(self.root, self.f.manifest)
        self.f.freeze["manifest_sha256"] = digest(self.f.manifest)
        self.f.freeze["evaluation"]["fixture-1"] = self.f.task.material_sha256
        self.f.freeze_ref = record(self.root, "records/curation/timing-freeze.json", self.f.freeze)
        self.f.row["material_sha256"] = self.f.task.material_sha256
        self.f.save()
        auth_path = f"{self.f.gate}/generation-authorization.json"
        auth = json.loads((self.root / auth_path).read_text())
        auth["evidence"].append(self.f.freeze_ref)
        record(self.root, auth_path, auth)

    def test_production_approval_accepts_pending_held_out_material(self):
        with self.assertRaisesRegex(ValueError, "Unsupported executable domain predicate"):
            DataTask(self.f.task_record)
        _, authority = authorize(self.root, "evaluation")
        self.assertEqual(authority["review_timing"], {"freeze": self.f.freeze_ref})
        statuses, _ = verify(self.root, self.f.manifest, self.f.freeze_ref)
        self.assertEqual(statuses, {"fixture-1": "validation_pending"})

    def test_final_release_still_requires_two_current_blinded_reviews(self):
        f = self.f
        rows = [f.row]
        for split in ("development", "evaluation"):
            for task_id in f.freeze[split]:
                if task_id == "fixture-1":
                    continue
                task_record = material(task_id, split)
                task = DataTask(task_record)
                f.freeze[split][task_id] = task.material_sha256
                task_record["reviews"] = approvals(task)
                rows.append(
                    {
                        "task_id": task_id,
                        "material_sha256": task.material_sha256,
                        "task": record(self.root, f"records/materials/{task_id}.json", task_record),
                        "critical_reason": "",
                        "disputes_resolved": True,
                        "outcome_exposed_humans": [],
                    }
                )
        f.freeze_ref = record(self.root, "records/curation/timing-freeze.json", f.freeze)

        def save():
            f.row["task"] = record(self.root, "records/curation/task.json", f.task_record)
            return record(
                self.root,
                f.freeze["review_state_path"],
                {"version": 1, "freeze": f.freeze_ref, "tasks": rows},
            )

        with self.assertRaisesRegex(ValueError, "released human reviews"):
            verify(self.root, f.manifest, f.freeze_ref, save(), final=True)
        f.task_record["reviews"] = approvals(f.task)
        f.row["disputes_resolved"] = True
        f.row["outcome_exposed_humans"] = ["AarnavSawant"]
        with self.assertRaisesRegex(ValueError, "released human reviews"):
            verify(self.root, f.manifest, f.freeze_ref, save(), final=True)
        f.row["outcome_exposed_humans"] = []
        statuses, _ = verify(self.root, f.manifest, f.freeze_ref, save(), final=True)
        self.assertEqual(len(statuses), 120)
        self.assertEqual(set(statuses.values()), {"released"})
        f.task_record["reviews"][0]["material_sha256"] = digest("unrelated material")
        with self.assertRaisesRegex(ValueError, "Review is stale"):
            verify(self.root, f.manifest, f.freeze_ref, save(), final=True)

    def test_malformed_or_foreign_domain_routes_refuse(self):
        f = self.f
        original = deepcopy(f.task_record)
        overrides: tuple[dict[str, Any], ...] = (
            {"split": "development"},
            {"domain": []},
            {"domain": {"id": ["not text"], "description": "Malformed."}},
            {"domain": {"id": "evaluation_unknown_v1", "description": "Unregistered."}},
        )
        for override in overrides:
            with self.subTest(override=override):
                f.task_record = deepcopy(original)
                f.task_record["public"].update(override)
                f.save()
                with self.assertRaises(ValueError):
                    verify(self.root, f.manifest, f.freeze_ref)

    def test_legacy_evaluation_and_development_remain_admitted(self):
        for split in ("evaluation", "development"):
            with self.subTest(split=split), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                legacy = TimingFixture(root, split=split)
                _, authority = authorize(root, legacy.manifest["purpose"])
                self.assertEqual(authority["review_timing"], {"freeze": legacy.freeze_ref})
                self.assertEqual(
                    verify(root, legacy.manifest, legacy.freeze_ref)[0], {"fixture-1": "validation_pending"}
                )
