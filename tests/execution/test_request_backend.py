"""Inert activation records and fake outer controls; never execute supplied source."""

import copy
import hashlib
import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

from src.test_anchoring.execution.implementation_registry import (
    REGISTRY_LIMIT,
    implementation_entry,
    load_registry,
    parse_registry,
)
from src.test_anchoring.execution.preparation import ExecutionRequest, execute, prepare
from src.test_anchoring.execution.request_backend import GATES, authorize, engineering_proof, run_request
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
    base, outputs = GATES[purpose]
    evidence = f"{outputs}/human-run-evidence.json"
    evidence_hash = write_record(
        root,
        evidence,
        {
            "evidence_type": "fixed_engineering_authorization"
            if purpose == "engineering"
            else "synthetic reviewed-record fixture",
            "research_approval": False,
        },
    )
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
    def test_derived_body_receipt_composes_with_existing_gate_without_executing(self):
        # Fixed backend binds body/schedule; helper and lead review bind extraction.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            request, _, index = gate(root)
            receipt = {
                "version": 1,
                "evidence_type": "DERIVED_response_admission",
                "request_id": "fixed-request",
                "suite_sha256": hashlib.sha256(request.suite).hexdigest(),
                "raw_suite_sha256": hashlib.sha256(b"authored inert raw envelope").hexdigest(),
            }
            reference = index["inputs"][0]["generation_receipt"]
            reference["sha256"] = write_record(root, reference["path"], receipt)
            write_record(root, "records/pilot/execution-inputs.json", index)
            with (
                patch("src.test_anchoring.execution.request_backend.ROOT", root),
                patch("src.test_anchoring.execution.request_backend.verify_inputs"),
            ):
                authorize(request, "pilot")
                with self.assertRaises(ValueError):
                    authorize(ExecutionRequest(request.suite + b"changed", request.implementation), "pilot")
                receipt["suite_sha256"] = hashlib.sha256(b"wrong body").hexdigest()
                reference["sha256"] = write_record(root, reference["path"], receipt)
                write_record(root, "records/pilot/execution-inputs.json", index)
                with self.assertRaises(ValueError):
                    authorize(request, "pilot")

    def test_engineering_pair_guard_is_independent_of_registry_and_records(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            request, approval, _ = gate(root, "engineering")
            with (
                patch("src.test_anchoring.execution.request_backend.ROOT", root),
                patch("src.test_anchoring.execution.request_backend.verify_inputs"),
            ):
                self.assertEqual(authorize(request, "engineering")[1]["purpose"], "engineering")
                for changed in (
                    ExecutionRequest(request.suite + b"\n", request.implementation),
                    ExecutionRequest(request.suite, request.implementation + b"\n"),
                ):
                    with patch(
                        "src.test_anchoring.execution.request_backend.implementation_entry"
                    ) as registry:
                        with self.assertRaisesRegex(ValueError, "independently pinned"):
                            authorize(changed, "engineering")
                        registry.assert_not_called()
                approval["evidence"][0] = {
                    "path": "records/pilot/claim.json",
                    "sha256": write_record(root, "records/pilot/claim.json", {"research_approval": True}),
                }
                write_record(root, f"{GATES['engineering'][0]}/execution-authorization.json", approval)
                with self.assertRaisesRegex(ValueError, "outside record scopes"):
                    authorize(request, "engineering")

    def test_engineering_driver_retains_gates_and_cleans_after_success_or_failed_run(self):
        for mode in ("success", "observer_error", "invalid_outcome", "changed_authorization"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                write_record(root, "config/sandbox/reusable-image.json", {"image_id": "synthetic"})
                write_record(root, "config/research.json", {"evaluation_enabled": False})
                active = root / GATES["engineering"][0]
                counter = 0

                @contextmanager
                def boundary(_manifest):
                    yield object(), "image", {}, Path("profile"), {"image_id": "image"}

                def run_case(*_args, selected_mode=mode, active_directory=active, **kwargs):
                    nonlocal counter
                    counter += 1
                    if selected_mode == "observer_error":
                        raise OSError("fixed observer failure")
                    result: dict[str, Any] = {
                        "container_id": f"fixed-{counter}",
                        "boundary_verified": True,
                        "cleanup_confirmed": True,
                    }
                    if "request" in kwargs:
                        bug = kwargs["request"].implementation == fixed_request("bug").implementation
                        result["outcome"] = {
                            "status": "failed" if bug else "passed",
                            "collected": 3,
                            "passed": 2 if bug else 3,
                            "failed": 1 if bug else 0,
                        }
                        if selected_mode == "invalid_outcome":
                            result["outcome"]["status"] = "invalid"
                        if selected_mode == "changed_authorization":
                            (active_directory / "execution-authorization.json").write_bytes(
                                b"externally changed"
                            )
                    return result

                with (
                    patch("src.test_anchoring.execution.request_backend.ROOT", root),
                    patch("src.test_anchoring.execution.request_backend.verify_inputs"),
                    patch("src.test_anchoring.execution.request_backend.verified_runtime", boundary),
                    patch("src.test_anchoring.execution.request_backend._run_one", side_effect=run_case),
                ):
                    result = engineering_proof()
                self.assertEqual(result["complete"], mode == "success")
                self.assertEqual(len(result["gate_records"]), 6)
                self.assertEqual(
                    result["gate_records"][-1]["path"],
                    f"{GATES['engineering'][0]}/execution-authorization.json",
                )
                for record in result["gate_records"]:
                    self.assertEqual(
                        record["digest"],
                        "sha256:" + hashlib.sha256(record["raw_json_utf8"].encode()).hexdigest(),
                    )
                if mode == "changed_authorization":
                    self.assertFalse(result["activation_removed"])
                    self.assertFalse(result["owned_files_removed"])
                    self.assertEqual(
                        (active / "execution-authorization.json").read_bytes(), b"externally changed"
                    )
                else:
                    self.assertTrue(result["activation_removed"])
                    self.assertTrue(result["owned_files_removed"])
                    self.assertFalse(active.exists())
                self.assertFalse((root / "records/pilot").exists())
                self.assertFalse((root / "config/freeze").exists())

    def test_engineering_driver_preserves_preexisting_directory_and_refuses_changed_fixture(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            write_record(root, "config/sandbox/reusable-image.json", {"image_id": "synthetic"})
            active = root / GATES["engineering"][0]
            active.mkdir()
            sentinel = active / "execution-authorization.json"
            sentinel.write_bytes(b"prior owner")
            with (
                patch("src.test_anchoring.execution.request_backend.ROOT", root),
                patch("src.test_anchoring.execution.request_backend.verify_inputs"),
                patch("src.test_anchoring.execution.request_backend.run_request") as runner,
            ):
                self.assertFalse(engineering_proof()["complete"])
                self.assertEqual(sentinel.read_bytes(), b"prior owner")
                with patch(
                    "src.test_anchoring.execution.request_backend.fixed_request",
                    return_value=ExecutionRequest(b"changed", b"changed"),
                ):
                    result = engineering_proof()
                    self.assertFalse(result["complete"])
                    self.assertEqual(result["gate_records"], [])
                runner.assert_not_called()

    def test_registry_is_finite_strict_and_has_no_import_side_effect_authority(self):
        identity = prepare(fixed_request("reference")).implementation_sha256
        value = {
            "version": 1,
            "entries": [
                {
                    "implementation_sha256": identity,
                    "public_functions": ["is_nonnegative"],
                }
            ],
        }
        parsed = parse_registry(json.dumps(value).encode())
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0].implementation_sha256, identity)
        self.assertEqual(parsed[0].public_functions, ("is_nonnegative",))
        for mutate in (
            lambda v: v["entries"].append(v["entries"][0]),
            lambda v: v["entries"][0].update(public_functions=["pytest_generate_tests"]),
            lambda v: v["entries"][0].update(implementation_sha256="*"),
            lambda v: v["entries"][0].update(approved=True),
            lambda v: v["entries"][0].update(public_functions=["x" * 513]),
            lambda v: v.update(entries=[]),
            lambda v: v.update(entries=[{}] * 4097),
            lambda v: v.update(approved=True),
        ):
            changed = copy.deepcopy(value)
            mutate(changed)
            with self.assertRaises(ValueError):
                parse_registry(json.dumps(changed).encode())
        with self.assertRaises(ValueError):
            parse_registry(b'{"version":1,"version":1,"entries":[]}')
        with self.assertRaisesRegex(ValueError, "registry byte bound"):
            parse_registry(b" " * (REGISTRY_LIMIT + 1))
        with self.assertRaises(ValueError):
            implementation_entry("0" * 64)

    def test_additional_explicit_entry_does_not_authorize_engineering_execution(self):
        implementation = b"def is_nonnegative(value):\n    return value > -1\n"
        identity = hashlib.sha256(implementation).hexdigest()
        existing = load_registry()
        self.assertNotIn(identity, {entry.implementation_sha256 for entry in existing})
        value = {
            "version": 1,
            "entries": [
                {
                    "implementation_sha256": entry.implementation_sha256,
                    "public_functions": list(entry.public_functions),
                }
                for entry in existing
            ]
            + [{"implementation_sha256": identity, "public_functions": ["is_nonnegative"]}],
        }
        entries = parse_registry(json.dumps(value).encode())
        self.assertEqual(len(entries), len(existing) + 1)
        with (
            tempfile.TemporaryDirectory() as temp,
            patch("src.test_anchoring.execution.implementation_registry.load_registry", return_value=entries),
            patch("src.test_anchoring.execution.request_backend.load_registry", return_value=entries),
            patch(f"{__name__}.load_registry", return_value=entries),
            patch("src.test_anchoring.execution.request_backend.ROOT", Path(temp)),
            patch("src.test_anchoring.execution.request_backend.verify_inputs"),
            patch(
                "src.test_anchoring.execution.request_backend.verified_runtime",
                side_effect=AssertionError("unexpected runtime"),
            ) as runtime,
            patch("subprocess.Popen", side_effect=AssertionError("unexpected process")) as process,
        ):
            self.assertEqual(implementation_entry(identity).public_functions, ("is_nonnegative",))
            with self.assertRaises(ValueError):
                implementation_entry("0" * 64)
            request, _, _ = gate(Path(temp), "engineering")
            schedule = json.loads(
                (Path(temp) / GATES["engineering"][0] / "execution-schedule.json").read_text()
            )
            self.assertIn(identity, schedule["requests"][0]["implementation_sha256s"])
            self.assertEqual(authorize(request, "engineering")[1]["purpose"], "engineering")
            candidate = ExecutionRequest(request.suite, implementation)
            with self.assertRaisesRegex(ValueError, "independently pinned"):
                authorize(candidate, "engineering")
            result = run_request(candidate, purpose="engineering")
            self.assertFalse(result["execution_authorized"])
            self.assertEqual(result["outcome"]["status"], "infrastructure_error")
            runtime.assert_not_called()
            process.assert_not_called()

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
