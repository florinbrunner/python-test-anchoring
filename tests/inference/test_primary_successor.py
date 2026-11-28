from __future__ import annotations

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from src.test_anchoring.data.evaluation_contracts import EvaluationDataTask
from src.test_anchoring.inference import primary_successor as successor
from src.test_anchoring.inference.adapter import authorize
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
    def _manifest(task, run_id):
        values = fixtures(purpose="evaluation")
        values.update(
            run_id=run_id,
            bundles=[
                {
                    "condition": arm,
                    "material_sha256": task.material_sha256,
                    "bundle": task.generation_bundle(arm, preparation=True),
                }
                for arm in ("A", "B")
            ],
            shard_size=6,
            tokenizer=FakeTokenizer(),
        )
        return make_manifest(**values)

    def _state(self):
        return self._write(
            successor.STATE_PATH, {"version": 3, "freeze": self.freeze_ref, "tasks": [self.row]}
        )

    def _resolve(self):
        self.row["disputes_resolved"] = True
        self.row["human_resolution"] = self._write("records/private-resolution.json", self.resolution)
        return self._state()

    def _authorize(self, shards=(0,)):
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
                        {"evidence_type": "compute_preflight", "launch_authorized": True},
                    ),
                    self.freeze_ref,
                    self._write(
                        PRIMARY_EXCLUSION_PATH,
                        {
                            "version": 1,
                            "evidence_type": PRIMARY_EXCLUSION_EVIDENCE,
                            "run_id": successor.RUN_ID,
                            "manifest_sha256": digest(self.manifest),
                        },
                    ),
                    self._write(
                        "config/freeze/evaluation-runtime.json",
                        {"route": "primary", "approved": True, "shards": list(shards)},
                    ),
                ],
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
