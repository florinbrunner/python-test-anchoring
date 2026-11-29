from __future__ import annotations

import json
import tempfile
import unittest
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

from src.test_anchoring.data.evaluation_contracts import EvaluationDataTask
from src.test_anchoring.inference import primary_successor as successor
from src.test_anchoring.inference import response_envelope
from src.test_anchoring.inference.adapter import authorize
from src.test_anchoring.inference.evaluation_runtime import _verify_cd_budget
from src.test_anchoring.inference.manifest import canonical, digest, make_manifest
from src.test_anchoring.inference.review_timing import verify
from src.test_anchoring.inference.secondary import PRIMARY_EXCLUSION_EVIDENCE, PRIMARY_EXCLUSION_PATH
from src.test_anchoring.scoring.artifacts import collect
from tests.inference.test_inference import FakeTokenizer, fixtures

ROOT = Path(__file__).resolve().parents[2]


class SuccessorTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        path = self.root / successor.PARENT_RECORD["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((ROOT / successor.PARENT_RECORD["path"]).read_bytes())
        material = json.loads(path.read_bytes())
        material["evaluator"]["designated_bug"]["source"] += "\n"
        material_ref = self._write(successor.MATERIAL["path"], material)
        self._replace_constant("MATERIAL", material_ref)
        lineage = self._write(
            successor.LINEAGE["path"], {"original_record_sha256": successor.PARENT_RECORD["sha256"]}
        )
        self._replace_constant("LINEAGE", lineage)
        qualification = self._write(
            successor.QUALIFICATION["path"],
            {
                "exact_v2_record_sha256": material_ref["sha256"],
                "lineage_sha256": lineage["sha256"],
                "isolated_qualification": "pass",
            },
        )
        self._replace_constant("QUALIFICATION", qualification)
        self.v1 = self._task(successor.PARENT_RECORD)
        self.v2 = self._task(successor.MATERIAL)
        parent = self._manifest(self.v1, successor.PARENT_RUN_ID)
        for row in parent["requests"]:
            row["shard"] = 98
        parent_ref = self._write("records/parent.json", parent)
        self._replace_constant("PARENT_MANIFEST_FILE_SHA256", parent_ref["sha256"])
        scope_ref = self._write(
            "records/parent-scope.json",
            {
                "run_id": successor.PARENT_RUN_ID,
                "requests": 594,
                "held_requests": {"task": successor.TASK_ID, "count": 6, "shard": 98},
                "allocations": [{"shards": [0, 2]}],
            },
        )
        self._replace_constant("PARENT_SCOPE_SHA256", scope_ref["sha256"])
        self.manifest = self._manifest(self.v2, successor.RUN_ID)
        self.manifest_ref = self._write("config/freeze/generation-manifest.json", self.manifest)
        row = self.manifest["requests"][3]
        render = {
            key: row[key]
            for key in ("bundle_sha256", "prompt", "prompt_sha256", "prompt_token_ids", "prompt_tokens")
        }
        self.render = render | {
            "task_id": successor.TASK_ID,
            "material_version": 2,
            "condition": "B",
            "input_sha256": successor.RENDER_INPUT_SHA256,
            "tokenizer": self.manifest["model"],
            "new_gpu_seconds": 0,
            "generation_authorized": False,
        }
        self.freeze = {
            "version": 3,
            "evidence_type": "review_timing_freeze",
            "manifest_sha256": digest(self.manifest),
            "batches": [[0]],
            "parent_manifest": parent_ref,
            "parent_scope": scope_ref,
            "material": successor.MATERIAL,
            "lineage": successor.LINEAGE,
            "qualification": successor.QUALIFICATION,
            "B_render": self._write("records/render.json", self.render),
            "review_state_path": successor.STATE_PATH,
        }
        self.freeze_ref = self._write("config/freeze/review-timing.json", self.freeze)
        self.row = {
            "task_id": successor.TASK_ID,
            "material_sha256": self.v2.material_sha256,
            "task": successor.MATERIAL,
            "critical_reason": "",
            "disputes_resolved": False,
            "outcome_exposed_humans": [],
            "material_flag": successor.FLAG,
            "human_resolution": None,
        }
        self._state()
        self.resolution = {
            "version": 1,
            "task_id": successor.TASK_ID,
            "material_version": 2,
            "material_sha256": self.v2.material_sha256,
            "flag": successor.FLAG,
            "human": "florinbrunner",
            "native_evidence": {
                "thread": "00000000-0000-4000-8000-000000000001",
                "turn": "00000000-0000-4000-8000-000000000002",
                "item": "00000000-0000-4000-8000-000000000003",
            },
            "decisions": dict.fromkeys(("specification_domain", "reference", "defect", "witness"), True),
        }

    def _replace_constant(self, name, value):
        patcher = patch.object(successor, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _task(self, ref):
        return EvaluationDataTask(json.loads((self.root / ref["path"]).read_bytes()))

    def _write(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(canonical(value))
        return {"path": relative, "sha256": digest(value)}

    @staticmethod
    def _manifest(task, run_id, arms=("A", "B")):
        values = fixtures(purpose="evaluation")
        values.update(
            run_id=run_id,
            bundles=[
                {
                    "condition": arm,
                    "material_sha256": task.material_sha256,
                    "bundle": task.generation_bundle(arm, preparation=True),
                }
                for arm in arms
            ],
            shard_size=6,
            tokenizer=FakeTokenizer(),
        )
        return make_manifest(**values)

    def _state(self):
        return self._write(
            self.freeze["review_state_path"],
            {"version": self.freeze["version"], "freeze": self.freeze_ref, "tasks": [self.row]},
        )

    def _resolve(self):
        self.row["disputes_resolved"] = True
        self.row["human_resolution"] = self._write("records/private-resolution.json", self.resolution)
        return self._state()

    def _authorize(self, shards=(0,), *, policy=True, cd_preflight=True):
        research = json.loads((ROOT / "config/research.json").read_bytes())
        research_ref = self._write("config/research.json", research | {"evaluation_enabled": True})
        self._write("config/models.json", json.loads((ROOT / "config/models.json").read_bytes()))
        self._write(
            "config/freeze/generation-authorization.json",
            {
                "version": 1,
                "purpose": "evaluation",
                "manifest_sha256": self.manifest_ref["sha256"],
                "research_sha256": research_ref["sha256"],
                "evidence": [
                    self._write(
                        "records/preflight.json",
                        {"evidence_type": "compute_preflight", "launch_authorized": True}
                        | (
                            {"task": "T078", "scope_sha256": successor.CD_PROPOSAL}
                            if self.manifest["run_id"] == successor.CD_RUN_ID and cd_preflight
                            else {}
                        ),
                    ),
                    self.freeze_ref,
                    self._write(
                        PRIMARY_EXCLUSION_PATH,
                        {
                            "version": 1,
                            "evidence_type": PRIMARY_EXCLUSION_EVIDENCE,
                            "run_id": self.manifest["run_id"],
                            "manifest_sha256": digest(self.manifest),
                        },
                    ),
                    self._write(
                        "config/freeze/evaluation-runtime.json",
                        {"route": "primary", "approved": True, "shards": list(shards)},
                    ),
                ]
                + ([self._policy()] if self.manifest["run_id"] == successor.CD_RUN_ID and policy else []),
            },
        )
        return authorize(self.root, "evaluation")

    def test_generation_requires_current_exact_blind_v2_disposition(self):
        self.assertEqual(
            verify(self.root, self.manifest, self.freeze_ref)[0], {"Mbpp/56": "validation_pending"}
        )
        with self.assertRaisesRegex(ValueError, "unresolved material"):
            self._authorize()
        state = self._resolve()
        self.assertEqual(self._authorize()[1]["review_timing"], {"freeze": self.freeze_ref, "shards": [0]})
        self.assertEqual(
            verify(self.root, self.manifest, self.freeze_ref, state, final=True)[0], {"Mbpp/56": "released"}
        )
        self.row["outcome_exposed_humans"] = ["florinbrunner"]
        self._state()
        with self.assertRaisesRegex(ValueError, "snapshot is not current"):
            verify(self.root, self.manifest, self.freeze_ref, state, final=True)
        with self.assertRaisesRegex(ValueError, "unresolved material"):
            self._authorize()

    def test_rejects_v1_decision_foreign_cells_and_allocation(self):
        self.resolution["material_version"] = 1
        self._resolve()
        with self.assertRaisesRegex(ValueError, "unresolved material"):
            self._authorize()
        self.resolution["material_version"] = 2
        self._resolve()
        with self.assertRaisesRegex(ValueError, "frozen automated-review batch"):
            self._authorize(shards=(98,))
        other = deepcopy(self.manifest)
        other["requests"] = other["requests"][:3]
        with self.assertRaisesRegex(ValueError, "six frozen"):
            successor.validate_schedule(other)

    def test_rejects_wrong_render_and_standalone_scoring(self):
        self.freeze["B_render"] = self._write(
            "records/render.json", self.render | {"prompt_token_ids": [999]}
        )
        self.freeze_ref = self._write("config/freeze/review-timing.json", self.freeze)
        with self.assertRaisesRegex(ValueError, "verified rendering"):
            self._authorize()
        plan = self._write(
            "records/plan.json",
            {
                "version": 3,
                "evidence_kind": "heldout",
                "manifest": self.manifest_ref,
                "implementations": [],
                "response_context": {},
                "primary_response_context": None,
                "review_timing": {},
            },
        )
        with self.assertRaisesRegex(ValueError, "only be collected in the primary A/B replay"):
            collect(self.root, plan["path"], plan["sha256"], "missing", "unused", primary_ab_only=True)

    def _policy(self):
        return self._write(
            "config/freeze/response-policy.json",
            {
                "version": 1,
                "evidence_type": "response_policy_freeze",
                "policy_id": response_envelope.POLICY,
                "proposal_sha256": response_envelope.PROPOSAL,
                "manifest": self.manifest_ref,
                "scope": "all_requests_conditions_seeds_models",
            },
        )

    def _cd_fixture(self):
        self.manifest = self._manifest(self.v2, successor.CD_RUN_ID, successor.CD_ARMS)
        self.manifest_ref = self._write("config/freeze/generation-manifest.json", self.manifest)
        self._replace_constant("CD_SUCCESSOR_SHA256", self.manifest_ref["sha256"])
        parent = self._manifest(self.v1, successor.PARENT_RUN_ID, successor.CD_ARMS)
        for row in parent["requests"]:
            row["ordinal"] += 594
            row["shard"] = 99
        parent_ref = self._write("records/parent.json", parent)
        self._replace_constant("PARENT_MANIFEST_FILE_SHA256", parent_ref["sha256"])
        rows = self.manifest["requests"]
        scope = self._write(
            "records/cd-scope.json",
            {
                "original_manifest_sha256": parent_ref["sha256"],
                "successor_manifest": {"sha256": self.manifest_ref["sha256"]},
                "repair": {
                    "mapping": [
                        {
                            "condition": row["condition"],
                            "seed": row["seed"],
                            "original_held_id": prior["request_id"],
                            "original_ordinal": prior["ordinal"],
                            "original_shard": 99,
                            "successor_id": row["request_id"],
                            "prompt_sha256": row["prompt_sha256"],
                            "prompt_tokens": row["prompt_tokens"],
                        }
                        for prior, row in zip(parent["requests"], rows, strict=True)
                    ],
                },
                "allocations": [
                    {
                        "run_id": successor.CD_RUN_ID,
                        "shards": [0],
                        "count": 6,
                        "request_rows_sha256": digest(rows),
                        "requests": [r["request_id"] for r in rows],
                    },
                ],
            },
        )
        self._replace_constant("CD_PROPOSAL", scope["sha256"])
        patcher = patch("src.test_anchoring.data.review_timing.CD_PROPOSAL", scope["sha256"])
        patcher.start()
        self.addCleanup(patcher.stop)
        cpu_rows = [
            rows[0],
            rows[3],
            rows[0],
            rows[3],
            self._manifest(self.v2, successor.RUN_ID)["requests"][3],
        ]
        cpu_input = self._write(
            "records/cd-tokenizer-input.json",
            {
                "model": self.manifest["model"],
                "successor_manifest_sha256": self.manifest_ref["sha256"],
                "rows": cpu_rows,
            },
        )
        self._replace_constant("CD_TOKENIZER_INPUT_SHA256", cpu_input["sha256"])
        self.cpu_receipt = {
            "evidence_type": "cd_pinned_tokenizer_cpu_readback",
            "status": "all_five_baseline_and_candidate_renders_matched",
            "successor_manifest_sha256": self.manifest_ref["sha256"],
            "input_sha256": cpu_input["sha256"],
            "tokenizer_revision": self.manifest["model"]["tokenizer_revision"],
            "rows": [
                {k: row[k] for k in ("condition", "prompt_sha256", "prompt_tokens")} for row in cpu_rows
            ],
            "new_gpu_seconds": 0,
            "generation_authorized": False,
        }
        self.scheduler_rows = [
            [
                job,
                "team18-evaluation",
                "fbrunner3",
                "coc",
                "coc-gpu",
                "COMPLETED",
                "0:0",
                "100",
                "60",
                "gres/gpu:a100=1",
                "start",
                "end",
            ]
            for job in successor.CD_PREDECESSORS
        ]
        self.cd_return: dict[str, Any] = {
            "accounting": {
                "observed_utc": datetime.fromtimestamp(successor.CD_OWNER_AT, UTC).isoformat(),
                "scheduler_rows": self.scheduler_rows,
                "journal_sha256_by_job": successor.CD_PREDECESSORS,
                "active_course_evaluation_gpu_rows": [],
                "confirmed_prior_gpu_seconds": 36000,
                "scope_sha256": scope["sha256"],
            },
            "tokenizer": self.cpu_receipt,
            "cpu_job_id": "1234",
        }
        del self.freeze["B_render"]
        self.freeze.update(
            version=4,
            parent_manifest=parent_ref,
            parent_scope=scope,
            cd_scope=scope,
            cd_tokenizer_input=cpu_input,
            manifest_sha256=self.manifest_ref["sha256"],
            review_state_path=successor.CD_STATES[successor.CD_RUN_ID],
        )
        self._cd_approval()

    def _cd_approval(self, preflight=None):
        if preflight is None:
            preflight = {
                "prior_budget_verified": True,
                "remote_receipt_sha256": digest(self.cd_return),
                "remote_receipt": self.cd_return,
            }
        self.cd_budget = {"version": 2, "prior_gpu_seconds": 0, "total_gpu_seconds": 64800}
        self.cd_owner = {
            "version": 1,
            "evidence_type": "cd_owner_approval",
            "approved": True,
            "scope_sha256": self.freeze["cd_scope"]["sha256"],
            "owner_item": successor.CD_OWNER_ITEM,
            "budget": self._write("records/budget.json", self.cd_budget),
            "pace_preflight": self._write("records/cd-preflight.json", preflight),
            "expires_at": successor.CD_EXPIRY,
        }
        self.freeze["cd_approval"] = self._write("records/cd-owner.json", self.cd_owner)
        self.freeze_ref = self._write("config/freeze/review-timing.json", self.freeze)
        self.state_ref = self._state()

    def test_cd_successor_requires_current_review_and_direct_policy(self):
        self._cd_fixture()
        with self.assertRaisesRegex(ValueError, "unresolved material"):
            self._authorize()
        state = self._resolve()
        verified, authority = self._authorize()
        self.assertEqual(verified, self.manifest)
        self.assertEqual(authority["cd_allocation"], 8)
        self.assertEqual(authority["cd_budget"], self.cd_owner["budget"])
        self.assertEqual(verify(self.root, self.manifest, self.freeze_ref, state)[0], {"Mbpp/56": "released"})
        with self.assertRaisesRegex(ValueError, "own affirmative T078 compute preflight"):
            self._authorize(cd_preflight=False)
        with self.assertRaisesRegex(ValueError, "directly bound response policy"):
            self._authorize(policy=False)
        with self.assertRaisesRegex(ValueError, "frozen automated-review batch"):
            self._authorize(shards=(0, 99))
        self.row["outcome_exposed_humans"] = ["florinbrunner"]
        self._state()
        with self.assertRaisesRegex(ValueError, "snapshot is not current"):
            verify(self.root, self.manifest, self.freeze_ref, state, final=True)

    def test_cd_accepts_only_exact_local_tokenizer_and_separate_accounting(self):
        self._cd_fixture()
        self._resolve()
        local = self._write("records/local-tokenizer.json", {"tokenizer": self.cpu_receipt})
        self._replace_constant("CD_LOCAL_TOKENIZER_SHA256", local["sha256"])
        accounting = self.cd_return["accounting"]
        preflight = {
            "prior_budget_verified": True,
            "remote_receipt_sha256": digest(accounting),
            "remote_receipt": {"accounting": accounting},
            "local_tokenizer": local,
        }
        self._cd_approval(preflight)
        self.assertEqual(self._authorize()[1]["cd_allocation"], 8)
        for invalid, error in (
            (preflight | {"remote_receipt": self.cd_return}, "C/D PACE return"),
            (
                preflight | {"remote_receipt_sha256": digest(preflight["remote_receipt"])},
                "verified PACE return",
            ),
            (
                preflight | {"local_tokenizer": self._write("records/other-local.json", {"tokenizer": {}})},
                "reviewed local tokenizer receipt",
            ),
        ):
            with self.subTest(error=error):
                self._cd_approval(invalid)
                with self.assertRaisesRegex(ValueError, error):
                    self._authorize()

    def test_cd_response_refuses_equivalent_secondary_policy_reference(self):
        self._cd_fixture()
        self._resolve()
        self._authorize()
        gate = "config/freeze/generation-authorization.json"
        approval = json.loads((self.root / gate).read_bytes())
        data = json.loads((self.root / self._policy()["path"]).read_bytes())
        other = self._write("records/cd-policy-alias.json", data)
        approval["evidence"].append(other)
        original_approval = self._write(gate, approval)
        context = {
            "manifest": self.manifest_ref,
            "authorization": original_approval,
            "policy": self._policy(),
        }
        self.assertEqual(response_envelope._context(self.root, context)[0], self.manifest)
        with self.assertRaisesRegex(ValueError, "canonical allocation policy"):
            response_envelope._context(self.root, context | {"policy": other})

    def test_cd_successor_refuses_wrong_tokens_receipt_and_scope(self):
        self._cd_fixture()
        self._resolve()
        self.cpu_receipt["rows"][0]["prompt_sha256"] = "0" * 64
        self._cd_approval()
        with self.assertRaisesRegex(ValueError, "verified CPU tokenizer"):
            self._authorize()
        self.cpu_receipt["rows"][0]["prompt_sha256"] = self.manifest["requests"][0]["prompt_sha256"]
        self.cd_return["accounting"]["active_course_evaluation_gpu_rows"] = [["unresolved"]]
        self._cd_approval()
        with self.assertRaisesRegex(ValueError, "ten predecessors"):
            self._authorize()

    def test_cd_budget_requires_exact_ten_charges_without_double_counting(self):
        self._cd_fixture()
        self._resolve()
        _, authority = self._authorize()
        receipts = {
            row[0]: {
                "reserved_gpu_seconds": 3600,
                "reservation_sha256": successor.CD_PREDECESSORS[row[0]],
                "elapsed_seconds": int(row[7]),
                "scheduler_accounting_sha256": digest(row),
                "terminal_state": row[5],
                "exit_code": row[6],
            }
            for row in self.scheduler_rows
        }
        _verify_cd_budget(self.root, authority, self.cd_budget, receipts)
        with self.assertRaisesRegex(ValueError, "charge the ten verified reservations"):
            _verify_cd_budget(self.root, authority, self.cd_budget | {"prior_gpu_seconds": 36000}, receipts)
        receipts.pop("7403847")
        with self.assertRaisesRegex(ValueError, "charge the ten verified reservations"):
            _verify_cd_budget(self.root, authority, self.cd_budget, receipts)

    def test_cd_successor_collects_only_its_six_slots(self):
        self._cd_fixture()
        state = self._resolve()
        self._authorize()
        plan = self._write(
            "records/cd-plan.json",
            {
                "version": 3,
                "evidence_kind": "heldout",
                "manifest": self.manifest_ref,
                "implementations": [successor.assessment_material(self.root)[0]],
                "response_context": {
                    "manifest": self.manifest_ref,
                    "policy": self._policy(),
                    "authorization": {
                        "path": "config/freeze/generation-authorization.json",
                        "sha256": digest(
                            json.loads(
                                (self.root / "config/freeze/generation-authorization.json").read_bytes()
                            )
                        ),
                    },
                },
                "primary_response_context": None,
                "review_timing": {"freeze": self.freeze_ref, "state": state},
            },
        )
        snapshot = self._write(
            "records/cd-snapshot.json",
            {"version": 1, "plan_sha256": plan["sha256"], "generations": [], "assessments": []},
        )
        references = (self.root, plan["path"], plan["sha256"], snapshot["path"], snapshot["sha256"])
        result = collect(*references, primary_cd_only=True, primary_successor=True)
        self.assertEqual(
            (result["scoring_scope"], result["expected_cells"], result["scored_cells"]), ("primary_cd", 6, 0)
        )
        with self.assertRaisesRegex(ValueError, "reviewed C/D scoring scope"):
            collect(*references, primary_ab_only=True, primary_successor=True)
