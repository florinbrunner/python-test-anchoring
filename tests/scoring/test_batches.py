"""Inert scoped A/B replay fixtures in separate allocation roots."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.scoring.__main__ import main
from src.test_anchoring.analysis.paired import IncompleteAnalysis
from src.test_anchoring.inference import primary_successor
from src.test_anchoring.inference.manifest import digest, make_manifest
from src.test_anchoring.inference.response_envelope import _context, execution_input
from src.test_anchoring.inference.review_timing import bound
from src.test_anchoring.inference.secondary import PRIMARY_EXCLUSION_EVIDENCE, PRIMARY_EXCLUSION_PATH
from src.test_anchoring.scoring import batches
from tests.inference.test_inference import fixtures, record
from tests.inference.test_response_envelope import EnvelopeFixture
from tests.scoring import test_artifacts


class CompactTokenizer:
    def render(self, messages):
        return messages[0]["content"]

    def encode(self, rendered):
        return [1]


class BatchReplayTests(unittest.TestCase):
    manifest: dict[str, Any]
    groups: list[list[int]]
    tasks: set[str]

    @classmethod
    def setUpClass(cls):
        args = fixtures(conditions=("A", "B", "C", "D"), purpose="evaluation")
        templates = args["bundles"]
        args.update(
            run_id="team18-primary-prospective-inert-campaign",
            shard_size=6,
            tokenizer=CompactTokenizer(),
            bundles=[
                {**row, "bundle": {**row["bundle"], "task_id": f"fixture-{i:03}"}}
                for i in range(100)
                for row in templates
            ],
        )
        cls.manifest = make_manifest(**args)
        cls.groups = [list(range(0, 100, 2)), list(range(100, 198, 2)), [198]]
        cls.tasks = {r["task_id"] for r in cls.manifest["requests"]}

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.authorities: dict[Path, tuple[dict[str, Any], dict[str, Any], dict[str, Any]]] = {}
        self.review_states: dict[Path, dict[str, str]] = {}
        self.selections: list[dict[str, Any]] = []
        self.development = {f"development-{i:02}" for i in range(20)}
        self.state: dict[str, Any] = {
            "version": 2,
            "statuses": dict.fromkeys(self.tasks | self.development, "released"),
        }
        self.successor_manifest: dict[str, Any] | None = None
        self.successor_selection: dict[str, Any] | None = None
        review = self.enterContext(
            patch("src.test_anchoring.inference.review_timing.verify", side_effect=self.inert_review)
        )
        self.enterContext(patch.object(batches, "verify", review))
        # The campaign preflight uses the actual original authorization reader. During each
        # collector call, reuse that verified fixture context rather than reparse it per cell.
        self.enterContext(patch("src.test_anchoring.scoring.artifacts._context", side_effect=self.context))
        self.enterContext(
            patch("src.test_anchoring.inference.response_envelope._context", side_effect=self.context)
        )

    def inert_review(self, root, manifest, freeze, state_ref=None, *, final=False):
        successor = manifest["run_id"] == primary_successor.RUN_ID
        self.assertEqual(manifest, self.successor_manifest if successor else self.manifest)
        bound(root, freeze)
        if state_ref is None:
            state_ref = self.review_states[root]
        statuses = bound(root, state_ref)["statuses"]
        if final and any(status != "released" for status in statuses.values()):
            raise ValueError("unreleased inert fixture")
        return statuses, state_ref

    def context(self, root, context):
        manifest, authority, reviewed = self.authorities[root]
        self.assertEqual(context, reviewed)
        return manifest, authority

    def make_allocation(self, group, *, outcomes=False, assess_first=False):
        name = f"allocation-{group}"
        root = self.root / name
        fixture = test_artifacts.ArtifactsFixture(root, self.manifest)
        envelope = EnvelopeFixture(root, self.manifest)
        freeze = record(
            root,
            "config/freeze/review-timing.json",
            {
                "version": 2,
                "evidence_type": "review_timing_freeze",
                "evaluation": dict.fromkeys(self.tasks),
                "development": dict.fromkeys(self.development),
                "batches": self.groups,
            },
        )
        self.timing = {"freeze": freeze, "state": record(root, "state.json", self.state)}
        self.review_states[root] = self.timing["state"]
        authorization = envelope.context["authorization"]["path"]
        auth = json.loads((root / authorization).read_bytes())
        auth["evidence"] += [
            freeze,
            record(
                root,
                PRIMARY_EXCLUSION_PATH,
                {
                    "version": 1,
                    "evidence_type": PRIMARY_EXCLUSION_EVIDENCE,
                    "run_id": self.manifest["run_id"],
                    "manifest_sha256": digest(self.manifest),
                },
            ),
            record(
                root,
                "config/freeze/evaluation-runtime.json",
                {"approved": True, "route": "primary", "shards": self.groups[group]},
            ),
        ]
        envelope.context["authorization"] = record(root, authorization, auth)
        fixture.plan.update(
            version=3,
            evidence_kind="heldout",
            manifest=envelope.context["manifest"],
            response_context=envelope.context,
            primary_response_context=None,
            review_timing=self.timing,
        )
        plan = record(root, "plan.json", fixture.plan)
        fixture.snapshot["plan_sha256"] = plan["sha256"]
        frozen, authority = _context(root, envelope.context)
        self.authorities[root] = frozen, authority, envelope.context
        execution: dict[str, Any] | None = None
        if outcomes:
            requests = [r for r in self.manifest["requests"] if r["shard"] in self.groups[group]]
            for i, request in enumerate(requests):
                if i == 0 and assess_first:
                    case = test_artifacts.ProspectiveArtifactTests()
                    case.f, case.root, case.envelope = fixture, root, envelope
                    case.add(request["ordinal"])
                    execution = self.bind_execution(fixture)
                else:
                    fixture.snapshot["generations"].append(self.rejected(envelope, request, authority))
        snapshot = record(root, "snapshot.json", fixture.snapshot)
        self.selections.append(
            {
                "checkout": name,
                "shards": self.groups[group],
                "plan": plan,
                "snapshot": snapshot,
                "execution": execution,
            }
        )
        return fixture

    def rejected(self, envelope, request, authority):
        root = envelope.root
        manifest_sha = digest(envelope.manifest)
        directory = f"records/runs/generations/{manifest_sha}/{request['ordinal']:08d}"
        attempt = record(root, f"{directory}/attempt.json", {"request": request, "authority": authority})
        fence = chr(96) * 3
        raw = f"{fence}other\ninert fixture\n{fence}\n"
        output = record(root, f"{directory}/backend-output.json", {"text": raw})
        (root / directory / "suite.py").write_text(raw)
        receipt = record(
            root,
            f"{directory}/receipt.json",
            {
                "version": 1,
                "request_id": request["request_id"],
                "request_sha256": digest(request),
                "manifest_sha256": manifest_sha,
                "status": "completed",
                "suite_sha256": hashlib.sha256(raw.encode()).hexdigest(),
                "backend_output_sha256": output["sha256"],
            },
        )
        generation = {
            "directory": directory,
            "receipt_sha256": receipt["sha256"],
            "attempt_sha256": attempt["sha256"],
        }
        admission = envelope.prepare(generation, f"derived-{request['ordinal']}", request["ordinal"])
        return generation | {"request_id": request["request_id"], "admission": admission}

    def bind_execution(self, fixture):
        root = fixture.root
        row = fixture.snapshot["assessments"][0]
        assessment = json.loads((root / row["artifact"]["path"]).read_bytes())
        identity = row["request_id"]
        task = next(r["task_id"] for r in self.manifest["requests"] if r["request_id"] == identity)
        pair = next(row for row in fixture.plan["implementations"] if row["task_id"] == task)
        schedule = record(
            root,
            "config/freeze/execution-schedule.json",
            {
                "version": 1,
                "requests": [
                    {
                        "request_id": identity,
                        "implementation_sha256s": [pair["reference_sha256"], pair["defect_sha256"]],
                    }
                ],
            },
        )
        auth = record(
            root,
            "config/freeze/execution-authorization.json",
            {
                "version": 1,
                "purpose": "evaluation",
                "image_manifest_sha256": digest("inert image"),
                "registry_sha256": digest("inert registry"),
                "research_sha256": digest("inert config"),
                "schedule_sha256": schedule["sha256"],
                "evidence": [],
            },
        )
        admission_ref = fixture.snapshot["generations"][0]["admission"]
        admission = bound(root, admission_ref)
        inputs = record(
            root,
            "records/runs/execution-inputs.json",
            {"version": 1, "inputs": [execution_input(admission, admission_ref)]},
        )
        for role in ("reference", "defect"):
            path = assessment[role]["path"]
            receipt = json.loads((root / path).read_bytes())
            receipt["authorization"] = {
                "purpose": "evaluation",
                "authorization_sha256": auth["sha256"],
                "input_index_sha256": inputs["sha256"],
                "registry_sha256": digest("inert registry"),
                "authorized_request_ids": [identity],
            }
            assessment[role] = record(root, path, receipt)
        row["artifact"] = record(root, row["artifact"]["path"], assessment)
        return {"authorization": auth, "inputs": inputs}

    def make_successor(self, task_id, *, released=True, outcomes=True):
        args = fixtures(conditions=("A", "B"), purpose="evaluation")
        args.update(run_id=primary_successor.RUN_ID, tokenizer=CompactTokenizer(), shard_size=6)
        for row in args["bundles"]:
            row["bundle"]["task_id"] = task_id
            row["material_sha256"] = digest("inert successor material")
        self.successor_manifest = manifest = make_manifest(**args)
        root = self.root / "successor"
        fixture = test_artifacts.ArtifactsFixture(root, manifest)
        envelope = EnvelopeFixture(root, manifest)
        freeze = record(root, "config/freeze/timing.json", {"version": 3, "batches": [[0]]})
        status = "released" if released else "validation_pending"
        state = record(root, "state.json", {"statuses": {task_id: status}})
        self.review_states[root] = state
        timing = {"freeze": freeze, "state": state}
        authority = {
            "manifest_sha256": digest(manifest),
            "review_timing": {"freeze": freeze, "shards": [0]},
        }
        self.authorities[root] = manifest, authority, envelope.context
        fixture.plan.update(
            version=3,
            evidence_kind="heldout",
            manifest=envelope.context["manifest"],
            response_context=envelope.context,
            primary_response_context=None,
            review_timing=timing,
        )
        plan = record(root, "plan.json", fixture.plan)
        fixture.snapshot["plan_sha256"] = plan["sha256"]
        if outcomes:
            for request in manifest["requests"]:
                fixture.snapshot["generations"].append(self.rejected(envelope, request, authority))
        self.successor_selection = {
            "manifest_sha256": digest(manifest),
            "review_timing": timing,
            "allocation": {
                "checkout": root.name,
                "shards": [0],
                "plan": plan,
                "snapshot": record(root, "snapshot.json", fixture.snapshot),
                "execution": None,
            },
        }
        return fixture

    def campaign(self, *, manifest_sha=None):
        value = {
            "version": 1,
            "manifest_sha256": manifest_sha or digest(self.manifest),
            "review_timing": self.timing,
            "allocations": self.selections,
        }
        if self.successor_selection is not None:
            value.update(version=2, successor=self.successor_selection)
        return record(self.root, "campaign.json", value)

    def replay(self, *, manifest_sha=None):
        campaign = self.campaign(manifest_sha=manifest_sha)
        return batches.primary_batch_estimate(self.root, campaign["path"], campaign["sha256"])

    def test_complete_separate_allocations_use_existing_estimator_and_execution_authority(self):
        first = self.make_allocation(0, outcomes=True, assess_first=True)
        self.make_allocation(1, outcomes=True)
        self.make_allocation(2, outcomes=True)
        result = self.replay()
        self.assertEqual(result["scoring_scope"], "primary_ab")
        self.assertEqual(result["manifest_expected_cells"], 1200)
        headline = result["estimate"]
        self.assertEqual(headline["task_count"], 100)
        self.assertEqual(headline["denominator_per_condition"], 300)
        self.assertEqual((headline["bdr_a"], headline["bdr_b"]), (1 / 300, 0))
        self.assertFalse(headline["decision_rule_met"])

        execution = self.selections[0]["execution"]
        path = execution["inputs"]["path"]
        original = json.loads((first.root / path).read_bytes())
        changed = deepcopy(original)
        changed["inputs"][0]["suite_sha256"] = digest("foreign suite")
        execution["inputs"] = record(first.root, path, changed)
        with patch.object(batches, "collect") as collect:
            with self.assertRaisesRegex(ValueError, "execution input differs"):
                self.replay()
            collect.assert_not_called()
        execution["inputs"] = record(first.root, path, original)

        row = first.snapshot["assessments"][0]
        assessment = json.loads((first.root / row["artifact"]["path"]).read_bytes())
        retained = assessment["defect"]["path"]
        receipt = json.loads((first.root / retained).read_bytes())
        receipt["authorization"]["input_index_sha256"] = digest("foreign allocation index")
        assessment["defect"] = record(first.root, retained, receipt)
        row["artifact"] = record(first.root, row["artifact"]["path"], assessment)
        self.selections[0]["snapshot"] = record(first.root, "snapshot.json", first.snapshot)
        with self.assertRaisesRegex(ValueError, "original allocation authority"):
            self.replay()

        absent = first.snapshot["generations"].pop(1)["request_id"]
        schedule_path = "config/freeze/execution-schedule.json"
        schedule = json.loads((first.root / schedule_path).read_bytes())
        schedule["requests"].append(schedule["requests"][0] | {"request_id": absent})
        schedule_ref = record(first.root, schedule_path, schedule)
        approval_path = execution["authorization"]["path"]
        approval = json.loads((first.root / approval_path).read_bytes())
        approval["schedule_sha256"] = schedule_ref["sha256"]
        execution["authorization"] = record(first.root, approval_path, approval)
        self.selections[0]["snapshot"] = record(first.root, "snapshot.json", first.snapshot)
        with patch.object(batches, "collect") as collect, self.assertRaises(IncompleteAnalysis) as failure:
            self.replay()
        collect.assert_not_called()
        self.assertEqual(failure.exception.missing, [("fixture-000", "A", 22)])

    def test_held_absent_shard_keeps_exact_six_missing_cells_and_opens_no_outcomes(self):
        self.state["statuses"]["fixture-099"] = "validation_pending"
        self.make_allocation(0, outcomes=True)
        self.make_allocation(1, outcomes=True)
        with patch.object(batches, "collect") as collect, self.assertRaises(IncompleteAnalysis) as failure:
            self.replay()
        collect.assert_not_called()
        self.assertEqual(
            failure.exception.missing,
            [("fixture-099", condition, seed) for condition in ("A", "B") for seed in (11, 22, 33)],
        )

    def test_wrong_scope_duplicate_root_and_foreign_run_refuse_before_collection(self):
        self.make_allocation(0)
        first = deepcopy(self.selections[0])
        with patch.object(batches, "collect") as collect:
            self.selections[0]["shards"] = self.groups[1]
            with self.assertRaisesRegex(ValueError, "original frozen shard"):
                self.replay()
            self.selections[:] = [first, deepcopy(first)]
            with self.assertRaisesRegex(ValueError, "distinct"):
                self.replay()
            self.selections[:] = [first]
            with self.assertRaisesRegex(ValueError, "exact prospective manifest"):
                self.replay(manifest_sha=digest("foreign run"))
            collect.assert_not_called()

    def test_reordered_or_stale_metadata_refuses_before_collection(self):
        self.make_allocation(0)
        self.make_allocation(1)
        with patch.object(batches, "collect") as collect:
            self.selections.reverse()
            with self.assertRaisesRegex(ValueError, "frozen batch order"):
                self.replay()
            self.selections.reverse()
            record(self.root / self.selections[1]["checkout"], "state.json", {"version": 2, "statuses": {}})
            with self.assertRaisesRegex(ValueError, "evidence changed"):
                self.replay()
            collect.assert_not_called()

    def test_successor_cli_uses_fixed_pairing_and_rejects_a_missing_replacement(self):
        held = "fixture-099"
        self.state["statuses"][held] = "validation_pending"
        shards = list(range(0, 198, 2))
        self.groups = [
            shards[:6],
            shards[6:22],
            shards[22:38],
            shards[38:54],
            [198],
            shards[54:70],
            shards[70:86],
            shards[86:],
        ]
        for group in (0, 1, 2, 3, 5, 6, 7):
            self.make_allocation(group, outcomes=True)
        successor = self.make_successor(held)
        selection = self.successor_selection
        assert selection is not None

        with (
            patch.object(primary_successor, "PARENT_MANIFEST_SHA256", digest(self.manifest)),
            patch.object(batches, "PARENT_FREEZE", self.timing["freeze"]),
            patch.object(primary_successor, "TASK_ID", held),
            patch.object(batches, "_context", side_effect=self.context),
            patch.object(
                primary_successor,
                "assessment_material",
                return_value=(successor.plan["implementations"][0], {}),
            ),
        ):
            campaign = self.campaign()
            argv = [
                "scripts.reproduce",
                "--root",
                str(self.root),
                "--campaign",
                campaign["path"],
                "--reviewed-campaign-sha256",
                campaign["sha256"],
            ]
            output = StringIO()
            with patch.object(sys, "argv", argv), redirect_stdout(output):
                main(estimate=True)
            result = json.loads(output.getvalue())
            self.assertEqual(result["expected_primary_cells"], 600)
            self.assertEqual(result["estimate"]["denominator_per_condition"], 300)
            self.assertEqual(result["estimate"]["task_count"], 100)
            self.assertEqual((result["estimate"]["bdr_a"], result["estimate"]["bdr_b"]), (0, 0))
            lineage = result["source_lineage"]
            self.assertEqual(lineage["original"]["primary_cells"], 594)
            self.assertEqual(lineage["successor"]["primary_cells"], 6)
            self.assertEqual(lineage["successor"]["allocations"], [selection["allocation"]])
            self.assertEqual(len(lineage["replacements"]), 6)
            self.assertEqual({row["task_id"] for row in lineage["replacements"]}, {held})
            self.assertTrue(
                all(
                    row["original_request_id"] != row["successor_request_id"]
                    for row in lineage["replacements"]
                )
            )

            generation = successor.snapshot["generations"][-1]
            receipt = f"{generation['directory']}/receipt.json"
            saved = json.loads((successor.root / receipt).read_bytes())
            generation["receipt_sha256"] = record(
                successor.root, receipt, saved | {"manifest_sha256": digest(self.manifest)}
            )["sha256"]
            selection["allocation"]["snapshot"] = record(successor.root, "snapshot.json", successor.snapshot)
            with patch.object(batches, "collect") as collect:
                with self.assertRaisesRegex(ValueError, "generation receipt differs"):
                    self.replay()
                collect.assert_not_called()

            successor.snapshot["generations"].pop()
            selection["allocation"]["snapshot"] = record(successor.root, "snapshot.json", successor.snapshot)
            with patch.object(batches, "collect") as collect, self.assertRaises(IncompleteAnalysis) as error:
                self.replay()
            self.assertEqual(error.exception.missing, [(held, "B", 33)])
            collect.assert_not_called()

    def test_successor_refuses_unreleased_or_foreign_scope_before_collection(self):
        held = "fixture-099"
        self.state["statuses"][held] = "validation_pending"
        self.make_allocation(0)
        self.make_successor(held, released=False, outcomes=False)
        selection = self.successor_selection
        assert selection is not None

        with (
            patch.object(primary_successor, "PARENT_MANIFEST_SHA256", digest(self.manifest)),
            patch.object(batches, "PARENT_FREEZE", self.timing["freeze"]),
            patch.object(primary_successor, "TASK_ID", held),
            patch.object(batches, "_context", side_effect=self.context),
            patch.object(batches, "collect") as collect,
        ):
            with self.assertRaisesRegex(ValueError, "exact registered parent"):
                self.replay(manifest_sha=digest("foreign parent"))
            with self.assertRaisesRegex(ValueError, "not released"):
                self.replay()
            selection["allocation"]["checkout"] = self.selections[0]["checkout"]
            with self.assertRaisesRegex(ValueError, "distinct"):
                self.replay()
            self.state["statuses"][held] = "released"
            self.selections.clear()
            self.make_allocation(2)
            with self.assertRaisesRegex(ValueError, "superseded Mbpp/56 v1 shard"):
                self.replay()
            collect.assert_not_called()
