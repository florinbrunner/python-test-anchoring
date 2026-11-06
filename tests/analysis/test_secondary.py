import unittest

from src.test_anchoring.analysis.secondary import (
    AssertionObservation,
    MutantObservation,
    summarize_assertions,
    summarize_mutation,
)


class SecondarySummaryTests(unittest.TestCase):
    def test_mutants_exclude_designated_and_equivalent_and_count_timeouts_as_non_kills(self):
        mutants = [
            MutantObservation("hidden-kill", "eligible", "killed"),
            MutantObservation("hidden-timeout", "eligible", "timeout"),
            MutantObservation("designated", "designated", "killed", "primary designated defect"),
            MutantObservation("equivalent", "equivalent", None, "no in-domain difference"),
        ]
        result = summarize_mutation(mutants, suite_valid=True)
        self.assertEqual((result.eligible_mutants, result.kills, result.score), (2, 1, 0.5))
        self.assertEqual(len(result.exclusions), 2)
        self.assertEqual(summarize_mutation(mutants, suite_valid=False).score, 0)
        self.assertIsNone(summarize_mutation(mutants, suite_valid=None).score)

    def test_mutant_missingness_and_no_eligible_tasks_are_explicit(self):
        result = summarize_mutation(
            [MutantObservation("pending", "eligible", "infrastructure_error")], suite_valid=True
        )
        self.assertEqual(result.unresolved_mutants, 1)
        self.assertIsNone(result.score)
        result = summarize_mutation(
            [MutantObservation("bad", "invalid", exclusion_reason="does not compile")], suite_valid=True
        )
        self.assertEqual(result.eligible_mutants, 0)
        self.assertIsNone(result.score)
        self.assertIn("exclude task", result.reason)
        with self.assertRaises(ValueError):
            MutantObservation("bad", "invalid")

    def test_assertions_preserve_full_suite_and_assertion_denominators(self):
        result = summarize_assertions(
            ["valid", "invalid-empty", "not-sampled"],
            ["valid", "invalid-empty"],
            [
                AssertionObservation("valid", "one", "aligned"),
                AssertionObservation("valid", "two", "ambiguous"),
            ],
        )
        self.assertEqual((result.total_suites, result.audited_suites, result.unaudited_suites), (3, 2, 1))
        self.assertEqual(result.audited_suites_without_assertions, 1)
        self.assertEqual(result.total_assertions, 2)
        self.assertEqual(result.label_counts["ambiguous"], 1)
        self.assertEqual(result.label_counts["not_auditable"], 0)
        observation = AssertionObservation("valid", "one", "aligned")
        with self.assertRaises(ValueError):
            summarize_assertions(["valid"], ["valid"], [observation, observation])
        with self.assertRaises(ValueError):
            summarize_assertions(["valid"], [], [observation])
