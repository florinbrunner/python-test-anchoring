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
