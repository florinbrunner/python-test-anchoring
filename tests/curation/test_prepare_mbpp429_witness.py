"""Inert transport and synthetic report checks for the fixed Mbpp/429 pair."""

import ast
import builtins
import hashlib
import io
import json
import subprocess
import unittest
from dataclasses import replace
from unittest.mock import patch

from config.sandbox import mbpp429_witness_entry as entry
from scripts.curation import prepare_mbpp429_witness as witness
from src.test_anchoring.execution import curation_types, framing, permitted, restricted_report
from src.test_anchoring.execution.contract import Observation
from src.test_anchoring.execution.preparation import prepare


class Mbpp429WitnessTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(ast, "parse", side_effect=AssertionError("host AST forbidden")))
        self.enterContext(
            patch.object(builtins, "compile", side_effect=AssertionError("host compile forbidden"))
        )
        self.enterContext(
            patch.object(subprocess, "Popen", side_effect=AssertionError("operator launch forbidden"))
        )

    def test_projection_is_inert_and_exact(self):
        plan, files = witness.projection_context()
        raw, projection, _, handoff = witness.verified_records()
        self.assertFalse(
            any(plan[k] for k in ("build_authorized", "execution_authorized", "generation_authorized"))
        )
        self.assertEqual(plan["projection_sha256"], entry.digest(raw))
        self.assertEqual(plan["context_sha256"], {name: entry.digest(raw) for name, raw in files.items()})
        self.assertEqual(
            plan["context_modes"],
            {"private_root": "0700", "copied_file": "0644", "copied_child_directory": "0755"},
        )
        self.assertTrue(all(row["observation"] is None for row in handoff["requests"]))
        self.assertEqual(
            files[projection["registry"]["image_path"]], entry.projected_bytes(projection, "registry")
        )
        self.assertNotIn("config/development-small-batch-01/schema-materials.json", files)
        with self.assertRaisesRegex(ValueError, "projection differs"):
            entry.verified_projection(raw + b" ")

    def test_both_image_frame_and_host_report_refuse_unrelated_bytes(self):
        _, projection, _, _ = witness.verified_records()
        historical = curation_types.BATCH02_AUTHORIZATIONS
        self.assertEqual(sum(len(row[2]) for row in historical), 49)
        for request in witness.requests():
            unrelated = replace(request, suite=request.suite + b"\n")
            stale_source = replace(request, implementation=request.implementation + b"\n")
            self.assertEqual(curation_types.request_grammar(request), permitted.GRAMMAR_VERSION)
            self.assertEqual(entry.read_pair(io.BytesIO(framing.frame_request(request)), projection), request)
            with witness.report_scope():
                actual = restricted_report.input_receipt(request)
                self.assertEqual(actual["grammar_version"], curation_types.BATCH02_GRAMMAR_VERSION)
                self.assertEqual(actual["registry_sha256"], projection["registry"]["encoded_sha256"][7:])
                for altered in (unrelated, stale_source):
                    self.assertEqual(curation_types.request_grammar(altered), permitted.GRAMMAR_VERSION)
                    with self.assertRaisesRegex(ValueError, "outside"):
                        entry.read_pair(io.BytesIO(framing.frame_request(altered)), projection)
                    with self.assertRaisesRegex(ValueError, "outside"):
                        restricted_report.input_receipt(altered)
                with self.assertRaisesRegex(ValueError, "ambient or nested"), witness.report_scope():
                    self.fail("nested report scope was entered")
            self.assertIs(curation_types.BATCH02_AUTHORIZATIONS, historical)
            self.assertEqual(curation_types.request_grammar(request), permitted.GRAMMAR_VERSION)
        with self.assertRaisesRegex(RuntimeError, "inert fault"):
            with witness.report_scope():
                raise RuntimeError("inert fault")
        self.assertIs(curation_types.BATCH02_AUTHORIZATIONS, historical)
        self.assertIs(restricted_report.request_grammar, curation_types.request_grammar)
        with self.assertRaisesRegex(RuntimeError, "image-only"):
            entry.main()

    def test_synthetic_reports_remain_pair_and_typed_route_bound(self):
        with witness.report_scope():
            for request, status in zip(witness.requests(), ("passed", "failed"), strict=True):
                self._check_synthetic_outcome(request, status)

    def _check_synthetic_outcome(self, request, status):
        prepared = prepare(request)
        receipt = restricted_report.input_receipt(request)
        outer = Observation(
            prepared.suite_sha256,
            prepared.implementation_sha256,
            {"backend": "synthetic fixture only"},
            boundary_verified=True,
            fresh_environment=True,
            cleanup_confirmed=True,
            outer_observer_healthy=True,
            trusted_outer_completion=True,
            exit_code=0,
        )
        node = "test_suite.py::test_witness"
        report = {
            **receipt,
            "kind": curation_types.BATCH02_REPORT_KIND,
            "disposition": "completed",
            "reason": None,
            "predicted": [{"name": "test_witness", "cases": 1}],
            "collection": [{"name": "test_witness", "nodeid": node}],
            "collection_failures": [],
            "reports": [
                {
                    "nodeid": node,
                    "when": phase,
                    "outcome": status if phase == "call" else "passed",
                    "wasxfail": False,
                }
                for phase in ("setup", "call", "teardown")
            ],
            "collection_completed": True,
            "suite_completed": True,
            "pytest_exit_code": int(status == "failed"),
            "transcript": "",
            "transcript_sha256": hashlib.sha256(b"").hexdigest(),
            "transcript_complete": True,
        }

        def evidence(candidate):
            raw = (json.dumps(receipt) + "\n" + json.dumps(candidate) + "\n").encode()
            return restricted_report.report_evidence(raw, request, outer, transport_complete=True)

        self.assertEqual(evidence(report).status, status)
        self.assertEqual(
            evidence(report | {"grammar_version": permitted.GRAMMAR_VERSION}).status, "infrastructure_error"
        )
        self.assertEqual(
            evidence(report | {"implementation_sha256": "0" * 64}).status, "infrastructure_error"
        )
