"""Synthetic authority and reservations for the isolated Mbpp/135 pilot path."""

import time
import unittest
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

from src.test_anchoring.inference import evaluation_runtime as runtime
from src.test_anchoring.inference import one_block_pilot as pilot
from src.test_anchoring.inference.adapter import BackendOutput, read_record
from src.test_anchoring.inference.manifest import digest
from src.test_anchoring.inference.response_envelope import POLICY, PROPOSAL, _context
from tests.inference import test_evaluation_runtime as shared

# Stable inert identities, never native approval.
OWNER_ITEM = "00000000-0000-0000-0000-000000000001"
REVIEWER = "00000000-0000-0000-0000-000000000002"
HEAD = "a" * 40


class PilotFixture:
    def __init__(self, case, *, pending=False, stale=False, late=False, unknown=False):
        self.test = shared.EvaluationRuntimeTests()
        self.test.setUp()
        case.addCleanup(self.test.doCleanups)
        self.root = self.test.root.parent / f"evaluation-{pilot.RUN_ID}"
        self.root.mkdir()
        self.test.root = self.root
        self.test.backend.behavior = lambda _: BackendOutput(
            "```python\nmissing closing fence", (), "stop", None
        )
        model = self.test.manifest["model"]
        requests = [
            dict(
                deepcopy(self.test.manifest["requests"][0]),
                task_id="Mbpp/135",
                condition=condition,
                seed=seed,
                shard=0,
                ordinal=ordinal,
                request_id=f"{pilot.RUN_ID}/Mbpp/135/{condition}/{seed}",
            )
            for ordinal, (condition, seed) in enumerate(
                (condition, seed) for condition in ("A", "B1", "U1", "N1") for seed in (11, 22, 33)
            )
        ]
        self.manifest = {
            "purpose": "evaluation",
            "run_id": pilot.RUN_ID,
            "method_id": pilot.ROUTE,
            "model": model,
            "settings": self.test.manifest["settings"],
            "requests": requests,
        }
        case.enterContext(patch.object(pilot, "MANIFEST_SHA256", digest(self.manifest)))
        self.test.activate(pilot.ROUTE, manifest=self.manifest)
        self.test.settings["version"] = 2
        self.test.settings["job"]["id"] = runtime.STARTUP
        self.test.settings["expires_at"] = int(time.time()) + 600
        old, cd, reservations, jobs = {}, {}, [], {pilot.CD_TIMEOUT: pilot.CD_TIMEOUT_ROW.copy()}
        for job_id in sorted(set(pilot.CD_PREDECESSORS) | set(pilot.CD_SUCCESSFUL_RESERVATIONS)):
            _, receipt = self.test.retain_predecessor(job_id=job_id)
            if job_id in pilot.CD_PREDECESSORS:
                old[job_id] = receipt["reservation_sha256"]
            else:
                cd[job_id] = receipt["reservation_sha256"]
            row = {
                "state": "PENDING" if pending and job_id == pilot.CD_REPLACEMENT else "COMPLETED",
                "exit_code": "0:0",
                "elapsed_seconds": receipt["elapsed_seconds"],
                "started": True,
                "reservation_sha256": receipt["reservation_sha256"],
            }
            jobs[job_id] = row
            reservations.append(receipt | {"scheduler_accounting_sha256": digest(row)})
        case.enterContext(patch.object(pilot, "CD_PREDECESSORS", old))
        case.enterContext(patch.object(pilot, "CD_SUCCESSFUL_RESERVATIONS", cd))
        self.jobs = jobs
        self.reservations = dict(zip(sorted(set(old) | set(cd)), reservations, strict=True))
        self.test.successor_budget(reservations, cap=(len(reservations) + 1) * pilot.WALL_SECONDS)
        self.retained = len(reservations)
        base, _ = read_record(self.root, "config/freeze/generation-authorization.json")
        refs = [ref for ref in base["evidence"] if ref["path"] != "records/compute/fixture.json"]
        (self.runtime,) = (ref for ref in refs if ref["path"] == runtime.RUNTIME)
        self.budget = self.test.settings["budget"]
        manifest_ref = self.record(f"{pilot.GATE}/generation-manifest.json", self.manifest)
        material = self.record(
            pilot.MATERIAL_EVIDENCE,
            {
                "run_id": pilot.RUN_ID,
                "pre_output": True,
                "existing_qualification": {"unresolved_substantive_concern": False},
                "private_human_review_intake": {"unresolved_substantive_concern": False},
            },
        )
        case.enterContext(patch.object(pilot, "MATERIAL_SHA256", material["sha256"]))
        conditional = self.record(
            pilot.BUDGET_ENVELOPE["path"],
            {
                "c_d_priority": True,
                "allocation_authorized": False,
                "generation_authorized": False,
                "exact_package_owner_approval_pending": True,
            },
        )
        case.enterContext(patch.object(pilot, "BUDGET_ENVELOPE", conditional))
        policy = self.record(
            f"{pilot.GATE}/response-policy.json",
            {
                "version": 1,
                "evidence_type": "response_policy_freeze",
                "policy_id": POLICY,
                "proposal_sha256": PROPOSAL,
                "manifest": manifest_ref,
                "scope": "all_requests_conditions_seeds_models",
            },
        )
        for name in pilot.STAGED_ENTRYPOINTS:
            if not (self.root / name).exists():
                self.record(name, {"synthetic inert file": name})
        original_launcher = (Path(__file__).resolve().parents[2] / pilot.BATCH).read_bytes()
        (self.root / pilot.BATCH).write_bytes(
            original_launcher.replace(pilot.BATCH_EXEC.replace(b" -B ", b" "), pilot.BATCH_EXEC, 1)
        )
        code = pilot.staged_files(self.root, refs + [material, conditional, policy, manifest_ref])
        inventory = self.record(f"{pilot.GATE}/staged-inventory.json", {"source_head": HEAD, "files": code})
        proposal = {
            "run_id": pilot.RUN_ID,
            "manifest_sha256": pilot.MANIFEST_SHA256,
            "material_sha256": material["sha256"],
            "request_count": 12,
            "source_head": HEAD,
            "staged_inventory_sha256": inventory["sha256"],
            "runtime": self.runtime,
            "budget": self.budget,
            "allocation": pilot.SCHEDULE,
            "total_gpu_seconds": (self.retained + 1) * pilot.WALL_SECONDS,
        }
        checked = int(time.time()) - (pilot.PREFLIGHT_SECONDS + 5 if stale else 400 if late else 2)
        owner = self.record(
            f"{pilot.GATE}/owner-decision.json",
            {
                "version": 1,
                "kind": "verified_native_pilot_decision",
                "owner": "florinbrunner",
                "native_item": OWNER_ITEM,
                "approved_at": checked - (601 if late else 5),
                "expires_at": self.test.settings["expires_at"],
                "approved": True,
                "proposal": proposal,
            },
        )
        engineering = self.record(
            f"{pilot.GATE}/engineering-acceptance.json",
            {
                "version": 1,
                "kind": "independent_pilot_engineering_review",
                "reviewer_session": REVIEWER,
                "source_head": HEAD,
                "staged_inventory_sha256": inventory["sha256"],
                "proposal_sha256": digest(proposal),
                "accepted": True,
            },
        )
        observed = checked - (600 if late else 1)
        submitted = observed + pilot.PREFLIGHT_SECONDS + 1 if late else checked
        self.submitted_utc = "Unknown" if unknown else datetime.fromtimestamp(submitted, UTC).isoformat()
        case.enterContext(
            patch.object(
                pilot,
                "observe_job_utc",
                return_value=(self.test.job_observation() + f" SubmitTime={self.submitted_utc}"),
            )
        )
        self.charge_source = self.record(
            f"{pilot.GATE}/pace-timeout-charge-source.json",
            {
                "job_id": pilot.CD_TIMEOUT,
                "charged_gpu_seconds": 0,
                "provider_record": "inert accounting fixture",
            },
        )
        self.charge = self.record(
            f"{pilot.GATE}/cd-timeout-charge.json",
            {
                "version": 1,
                "kind": "verified_pace_job_usage_charge",
                "job_id": pilot.CD_TIMEOUT,
                "gpu_seconds": 0,
                "source": self.charge_source,
            },
        )
        rows: dict[str, Any] = {
            "observed_at": observed,
            "queue": [],
            "jobs": jobs,
            "cd_recovery": {
                "timeout_inventory_sha256": pilot.CD_TIMEOUT_INVENTORY_SHA256,
                "replacement_journal_sha256": pilot.CD_REPLACEMENT_JOURNAL_SHA256,
                "timeout_charge": self.charge,
            },
        }
        self.pace_rows = rows
        capture = self.record(f"{pilot.GATE}/pace-readonly-capture.json", rows)
        pace = self.record(
            f"{pilot.GATE}/pace-accounting.json",
            rows
            | {
                "version": 1,
                "kind": "verified_course_queue_and_accounting",
                "proposal_sha256": digest(proposal),
                "raw_capture": capture,
            },
        )
        preflight = self.record(
            f"{pilot.GATE}/compute-preflight.json",
            {
                "version": 1,
                "evidence_type": "compute_preflight",
                "task": "T095",
                "decision": owner,
                "pace": pace,
                "engineering": engineering,
                "inventory": inventory,
                "checked_at": checked,
                "launch_authorized": True,
            },
        )
        self.context = {
            "manifest": manifest_ref,
            "policy": policy,
            "authorization": self.record(
                f"{pilot.GATE}/generation-authorization.json",
                base
                | {
                    "manifest_sha256": manifest_ref["sha256"],
                    "evidence": refs
                    + [
                        material,
                        conditional,
                        policy,
                        inventory,
                        owner,
                        engineering,
                        self.charge,
                        self.charge_source,
                        capture,
                        pace,
                        preflight,
                    ],
                },
            ),
        }

    def record(self, name, value):
        return shared.record(self.root, name, value)

    def reference(self, path: Path):
        relative = path.relative_to(self.root).as_posix()
        return {"path": relative, "sha256": read_record(self.root, relative)[1]}

    def run(self):
        return runtime.execute(self.root, builder=self.test.builder)


class PilotRuntimeTests(unittest.TestCase):
    def test_exact_budget_startup_and_response_scope(self):
        fixture = PilotFixture(self)
        self.assertEqual(runtime.check_reservations(fixture.root)["retained_gpu_seconds"], 18 * 3600)
        self.assertEqual(_context(fixture.root, fixture.context)[0], fixture.manifest)
        with self.assertRaises(ValueError):
            pilot.run_shard(fixture.root, shard=0, backend_factory=lambda _: self.fail("unbound call"))
        result = fixture.run()
        self.assertEqual(result["completed_cells"], 12)
        self.assertEqual(result["reused_cells"], 0)
        with self.assertRaisesRegex(ValueError, "already bound"):
            fixture.run()
        self.assertEqual(len(fixture.test.backend.calls), 12)

    def test_pending_cd_prevents_start(self):
        fixture = PilotFixture(self, pending=True)
        with self.assertRaisesRegex(ValueError, "Pending or unresolved C/D"):
            fixture.run()
        self.assertEqual(fixture.test.backend.calls, [])

    def test_timeout_with_charge_exceeds_existing_cap(self):
        fixture = PilotFixture(self)
        usage = fixture.record(
            f"{pilot.GATE}/charged-test.json",
            {
                "job_id": pilot.CD_TIMEOUT,
                "charged_gpu_seconds": 3615,
                "provider_record": "inert charged fixture",
            },
        )
        charge = fixture.root / fixture.charge["path"]
        charge.unlink()
        charge_ref = fixture.record(
            fixture.charge["path"],
            {
                "version": 1,
                "kind": "verified_pace_job_usage_charge",
                "job_id": pilot.CD_TIMEOUT,
                "gpu_seconds": 3615,
                "source": usage,
            },
        )
        rows = fixture.pace_rows | {
            "cd_recovery": fixture.pace_rows["cd_recovery"] | {"timeout_charge": charge_ref}
        }
        ref = fixture.record(f"{pilot.GATE}/charged-rows-test.json", rows)
        with self.assertRaisesRegex(ValueError, "72015 GPU-seconds above the 68400 ceiling"):
            pilot.verify_budget(
                fixture.root, {"pilot_pace": ref, "pilot_total_gpu_seconds": 68400}, {}, fixture.reservations
            )

    def test_cannot_hide_timeout_or_supply_an_extra_reservation(self):
        fixture = PilotFixture(self)
        replacements = (
            (
                fixture.jobs | {pilot.CD_TIMEOUT: pilot.CD_TIMEOUT_ROW | {"elapsed_seconds": 0}},
                fixture.reservations,
            ),
            (fixture.jobs | {"999999": pilot.CD_TIMEOUT_ROW}, fixture.reservations),
            (fixture.jobs, fixture.reservations | {pilot.CD_TIMEOUT: {}}),
        )
        for i, (jobs, receipts) in enumerate(replacements):
            ref = fixture.record(f"{pilot.GATE}/invalid-rows-{i}.json", fixture.pace_rows | {"jobs": jobs})
            with self.subTest(i=i), self.assertRaises(ValueError):
                pilot.verify_budget(
                    fixture.root, {"pilot_pace": ref, "pilot_total_gpu_seconds": 68400}, {}, receipts
                )
        ref = fixture.record(
            f"{pilot.GATE}/missing-charge-test.json",
            fixture.pace_rows | {"cd_recovery": fixture.pace_rows["cd_recovery"] | {"timeout_charge": None}},
        )
        with self.assertRaisesRegex(ValueError, "Verified PACE charge disposition"):
            pilot.verify_budget(
                fixture.root, {"pilot_pace": ref, "pilot_total_gpu_seconds": 68400}, {}, fixture.reservations
            )

    def test_self_consistent_substituted_cd_reservation_is_refused(self):
        fixture = PilotFixture(self)
        job = "7408962"
        reservation = "1" * 64
        row = fixture.jobs[job] | {"reservation_sha256": reservation}
        receipts = fixture.reservations | {
            job: fixture.reservations[job]
            | {"reservation_sha256": reservation, "scheduler_accounting_sha256": digest(row)},
        }
        ref = fixture.record(
            f"{pilot.GATE}/substituted-test.json",
            fixture.pace_rows | {"jobs": fixture.jobs | {job: row}},
        )
        with self.assertRaisesRegex(ValueError, "Exact prior scheduler and reservation charge"):
            pilot.verify_budget(
                fixture.root, {"pilot_pace": ref, "pilot_total_gpu_seconds": 68400}, {}, receipts
            )

    def test_stale_preflight_and_modified_staged_code_refused(self):
        fixture = PilotFixture(self, stale=True)
        with self.assertRaisesRegex(ValueError, "approved one-shot"):
            runtime.check_reservations(fixture.root)
        launcher = fixture.root / pilot.BATCH
        launcher.write_bytes(launcher.read_bytes() + b"\n# drift\n")
        with self.assertRaisesRegex(ValueError, "bytecode-free exact batch"):
            fixture.run()
        self.assertEqual(fixture.test.backend.calls, [])

    def test_queue_dwell_does_not_reset_the_submission_window(self):
        fixture = PilotFixture(self, stale=True)
        with self.assertRaisesRegex(ValueError, "approved one-shot"):
            runtime.check_reservations(fixture.root)
        self.assertEqual(fixture.run()["completed_cells"], 12)

    def test_late_or_unknown_actual_submit_retains_charge_without_backend(self):
        for flags in ({"late": True}, {"unknown": True}):
            with self.subTest(flags=flags), self.assertRaisesRegex(ValueError, "SubmitTime|submission falls"):
                fixture = PilotFixture(self, **flags)
                try:
                    fixture.run()
                finally:
                    self.assertEqual(fixture.test.backend.calls, [])
                    self.assertTrue((fixture.test.course / "state/evaluation-job-123.json").is_file())
                    self.assertFalse((fixture.root / pilot.SUBMISSION_RECORD).exists())

    def test_extra_runnable_member_refuses_start(self):
        fixture = PilotFixture(self)
        fixture.record("scripts/unreviewed-helper.py", {"inert": True})
        with self.assertRaisesRegex(ValueError, "unexpected members"):
            fixture.run()
        self.assertEqual(fixture.test.backend.calls, [])

    def test_original_non_bytecode_free_batch_requires_reviewed_stage_overlay(self):
        fixture = PilotFixture(self)
        (fixture.root / pilot.BATCH).write_bytes(pilot.BATCH_EXEC.replace(b" -B ", b" ") + b"\n")
        with self.assertRaisesRegex(ValueError, "bytecode-free exact batch"):
            fixture.run()
        self.assertEqual(fixture.test.backend.calls, [])
