"""Inactive fixed three-task preparation; synthetic tokenization is not PACE feasibility evidence."""

import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.curation import development_small_batch01  # noqa: F401
from scripts.pilot import followup, one_task
from scripts.pilot.test_one_task import InertTokenizer
from src.test_anchoring.inference.manifest import PUBLIC, sha_text

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "records/compute/development-small-batch-01/checkpoint-evidence.json"
ENVIRONMENT = ROOT / "records/compute/2026-11-12-standard-cpu-install/environment.json"


class SmallBatchPilotTests(unittest.TestCase):
    def prepared(self, root):
        followup.response_policy()  # Import trusted policy code before the candidate-parser denial.
        with (
            patch("ast.parse", side_effect=AssertionError("no candidate source parser")),
            patch("builtins.compile", side_effect=AssertionError("no candidate source compilation")),
            patch(
                "src.test_anchoring.data.contracts.DataTask",
                side_effect=AssertionError("no host candidate constructor"),
            ),
        ):
            return one_task.prepare(
                ROOT,
                EVIDENCE,
                ENVIRONMENT,
                root / "public-inputs",
                response_envelope=True,
                fixed_small_batch=True,
                run_id="team18-pilot-111122223333",
            )

    def test_exact_eighteen_scope_and_public_boundary_with_synthetic_rendering(self):
        with tempfile.TemporaryDirectory() as temporary:
            inputs = self.prepared(Path(temporary))
            self.assertEqual(inputs["expected_requests"], 18)
            self.assertEqual(inputs["review_route"], "default_two_humans")
            self.assertEqual(
                [row["task_id"] for row in inputs["data_approval"]["materials"]],
                ["Mbpp/100", "Mbpp/555", "Mbpp/77"],
            )
            self.assertTrue(all(row["reviews"] == [] for row in inputs["data_approval"]["materials"]))
            for row in inputs["bundles"]:
                self.assertEqual(
                    set(row["bundle"]), PUBLIC | ({"implementation"} if row["condition"] == "B" else set())
                )
                self.assertFalse(
                    set(row["bundle"]) & {"reference", "witness", "provenance", "exposure", "reviews"}
                )
            synthetic = copy.deepcopy(inputs)
            synthetic["chat_template_sha256"] = sha_text(InertTokenizer.chat_template)
            frozen = one_task.freeze_requests(synthetic, InertTokenizer())
            self.assertEqual(len(frozen["requests"]), 18)
            self.assertEqual({row["shard"] for row in frozen["requests"]}, {0})
            self.assertEqual(
                [(row["task_id"], row["condition"], row["seed"]) for row in frozen["requests"]],
                [
                    (task, condition, seed)
                    for task in ("Mbpp/100", "Mbpp/555", "Mbpp/77")
                    for condition in ("A", "B")
                    for seed in (11, 22, 33)
                ],
            )
            synthetic["request_schedule"][0]["seed"] = 44
            with self.assertRaisesRegex(ValueError, "eighteen-request schedule"):
                one_task.freeze_requests(synthetic, InertTokenizer())
            with self.assertRaisesRegex(ValueError, "tokenizer template differs"):
                one_task.freeze_requests(inputs, InertTokenizer())
            self.assertEqual(one_task.scope_layout({}), (["Mbpp/4"], [("A", "Mbpp/4"), ("B", "Mbpp/4")], 6))
            with self.assertRaises(ValueError):
                one_task.scope_layout(dict(inputs, material_batch="arbitrary-new-batch"))

    def test_missing_reviews_and_owner_approval_fail_closed_before_launch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            inputs = self.prepared(root)
            with self.assertRaisesRegex(ValueError, "Two authentic human"):
                one_task.require_small_batch_reviews(inputs)
            # Trusted synthetic attestations test shape/content binding; no real verdicts are supplied.
            synthetic = copy.deepcopy(inputs)
            for row in synthetic["data_approval"]["materials"]:
                row["reviews"] = [
                    dict(
                        human=human,
                        material_sha256=row["material_sha256"],
                        specification=True,
                        witness=True,
                        evidence_url="https://github.com/florinbrunner/python-test-anchoring/issues/0#synthetic-fixture",
                    )
                    for human in ("florinbrunner", "AarnavSawant")
                ]
            one_task.require_small_batch_reviews(synthetic)
            for mutation in ("duplicate", "stale", "missing_task"):
                changed = copy.deepcopy(synthetic)
                if mutation == "duplicate":
                    changed["data_approval"]["materials"][0]["reviews"][1]["human"] = "florinbrunner"
                elif mutation == "stale":
                    changed["data_approval"]["materials"][0]["reviews"][0]["material_sha256"] = "a" * 64
                else:
                    changed["data_approval"]["materials"].pop()
                with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                    one_task.require_small_batch_reviews(changed)
            for name in followup.ENVELOPE_MEMBERS:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((ROOT / name).read_bytes())
            (root / "SOURCE_COMMIT").write_text("0" * 40 + "\n")
            (root / "source-files.json").write_bytes(
                one_task.canonical(
                    {name: followup.sha((ROOT / name).read_bytes()) for name in followup.ENVELOPE_MEMBERS}
                )
            )
            scope = followup.scope(root, root / "public-inputs")
            self.assertEqual(scope["expected_requests"], 18)
            self.assertFalse(scope["approved"])
            with self.assertRaisesRegex(ValueError, "Two authentic human"):
                followup.approved_scope(root, root / "public-inputs")
