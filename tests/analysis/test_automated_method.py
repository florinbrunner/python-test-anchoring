"""Automated annotation keeps its declared limitations and full population."""

import unittest

from src.test_anchoring.analysis.secondary import AssertionObservation, summarize_assertions


class AutomatedAssertionMethodTests(unittest.TestCase):
    def test_agent_labels_are_reported_as_exploratory_with_missing_suites_visible(self):
        result = summarize_assertions(
            ["one", "two"],
            ["one"],
            [AssertionObservation("one", "a", "ambiguous")],
            assessment_method="automated",
        )
        self.assertEqual((result.total_suites, result.unaudited_suites), (2, 1))
        self.assertEqual(result.label_counts["ambiguous"], 1)
        self.assertIn("agent-assessed", result.analysis)
        self.assertIn("no independent human validation", result.analysis)
        with self.assertRaises(ValueError):
            summarize_assertions([], [], [], assessment_method="invented")
