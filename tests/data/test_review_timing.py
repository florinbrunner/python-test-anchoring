"""Synthetic materials only; no actual candidate or generated-source execution."""

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any

from src.test_anchoring.data.contracts import DataTask, digest
from src.test_anchoring.data.review_timing import FROZEN, POLICY, PROPOSAL, disposition, validate_freeze
from src.test_anchoring.inference.adapter import authorize, run_shard
from src.test_anchoring.inference.manifest import make_manifest
from src.test_anchoring.inference.review_timing import verify
from tests.inference.test_inference import FakeBackend, activate_fixture, fixtures, record


def material(task_id="fixture-1", split="development"):
    return {
        "version": 1,
        "public": {
            "task_id": task_id,
            "split": split,
            "specification": "Return the odd values.",
            "entry_point": "identity",
            "signature": "identity(values: list[int]) -> list[int]",
            "imports": ["from implementation import identity"],
            "domain": {"id": "odd_integer_list_v1", "description": "A bounded integer list."},
            "output": "An integer list.",
        },
        "evaluator": {
            "reference": "def identity(values):\n    return [x for x in values if x % 2]\n",
            "designated_bug": {
                "id": "fixture-bug",
                "category": "conditional",
                "source": "def identity(values):\n    return []\n",
                "faulty_rule": "Drops odds.",
            },
            "witness": {
                "args": [[1]],
                "expected": [1],
                "buggy_expected": [],
                "independent_reason": "One is odd.",
            },
            "provenance": {
                "dataset": "synthetic",
                "version": "1",
                "source_url": "https://example.com",
                "asset_sha256": digest("inert fixture"),
                "license": "fixture",
                "changes": "Authored.",
            },
            "rejected_ambiguities": ["None in fixture."],
            "exposure": ["Synthetic test."],
            "exposed_task_ids": [task_id],
        },
        "reviews": [],
    }


def approvals(task):
    return [
        {
            "human": h,
            "material_sha256": task.material_sha256,
            "specification": True,
            "witness": True,
            "evidence_url": "https://github.com/florinbrunner/python-test-anchoring/issues/1#synthetic",
        }
        for h in ("AarnavSawant", "clinder2")
    ]


class TimingFixture:
    def __init__(self, root, *, split="development"):
        self.root = root
        self.task_record = material(split=split)
        self.task = DataTask(self.task_record)
        args = fixtures(purpose="pilot" if split == "development" else "evaluation")
        for row in args["bundles"]:
            row["material_sha256"] = self.task.material_sha256
            row["bundle"] = self.task.generation_bundle(row["condition"], preparation=True)
        self.manifest = make_manifest(**args)
        activate_fixture(root, self.manifest)
        self.freeze: dict[str, Any] = {
            "version": 1,
            "evidence_type": "review_timing_freeze",
            "policy_id": POLICY,
            "proposal_sha256": PROPOSAL,
            "manifest_sha256": digest(self.manifest),
            "development": {f"dev-{i}": digest(i) for i in range(20)},
            "evaluation": {f"eval-{i}": digest(i) for i in range(100)},
            "development_closed": True,
            "review_state_path": "records/curation/state.json",
            "frozen": {k: record(root, f"records/freeze/{k}.json", {"synthetic": k}) for k in FROZEN},
        }
        rows = self.freeze[split]
        del rows[next(iter(rows))]
        rows["fixture-1"] = self.task.material_sha256
        self.freeze_ref = record(root, "records/curation/timing-freeze.json", self.freeze)
        self.row: dict[str, Any] = {
            "task_id": "fixture-1",
            "material_sha256": self.task.material_sha256,
            "task": None,
            "critical_reason": "",
            "disputes_resolved": False,
            "outcome_exposed_humans": [],
        }
        self.save()
        self.gate = "records/pilot" if split == "development" else "config/freeze"
        auth = json.loads((root / self.gate / "generation-authorization.json").read_text())
        auth["evidence"].append(self.freeze_ref)
        record(root, f"{self.gate}/generation-authorization.json", auth)

    def save(self):
        self.row["task"] = record(self.root, "records/curation/task.json", self.task_record)
        self.state_ref = record(
            self.root,
            self.freeze["review_state_path"],
            {"version": 1, "freeze": self.freeze_ref, "tasks": [self.row]},
        )
        return self.state_ref


class ReviewTimingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.f = TimingFixture(self.root)

    def test_defaults_and_explicit_pending_route(self):
        with self.assertRaisesRegex(ValueError, "Two human"):
            self.f.task.generation_bundle("A")
        self.assertNotIn("reference", self.f.task.generation_bundle("B", prospective_freeze=self.f.freeze))
        _, authority = authorize(self.root, "pilot")
        self.assertEqual(authority["review_timing"], {"freeze": self.f.freeze_ref})
        self.assertEqual(
            verify(self.root, self.f.manifest, self.f.freeze_ref)[0], {"fixture-1": "validation_pending"}
        )

    def test_freeze_refusals(self):
        for mutate in (
            lambda f: f.update(proposal_sha256=digest("wrong")),
            lambda f: f["evaluation"].pop(next(iter(f["evaluation"]))),
            lambda f: f["frozen"].pop("technical_validation"),
            lambda f: f["evaluation"].update({"fixture-1": self.f.task.material_sha256}),
        ):
            bad = deepcopy(self.f.freeze)
            mutate(bad)
            with self.assertRaises(ValueError):
                validate_freeze(bad)
        (self.root / self.f.freeze["frozen"]["technical_validation"]["path"]).write_text("{}")
        with self.assertRaisesRegex(ValueError, "changed"):
            authorize(self.root, "pilot")

    def test_heldout_requires_closed_development_boundary(self):
        f = TimingFixture(self.root, split="evaluation")
        f.freeze["development_closed"] = False
        with self.assertRaisesRegex(ValueError, "must close"):
            DataTask(f.task_record).generation_bundle("A", prospective_freeze=f.freeze)

    def test_blinding_disputes_critical_and_unchanged_release(self):
        f = self.f
        f.task_record["reviews"] = approvals(f.task)
        f.row["disputes_resolved"] = True
        f.save()
        self.assertEqual(verify(self.root, f.manifest, f.freeze_ref)[0]["fixture-1"], "released")
        f.row["outcome_exposed_humans"] = ["AarnavSawant"]
        self.assertEqual(disposition(DataTask(f.task_record), f.row), "validation_pending")
        f.row["outcome_exposed_humans"] = []
        f.row["disputes_resolved"] = False
        self.assertEqual(disposition(DataTask(f.task_record), f.row), "validation_pending")
        f.row["critical_reason"] = "Reference correctness finding, before outcomes."
        f.save()
        with self.assertRaisesRegex(ValueError, "critical finding"):
            authorize(self.root, "pilot")
        self.assertEqual(verify(self.root, f.manifest, f.freeze_ref)[0]["fixture-1"], "invalidated")
        f.task_record["public"]["specification"] += " Revised meaning."
        f.task_record["reviews"] = []
        f.save()
        with self.assertRaisesRegex(ValueError, "differs"):
            verify(self.root, f.manifest, f.freeze_ref)

    def test_critical_finding_stops_before_next_call_without_removing_attempt(self):
        fixture = self.f

        class FindingBackend(FakeBackend):
            def generate(self, request):
                result = super().generate(request)
                fixture.row["critical_reason"] = "Independent witness finding."
                fixture.save()
                return result

        backend = FindingBackend()
        with self.assertRaisesRegex(ValueError, "critical finding"):
            run_shard(self.root, purpose="pilot", shard=0, backend_factory=lambda model: backend)
        self.assertEqual(len(backend.calls), 1)
        output = self.root / "records/pilot/generations" / digest(self.f.manifest)
        self.assertEqual(len(list(output.glob("*/attempt.json"))), 1)
        self.assertEqual(len(self.f.manifest["requests"]), 6)

    def test_matching_material_label_cannot_hide_changed_generation_context(self):
        args = fixtures()
        for row in args["bundles"]:
            row["material_sha256"] = self.f.task.material_sha256
        altered = make_manifest(**args)
        self.f.freeze["manifest_sha256"] = digest(altered)
        self.f.freeze_ref = record(self.root, "records/curation/timing-freeze.json", self.f.freeze)
        self.f.save()
        with self.assertRaisesRegex(ValueError, "generation context"):
            verify(self.root, altered, self.f.freeze_ref)

    def test_final_primary_requires_current_120_material_reviews(self):
        f = TimingFixture(self.root, split="evaluation")
        rows = []
        for split in ("development", "evaluation"):
            for task_id in f.freeze[split]:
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
        state = {"version": 1, "freeze": f.freeze_ref, "tasks": rows}
        live = f.freeze["review_state_path"]
        record(self.root, live, state)
        approved_snapshot = record(self.root, "records/curation/approved-snapshot.json", state)
        statuses, _ = verify(self.root, f.manifest, f.freeze_ref, approved_snapshot, final=True)
        self.assertEqual(len(statuses), 120)
        state["tasks"] = rows[20:]
        record(self.root, live, state)
        # Evaluation batch review can close while development verdicts remain pending.
        self.assertEqual(set(verify(self.root, f.manifest, f.freeze_ref)[0].values()), {"released"})
        with self.assertRaisesRegex(ValueError, "all 120"):
            verify(self.root, f.manifest, f.freeze_ref, final=True)
        with self.assertRaisesRegex(ValueError, "not current"):
            verify(self.root, f.manifest, f.freeze_ref, approved_snapshot, final=True)
        state["tasks"] = rows
        for field, value in (
            ("critical_reason", "Independent development witness finding."),
            ("outcome_exposed_humans", ["AarnavSawant"]),
            ("disputes_resolved", False),
        ):
            changed = deepcopy(state)
            changed["tasks"][0][field] = value
            record(self.root, live, changed)
            with self.assertRaisesRegex(ValueError, "all 120"):
                verify(self.root, f.manifest, f.freeze_ref, final=True)
        record(self.root, live, state)
        stale_record = material(rows[0]["task_id"])
        stale_record["reviews"] = approvals(DataTask(stale_record))
        stale_record["public"]["specification"] += " Changed meaning."
        state["tasks"][0]["task"] = record(self.root, "records/materials/stale.json", stale_record)
        record(self.root, live, state)
        with self.assertRaisesRegex(ValueError, "stale"):
            verify(self.root, f.manifest, f.freeze_ref, final=True)
