from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from typing import Any

from src.test_anchoring.analysis.paired import IncompleteAnalysis
from src.test_anchoring.inference.manifest import digest, make_manifest
from src.test_anchoring.inference.secondary import make_secondary_manifest
from src.test_anchoring.scoring.artifacts import collect, primary_estimate
from tests.inference.test_inference import fixtures, record
from tests.inference.test_secondary import panel_fixture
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

    def collect(self):
        return collect(self.root, "plan.json", self.plan_sha, "snapshot.json", self.save())

    def estimate(self):
        return primary_estimate(self.root, "plan.json", self.plan_sha, "snapshot.json", self.save())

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
