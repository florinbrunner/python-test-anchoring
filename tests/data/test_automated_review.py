"""Synthetic policy checks; no stored candidate or generated Python execution."""

import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any

from src.test_anchoring.data.contracts import DataTask, digest
from src.test_anchoring.data.review_timing import (
    AUTOMATED_DECISION,
    AUTOMATED_POLICY,
    validate_automated_qualification,
    validate_freeze,
)
from src.test_anchoring.inference.review_timing import verify
from tests.data.test_review_timing import TimingFixture, material
from tests.inference.test_inference import record


class AutomatedReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.f = TimingFixture(self.root)
        decision = Path("records/curation/automated-review-amendment/decision.json")
        (self.root / decision).parent.mkdir(parents=True, exist_ok=True)
        (self.root / decision).write_bytes((Path(__file__).resolve().parents[2] / decision).read_bytes())
        self.f.freeze.update(version=2, policy_id=AUTOMATED_POLICY, proposal_sha256=AUTOMATED_DECISION)
        self.materials = validate_freeze(self.f.freeze)
        receipt = record(self.root, "records/qualification/synthetic.json", {"synthetic": True})
        self.evidence: dict[str, Any] = {
            "version": 1,
            "evidence_type": "automated_material_validation",
            "policy_id": AUTOMATED_POLICY,
            "tasks": {
                task: {
                    "material_sha256": material,
                    "schema": True,
                    "reference": True,
                    "defect": True,
                    "witness": True,
                    "agent_assessment": "accept",
                    "agent_id": "synthetic-test-agent",
                    "agent_reason": "Synthetic authored fixture, not a real material verdict.",
                    "receipts": [receipt],
                }
                for task, material in self.materials.items()
            },
        }

    def save(self):
        self.f.freeze["frozen"]["technical_validation"] = record(
            self.root, "records/qualification/automated.json", self.evidence
        )
        self.f.freeze_ref = record(self.root, "records/curation/timing-freeze.json", self.f.freeze)
        self.f.save()

    def test_explicit_policy_releases_verified_material_without_inventing_humans(self):
        self.save()
        with self.assertRaisesRegex(ValueError, "all 120"):
            verify(self.root, self.f.manifest, self.f.freeze_ref)
        self.assertFalse(self.f.task.approved)
        self.assertEqual(self.f.task.evaluator_bundle()["reviews"], [])
        with self.assertRaisesRegex(ValueError, "all 120"):
            verify(self.root, self.f.manifest, self.f.freeze_ref, final=True)

    def test_failed_missing_or_flagged_qualification_is_not_auto_approved(self):
        original = deepcopy(self.evidence)
        task = next(iter(self.materials))
        for key, value in (
            ("reference", False),
            ("schema", 1),
            ("defect", False),
            ("witness", False),
            ("agent_assessment", "flagged"),
            ("receipts", []),
            ("material_sha256", digest("changed")),
        ):
            with self.subTest(key=key):
                evidence = deepcopy(original)
                evidence["tasks"][task][key] = value
                with self.assertRaises(ValueError):
                    validate_automated_qualification(evidence, self.materials)
        del self.evidence["tasks"][task]
        with self.assertRaisesRegex(ValueError, "all 120"):
            validate_automated_qualification(self.evidence, self.materials)

    def test_receipt_mutation_and_critical_findings_remain_effective(self):
        self.save()
        record(self.root, "records/qualification/synthetic.json", {"synthetic": "changed"})
        with self.assertRaisesRegex(ValueError, "evidence changed"):
            verify(self.root, self.f.manifest, self.f.freeze_ref)
        self.evidence["tasks"][next(iter(self.materials))]["receipts"] = []
        with self.assertRaises(ValueError):
            validate_automated_qualification(self.evidence, self.materials)

    def test_wrong_policy_version_and_instruction_digest_are_refused(self):
        for key, value in (("version", 1), ("proposal_sha256", digest("foreign"))):
            freeze = deepcopy(self.f.freeze)
            freeze[key] = value
            with self.assertRaises(ValueError):
                validate_freeze(freeze)

    def test_complete_qualification_does_not_override_critical_material_findings(self):
        self.save()
        self.f.row["critical_reason"] = "Automated oracle remains unresolved"
        self.f.save()
        from src.test_anchoring.data.review_timing import disposition

        self.assertEqual(disposition(self.f.task, self.f.row, automated=True), "invalidated")

    def test_final_release_uses_all_120_machine_accepted_materials_and_empty_human_arrays(self):
        tasks = {}
        rows = [self.f.row]
        for split, count in (("development", 20), ("evaluation", 100)):
            frozen = {"fixture-1": self.f.task.material_sha256} if split == "development" else {}
            for i in range(count - len(frozen)):
                task_id = f"synthetic-{split}-{i}"
                doc = material(task_id, split)
                task = DataTask(doc)
                frozen[task_id] = task.material_sha256
                rows.append(
                    {
                        "task_id": task_id,
                        "material_sha256": task.material_sha256,
                        "task": record(self.root, f"records/curation/{task_id}.json", doc),
                        "critical_reason": "",
                        "disputes_resolved": False,
                        "outcome_exposed_humans": [],
                    }
                )
            self.f.freeze[split] = frozen
            tasks.update(frozen)
        template = deepcopy(next(iter(self.evidence["tasks"].values())))
        self.evidence["tasks"] = {
            task_id: {**deepcopy(template), "material_sha256": identity}
            for task_id, identity in tasks.items()
        }
        self.save()
        record(
            self.root,
            self.f.freeze["review_state_path"],
            {
                "version": 1,
                "freeze": self.f.freeze_ref,
                "tasks": rows,
            },
        )
        statuses, _ = verify(self.root, self.f.manifest, self.f.freeze_ref, final=True)
        self.assertEqual(len(statuses), 120)
        self.assertEqual(set(statuses.values()), {"released"})
        self.assertEqual(self.f.task.evaluator_bundle()["reviews"], [])
