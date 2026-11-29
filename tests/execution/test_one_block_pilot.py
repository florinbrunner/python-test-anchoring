"""No Docker is contacted. All suite bytes and boundary observations are inert fixtures."""

import hashlib
import unittest
from contextlib import nullcontext
from copy import deepcopy
from unittest.mock import patch

from src.test_anchoring.execution import one_block_pilot as assessment
from src.test_anchoring.execution.preparation import prepare
from src.test_anchoring.inference import evaluation_runtime as runtime
from src.test_anchoring.inference import one_block_pilot as pilot
from src.test_anchoring.inference import response_envelope as envelope
from src.test_anchoring.inference.adapter import BackendOutput
from tests.inference.test_one_block_pilot import PilotFixture


class PilotAssessmentTests(unittest.TestCase):
    def prepare(self, fixture, *, interrupt=False):
        def generate(request):
            if interrupt and request.request_id == fixture.manifest["requests"][2]["request_id"]:
                raise RuntimeError("inert allocation interruption")
            return BackendOutput("identical inert bytes\n", (), "stop", None)

        fixture.test.backend.behavior = generate
        result = fixture.run()
        job = result["job"]
        state = fixture.test.course / "state"
        receipts = {row["request_id"] for row in result["receipts"]}
        (fixture.root / "records/runs/pilot-derived").mkdir()
        cells = {}

        def retained(path):
            import json

            return json.loads(path.read_bytes())

        for request in fixture.manifest["requests"]:
            request_id = request["request_id"]
            generation = admission = None
            if request_id in receipts:
                relative = f"records/runs/{pilot.ROUTE}/{pilot.MANIFEST_SHA256}/{request['ordinal']:08d}"
                directory = fixture.root / relative
                generation = {
                    "directory": relative,
                    "attempt_sha256": fixture.reference(directory / "attempt.json")["sha256"],
                    "receipt_sha256": fixture.reference(directory / "receipt.json")["sha256"],
                }
                if retained(directory / "receipt.json")["status"] == "completed":
                    admission = envelope.prepare(
                        fixture.root,
                        fixture.context,
                        request_id,
                        generation,
                        f"records/runs/pilot-derived/{request['ordinal']:08d}",
                    )
            cells[request_id] = {
                "generation": generation,
                "admission": admission,
                "reference": None,
                "defect": None,
                "attribution": None,
            }
        release = fixture.record(
            "records/approved-release.json",
            {
                "version": 1,
                "kind": "reviewed_mbpp135_generation_release",
                "manifest": fixture.context["manifest"],
                "authorization": fixture.context["authorization"],
                "material_review_sha256": pilot.MATERIAL_SHA256,
                "startup": fixture.reference(fixture.root / runtime.BINDING),
                "reservation": fixture.record(
                    "records/attached-reservation.json", retained(state / f"evaluation-job-{job['id']}.json")
                ),
                "terminal_accounting": fixture.record(
                    "records/attached-terminal.json",
                    {
                        "job": job,
                        "state": "FAILED" if interrupt else "COMPLETED",
                        "exit_code": "1:0" if interrupt else "0:0",
                        "elapsed_seconds": 54,
                        "submit_time": fixture.submitted_utc,
                    },
                ),
                "submission": fixture.reference(fixture.root / pilot.SUBMISSION_RECORD),
                "result": fixture.record("records/attached-result.json", result),
                "generations": {key: row["generation"] for key, row in cells.items()},
            },
        )
        return {
            "version": 1,
            "context": fixture.context,
            "release": release,
            "execution": None,
            "cells": cells,
        }

    def execution(self, fixture, snapshot):
        exact = {}
        raw_sources = {"reference": b"trusted reference fixture", "defect": b"trusted defect fixture"}
        for role, data in raw_sources.items():
            path = f"records/{role}.txt"
            (fixture.root / path).write_bytes(data)
            exact[role] = hashlib.sha256(data).hexdigest()
        self.enterContext(patch.object(assessment, "IMPLEMENTATIONS", exact))
        self.enterContext(patch.object(assessment, "REFERENCE", exact["reference"]))
        self.enterContext(patch.object(assessment, "DEFECT", exact["defect"]))
        self.enterContext(patch.object(assessment.request_backend, "ROOT", fixture.root))
        prepared = fixture.record("records/prepared.json", snapshot)
        image = {"image_id": assessment.IMAGE_ID}
        image_ref = fixture.record(assessment.IMAGE, image)
        qualification = fixture.record("records/qualified.json", image)
        schedule = fixture.record(
            assessment.SCHEDULE,
            {
                "version": 1,
                "requests": [
                    {"request_id": request_id, "implementation_sha256s": list(exact.values())}
                    for request_id, cell in snapshot["cells"].items()
                    if cell["admission"] is not None
                ],
            },
        )
        inputs = fixture.record(
            assessment.INPUTS,
            {
                "version": 1,
                "inputs": [
                    envelope.execution_input(
                        envelope.pinned(fixture.root, cell["admission"]), cell["admission"]
                    )
                    for cell in snapshot["cells"].values()
                    if cell["admission"] is not None
                ],
            },
        )
        approval = fixture.record(
            assessment.APPROVAL,
            {
                "purpose": "evaluation",
                "image_manifest_sha256": image_ref["sha256"],
                "registry_sha256": assessment.REGISTRY_SHA256,
                "schedule_sha256": schedule["sha256"],
                "evidence": [
                    prepared,
                    snapshot["context"]["authorization"],
                    snapshot["release"],
                    qualification,
                ],
            },
        )
        binding = {
            "authorization_sha256": approval["sha256"],
            "input_index_sha256": inputs["sha256"],
            "registry_sha256": assessment.REGISTRY_SHA256,
        }
        scope = fixture.record(
            "records/independently-reviewed-scope.json",
            {
                "version": 1,
                "prepared": prepared,
                "binding": binding,
                "image": image_ref,
                "qualification": qualification,
                "sources": {
                    role: {"path": f"records/{role}.txt", "sha256": identity}
                    for role, identity in exact.items()
                },
            },
        )
        return prepared, scope, image, binding

    def test_terminal_release_keeps_missing_and_infrastructure_slots(self):
        fixture = PilotFixture(self)
        snapshot = self.prepare(fixture, interrupt=True)
        scored = assessment.replay(fixture.root, fixture.record("records/assessment.json", snapshot))
        statuses = [cell["reason"] for cell in scored["cells"]]
        self.assertEqual(
            statuses[:3], ["isolated_assessment_pending"] * 2 + ["generation_infrastructure_error"]
        )
        self.assertEqual(statuses[3:], ["generation_missing"] * 9)
        self.assertEqual(sum(scored["planned"].values()), 12)
        prior = snapshot["cells"][fixture.manifest["requests"][0]["request_id"]]
        prior.update(generation=None, admission=None)
        with self.assertRaisesRegex(ValueError, "independently released request"):
            assessment.replay(fixture.root, fixture.record("records/modified-assessment.json", snapshot))

    def test_assessments_bind_same_image_and_exact_slots(self):
        fixture = PilotFixture(self)
        snapshot = self.prepare(fixture, interrupt=True)
        prepared, scope, image, binding = self.execution(fixture, snapshot)
        request_ids = list(snapshot["cells"])[:2]
        authorization = {"purpose": "evaluation", "authorized_request_ids": request_ids} | binding

        def synthetic_boundary(*args, request=None, **kwargs):
            if request is None:
                return {"boundary_verified": True, "cleanup_confirmed": True}
            identity = prepare(request)
            return {
                "boundary_verified": True,
                "cleanup_confirmed": True,
                "outcome": {
                    "status": "passed",
                    "collected": 1,
                    "passed": 1,
                    "failed": 0,
                    "skipped": 0,
                    "trusted_outer_completion": True,
                    "suite_sha256": identity.suite_sha256,
                    "implementation_sha256": identity.implementation_sha256,
                    "runtime_provenance": {"test": "synthetic"},
                },
            }

        with (
            patch.object(assessment.request_backend, "authorize", return_value=(image, authorization)),
            patch.object(
                assessment,
                "verified_runtime",
                side_effect=lambda supplied: nullcontext(
                    (None, supplied["image_id"], None, None, {"image_id": supplied["image_id"]})
                ),
            ),
            patch.object(assessment, "_run_one", side_effect=synthetic_boundary) as boundary,
        ):
            index = assessment.execute(fixture.root, prepared, scope)
            self.assertEqual(boundary.call_count, 8)
            with self.assertRaises(FileExistsError):
                assessment.execute(fixture.root, prepared, scope)
            self.assertEqual(boundary.call_count, 8)
        snapshot["execution"] = index
        saved = envelope.pinned(fixture.root, index)
        for request_id, row in snapshot["cells"].items():
            row.update(saved["receipts"][request_id])
        scores = assessment.replay(fixture.root, fixture.record("records/final-assessment.json", snapshot))
        self.assertEqual([cell["score"] for cell in scores["cells"][:3]], [0, 0, None])
        changed = deepcopy(snapshot)
        changed["cells"][request_ids[0]]["reference"] = changed["cells"][request_ids[1]]["reference"]
        with self.assertRaisesRegex(ValueError, "write-once index"):
            assessment.replay(fixture.root, fixture.record("records/foreign-assessment.json", changed))

    def test_image_drift_never_enters_boundary(self):
        fixture = PilotFixture(self)
        snapshot = self.prepare(fixture, interrupt=True)
        prepared, scope, _, binding = self.execution(fixture, snapshot)
        authorization = {"purpose": "evaluation", "authorized_request_ids": list(snapshot["cells"])} | binding
        with (
            patch.object(
                assessment.request_backend, "authorize", return_value=({"image_id": "wrong"}, authorization)
            ),
            patch.object(assessment, "verified_runtime") as isolated,
            self.assertRaisesRegex(ValueError, "qualified image"),
        ):
            assessment.execute(fixture.root, prepared, scope)
        isolated.assert_not_called()

    def test_completed_scheduler_state_cannot_hide_partial_generation(self):
        fixture = PilotFixture(self)
        snapshot = self.prepare(fixture, interrupt=True)
        release = envelope.pinned(fixture.root, snapshot["release"])
        terminal = envelope.pinned(fixture.root, release["terminal_accounting"])
        release["terminal_accounting"] = fixture.record(
            "records/contradictory-terminal.json", terminal | {"state": "COMPLETED", "exit_code": "0:0"}
        )
        snapshot["release"] = fixture.record("records/contradictory-release.json", release)
        with self.assertRaisesRegex(ValueError, "must complete all twelve"):
            assessment.replay(fixture.root, fixture.record("records/contradictory-snapshot.json", snapshot))
