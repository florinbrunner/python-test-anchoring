"""Inert released-allocation fixtures. No Docker or source execution."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.evaluation import assess
from src.test_anchoring.analysis.paired import IncompleteAnalysis
from src.test_anchoring.data.evaluation_contracts import EvaluationDataTask
from src.test_anchoring.inference.manifest import digest, make_manifest
from src.test_anchoring.inference.review_timing import bound
from src.test_anchoring.inference.secondary import PRIMARY_EXCLUSION_EVIDENCE, PRIMARY_EXCLUSION_PATH
from src.test_anchoring.scoring import batches
from src.test_anchoring.scoring.artifacts import collect
from tests.data.test_review_timing import material
from tests.inference.test_inference import fixtures, record
from tests.inference.test_response_envelope import EnvelopeFixture
from tests.scoring.test_batches import CompactTokenizer
from tests.scoring.test_records import execution


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class EvaluationAssessmentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.parent = Path(temporary.name).resolve()
        self.root = self.parent / "allocation"
        self.root.mkdir()
        self.real_root_check = assess._root
        self.enterContext(patch.object(assess, "_root", side_effect=lambda path: path.resolve()))
        self.verify_runtime = self.enterContext(
            patch.object(
                assess.restricted_image, "verify_inputs", side_effect=lambda image: image["image_id"]
            )
        )
        review = self.enterContext(
            patch("src.test_anchoring.inference.review_timing.verify", side_effect=self.inert_review)
        )
        self.enterContext(patch.object(assess, "verify", review))
        self.enterContext(patch.object(batches, "verify", review))

        self.manifest, self.runtime = self.material_and_runtime()
        self.envelope = EnvelopeFixture(self.root, self.manifest)
        self.state = {
            "statuses": dict.fromkeys({r["task_id"] for r in self.manifest["requests"]}, "released")
        }
        self.freeze = record(
            self.root,
            "config/freeze/review-timing.json",
            {
                "version": 2,
                "evidence_type": "review_timing_freeze",
                "evaluation": self.state["statuses"],
                "batches": [[i] for i in range(0, 200, 2)],
                "review_state_path": "config/freeze/current-state.json",
            },
        )
        self.timing = {"freeze": self.freeze, "state": self.write_state()}
        original = self.envelope.context["authorization"]["path"]
        auth = self.read(original)
        auth["evidence"] += [
            self.freeze,
            record(
                self.root,
                PRIMARY_EXCLUSION_PATH,
                {
                    "version": 1,
                    "evidence_type": PRIMARY_EXCLUSION_EVIDENCE,
                    "run_id": self.manifest["run_id"],
                    "manifest_sha256": digest(self.manifest),
                },
            ),
            record(
                self.root,
                "config/freeze/evaluation-runtime.json",
                {"approved": True, "route": "primary", "shards": [0]},
            ),
        ]
        self.envelope.context["authorization"] = record(self.root, original, auth)
        fence = chr(96) * 3
        self.selection: dict[str, Any] = {
            "version": 1,
            "response_context": self.envelope.context,
            "review_timing": self.timing,
            "shards": [0],
            "generations": [
                self.generation(0, b"inert accepted body\n"),
                self.generation(1, f"{fence}other\ninert rejected\n{fence}\n".encode()),
                self.generation(2, b"inert infrastructure report", infrastructure=True),
            ],
            "runtime": self.runtime,
        }

    def material_and_runtime(self):
        args = fixtures(conditions=("A", "B", "C", "D"), purpose="evaluation")
        args.update(
            run_id="team18-primary-prospective-t085-inert",
            shard_size=6,
            tokenizer=CompactTokenizer(),
            bundles=[],
        )
        adoption = []
        pairs = {}
        for i in range(100):
            task_id = f"fixture-{i:03}"
            payload = material(task_id, "evaluation")
            payload["public"].update(
                specification="Return the integer argument.",
                signature="identity(value: int) -> int",
                domain={"id": "evaluation_integer_to_integer_v1", "description": "An integer."},
                output="The input integer.",
            )
            payload["evaluator"]["reference"] = "def identity(value):\n    return value\n"
            payload["evaluator"]["designated_bug"]["source"] = "def identity(value):\n    return value + 1\n"
            payload["evaluator"]["witness"].update(args=[1], expected=1, buggy_expected=2)
            task = EvaluationDataTask(payload)
            source = record(self.root, f"records/curation/{task_id}.json", payload)
            version = 2 if i == 0 else 1
            adoption.append(
                {
                    "task_id": task_id,
                    "material_version": version,
                    "review_material_sha256": f"sha256:{task.material_sha256}",
                    "record": source | {"sha256": f"sha256:{source['sha256']}"},
                }
            )
            pairs[task_id] = {
                "material_version": version,
                "material_sha256": task.material_sha256,
                "record_sha256": source["sha256"],
                "reference_sha256": sha(payload["evaluator"]["reference"].encode()),
                "designated_bug_sha256": sha(payload["evaluator"]["designated_bug"]["source"].encode()),
            }
            args["bundles"].extend(
                {
                    "condition": condition,
                    "material_sha256": task.material_sha256,
                    "bundle": task.generation_bundle(condition, preparation=True),
                }
                for condition in ("A", "B", "C", "D")
            )
        adopted = record(self.root, assess.ADOPTION, {"version": 1, "task": "T076", "materials": adoption})
        projection = record(self.root, "records/runtime/projection.json", {"tasks": pairs})
        registry = record(self.root, assess.REGISTRY, {"inert": "projected registry fixture"})
        binding = record(
            self.root,
            assess.BINDINGS,
            {
                "ordered_primary_adoption_sha256": f"sha256:{adopted['sha256']}",
                "projection_sha256": f"sha256:{projection['sha256']}",
                "projected_registry_sha256": f"sha256:{registry['sha256']}",
            },
        )
        shared = {
            "base_image": "inert pinned base",
            "dependency_base": {},
            "host_inputs_sha256": {},
            "profile_sha256": digest("inert profile fixture"),
        }
        image_inputs = {assess.REGISTRY: registry["sha256"]}
        preparation = record(
            self.root,
            "records/runtime/preparation.json",
            {
                **shared,
                "version": 1,
                "image_id": None,
                "evidence_type": "inactive-held-out-assessment-preparation",
                "image_inputs_sha256": image_inputs,
                "materials": {
                    "adoption_sha256": adopted["sha256"],
                    "projection_sha256": projection["sha256"],
                    "implementation_registry_sha256": registry["sha256"],
                    "bindings_sha256": binding["sha256"],
                },
            },
        )
        image = record(
            self.root,
            assess.IMAGE,
            {**shared, "image_id": f"sha256:{digest('inert image')}", "inputs_sha256": image_inputs},
        )
        qualification = record(
            self.root,
            "records/runtime/qualification.json",
            {"image_id": self.read(assess.IMAGE)["image_id"], "evidence_type": "inert qualification fixture"},
        )
        return make_manifest(**args), {
            "image": image,
            "preparation": preparation,
            "projection": projection,
            "qualification": qualification,
        }

    def read(self, name):
        return json.loads((self.root / name).read_bytes())

    def write_state(self):
        return record(self.root, "config/freeze/current-state.json", self.state)

    def inert_review(self, root, manifest, freeze, state_ref=None, *, final=False):
        self.assertEqual(manifest, self.manifest)
        bound(root, freeze)
        state_ref = state_ref if state_ref is not None else self.write_state()
        statuses = bound(root, state_ref)["statuses"]
        if final and any(status != "released" for status in statuses.values()):
            raise ValueError("inert fixture is held")
        return statuses, state_ref

    def generation(self, index, raw, *, infrastructure=False):
        request = self.manifest["requests"][index]
        path = f"records/runs/generations/{digest(self.manifest)}/{request['ordinal']:08d}"
        generation = self.envelope.generation(index, raw, name=path)
        if infrastructure:
            receipt = self.read(f"{path}/receipt.json")
            receipt.update(status="infrastructure_error", suite_sha256=None)
            generation["receipt_sha256"] = record(self.root, f"{path}/receipt.json", receipt)["sha256"]
            (self.root / path / "suite.py").unlink()
        return {"request_id": request["request_id"], **generation}

    def prepare(self):
        selection = record(self.root, "reviewed-selection.json", self.selection)
        return assess.prepare(self.root, selection["path"], selection["sha256"])

    def authorize_fixture(self, prepared):
        value = self.read(prepared["path"])
        approval = record(
            self.root,
            assess.APPROVAL,
            {
                "version": 1,
                "purpose": "evaluation",
                "image_manifest_sha256": self.runtime["image"]["sha256"],
                "registry_sha256": sha((self.root / assess.REGISTRY).read_bytes()),
                "research_sha256": sha((self.root / "config/research.json").read_bytes()),
                "schedule_sha256": value["schedule"]["sha256"],
                "evidence": [prepared, self.envelope.context["authorization"], self.runtime["qualification"]],
            },
        )
        authority = {
            "purpose": "evaluation",
            "authorization_sha256": approval["sha256"],
            "registry_sha256": self.read(assess.APPROVAL)["registry_sha256"],
            "input_index_sha256": value["inputs"]["sha256"],
            "authorized_request_ids": [self.selection["generations"][0]["request_id"]],
        }
        return approval, authority

    def test_only_released_exact_outcomes_are_staged_and_missing_cells_are_scheduled(self):
        with patch.object(assess.request_backend, "run_request") as backend:
            prepared = self.prepare()
            backend.assert_not_called()
        value = self.read(prepared["path"])
        schedule = self.read(value["schedule"]["path"])
        self.assertEqual(
            [r["request_id"] for r in schedule["requests"]],
            [r["request_id"] for r in self.manifest["requests"][:6]],
        )
        inputs = self.read(value["inputs"]["path"])["inputs"]
        self.assertEqual(len(inputs), 1)
        self.assertEqual(inputs[0]["request_id"], self.selection["generations"][0]["request_id"])
        self.assertIsNotNone(value["generations"][1]["admission"])
        self.assertIsNone(value["generations"][2]["admission"])
        self.assertFalse((self.root / assess.APPROVAL).exists())
        with self.assertRaisesRegex(ValueError, "will not overwrite"):
            self.prepare()

    def test_held_wrong_scope_and_changed_attempt_are_refused_before_raw_read(self):
        original = self.selection["shards"]
        with patch.object(assess.envelope, "prepare") as derive:
            self.selection["shards"] = [2]
            with self.assertRaisesRegex(ValueError, "original prospective allocation"):
                self.prepare()
            self.selection["shards"] = original
            held_task = self.manifest["requests"][0]["task_id"]
            self.state["statuses"][held_task] = "validation_pending"
            self.timing["state"] = self.write_state()
            with self.assertRaisesRegex(ValueError, "unresolved material evidence|hold"):
                self.prepare()
            self.state["statuses"][held_task] = "released"
            self.timing["state"] = self.write_state()
            generation = self.selection["generations"][-1]
            path = f"{generation['directory']}/attempt.json"
            attempt = self.read(path)
            attempt["authority"]["authorization_sha256"] = digest("foreign generation authority")
            generation["attempt_sha256"] = record(self.root, path, attempt)["sha256"]
            with self.assertRaisesRegex(ValueError, "frozen request or authority"):
                self.prepare()
            derive.assert_not_called()
            self.assertFalse((self.root / assess.BASE).exists())

    def test_runtime_mismatch_and_the_backend_actual_root_are_refused(self):
        with patch.object(assess, "ROOT", self.root):
            with self.assertRaisesRegex(ValueError, "actual owned worktree"):
                self.real_root_check(self.root)
        image = self.read(assess.IMAGE)
        image["profile_sha256"] = digest("nonmatching profile")
        self.runtime["image"] = record(self.root, assess.IMAGE, image)
        with patch.object(assess.envelope, "prepare") as derive:
            with self.assertRaisesRegex(ValueError, "T083 source, image"):
                self.prepare()
            derive.assert_not_called()

    def test_missing_wrong_or_manifest_alias_qualification_is_refused_before_admission(self):
        genuine = self.runtime.pop("qualification")
        with patch.object(assess.envelope, "prepare") as derive:
            with self.assertRaisesRegex(ValueError, "T083 runtime evidence"):
                self.prepare()
            self.runtime["qualification"] = self.runtime["image"]
            with self.assertRaisesRegex(ValueError, "distinct qualification"):
                self.prepare()
            self.runtime["qualification"] = record(
                self.root,
                genuine["path"],
                {"image_id": f"sha256:{digest('different inert image')}"},
            )
            with self.assertRaisesRegex(ValueError, "qualification evidence for the exact image"):
                self.prepare()
            derive.assert_not_called()

    def test_actual_gate_is_required_before_backend_and_current_input_is_preserved(self):
        prepared = self.prepare()
        with (
            patch.object(assess.envelope, "verify") as verify_admission,
            patch.object(assess.request_backend, "run_request") as backend,
        ):
            with self.assertRaises(ValueError):
                assess.execute(self.root, prepared["sha256"], digest("unapproved"))
            approval, _ = self.authorize_fixture(prepared)
            gate = self.read(approval["path"])
            gate["evidence"].remove(self.runtime["qualification"])
            approval = record(self.root, approval["path"], gate)
            with self.assertRaisesRegex(ValueError, "execution authority does not bind"):
                assess.execute(self.root, prepared["sha256"], approval["sha256"])
            verify_admission.assert_not_called()
            backend.assert_not_called()

    def inert_receipt(self, request, authority, purpose):
        self.assertEqual(purpose, "evaluation")
        self.assertEqual(request.suite, b"inert accepted body\n")
        outcome = asdict(
            execution(
                "failed" if b"+ 1" in request.implementation else "passed",
                suite_sha256=sha(request.suite),
                implementation_sha256=sha(request.implementation),
            )
        )
        boundary = {"boundary_verified": True, "cleanup_confirmed": True}
        return {
            "complete": True,
            "execution_authorized": True,
            "authorization": authority,
            "image_id": self.read(assess.IMAGE)["image_id"],
            "outcome": outcome,
            "probe": boundary,
            "request": boundary | {"outcome": outcome},
        }

    def test_new_hold_stops_before_reading_the_next_body(self):
        self.selection["generations"][1] = self.generation(1, b"second inert accepted body\n")
        prepared = self.prepare()
        approval, authority = self.authorize_fixture(prepared)
        authority["authorized_request_ids"].append(self.selection["generations"][1]["request_id"])
        observed: list[str] = []
        ran = 0
        source = assess._raw

        def observe(root, name, limit):
            if name.endswith("executable-body.py"):
                observed.append(name)
            return source(root, name, limit)

        def backend(request, *, purpose):
            nonlocal ran
            ran += 1
            if ran == 2:
                self.state["statuses"][self.manifest["requests"][0]["task_id"]] = "validation_pending"
                self.write_state()
            return self.inert_receipt(request, authority, purpose)

        with (
            patch.object(assess, "_raw", side_effect=observe),
            patch.object(
                assess.request_backend, "authorize", return_value=(self.read(assess.IMAGE), authority)
            ),
            patch.object(assess.request_backend, "run_request", side_effect=backend),
        ):
            with self.assertRaisesRegex(ValueError, "evidence changed"):
                assess.execute(self.root, prepared["sha256"], approval["sha256"])
        self.assertEqual(ran, 2)
        self.assertEqual(len(observed), 1)
        self.assertEqual(len(self.read(f"{assess.BASE}/execution/index.json")["pairs"]), 2)

    def test_verified_stub_receipts_handoff_to_the_actual_t084_readers(self):
        prepared = self.prepare()
        value = self.read(prepared["path"])
        approval, authority = self.authorize_fixture(prepared)

        with (
            patch.object(
                assess.request_backend, "authorize", return_value=(self.read(assess.IMAGE), authority)
            ),
            patch.object(
                assess.request_backend,
                "run_request",
                side_effect=lambda request, *, purpose: self.inert_receipt(request, authority, purpose),
            ) as backend,
        ):
            run = assess.execute(self.root, prepared["sha256"], approval["sha256"])
            self.assertEqual(backend.call_count, 2)
            with self.assertRaises(FileExistsError):
                assess.execute(self.root, prepared["sha256"], approval["sha256"])
            self.assertEqual(backend.call_count, 2)
        pairs = self.read(run["path"])["pairs"]
        request_id = value["generations"][0]["request_id"]
        body = self.read(value["inputs"]["path"])["inputs"][0]
        fixture = record(
            self.root,
            "records/reviewed-assessment.json",
            {
                "version": 2,
                "request_id": request_id,
                "manifest_sha256": digest(self.manifest),
                "suite_sha256": body["suite_sha256"],
                "permitted": True,
                "invalid_reason": None,
                "reference": pairs[0]["receipt"],
                "defect": pairs[1]["receipt"],
                "admission": value["generations"][0]["admission"],
                "attribution": None,
            },
        )
        review = record(
            self.root,
            "records/reviewed-assessment-index.json",
            {
                "version": 1,
                "prepared_sha256": prepared["sha256"],
                "receipt_index": run,
                "assessments": [{"request_id": request_id, "artifact": fixture}],
            },
        )
        handoff = assess.snapshot(self.root, prepared["sha256"], review["path"], review["sha256"])
        plan, snapshot = handoff["plan"], handoff["snapshot"]
        scored = collect(
            self.root,
            plan["path"],
            plan["sha256"],
            snapshot["path"],
            snapshot["sha256"],
            primary_ab_only=True,
        )
        self.assertEqual(scored["expected_cells"], 600)
        self.assertEqual(
            [c["status"] for c in scored["cells"][:4]],
            [
                "assessment_unresolved",
                "scored",
                "generation_infrastructure_error",
                "generation_missing",
            ],
        )
        campaign = record(
            self.parent,
            "campaign.json",
            {
                "version": 1,
                "manifest_sha256": digest(self.manifest),
                "review_timing": self.timing,
                "allocations": [handoff | {"checkout": self.root.name}],
            },
        )
        with self.assertRaises(IncompleteAnalysis) as missing:
            batches.primary_batch_estimate(self.parent, campaign["path"], campaign["sha256"])
        self.assertEqual(len(missing.exception.missing), 597)
