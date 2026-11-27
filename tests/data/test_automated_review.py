"""Exact retained qualification identity and fail-closed material checks."""

import hashlib
import json
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any, ClassVar

from src.test_anchoring.data.review_timing import (
    AUTOMATED_PROPOSAL,
    AUTOMATED_RECORDS,
    automated_disposition,
    qualification_flag,
)
from src.test_anchoring.inference.review_timing import _task_from_record, released_batch

ROOT = Path(__file__).resolve().parents[2]


class AutomatedQualificationTests(unittest.TestCase):
    basis: ClassVar[dict[str, Any]]

    @classmethod
    def setUpClass(cls) -> None:
        raw = (ROOT / AUTOMATED_RECORDS / "decision.json").read_bytes()
        assert hashlib.sha256(raw).hexdigest() == AUTOMATED_PROPOSAL
        projection = json.loads(raw)["qualification"]
        raw = (ROOT / projection["path"]).read_bytes()
        assert "sha256:" + hashlib.sha256(raw).hexdigest() == projection["sha256"]
        cls.basis = json.loads(raw)

    def test_exact_qualification_matches_current_material(self):
        adoption = json.loads((ROOT / "records/curation/evaluation-v1/primary-adoption-v1.json").read_text())
        flags = {}
        for record in adoption["materials"]:
            material = _task_from_record(json.loads((ROOT / record["record"]["path"]).read_text()))
            task_id = record["task_id"]
            flags[task_id] = qualification_flag(self.basis, task_id, material.material_sha256, "evaluation")
        self.assertEqual(len(flags), 100)
        self.assertEqual({task for task, flag in flags.items() if flag is not None}, {"Mbpp/56"})

    def test_different_task_stale_version_wrong_check_failed_and_missing_are_refused(self):
        row: dict[str, Any] = self.basis["evaluation"]["Mbpp/101"]
        material = row["material_sha256"].removeprefix("sha256:")
        for edit in (
            self.basis["evaluation"]["Mbpp/108"],
            {"version": 2},
            {"check": "B2-witness"},
            {"result": dict(row["result"], B1_witness_mismatch_confirmed=0)},
        ):
            with self.subTest(edit=edit):
                basis = deepcopy(self.basis)
                basis["evaluation"]["Mbpp/101"].update(edit)
                with self.assertRaises(ValueError):
                    qualification_flag(basis, "Mbpp/101", material, "evaluation")
        with self.assertRaises(ValueError):
            qualification_flag(self.basis, "Mbpp/does-not-exist", material, "evaluation")

    def test_flagged_batch_does_not_block_an_independent_batch(self):
        manifest = {"requests": [{"task_id": "Mbpp/101", "shard": 0}, {"task_id": "Mbpp/56", "shard": 98}]}
        statuses = {"Mbpp/101": "released", "Mbpp/56": "validation_pending"}
        self.assertTrue(released_batch(manifest, [[0], [98]], [0], statuses))
        self.assertFalse(released_batch(manifest, [[0], [98]], [98], statuses))
        with self.assertRaises(ValueError):
            released_batch(manifest, [[0], [98]], [0, 98], statuses)

    def test_flag_requires_current_blinded_human_decision(self):
        source = "records/curation/evaluation-v1/candidates/mbpp-56-task.json"
        task = _task_from_record(json.loads((ROOT / source).read_text()))
        material = task.material_sha256
        flag = qualification_flag(self.basis, "Mbpp/56", material, "evaluation")
        row: dict[str, Any] = {
            "task_id": "Mbpp/56",
            "material_sha256": material,
            "task": None,
            "critical_reason": "",
            "disputes_resolved": True,
            "outcome_exposed_humans": [],
            "material_flag": None,
            "human_resolution": None,
        }
        decision = {
            "version": 1,
            "task_id": "Mbpp/56",
            "material_version": 1,
            "material_sha256": material,
            "flag": flag,
            "human": "florinbrunner",
            "evidence_url": "https://github.com/florinbrunner/python-test-anchoring/issues/47",
            "decisions": {"specification_domain": True, "reference": True, "defect": True, "witness": True},
        }
        self.assertEqual(automated_disposition(task, row, flag, None), "validation_pending")
        self.assertEqual(automated_disposition(task, row, flag, decision), "released")
        self.assertEqual(
            automated_disposition(task, row, flag, decision | {"material_version": 2}), "validation_pending"
        )
        exposed = row | {"outcome_exposed_humans": [decision["human"]]}
        self.assertEqual(automated_disposition(task, exposed, flag, decision), "validation_pending")
