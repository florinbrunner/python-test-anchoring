from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from typing import Any
from unittest.mock import patch

from src.test_anchoring.analysis.paired import IncompleteAnalysis
from src.test_anchoring.data.contracts import DataTask
from src.test_anchoring.data.review_timing import FROZEN, POLICY, PROPOSAL
from src.test_anchoring.inference.manifest import digest, make_manifest
from src.test_anchoring.inference.secondary import (
    PRIMARY_EXCLUSION_PATH,
    make_secondary_manifest,
    run_secondary_shard,
)
from src.test_anchoring.scoring.artifacts import collect, primary_estimate
from tests.data.test_review_timing import approvals, material
from tests.inference.test_inference import FakeBackend, fixtures, record
from tests.inference.test_response_envelope import EnvelopeFixture
from tests.inference.test_secondary import (
    activate_fresh_panel,
    fresh_panel,
    panel_fixture,
)
from tests.scoring.test_records import execution


class ArtifactsFixture:
    """Inert synthetic records only: suite text is never compiled or executed."""

    def __init__(self, root, manifest=None, primary=None):
        self.root = root
        self.manifest = manifest or make_manifest(**fixtures())
        self.primary = primary
        if primary:
            record(root, "config/freeze/generation-manifest.json", primary)
        tasks = {}
        for request in self.manifest["requests"]:
            tasks[request["task_id"]] = {
                "task_id": request["task_id"],
                "material_sha256": request["material_sha256"],
                "reference_sha256": digest("reference fixture"),
                "defect_sha256": digest("bug fixture"),
            }
        self.plan = {
            "version": 1,
            "evidence_kind": "fixture",
            "manifest": record(root, "manifest.json", self.manifest),
            "implementations": list(tasks.values()),
        }
        self.plan_sha = record(root, "plan.json", self.plan)["sha256"]
        self.snapshot = {"version": 1, "plan_sha256": self.plan_sha, "generations": [], "assessments": []}

    def save(self):
        return record(self.root, "snapshot.json", self.snapshot)["sha256"]

    def collect(self, **kwargs):
        return collect(self.root, "plan.json", self.plan_sha, "snapshot.json", self.save(), **kwargs)

    def estimate(self, **kwargs):
        return primary_estimate(self.root, "plan.json", self.plan_sha, "snapshot.json", self.save(), **kwargs)

    def add(self, ordinal, *, status="completed", assessed=True, invalid=None, attributed=True):
        request = self.manifest["requests"][ordinal]
        source = request
        manifest_sha = digest(self.manifest)
        if request.get("reuse"):
            source = self.primary["requests"][request["reuse"]["ordinal"]]
            manifest_sha = digest(self.primary)
        directory = f"generations/{ordinal}"
        record(
            self.root,
            f"{directory}/attempt.json",
            {"request": source, "authority": {"manifest_sha256": manifest_sha}},
        )
        raw: dict[str, Any] = {
            "text": "not executable fixture text",
            "token_ids": [],
            "finish_reason": "stop",
            "stop_reason": None,
        }
        output = record(self.root, f"{directory}/backend-output.json", raw)
        suite = hashlib.sha256(raw["text"].encode()).hexdigest()
        (self.root / directory / "suite.py").write_text(raw["text"])
        receipt = {
            "version": 1,
            "request_id": source["request_id"],
            "request_sha256": digest(source),
            "manifest_sha256": manifest_sha,
            "status": status,
            "suite_sha256": suite if status == "completed" else None,
            "backend_output_sha256": output["sha256"],
            "elapsed_seconds": 0.1,
        }
        receipt_ref = record(self.root, f"{directory}/receipt.json", receipt)
        self.snapshot["generations"].append(
            {
                "request_id": request["request_id"],
                "directory": directory,
                "receipt_sha256": receipt_ref["sha256"],
            }
        )
        if not assessed or status != "completed":
            return
        impl = next(i for i in self.plan["implementations"] if i["task_id"] == request["task_id"])
        refs = {}
        for role in ("reference", "defect"):
            outcome = asdict(
                execution(
                    "passed" if role == "reference" else "failed",
                    suite_sha256=suite,
                    implementation_sha256=impl[f"{role}_sha256"],
                )
            )
            outer = {
                "complete": True,
                "execution_authorized": True,
                "outcome": outcome,
                "probe": {"boundary_verified": True, "cleanup_confirmed": True},
                "request": {"boundary_verified": True, "cleanup_confirmed": True, "outcome": outcome},
            }
            refs[role] = record(self.root, f"assessments/{ordinal}-{role}.json", outer)
        attribution = record(
            self.root,
            f"assessments/{ordinal}-attribution.json",
            {
                "request_id": request["request_id"],
                "suite_sha256": suite,
                "implementation_sha256": impl["defect_sha256"],
                "verdict": "designated_valid_input",
                "reason": "Synthetic attribution fixture, not a human verdict.",
            },
        )
        assessment = {
            "version": 1,
            "request_id": request["request_id"],
            "manifest_sha256": digest(self.manifest),
            "suite_sha256": suite,
            "permitted": not bool(invalid),
            "invalid_reason": invalid,
            "reference": None if invalid else refs["reference"],
            "defect": None if invalid else refs["defect"],
            "attribution": attribution if attributed and not invalid else None,
        }
        self.snapshot["assessments"].append(
            {
                "request_id": request["request_id"],
                "artifact": record(self.root, f"assessments/{ordinal}.json", assessment),
            }
        )


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.fixture = ArtifactsFixture(self.root)

    def test_partial_cells_and_complete_replay_preserve_denominator(self):
        f = self.fixture
        f.add(0)
        f.add(1, invalid="malformed")
        result = f.collect()
        self.assertEqual((result["expected_cells"], result["scored_cells"]), (6, 2))
        self.assertEqual([c["score"] for c in result["cells"][:2]], [1, 0])
        with self.assertRaises(IncompleteAnalysis):
            f.estimate()
        for ordinal in range(2, 6):
            f.add(ordinal)
        f.save()
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        first, second = f.estimate(), f.estimate()
        self.assertEqual(first, second)
        self.assertEqual(first["estimate"]["denominator_per_condition"], 3)
        self.assertIn("fixture evidence only", first["estimate"]["interpretation"])
        self.assertEqual(
            before, {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        )

    def test_infrastructure_and_unattributed_failures_remain_unresolved(self):
        self.fixture.add(0, status="infrastructure_error")
        self.fixture.add(1, attributed=False)
        self.fixture.add(2, assessed=False)
        result = self.fixture.collect()
        self.assertEqual(
            [c["status"] for c in result["cells"][:3]],
            ["generation_infrastructure_error", "assessment_unresolved", "assessment_missing"],
        )
        self.assertTrue(all(c["score"] is None for c in result["cells"]))
        with self.assertRaises(IncompleteAnalysis):
            self.fixture.estimate()

    def test_reviewed_hashes_and_tampered_raw_source_refused(self):
        self.fixture.add(0)
        snapshot = self.fixture.save()
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            collect(self.root, "plan.json", digest("wrong"), "snapshot.json", snapshot)
        (self.root / "generations/0/suite.py").write_text("changed exact raw output")
        with self.assertRaisesRegex(ValueError, "raw suite changed"):
            self.fixture.collect()

    def test_foreign_duplicate_and_unbacked_assessment_refused(self):
        self.fixture.add(0)
        original = deepcopy(self.fixture.snapshot)
        for mutation in ("duplicate", "foreign", "unbacked"):
            self.fixture.snapshot = deepcopy(original)
            if mutation == "duplicate":
                self.fixture.snapshot["generations"] *= 2
            elif mutation == "foreign":
                self.fixture.snapshot["generations"][0]["request_id"] = "foreign"
            else:
                self.fixture.snapshot["generations"] = []
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                self.fixture.collect()

    def test_execution_identity_outer_evidence_and_attribution_are_bound(self):
        self.fixture.add(0)
        ref = self.fixture.snapshot["assessments"][0]["artifact"]
        original = json.loads((self.root / ref["path"]).read_text())
        for changed in ("suite", "implementation", "outer", "attribution"):
            assessment = deepcopy(original)
            if changed == "attribution":
                value = json.loads((self.root / assessment["attribution"]["path"]).read_text())
                value["request_id"] = "wrong"
                assessment["attribution"] = record(self.root, "changed.json", value)
            else:
                value = json.loads((self.root / assessment["reference"]["path"]).read_text())
                if changed == "outer":
                    value["probe"]["cleanup_confirmed"] = False
                else:
                    value["outcome"][f"{changed}_sha256"] = digest("wrong")
                assessment["reference"] = record(self.root, "changed.json", value)
            self.fixture.snapshot["assessments"][0]["artifact"] = record(
                self.root, "changed-assessment.json", assessment
            )
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.fixture.collect()

    def test_symlink_escape_duplicate_json_and_mislabelled_evidence_refused(self):
        self.fixture.add(0)
        (self.root / "alias").symlink_to(self.root / "generations", target_is_directory=True)
        self.fixture.snapshot["generations"][0]["directory"] = "alias/0"
        with self.assertRaisesRegex(ValueError, "symlink"):
            self.fixture.collect()
        bad = b'{"version":1,"version":1}'
        (self.root / "bad.json").write_bytes(bad)
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            collect(
                self.root, "bad.json", hashlib.sha256(bad).hexdigest(), "snapshot.json", self.fixture.save()
            )
        self.fixture.plan["evidence_kind"] = "heldout"
        self.fixture.plan_sha = record(self.root, "plan.json", self.fixture.plan)["sha256"]
        with self.assertRaisesRegex(ValueError, "evidence label"):
            self.fixture.collect()

    def test_fresh_panel_scores_own_back_end_receipt_through_response_admission(self):
        manifest = fresh_panel(self.root)
        f = ArtifactsFixture(self.root, manifest)
        envelope = EnvelopeFixture(self.root, manifest, gate="config/freeze/secondary", activate=False)
        envelope.context["authorization"] = activate_fresh_panel(
            self.root, manifest, extra_evidence=(envelope.context["policy"],)
        )
        f.plan.update(
            version=2,
            manifest=envelope.context["manifest"],
            response_context=envelope.context,
            primary_response_context=None,
        )
        f.plan_sha = record(self.root, "plan.json", f.plan)["sha256"]
        f.snapshot["plan_sha256"] = f.plan_sha
        run_secondary_shard(self.root, shard=0, backend_factory=lambda _: FakeBackend())
        relative = f"records/runs/secondary-generations/{digest(manifest)}/00000000"
        row = {
            "directory": relative,
            "attempt_sha256": hashlib.sha256(
                (self.root / relative / "attempt.json").read_bytes()
            ).hexdigest(),
            "receipt_sha256": hashlib.sha256(
                (self.root / relative / "receipt.json").read_bytes()
            ).hexdigest(),
        }
        admission = envelope.prepare(row)
        request_id = manifest["requests"][0]["request_id"]
        f.snapshot["generations"].append(row | {"request_id": request_id, "admission": admission})
        result = f.collect()
        self.assertEqual(result["expected_cells"], 252)
        self.assertEqual(result["cells"][0]["generation_request_id"], request_id)
        self.assertEqual(result["cells"][0]["response_disposition"], "accepted")
        self.assertEqual(result["cells"][0]["status"], "assessment_missing")
        self.assertFalse((self.root / "records/runs/generations").exists())

    def test_legacy_scoring_refuses_excluded_primary_even_with_exact_prompts(self):
        primary, args = panel_fixture()
        fresh_panel(self.root)
        old = ArtifactsFixture(self.root, make_secondary_manifest(**args), primary)
        with self.assertRaisesRegex(ValueError, "permanently excluded"):
            old.collect()

    def test_legacy_scoring_refuses_excluded_attempt_before_reading_raw_artifacts(self):
        primary, args = panel_fixture()
        old = ArtifactsFixture(self.root, make_secondary_manifest(**args), primary)
        old.add(0)
        directory = old.snapshot["generations"][0]["directory"]
        attempt_file = self.root / directory / "attempt.json"
        attempt = json.loads(attempt_file.read_text())
        attempt["authority"]["evidence"] = [{"path": PRIMARY_EXCLUSION_PATH, "sha256": "a" * 64}]
        record(self.root, f"{directory}/attempt.json", attempt)
        (self.root / directory / "backend-output.json").unlink()
        with self.assertRaisesRegex(ValueError, "permanently excluded"):
            old.collect()

    def test_secondary_exact_reuse_retains_logical_and_source_identities(self):
        primary, args = panel_fixture()
        secondary = make_secondary_manifest(**args)
        f = ArtifactsFixture(self.root, secondary, primary)
        f.add(0)
        result = f.collect()
        self.assertEqual(result["expected_cells"], 252)
        self.assertEqual(
            result["cells"][0]["generation_request_id"], secondary["requests"][0]["reuse"]["request_id"]
        )
        self.assertNotEqual(result["cells"][0]["request_id"], result["cells"][0]["generation_request_id"])
        self.assertEqual(result["scored_cells"], 1)


if __name__ == "__main__":
    unittest.main()


class ProspectiveArtifactTests(unittest.TestCase):
    def setUp(self):
        from tests.inference.test_response_envelope import EnvelopeFixture

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.f = ArtifactsFixture(self.root)
        self.envelope = EnvelopeFixture(self.root, self.f.manifest)
        self.f.plan.update(
            version=2,
            manifest=self.envelope.context["manifest"],
            response_context=self.envelope.context,
            primary_response_context=None,
        )
        self.f.plan_sha = record(self.root, "plan.json", self.f.plan)["sha256"]
        self.f.snapshot["plan_sha256"] = self.f.plan_sha

    def add(self, ordinal, *, raw=b"```python\ninert fixture body\n```\n", **kwargs):
        self.f.add(ordinal, **kwargs)
        row = self.f.snapshot["generations"][-1]
        if kwargs.get("status", "completed") != "completed":
            row.update(
                attempt_sha256=hashlib.sha256(
                    (self.root / row["directory"] / "attempt.json").read_bytes()
                ).hexdigest(),
                admission=None,
            )
            return
        source_context = None
        source = self.envelope
        source_ordinal = ordinal
        request = self.f.manifest["requests"][ordinal]
        if request.get("reuse"):
            source = self.primary_envelope
            source_ordinal = request["reuse"]["ordinal"]
            source_context = source.context
        generation = source.generation(source_ordinal, raw, name=row["directory"])
        row.update(generation)
        ref = self.envelope.prepare(generation, f"derived-{ordinal}", ordinal, source_context=source_context)
        row["admission"] = ref
        admission = self.envelope.verify(generation, ref, ordinal, source_context=source_context)
        if admission["disposition"] == "rejected":
            self.f.snapshot["assessments"] = [
                a for a in self.f.snapshot["assessments"] if a["request_id"] != row["request_id"]
            ]
            return
        assessment_row = next(
            (a for a in self.f.snapshot["assessments"] if a["request_id"] == row["request_id"]), None
        )
        if assessment_row is None:
            return
        assessment = json.loads((self.root / assessment_row["artifact"]["path"]).read_text())
        assessment.update(version=2, admission=ref, suite_sha256=admission["suite_sha256"])
        for role in ("reference", "defect"):
            if assessment[role] is None:
                continue
            value = json.loads((self.root / assessment[role]["path"]).read_text())
            value["outcome"]["suite_sha256"] = admission["suite_sha256"]
            value["request"]["outcome"]["suite_sha256"] = admission["suite_sha256"]
            assessment[role] = record(self.root, assessment[role]["path"], value)
        if assessment["attribution"] is not None:
            value = json.loads((self.root / assessment["attribution"]["path"]).read_text())
            value["suite_sha256"] = admission["suite_sha256"]
            assessment["attribution"] = record(self.root, assessment["attribution"]["path"], value)
        assessment_row["artifact"] = record(self.root, assessment_row["artifact"]["path"], assessment)

    def test_v2_body_identity_invalid_rejections_and_full_denominator(self):
        self.add(0)
        self.add(1, raw=b"```other\ninert\n```\n")
        self.add(2, raw=b"x" * 131_073)
        self.add(3, raw=b"```\n```\n", invalid="empty")
        result = self.f.collect()
        self.assertEqual((result["version"], result["expected_cells"], result["scored_cells"]), (2, 6, 4))
        self.assertEqual([c["score"] for c in result["cells"]], [1, 0, 0, 0, None, None])
        first = result["cells"][0]
        self.assertNotEqual(first["raw_suite_sha256"], first["body"]["sha256"])
        self.assertEqual(first["body"]["sha256"], result["records"][0]["suite_sha256"])
        self.assertEqual(first["response_form"], "python_fence")
        with self.assertRaises(IncompleteAnalysis):
            self.f.estimate()
        self.add(4)
        self.add(5)
        self.assertEqual(self.f.estimate()["estimate"]["denominator_per_condition"], 3)

    def test_v2_infrastructure_missing_admission_and_unattributed_are_unresolved(self):
        self.add(0, status="infrastructure_error")
        self.add(1, attributed=False)
        self.add(2, assessed=False)
        self.f.snapshot["generations"][-1]["admission"] = None
        result = self.f.collect()
        self.assertEqual(
            [c["status"] for c in result["cells"][:3]],
            ["generation_infrastructure_error", "assessment_unresolved", "admission_missing"],
        )
        self.assertTrue(all(c["score"] is None for c in result["cells"]))

    def test_v2_rederives_sidecar_even_when_assessment_is_missing(self):
        self.add(0, assessed=False)
        (self.root / "derived-0/executable-body.py").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "body changed"):
            self.f.collect()

    def test_v2_rejects_raw_execution_identity_and_wrong_admission(self):
        self.add(0)
        row = self.f.snapshot["assessments"][0]
        original = json.loads((self.root / row["artifact"]["path"]).read_text())
        for change in ("suite", "admission"):
            value = deepcopy(original)
            if change == "suite":
                value["suite_sha256"] = digest("raw identity")
            else:
                value["admission"]["sha256"] = digest("wrong")
            row["artifact"] = record(self.root, row["artifact"]["path"], value)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.f.collect()

    def test_v2_secondary_reuse_binds_both_policy_contexts_and_all_cells(self):
        from tests.inference.test_response_envelope import EnvelopeFixture

        primary, args = panel_fixture()
        secondary = make_secondary_manifest(**args)
        self.f = ArtifactsFixture(self.root, secondary, primary)
        self.primary_envelope = EnvelopeFixture(self.root, primary)
        self.envelope = EnvelopeFixture(self.root, secondary, gate="config/freeze/secondary", activate=False)
        self.f.plan.update(
            version=2,
            manifest=self.envelope.context["manifest"],
            response_context=self.envelope.context,
            primary_response_context=self.primary_envelope.context,
        )
        self.f.plan_sha = record(self.root, "plan.json", self.f.plan)["sha256"]
        self.f.snapshot["plan_sha256"] = self.f.plan_sha
        self.add(0)
        result = self.f.collect()
        self.assertEqual((result["expected_cells"], result["scored_cells"]), (252, 1))
        self.assertNotEqual(result["cells"][0]["request_id"], result["cells"][0]["generation_request_id"])
        self.f.plan["primary_response_context"] = None
        self.f.plan_sha = record(self.root, "plan.json", self.f.plan)["sha256"]
        self.f.snapshot["plan_sha256"] = self.f.plan_sha
        with self.assertRaisesRegex(ValueError, "primary prospective"):
            self.f.collect()


class ReviewTimingArtifactTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.configure()

    def configure(self, split="development"):
        from tests.data.test_review_timing import TimingFixture
        from tests.inference.test_response_envelope import EnvelopeFixture

        self.timing = TimingFixture(self.root, split=split)
        self.f = ArtifactsFixture(self.root, self.timing.manifest)
        self.envelope = EnvelopeFixture(self.root, self.f.manifest)
        authorization_path = f"{self.envelope.gate}/generation-authorization.json"
        auth = json.loads((self.root / authorization_path).read_text())
        auth["evidence"].append(self.timing.freeze_ref)
        self.envelope.context["authorization"] = record(self.root, authorization_path, auth)
        self.f.plan.update(
            version=3,
            evidence_kind="heldout" if split == "evaluation" else "fixture",
            manifest=self.envelope.context["manifest"],
            response_context=self.envelope.context,
            primary_response_context=None,
            review_timing={"freeze": self.timing.freeze_ref, "state": self.timing.state_ref},
        )
        self.save_plan()

    def save_plan(self):
        self.f.plan["review_timing"]["state"] = self.timing.save()
        self.f.plan_sha = record(self.root, "plan.json", self.f.plan)["sha256"]
        self.f.snapshot["plan_sha256"] = self.f.plan_sha

    def add(self, ordinal, **kwargs):
        fixture: Any = self
        ProspectiveArtifactTests.add(fixture, ordinal, **kwargs)

    def test_pending_quarantine_then_original_output_release(self):
        from tests.data.test_review_timing import approvals

        for ordinal in range(6):
            self.add(ordinal)
        before = [
            (self.root / r["directory"] / "suite.py").read_bytes() for r in self.f.snapshot["generations"]
        ]
        pending = self.f.collect()
        self.assertEqual(
            (pending["expected_cells"], pending["attempted_cells"], pending["scored_cells"]), (6, 6, 0)
        )
        self.assertTrue(
            all(c["status"] == "validation_pending" and c["score"] is None for c in pending["cells"])
        )
        self.assertEqual(pending["records"], [])
        with self.assertRaises(IncompleteAnalysis):
            self.f.estimate()
        self.timing.task_record["reviews"] = approvals(self.timing.task)
        self.timing.row["disputes_resolved"] = True
        self.save_plan()
        released = self.f.collect()
        self.assertEqual(released["scored_cells"], 6)
        after = [
            (self.root / r["directory"] / "suite.py").read_bytes() for r in self.f.snapshot["generations"]
        ]
        self.assertEqual(before, after)

    def test_critical_invalidates_all_paired_cells_preserving_planned_and_attempted(self):
        for ordinal in (0, 3):
            self.add(ordinal)
        self.timing.row["critical_reason"] = "Witness invalid under frozen domain."
        self.save_plan()
        result = self.f.collect()
        self.assertEqual(
            (result["expected_cells"], result["attempted_cells"], result["scored_cells"]), (6, 2, 0)
        )
        self.assertEqual([c["status"] for c in result["cells"]].count("invalidated"), 6)
        with self.assertRaises(IncompleteAnalysis):
            self.f.estimate()

    def test_legacy_plan_cannot_release_prospective_attempts(self):
        self.add(0)
        self.f.plan.pop("review_timing")
        self.f.plan["version"] = 2
        self.f.plan_sha = record(self.root, "plan.json", self.f.plan)["sha256"]
        self.f.snapshot["plan_sha256"] = self.f.plan_sha
        with self.assertRaisesRegex(ValueError, "prospective timing"):
            self.f.collect()

    def test_historical_attempt_cannot_be_promoted_by_new_plan(self):
        self.add(0)
        row = self.f.snapshot["generations"][0]
        attempt_path = f"{row['directory']}/attempt.json"
        attempt = json.loads((self.root / attempt_path).read_text())
        attempt["authority"].pop("review_timing")
        row["attempt_sha256"] = record(self.root, attempt_path, attempt)["sha256"]
        with self.assertRaisesRegex(ValueError, "prospective timing"):
            self.f.collect()

    def test_final_heldout_estimate_refuses_missing_development_review_closure(self):
        from tests.data.test_review_timing import approvals

        self.configure("evaluation")
        for ordinal in range(6):
            self.add(ordinal)
        self.timing.task_record["reviews"] = approvals(self.timing.task)
        self.timing.row["disputes_resolved"] = True
        self.save_plan()
        self.assertEqual(self.f.collect()["scored_cells"], 6)
        with self.assertRaisesRegex(ValueError, "all 120"):
            self.f.estimate()


class AutomatedReviewArtifactTests(unittest.TestCase):
    def test_hold_and_wrong_allocation_stop_before_raw_generation_access(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            args = fixtures(purpose="evaluation")
            args["run_id"] = "team18-primary-prospective-inert"
            manifest = make_manifest(**args)
            fixture = ArtifactsFixture(root, manifest)
            request = manifest["requests"][0]
            freeze = record(root, "freeze.json", {"version": 2})
            state = record(root, "state.json", {"version": 2})
            fixture.plan |= {
                "version": 3,
                "evidence_kind": "heldout",
                "review_timing": {"freeze": freeze, "state": state},
                "response_context": {"manifest": fixture.plan["manifest"]},
                "primary_response_context": None,
            }
            fixture.plan_sha = record(root, "plan.json", fixture.plan)["sha256"]
            fixture.snapshot["plan_sha256"] = fixture.plan_sha
            authority = {"review_timing": {"freeze": freeze, "shards": [request["shard"]]}}
            attempt = record(root, "candidate/attempt.json", {"request": request, "authority": authority})
            fixture.snapshot["generations"].append(
                {
                    "request_id": request["request_id"],
                    "directory": "candidate",
                    "attempt_sha256": attempt["sha256"],
                    "receipt_sha256": digest("missing on purpose"),
                    "admission": None,
                }
            )
            # The source directory contains attempt metadata only. Either deny path
            # would fail on missing raw paths if the collector accessed them early.
            statuses = {request["task_id"]: "validation_pending"}
            with (
                patch("src.test_anchoring.inference.review_timing.verify", return_value=(statuses, state)),
                patch(
                    "src.test_anchoring.inference.review_timing.automated_batches",
                    return_value=[[request["shard"]]],
                ),
                patch("src.test_anchoring.scoring.artifacts._context") as context,
            ):
                self.assertEqual(fixture.collect()["cells"][0]["status"], "validation_pending")
                context.assert_not_called()
                statuses[request["task_id"]] = "released"
                context.return_value = (manifest, authority | {"authorization_sha256": digest("different")})
                with self.assertRaisesRegex(ValueError, "original allocation authorization"):
                    fixture.collect()


class PrimaryABArtifactTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        args = fixtures(conditions=("A", "B", "C", "D"), purpose="evaluation")
        conditions = [row["condition"] for row in args["bundles"]]
        self.tasks = {
            f"{split}-{i:03d}": material(f"{split}-{i:03d}", split)
            for split, count in (("evaluation", 100), ("development", 20))
            for i in range(count)
        }
        args["bundles"] = []
        frozen: dict[str, dict[str, str]] = {"evaluation": {}, "development": {}}
        for task_id, payload in self.tasks.items():
            task = DataTask(payload)
            payload["reviews"] = approvals(task)
            split = payload["public"]["split"]
            frozen[split][task_id] = task.material_sha256
            if split == "evaluation":
                args["bundles"].extend(
                    {
                        "condition": condition,
                        "material_sha256": task.material_sha256,
                        "bundle": task.generation_bundle(condition, preparation=True),
                    }
                    for condition in conditions
                )
        manifest = make_manifest(**args)
        self.f = ArtifactsFixture(self.root, manifest)
        self.envelope = EnvelopeFixture(self.root, manifest)
        self.state_path = "records/curation/state.json"
        self.freeze = record(
            self.root,
            "records/curation/timing-freeze.json",
            {
                "version": 1,
                "evidence_type": "review_timing_freeze",
                "policy_id": POLICY,
                "proposal_sha256": PROPOSAL,
                "manifest_sha256": digest(manifest),
                **frozen,
                "development_closed": True,
                "review_state_path": self.state_path,
                "frozen": {
                    k: record(self.root, f"records/freeze/{k}.json", {"synthetic": k}) for k in FROZEN
                },
            },
        )
        authorization_path = self.envelope.context["authorization"]["path"]
        auth = json.loads((self.root / authorization_path).read_text())
        auth["evidence"].append(self.freeze)
        self.envelope.context["authorization"] = record(self.root, authorization_path, auth)
        self.f.plan.update(
            version=3,
            evidence_kind="heldout",
            manifest=self.envelope.context["manifest"],
            response_context=self.envelope.context,
            primary_response_context=None,
        )
        self.save_plan()

    def save_plan(self, *, pending_task=None, omit_development=True, critical_reason=""):
        rows = []
        for task_id, payload in self.tasks.items():
            if omit_development and payload["public"]["split"] == "development":
                continue
            rows.append(
                {
                    "task_id": task_id,
                    "material_sha256": DataTask(payload).material_sha256,
                    "task": record(self.root, f"records/curation/{task_id}.json", payload),
                    "critical_reason": critical_reason if task_id == pending_task else "",
                    "disputes_resolved": task_id != pending_task,
                    "outcome_exposed_humans": [],
                }
            )
        state = record(self.root, self.state_path, {"version": 1, "freeze": self.freeze, "tasks": rows})
        self.f.plan["review_timing"] = {"freeze": self.freeze, "state": state}
        self.f.plan_sha = record(self.root, "plan.json", self.f.plan)["sha256"]
        self.f.snapshot["plan_sha256"] = self.f.plan_sha

    def add_ab(self):
        fixture: Any = self
        ProspectiveArtifactTests.add(fixture, 0)

    def test_reads_only_ab_artifacts_and_keeps_full_index_integrity(self):
        self.add_ab()
        excluded = self.f.manifest["requests"][6]
        self.assertEqual(excluded["condition"], "C")
        row = dict(self.f.snapshot["generations"][0], request_id=excluded["request_id"], directory="absent")
        self.f.snapshot["generations"].append(row)
        self.f.snapshot["assessments"].append(
            {
                "request_id": excluded["request_id"],
                "artifact": {"path": "absent.json", "sha256": digest(None)},
            }
        )
        result = self.f.collect(primary_ab_only=True)
        self.assertEqual(result["scoring_scope"], "primary_ab")
        self.assertEqual((result["manifest_expected_cells"], result["expected_cells"]), (1200, 600))
        self.assertEqual(
            (result["planned_tasks"], result["attempted_cells"], result["scored_cells"]), (100, 1, 1)
        )
        self.assertEqual({c["condition"] for c in result["cells"]}, {"A", "B"})
        self.assertEqual(len(result["records"]), 1)
        with self.assertRaises(IncompleteAnalysis) as error:
            self.f.estimate(primary_ab_only=True)
        self.assertEqual(len(error.exception.missing), 599)
        with self.assertRaisesRegex(ValueError, "missing or not an ordinary"):
            self.f.collect()
        for invalid in (row, dict(row, request_id="foreign")):
            self.f.snapshot["generations"].append(invalid)
            with self.assertRaisesRegex(ValueError, "foreign or duplicate"):
                self.f.collect(primary_ab_only=True)
            self.f.snapshot["generations"].pop()

    def test_stale_pending_and_invalidated_batch_cannot_release_ab(self):
        self.add_ab()
        original = (self.root / self.state_path).read_bytes()
        self.save_plan(pending_task="evaluation-001")
        result = self.f.collect(primary_ab_only=True)
        self.assertEqual((result["scored_cells"], result["cells"][0]["status"]), (0, "validation_pending"))
        self.save_plan(pending_task="evaluation-001", critical_reason="Synthetic critical finding.")
        result = self.f.collect(primary_ab_only=True)
        self.assertEqual(result["scored_cells"], 0)
        self.assertEqual([c["status"] for c in result["cells"]].count("invalidated"), 6)
        (self.root / self.state_path).write_bytes(original)
        with self.assertRaisesRegex(ValueError, "not current"):
            self.f.collect(primary_ab_only=True)

    def test_headline_reuses_estimator_only_after_full_human_closure(self):
        self.add_ab()
        result = self.f.collect(primary_ab_only=True)
        # Reuse one verified synthetic assessment to supply a full inert estimator input.
        template = result["records"][0]
        for cell in result["cells"]:
            cell["status"] = "scored"
        result["records"] = [
            dict(template, task_id=c["task_id"], condition=c["condition"], seed=c["seed"])
            for c in result["cells"]
        ]
        with patch("src.test_anchoring.scoring.artifacts.collect", return_value=result) as score:
            with self.assertRaisesRegex(ValueError, "all 120"):
                self.f.estimate(primary_ab_only=True)
            self.save_plan(omit_development=False)
            headline = self.f.estimate(primary_ab_only=True)
            self.assertIs(score.call_args.kwargs["primary_ab_only"], True)
        self.assertEqual(headline["manifest_expected_cells"], 1200)
        estimate = headline["estimate"]
        self.assertEqual(estimate["evidence_kind"], "heldout_primary")
        self.assertEqual((estimate["task_count"], estimate["denominator_per_condition"]), (100, 300))
        self.assertEqual(estimate["delta_pp"], 0)

    def test_incomplete_or_wrong_model_manifest_refused_before_reading_artifacts(self):
        full = self.f.manifest
        for manifest in (
            dict(full, requests=full["requests"][:-3]),
            dict(full, model=dict(full["model"], id="mistralai/Mistral-7B-Instruct-v0.3")),
        ):
            ref = record(self.root, "unsupported.json", manifest)
            self.f.plan["manifest"] = ref
            self.f.plan["response_context"]["manifest"] = ref
            self.save_plan()
            with self.assertRaisesRegex(ValueError, "full 1,200-cell held-out Llama manifest"):
                self.f.collect(primary_ab_only=True)
