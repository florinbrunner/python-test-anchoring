"""Finite bytes/data tests; never parse stored research Python on the host."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.curation import development_small_batch01 as small
from scripts.curation import reference_batch04_admission as admission
from src.test_anchoring.execution import curation_types
from src.test_anchoring.execution.restricted_image import verify_inputs


class Batch04AdmissionTests(unittest.TestCase):
    def test_nine_exact_pairs_order_counts_and_unchanged_preparation(self):
        master, artifacts = admission.verified_master()
        self.assertEqual(admission.authorizations(), curation_types.BATCH04_AUTHORIZATIONS)
        rows = admission.schedule()
        self.assertEqual(len(rows), 143)
        self.assertEqual([r["global_request_index"] for r in rows], list(range(143)))
        self.assertEqual(sum(r["case_count"] for r in rows if r["role"] == "original_inputs"), 903)
        self.assertEqual(sum(r["case_count"] for r in rows if r["role"] == "separate_controls"), 69)
        self.assertEqual(
            (master["proposed_domain_input_count"], master["upstream_only_input_count"]), (896, 7)
        )
        for row in rows:
            self.assertEqual(
                curation_types.batch04_public(row["suite_sha256"][7:], row["implementation_sha256"][7:]),
                (row["entry_point"],),
            )
            self.assertEqual(admission.preparation.digest(artifacts[row["suite_path"]]), row["suite_sha256"])
            for other in rows:
                if other["task_id"] != row["task_id"]:
                    self.assertIsNone(
                        curation_types.batch04_public(
                            row["suite_sha256"][7:], other["implementation_sha256"][7:]
                        )
                    )
        self.assertEqual(
            admission.read(f"{admission.RECORDS}/plan.json"),
            admission.preparation.encoded(admission.admission_plan()),
        )

    def test_only_nine_added_registry_entries_and_old_image_is_rejected(self):
        before = admission.value(admission.read(f"{admission.RECORDS}/registry-before.json"))
        current = admission.value(admission.enrolled_registry())
        self.assertEqual(current["entries"][:-9], before["entries"])
        self.assertEqual(
            small.prior_tooling()["config/sandbox/implementation-registry.json"],
            admission.enrolled_registry(),
        )
        self.assertEqual(len(current["entries"]), len(before["entries"]) + 9)
        with self.assertRaisesRegex(ValueError, "image/source identity mismatch"):
            verify_inputs(admission.value(admission.read(f"{admission.RECORDS}/reusable-image-before.json")))

    def test_changed_master_source_suite_plan_and_archive_fail_closed(self):
        read = admission.read
        paths = [
            f"{admission.preparation.RECORDS}/plan.json",
            f"{admission.preparation.RECORDS}/plans/mbpp-608.json",
            f"{admission.preparation.RECORDS}/inert/mbpp-608-reference.py.txt",
            f"{admission.preparation.RECORDS}/inert/mbpp-608-suite-000.py.txt",
            f"{admission.RECORDS}/curation-types-before.py.txt",
        ]
        for path in paths:
            with (
                self.subTest(path=path),
                patch.object(
                    admission,
                    "read",
                    side_effect=lambda name, path=path: read(name) + b" " if name == path else read(name),
                ),
            ):
                with self.assertRaisesRegex(ValueError, "differs"):
                    admission.verified_master()

    def test_no_admission_parser_or_host_reference_execution_in_preparation(self):
        with patch("ast.parse", side_effect=AssertionError("research AST forbidden")):
            master, _ = admission.verified_master()
            self.assertEqual(master["request_count"], 143)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "link").symlink_to(admission.ROOT / "config/sandbox/implementation-registry.json")
            with patch.object(admission, "ROOT", root), self.assertRaisesRegex(ValueError, "ordinary"):
                admission.read("link")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            admission.value(b'{"same": 1, "same": 2}')
