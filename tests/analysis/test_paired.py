import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path

from src.test_anchoring.analysis import AnalysisManifest, IncompleteAnalysis, analyze_primary
from src.test_anchoring.analysis.paired import PRIMARY_MODEL, PRIMARY_SEEDS, percentile
from src.test_anchoring.scoring import EvaluationRecord, ExecutionEvidence


def manifest(task_ids=("fixture-1", "fixture-2"), evidence_kind="fixture"):
    return AnalysisManifest(
        "fixture-run",
        evidence_kind,
        PRIMARY_MODEL,
        task_ids,
        PRIMARY_SEEDS,
        "fixture-provenance; no model output or held-out data",
    )


def cell(task, condition, seed, value):
    evidence = ExecutionEvidence(
        "passed",
        1,
        1,
        0,
        0,
        True,
        "a" * 64,
        "b" * 64,
        {"evidence_kind": "fixture"},
    )
    return EvaluationRecord(
        "fixture-run",
        task,
        condition,
        seed,
        "a" * 64,
        "fixture-generation",
        True,
        evidence,
        replace(evidence, status="failed", passed=0, failed=1) if value else evidence,
        attribution="designated_valid_input" if value else None,
        attribution_evidence="fixture-attribution" if value else None,
    )


def rows(design, successes):
    return [
        cell(task, condition, seed, (task, condition, seed) in successes)
        for task, condition, seed in sorted(design.expected_cells)
    ]


class PairedAnalysisTests(unittest.TestCase):
    def test_known_answer_retains_repetitions_and_task_clusters(self):
        design = manifest()
        # Task deltas +2/3 and -1/3; two-task cluster draws have exact extrema.
        observations = rows(design, {("fixture-1", "A", 11), ("fixture-1", "A", 22), ("fixture-2", "B", 11)})
        result = analyze_primary(design, observations)
        self.assertEqual(result.denominator_per_condition, 6)
        self.assertAlmostEqual(result.bdr_a, 1 / 3)
        self.assertAlmostEqual(result.bdr_b, 1 / 6)
        self.assertAlmostEqual(result.delta_pp, 100 / 6)
        self.assertAlmostEqual(result.ci_lower_pp, -100 / 3)
        self.assertAlmostEqual(result.ci_upper_pp, 200 / 3)
        self.assertFalse(result.decision_rule_met)
        self.assertIn("fixture evidence only", result.interpretation)
        self.assertEqual(result.bootstrap_resamples, 10_000)
        self.assertEqual(result.bootstrap_seed, 42)
        self.assertEqual(
            result,
            analyze_primary(
                replace(design, task_ids=tuple(reversed(design.task_ids))), list(reversed(observations))
            ),
        )

    def test_a_minus_b_sign_and_null_are_not_equivalence(self):
        design = manifest()
        positives = {key for key in design.expected_cells if key[1] == "A"}
        result = analyze_primary(design, rows(design, positives))
        self.assertEqual((result.delta_pp, result.ci_lower_pp, result.ci_upper_pp), (100, 100, 100))
        self.assertTrue(result.decision_rule_met)
        negatives = {key for key in design.expected_cells if key[1] == "B"}
        self.assertEqual(analyze_primary(design, rows(design, negatives)).delta_pp, -100)
        null = analyze_primary(design, rows(design, set()))
        self.assertEqual((null.delta_pp, null.ci_lower_pp, null.ci_upper_pp), (0, 0, 0))
        self.assertFalse(null.decision_rule_met)

    def test_primary_shape_threshold_and_interpretation(self):
        # Synthetic 100-task fixture exercises the heldout schema, never an experiment.
        design = manifest(tuple(f"fixture-{i:03}" for i in range(100)), "heldout_primary")
        for successes_count, expected_decision in ((4, False), (5, True), (0, False)):
            with self.subTest(successes_count=successes_count):
                successes = {
                    key
                    for key in design.expected_cells
                    if key[0] in design.task_ids[:successes_count] and key[1] == "A"
                }
                result = analyze_primary(design, rows(design, successes))
                self.assertEqual(result.denominator_per_condition, 300)
                self.assertEqual(result.delta_pp, successes_count)
                self.assertEqual(result.decision_rule_met, expected_decision)
                self.assertEqual(
                    result.interpretation,
                    "supported"
                    if expected_decision
                    else "not supported; this does not establish equivalence",
                )
        with self.assertRaises(ValueError):
            manifest(evidence_kind="heldout_primary")
        with self.assertRaises(ValueError):
            replace(design, seeds=(11, 22))
        with self.assertRaises(ValueError):
            replace(design, model="secondary-model")

    def test_exact_five_pp_with_fractional_task_means_meets_inclusive_threshold(self):
        design = manifest(tuple(f"fixture-{i:03}" for i in range(100)))
        successes = {(task, "A", 11) for task in design.task_ids[:15]}
        result = analyze_primary(design, rows(design, successes))
        self.assertEqual(result.delta_pp, 5)
        self.assertGreater(result.ci_lower_pp, 0)
        self.assertTrue(result.decision_rule_met)

    def test_lower_confidence_bound_must_be_strictly_positive(self):
        design = manifest()
        successes = {key for key in design.expected_cells if key[0] == "fixture-1" and key[1] == "A"}
        result = analyze_primary(design, rows(design, successes))
        self.assertEqual(result.delta_pp, 50)
        self.assertEqual(result.ci_lower_pp, 0)
        self.assertFalse(result.decision_rule_met)

    def test_missing_pairs_or_whole_task_never_shrink_the_manifest(self):
        design = manifest()
        complete = rows(design, set())
        for observations, count in ((complete[:-1], 1), (complete[:6], 6)):
            with self.subTest(count=count), self.assertRaises(IncompleteAnalysis) as error:
                analyze_primary(design, observations)
            self.assertEqual(len(error.exception.missing), count)

    def test_infrastructure_error_blocks_but_invalid_zero_retains_denominator(self):
        design = manifest()
        complete = rows(design, set())
        invalid = replace(
            complete[0], permitted=False, reference=None, defect=None, invalid_reason="malformed"
        )
        result = analyze_primary(design, [invalid, *complete[1:]])
        self.assertEqual(result.denominator_per_condition, 6)
        self.assertEqual(result.score_reasons["A"]["malformed"], 1)
        unresolved = replace(complete[0], reference=None)
        with self.assertRaises(IncompleteAnalysis) as error:
            analyze_primary(design, [unresolved, *complete[1:]])
        self.assertEqual(error.exception.unresolved, {unresolved.cell: "reference_missing"})

    def test_duplicate_extra_and_mixed_run_rows_are_refused(self):
        design = manifest()
        complete = rows(design, set())
        for extra in (
            complete[0],
            replace(complete[0], condition="C"),
            replace(complete[0], run_id="other-model-run"),
        ):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                analyze_primary(design, [*complete, extra])

    def test_development_is_limited_and_explicit(self):
        design = manifest(("development-fixture",), "development")
        result = analyze_primary(design, rows(design, set()))
        self.assertEqual(result.denominator_per_condition, 3)
        self.assertIn("no held-out hypothesis conclusion", result.interpretation)
        with self.assertRaises(ValueError):
            replace(design, task_ids=tuple(str(i) for i in range(21)))
        with self.assertRaises(ValueError):
            replace(design, task_ids=("same", "same"))
        with self.assertRaises(ValueError):
            replace(design, seeds=(11, 11))

    def test_linear_percentile_known_answer(self):
        self.assertEqual(percentile([0, 10, 20, 30], 0.25), 7.5)
        self.assertEqual(percentile([7], 0.975), 7)

    def test_cli_roundtrip_and_blocked_input_have_distinct_exit_status(self):
        design = manifest()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "manifest.json").write_text(json.dumps(asdict(design)))
            records_path = root / "records.json"
            records_path.write_text(json.dumps([asdict(item) for item in rows(design, set())]))
            command = [
                sys.executable,
                "-m",
                "src.test_anchoring.analysis",
                str(root / "manifest.json"),
                str(records_path),
            ]
            result = subprocess.run(command, capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(result.stdout)["evidence_kind"], "fixture")
            records_path.write_text("[]")
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertEqual(len(json.loads(result.stderr)["missing"]), 12)
