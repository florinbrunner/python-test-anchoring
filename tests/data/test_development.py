"""Inert selection, exposure and incomplete-panel refusal regressions."""

import json
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any

from src.test_anchoring.data import DataTask
from src.test_anchoring.data.contracts import digest
from src.test_anchoring.data.development import (
    CATEGORIES,
    PRIOR_EXPOSURE,
    approve_panel,
    candidate_order,
    check_evaluation_exposure,
    inspect_progress,
)


class DevelopmentSelectionTests(unittest.TestCase):
    def test_source_permutation_does_not_change_order_or_leak_prior_exposure(self):
        ids = [f"Mbpp/{v}" for v in range(1, 45)]
        order = candidate_order(ids)
        self.assertEqual(order, candidate_order(reversed(ids)))
        self.assertFalse(set(order) & PRIOR_EXPOSURE)
        self.assertEqual(len(order), 41)
        for bad in [ids + [ids[0]], ["Mbpp/04", "Mbpp/4"], ["Mbpp/0", "Mbpp/4"], ["Mbpp/8"]]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                candidate_order(bad)

    def test_rejection_stays_exposed_and_missing_prefix_is_refused(self):
        order = [f"Mbpp/{v}" for v in range(10, 112)]
        decision: dict[str, Any] = {
            "task_id": "Mbpp/10",
            "disposition": "reject",
            "category": None,
            "reason": "Unresolved input domain",
        }
        progress = inspect_progress(order, [decision])
        self.assertIn("Mbpp/10", progress["exposed_task_ids"])
        self.assertEqual(progress["next_task_id"], "Mbpp/11")
        changes: list[dict[str, Any]] = [
            {"task_id": "Mbpp/11"},
            {"reason": ""},
            {"model_score": 1},
            {"disposition": "skip"},
        ]
        for change in changes:
            bad = dict(decision)
            bad.update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                inspect_progress(order, [bad])
        for ids in [["Mbpp/10"], ["Mbpp/2"], ["Mbpp/601"], ["Mbpp/12", "Mbpp/12"]]:
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                check_evaluation_exposure(progress, ids)
        check_evaluation_exposure(progress, ["Mbpp/12"])

    def test_rejections_stop_before_consuming_evaluation_reserve(self):
        order = [f"Mbpp/{v}" for v in range(10, 130)]
        decisions = [
            {
                "task_id": task_id,
                "disposition": "reject",
                "category": None,
                "reason": "Unresolved domain; synthetic selection fixture",
            }
            for task_id in order[:20]
        ]
        progress = inspect_progress(order, decisions)
        self.assertFalse(progress["candidate_roster_complete"])
        self.assertIsNone(progress["next_task_id"])
        self.assertTrue(set(order[:20]).issubset(progress["exposed_task_ids"]))
        check_evaluation_exposure(progress, order[20:])
        self.assertEqual(len(order[20:]), 100)
        with self.assertRaisesRegex(ValueError, "100 uninspected"):
            inspect_progress(order, decisions + [{**decisions[0], "task_id": order[20]}])

    def test_category_balance_includes_existing_collection_and_requires_all_records(self):
        order = [f"Mbpp/{v}" for v in range(10, 150)]
        decisions: list[dict[str, Any]] = []
        for category in CATEGORIES:
            for _ in range(4 if category == "collection" else 5):
                decisions.append(
                    {
                        "task_id": order[len(decisions)],
                        "disposition": "retain",
                        "category": category,
                        "reason": "Synthetic feasibility fixture; not scientific evidence",
                    }
                )
        progress = inspect_progress(order, decisions)
        self.assertTrue(progress["candidate_roster_complete"])
        self.assertIsNone(progress["next_task_id"])
        self.assertTrue(set(order[19:]).isdisjoint(progress["exposed_task_ids"]))
        self.assertEqual({k: len(v) for k, v in progress["retained"].items()}, dict.fromkeys(CATEGORIES, 5))
        with self.assertRaisesRegex(ValueError, "Exactly twenty"):
            approve_panel(order, decisions, [])
        with self.assertRaisesRegex(ValueError, "quotas"):
            approve_panel(order, decisions[:-1], [])
        extra: dict[str, Any] = {
            "task_id": order[19],
            "disposition": "retain",
            "category": "collection",
            "reason": "Over quota",
        }
        with self.assertRaisesRegex(ValueError, "Roster already complete"):
            inspect_progress(order, decisions + [extra])
        extra.update(disposition="reject", category=None, reason="Accidental extra inspection")
        with self.assertRaisesRegex(ValueError, "reviewed amendment"):
            inspect_progress(order, decisions + [extra])
        unknown = deepcopy(decisions)
        unknown[0]["category"] = "easy"
        with self.assertRaises(ValueError):
            inspect_progress(order, unknown)

    def test_full_panel_refuses_unreviewed_wrong_category_or_repeated_record(self):
        order = [f"Mbpp/{v}" for v in range(10, 129)]
        decisions: list[dict[str, Any]] = []
        for category in CATEGORIES:
            for _ in range(4 if category == "collection" else 5):
                decisions.append(
                    {
                        "task_id": order[len(decisions)],
                        "disposition": "retain",
                        "category": category,
                        "reason": "Inert synthetic fixture",
                    }
                )
        progress = inspect_progress(order, decisions)
        template = json.loads(
            (Path(__file__).resolve().parents[2] / "records/curation/mbpp-4-development.json").read_text()
        )
        template["evaluator"]["exposed_task_ids"].append("Mbpp/999")
        records = []
        for category, ids in progress["retained"].items():
            for task_id in ids:
                record = deepcopy(template)
                record["public"]["task_id"] = task_id
                record["evaluator"]["designated_bug"]["category"] = category
                record["evaluator"]["exposed_task_ids"].append(task_id)
                material = digest({k: v for k, v in record.items() if k != "reviews"})
                for review in record["reviews"]:
                    review["material_sha256"] = material
                    review["evidence_url"] = (
                        "https://github.com/florinbrunner/python-test-anchoring/issues/11#fixture-only"
                    )
                records.append(DataTask(record))
        completed = approve_panel(order, decisions, records)
        self.assertTrue(completed["candidate_roster_complete"])
        with self.assertRaisesRegex(ValueError, "overlap"):
            check_evaluation_exposure(completed, ["Mbpp/999"])
        with self.assertRaisesRegex(ValueError, "unique"):
            approve_panel(order, decisions, records[:-1] + [records[0]])
        changed = records[0].evaluator_bundle()
        changed["reviews"] = []
        with self.assertRaisesRegex(ValueError, "Two human"):
            approve_panel(order, decisions, [DataTask(changed)] + records[1:])
        changed = records[0].evaluator_bundle()
        changed["evaluator"]["designated_bug"]["category"] = "collection"
        material = digest({k: v for k, v in changed.items() if k != "reviews"})
        for review in changed["reviews"]:
            review["material_sha256"] = material
        with self.assertRaisesRegex(ValueError, "category"):
            approve_panel(order, decisions, [DataTask(changed)] + records[1:])
