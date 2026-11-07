"""Host-safe known-report fixtures; the image-baked Python suite never runs here."""

import copy
import hashlib
import json
import unittest
from unittest.mock import patch

from src.test_anchoring.execution.docker_probe import CONFIG, _run_fixed, fixed_command
from src.test_anchoring.execution.trusted_toy import (
    IMAGE_FILES,
    NODEIDS,
    fixture_evidence,
    run_demonstration,
    score_pair,
)


def completed(variant, identity):
    transcript = "Synthetic trusted transcript for host-safe adapter regression\n"
    report = {
        "kind": "trusted_toy_pytest_v1",
        "suite_sha256": hashlib.sha256((CONFIG / "toy_suite.py.txt").read_bytes()).hexdigest(),
        "implementation_sha256": hashlib.sha256((CONFIG / f"toy_{variant}.py.txt").read_bytes()).hexdigest(),
        "pytest_version": "9.2.0",
        "image_files": IMAGE_FILES,
        "nodeids": NODEIDS,
        "collection_completed": True,
        "suite_completed": True,
        "pytest_transcript": transcript,
        "pytest_transcript_digest": "sha256:" + hashlib.sha256(transcript.encode()).hexdigest(),
        "pytest_exit_code": int(variant == "bug"),
        "reports": [
            {
                "nodeid": node,
                "when": phase,
                "outcome": "failed"
                if variant == "bug" and node.endswith("test_zero") and phase == "call"
                else "passed",
            }
            for node in NODEIDS
            for phase in ("setup", "call", "teardown")
        ],
    }
    image = json.loads(
        (CONFIG / ("image.json" if variant == "reference" else "toy-bug-image.json")).read_text()
    )["image_id"]
    return {
        "boundary_verified": True,
        "cleanup_confirmed": True,
        "container_id": identity,
        "image_id": image,
        "profile_sha256": "synthetic-profile",
        "trusted_toy_report": report,
    }


def runs():
    return [{"boundary_verified": True, "cleanup_confirmed": True} for _ in range(2)] + [
        completed("reference", "r1"),
        completed("bug", "b1"),
        completed("reference", "r2"),
        completed("bug", "b2"),
    ]


class TrustedToyTests(unittest.TestCase):
    def test_actual_scoring_ingestion_accepts_only_the_designated_zero_failure(self):
        reference, bug = completed("reference", "r"), completed("bug", "b")
        self.assertEqual(score_pair(reference, bug, 1)["score"]["value"], 1)
        swapped = copy.deepcopy(bug)
        for item in swapped["trusted_toy_report"]["reports"]:
            if item["when"] == "call":
                item["outcome"] = "failed" if item["nodeid"].endswith("test_negative") else "passed"
        self.assertEqual(fixture_evidence(swapped, "bug").failed, 1)
        self.assertIsNone(score_pair(reference, swapped, 1)["score"]["value"])

    def test_missing_phase_source_identity_and_cleanup_remain_infrastructure(self):
        original = completed("reference", "r")
        damaged = []
        for field, value in (
            ("suite_sha256", "0" * 64),
            ("suite_completed", False),
            ("reports", []),
            ("image_files", IMAGE_FILES + ["sibling.py"]),
        ):
            item = copy.deepcopy(original)
            item["trusted_toy_report"][field] = value
            damaged.append(item)
        damaged.append({**original, "cleanup_confirmed": False})
        for item in damaged:
            with self.subTest(item=item):
                self.assertEqual(fixture_evidence(item, "reference").status, "infrastructure_error")

    def test_unresolved_reference_stops_before_bug_or_replay_and_retains_partial_receipt(self):
        values = runs()
        values[2]["cleanup_confirmed"] = False
        with patch("src.test_anchoring.execution.trusted_toy._run_fixed", side_effect=values) as launch:
            receipt = run_demonstration()
        self.assertEqual(launch.call_count, 3)
        self.assertFalse(receipt["complete"])
        self.assertEqual(receipt["reason"], "reference_execution_unresolved")
        self.assertIn("reference", receipt["replays"][0])
        self.assertNotIn("bug", receipt["replays"][0])

    def test_preflight_exception_preserves_prior_receipt_and_stops_launches(self):
        values = runs()[:2] + [ValueError("fixture preflight failure")]
        with patch("src.test_anchoring.execution.trusted_toy._run_fixed", side_effect=values) as launch:
            receipt = run_demonstration()
        self.assertEqual(launch.call_count, 3)
        self.assertEqual(len(receipt["boundary_probes"]), 2)
        self.assertFalse(receipt["complete"])
        self.assertEqual(receipt["replays"][0]["reference"]["reason"], "fixed_runner_preflight_failed")

    def test_replay_requires_both_matching_outcomes_and_provenance(self):
        with patch("src.test_anchoring.execution.trusted_toy._run_fixed", side_effect=runs()):
            self.assertTrue(run_demonstration()["complete"])
        changed = runs()
        changed[4]["image_id"] = "sha256:different-image"
        with patch("src.test_anchoring.execution.trusted_toy._run_fixed", side_effect=changed):
            receipt = run_demonstration()
        self.assertTrue(receipt["semantic_replay_equal"])
        self.assertFalse(receipt["provenance_replay_equal"])
        self.assertFalse(receipt["complete"])

    def test_fixed_variants_share_identical_command_and_arbitrary_modes_never_launch(self):
        self.assertEqual(fixed_command("toy-reference"), fixed_command("toy-bug"))
        with (
            patch("subprocess.Popen", side_effect=AssertionError("unexpected launch")),
            self.assertRaises(ValueError),
        ):
            _run_fixed("/tmp/arbitrary_source.py")
