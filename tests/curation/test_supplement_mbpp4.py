"""Inert supplementary schedule and synthetic retention tests; no candidate execution."""

import copy
import hashlib
import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from scripts.curation import supplement_mbpp4 as driver


class SupplementTests(unittest.TestCase):
    def test_original_witness_bytes_and_two_sources_are_reused(self):
        requests = driver.requests()
        self.assertEqual(len(requests), 2)
        expected = driver.read("config/sandbox/curation-mbpp4-suite-11.py.txt")
        self.assertEqual([item.suite for item in requests], [expected, expected])
        self.assertEqual(expected.count(b"actual = heap_queue_largest(nums, 2)"), 1)
        self.assertNotEqual(requests[0].implementation, requests[1].implementation)
        with patch.object(driver, "read", return_value=b"changed witness"):
            with self.assertRaisesRegex(ValueError, "witness bytes changed"):
                driver.requests()

    def test_inventory_excludes_only_new_supplement_and_detects_original_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            old = root / driver.original.RECORDS / "attempt-01/request-12.json"
            old.parent.mkdir(parents=True)
            old.write_bytes(b"original failure")
            supplement = root / driver.RECORDS
            supplement.mkdir()
            (supplement / "new.json").write_bytes(b"new evidence")
            with patch.object(driver, "ROOT", root):
                before = driver.original_hashes()
                self.assertEqual(set(before), {str(old.relative_to(root))})
                (supplement / "new.json").write_bytes(b"changed new evidence")
                self.assertEqual(before, driver.original_hashes())
                old.write_bytes(b"changed original")
                self.assertNotEqual(before, driver.original_hashes())

    def test_incomplete_service_inspection_is_retained_and_rejected(self):
        outputs = iter([b"tid-one\n", b""])
        control: Any = SimpleNamespace(command=lambda _args: next(outputs))
        baseline = driver.original.encoded({"tid_after": [{"name": "/tid-one"}]})
        with tempfile.TemporaryDirectory() as temporary, patch.object(driver, "read", return_value=baseline):
            directory = Path(temporary)
            with self.assertRaisesRegex(ValueError, "inspection identities differ"):
                driver.service_snapshot(control, directory, "synthetic")
            self.assertEqual((directory / "synthetic.jsonl").read_bytes(), b"")

    def synthetic_run(self, *, fault=None, services_changed=False, originals_changed=False):
        selected = driver.requests()
        plan: dict[str, Any] = {
            "base_image": "synthetic",
            "inputs_sha256": {},
            "host_inputs_sha256": {},
            "profile_sha256": "synthetic",
            "original_evidence_sha256": {"original": "unchanged"},
            "schedule": [
                {
                    "role": "reference_witness",
                    "expected_outcome": ["passed", 1, 1, 0],
                    "expected_failed_check": None,
                },
                {
                    "role": "bug_witness",
                    "expected_outcome": ["failed", 1, 0, 1],
                    "expected_failed_check": "value",
                },
            ],
        }
        manifest = {key: plan[key] for key in driver.IMAGE_KEYS}
        manifest["image_id"] = "synthetic"
        calls: list[dict[str, Any]] = []

        @contextmanager
        def runtime(_manifest):
            yield None, "synthetic", {}, Path("unused"), {"evidence_type": "synthetic fixture"}

        def run_one(*_args, **kwargs):
            index = len(calls) - 1
            if index >= 1:
                self.assertTrue((attempt / f"request-{index - 1:02d}.json").is_file())
            item: dict[str, Any] = {
                "container_id": f"synthetic-{len(calls)}",
                "boundary_verified": True,
                "cleanup_confirmed": True,
                "raw_output": "synthetic report; no Python executed",
            }
            calls.append(kwargs)
            if index == -1:
                if fault == "probe":
                    item["boundary_verified"] = False
                return item
            expected = plan["schedule"][index]["expected_outcome"]
            item["outcome"] = dict(zip(("status", "collected", "passed", "failed"), expected, strict=True))
            item["outcome"].update(
                suite_sha256=hashlib.sha256(selected[index].suite).hexdigest(),
                implementation_sha256=hashlib.sha256(selected[index].implementation).hexdigest(),
            )
            if index == 0 and fault == "outcome":
                item["outcome"]["status"] = "infrastructure_error"
            if index == 0 and fault == "cleanup":
                item["cleanup_confirmed"] = False
            if index == 1 and fault == "duplicate":
                item["container_id"] = "synthetic-1"
            return item

        def diagnostic(_raw, request):
            if fault == "diagnostic":
                raise ValueError("synthetic missing diagnostic")
            index = selected.index(request)
            return {
                "expected": [5, 5],
                "actual": [5, 5] if index == 0 else [5, 1],
                "failed_check": None if index == 0 else "value",
            }

        before = [{"name": "synthetic-service", "running": True, "health": "healthy"}]
        after = copy.deepcopy(before)
        if services_changed:
            after[0]["running"] = False
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / driver.RECORDS).mkdir(parents=True)
            attempt = root / driver.RECORDS / "attempt-01"
            with (
                patch.object(driver, "ROOT", root),
                patch.object(driver, "verified_plan", return_value=(plan, selected)),
                patch.object(driver, "read", return_value=driver.original.encoded(manifest)),
                patch.object(driver, "verify_inputs"),
                patch.object(driver, "verified_runtime", runtime),
                patch.object(driver, "service_snapshot", side_effect=[before, after]),
                patch.object(driver, "_run_one", run_one),
                patch.object(driver, "read_curation_diagnostic", diagnostic),
                patch.object(
                    driver,
                    "original_hashes",
                    return_value={} if originals_changed else plan["original_evidence_sha256"],
                ),
            ):
                result = driver.execute()
                self.assertEqual(result, json.loads((attempt / "summary.json").read_text()))
                self.assertEqual(len(list(attempt.glob("request-*.json"))), result["retained_requests"])
                saved = {p.name: p.read_bytes() for p in attempt.iterdir()}
                with self.assertRaises(FileExistsError):
                    driver.execute()
                self.assertEqual(saved, {p.name: p.read_bytes() for p in attempt.iterdir()})
                return result, calls

    def test_one_probe_two_requests_and_observed_returns_retained(self):
        result, calls = self.synthetic_run()
        self.assertTrue(result["complete"])
        self.assertEqual((len(calls), result["retained_requests"]), (3, 2))
        self.assertEqual([item["actual"] for item in result["observed"]], [[5, 5], [5, 1]])
        self.assertTrue(result["original_evidence_unchanged"])
        self.assertTrue(result["shared_services_unchanged"])
        self.assertFalse(result["research_approval"])

    def test_raw_unresolved_receipt_retained_before_stop(self):
        for fault, count in (
            ("probe", 0),
            ("outcome", 1),
            ("cleanup", 1),
            ("diagnostic", 1),
            ("duplicate", 2),
        ):
            with self.subTest(fault=fault):
                result, calls = self.synthetic_run(fault=fault)
                self.assertFalse(result["complete"])
                self.assertEqual((result["retained_requests"], len(calls)), (count, count + 1))

    def test_preservation_failures_cannot_be_success(self):
        result, _ = self.synthetic_run(services_changed=True)
        self.assertFalse(result["complete"])
        self.assertFalse(result["shared_services_unchanged"])
        result, _ = self.synthetic_run(originals_changed=True)
        self.assertFalse(result["complete"])
        self.assertFalse(result["original_evidence_unchanged"])

    def test_plan_change_rejected_before_runtime(self):
        with (
            patch.object(driver, "inputs", return_value=({"schedule": "new"}, [])),
            patch.object(driver, "read", return_value=b'{"schedule":"old"}'),
            patch.object(driver, "verified_runtime") as runtime,
        ):
            with self.assertRaisesRegex(ValueError, "differs from reviewed"):
                driver.execute()
            runtime.assert_not_called()
