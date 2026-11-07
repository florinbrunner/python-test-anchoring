"""Inert activation records and fake outer controls; never execute supplied source."""

import copy
import hashlib
import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from src.test_anchoring.execution.implementation_registry import (
    implementation_entry,
    load_registry,
    parse_registry,
)
from src.test_anchoring.execution.preparation import ExecutionRequest, execute, prepare
from src.test_anchoring.execution.request_backend import authorize, run_request
from src.test_anchoring.execution.restricted_launcher import fixed_request
from src.test_anchoring.execution.restricted_report import report_evidence
from tests.execution.test_restricted_report import fixture, wire


def write_record(root, name, value):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value).encode()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def gate(root, purpose="pilot"):
    request = fixed_request("reference")
    prepared = prepare(request)
    entry = implementation_entry(prepared.implementation_sha256)
    base, outputs = (
        ("records/pilot", "records/pilot") if purpose == "pilot" else ("config/freeze", "records/runs")
    )
    evidence = f"{outputs}/human-run-evidence.json"
    evidence_hash = write_record(root, evidence, {"evidence_type": "synthetic reviewed-record fixture"})
    image_hash = write_record(root, f"{base}/sandbox-image.json", {"image_id": "synthetic"})
    schedule_hash = write_record(
        root,
        f"{base}/execution-schedule.json",
        {
            "version": 1,
            "requests": [
                {
                    "request_id": "fixed-request",
                    "implementation_sha256s": [item.implementation_sha256 for item in load_registry()],
                }
            ],
        },
    )
    research_hash = write_record(
        root, "config/research.json", {"evaluation_enabled": purpose == "evaluation"}
    )
    approval = {
        "version": 1,
        "purpose": purpose,
        "registry_sha256": entry.registry_sha256,
        "research_sha256": research_hash,
        "image_manifest_sha256": image_hash,
        "schedule_sha256": schedule_hash,
        "evidence": [{"path": evidence, "sha256": evidence_hash}],
    }
    write_record(root, f"{base}/execution-authorization.json", approval)
    generation = f"{outputs}/generation.json"
    generation_hash = write_record(
        root, generation, {"request_id": "fixed-request", "suite_sha256": prepared.suite_sha256}
    )
    index = {
        "version": 1,
        "inputs": [
            {
                "request_id": "fixed-request",
                "suite_sha256": prepared.suite_sha256,
                "generation_receipt": {"path": generation, "sha256": generation_hash},
            }
        ],
    }
    write_record(root, f"{outputs}/execution-inputs.json", index)
    write_record(root, "config/research.json", {"evaluation_enabled": purpose == "evaluation"})
    return request, approval, index


class RequestBackendTests(unittest.TestCase):
    def test_registry_is_finite_strict_and_has_no_import_side_effect_authority(self):
        entries = load_registry()
        self.assertEqual(len(entries), 2)
        value = {
            "version": 1,
            "entries": [
                {
                    "implementation_sha256": entries[0].implementation_sha256,
                    "public_functions": ["is_nonnegative"],
                }
            ],
        }
        for mutate in (
            lambda v: v["entries"].append(v["entries"][0]),
            lambda v: v["entries"][0].update(public_functions=["pytest_generate_tests"]),
            lambda v: v.update(approved=True),
        ):
            changed = copy.deepcopy(value)
            mutate(changed)
            with self.assertRaises(ValueError):
                parse_registry(json.dumps(changed).encode())
        with self.assertRaises(ValueError):
            parse_registry(b'{"version":1,"version":1,"entries":[]}')
        with self.assertRaises(ValueError):
            implementation_entry("0" * 64)

    def test_absent_gates_and_unknown_implementations_never_touch_docker(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch("src.test_anchoring.execution.request_backend.ROOT", Path(temp)),
            patch("subprocess.Popen", side_effect=AssertionError("unexpected process")),
        ):
            for request in (fixed_request("reference"), ExecutionRequest(b"import os", b"unknown")):
                result = run_request(request)
                self.assertFalse(result["execution_authorized"])
                self.assertEqual(result["outcome"]["status"], "infrastructure_error")
                self.assertEqual(execute(request).status, "infrastructure_error")

    def test_pilot_and_evaluation_require_exact_schedule_index_and_generation_identity(self):
        for purpose in ("pilot", "evaluation"):
            with self.subTest(purpose=purpose), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                request, _, index = gate(root, purpose)
                with (
                    patch("src.test_anchoring.execution.request_backend.ROOT", root),
                    patch("src.test_anchoring.execution.request_backend.verify_inputs"),
                ):
                    _, authority = authorize(request, purpose)
                    self.assertEqual(authority["authorized_request_ids"], ["fixed-request"])
                    bug_request = ExecutionRequest(request.suite, fixed_request("bug").implementation)
                    self.assertEqual(
                        authorize(bug_request, purpose)[1]["authorized_request_ids"], ["fixed-request"]
                    )
                    base = "records/pilot" if purpose == "pilot" else "config/freeze"
                    narrowed = {
                        "version": 1,
                        "requests": [
                            {
                                "request_id": "fixed-request",
                                "implementation_sha256s": [prepare(request).implementation_sha256],
                            }
                        ],
                    }
                    schedule_hash = write_record(root, f"{base}/execution-schedule.json", narrowed)
                    approval = json.loads((root / f"{base}/execution-authorization.json").read_text())
                    approval["schedule_sha256"] = schedule_hash
                    write_record(root, f"{base}/execution-authorization.json", approval)
                    with self.assertRaises(ValueError):
                        authorize(bug_request, purpose)
                    with self.assertRaises(ValueError):
                        authorize(ExecutionRequest(request.suite + b"\n", request.implementation), purpose)
                    index["inputs"][0]["request_id"] = "unplanned"
                    outputs = "records/pilot" if purpose == "pilot" else "records/runs"
                    write_record(root, f"{outputs}/execution-inputs.json", index)
                    with self.assertRaises(ValueError):
                        authorize(request, purpose)
                    if purpose == "evaluation":
                        write_record(root, "config/research.json", {"evaluation_enabled": False})
                        with self.assertRaises(ValueError):
                            authorize(request, purpose)

    def test_changed_image_registry_or_escaping_evidence_fails_before_outer_path(self):
        for change in (
            {"registry_sha256": "wrong"},
            {"image_manifest_sha256": "wrong"},
            {"evidence": [{"path": "records/../../outside", "sha256": "wrong"}]},
        ):
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                request, approval, _ = gate(root)
                approval.update(change)
                write_record(root, "records/pilot/execution-authorization.json", approval)
                with (
                    patch("src.test_anchoring.execution.request_backend.ROOT", root),
                    patch(
                        "src.test_anchoring.execution.request_backend.verified_runtime",
                        side_effect=AssertionError("outer path reached"),
                    ),
                ):
                    self.assertFalse(run_request(request)["execution_authorized"])

    def test_reusable_path_retains_complete_receipt_and_adapter_extracts_only_evidence(self):
        request, outer, report = fixture()
        evidence = report_evidence(wire(request, report), request, outer, transport_complete=True)

        @contextmanager
        def boundary(_manifest):
            yield object(), "image", {}, Path("profile"), {"image_id": "image"}

        records = [
            {"boundary_verified": True, "cleanup_confirmed": True},
            {"raw_output": "exact returned bytes", "outcome": evidence.to_dict()},
        ]
        with (
            patch(
                "src.test_anchoring.execution.request_backend.authorize",
                return_value=({}, {"purpose": "pilot"}),
            ),
            patch("src.test_anchoring.execution.request_backend.verified_runtime", boundary),
            patch("src.test_anchoring.execution.request_backend._run_one", side_effect=records) as runner,
        ):
            result = run_request(request)
            self.assertTrue(result["complete"])
            self.assertEqual(result["request"]["raw_output"], "exact returned bytes")
            self.assertIs(runner.call_args.kwargs["request"], request)
        with patch("src.test_anchoring.execution.request_backend.run_request", return_value=result):
            self.assertEqual(execute(request), evidence)

        @contextmanager
        def broken_teardown(_manifest):
            yield object(), "image", {}, Path("profile"), {"image_id": "image"}
            raise OSError("temporary boundary teardown failed")

        with (
            patch(
                "src.test_anchoring.execution.request_backend.authorize",
                return_value=({}, {"purpose": "pilot"}),
            ),
            patch("src.test_anchoring.execution.request_backend.verified_runtime", broken_teardown),
            patch("src.test_anchoring.execution.request_backend._run_one", side_effect=records),
        ):
            result = run_request(request)
            self.assertFalse(result["complete"])
            self.assertEqual(result["outcome"]["status"], "infrastructure_error")
            self.assertEqual(result["request"]["raw_output"], "exact returned bytes")
