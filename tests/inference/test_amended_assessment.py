"""Authored non-executable bytes and injected outer receipts; no live runtime."""

from __future__ import annotations

import io
import json
import tarfile
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.pilot import assess_amended as a
from src.test_anchoring.inference.manifest import canonical, digest, make_manifest
from src.test_anchoring.scoring.artifacts import collect
from tests.curation.historical_inputs import batch04_prior_inputs
from tests.inference.test_inference import fixtures
from tests.scoring.test_records import execution


class AmendedFixture:
    def __init__(self, root):
        self.root = root
        self.data: dict[str, bytes] = {}
        self.implementations = {"reference": b"inert reference fixture", "defect": b"inert defect fixture"}
        self.bindings = deepcopy(a.BINDINGS)
        args = fixtures()
        args["run_id"] = a.RUN
        for row in args["bundles"]:
            row["bundle"]["task_id"] = "Mbpp/4"
            row["material_sha256"] = self.bindings["material_sha256"]
        self.manifest = make_manifest(**args)
        self.bindings["environment_sha256"] = args["model"]["environment_sha256"]
        inputs = {
            "instructions": args["instructions"],
            "model": args["model"]["id"],
            "revision": args["model"]["revision"],
            "bundles": args["bundles"],
        }
        for name, value, field in (
            ("public-inputs/inputs.json", inputs, "inputs_sha256"),
            ("source-files.json", {"fixture": "authored byte inventory"}, "source_inventory_sha256"),
            (
                "records/pilot/owner-run-approval.json",
                {"approved": True, "fixture": True},
                "owner_approval_sha256",
            ),
        ):
            self.put(name, value)
            self.bindings[field] = a.identity(self.data[name])
        self.data["public-inputs/environment.json"] = b"inert environment bytes"
        self.bindings["environment_sha256"] = a.identity(self.data["public-inputs/environment.json"])
        self.manifest["model"]["environment_sha256"] = self.bindings["environment_sha256"]
        self.put("records/pilot/generation-manifest.json", self.manifest)
        self.data["SOURCE_COMMIT"] = (self.bindings["source_commit"] + "\n").encode()
        self.data["collection/status.txt"] = b"checksum_exit=0\naccounting_exit=0\nqueue_exit=0\n"
        for name in (
            "collection/accounting.txt",
            "collection/source-checksums.txt",
            "collection/missing.txt",
            "collection/queue.txt",
            "collection/run-state/pilot-allocation.json",
            "collection/run-state/pilot-launch-intent.json",
            "submission.txt",
            "launch-intent.json",
            "records/pilot/pilot-outcome.json",
        ):
            self.data[name] = b"authored inert provenance fixture"
        self.put(
            "records/pilot/job-start.json",
            {"job_id": "7076654", "cluster": "ice-slurm", "expected_requests": 6},
        )
        for name, value in (
            ("compute-preflight.json", {"evidence_type": "compute_preflight", "launch_authorized": True}),
            ("human-run-approval.json", {"fixture": True}),
        ):
            self.put("records/pilot/" + name, value)
        self.put(
            "records/pilot/generation-authorization.json",
            {
                "version": 1,
                "purpose": "pilot",
                "manifest_sha256": a.identity(self.data["records/pilot/generation-manifest.json"]),
                "research_sha256": a.RUNTIME["config/research.json"],
                "evidence": [
                    {"path": "records/pilot/" + n, "sha256": a.identity(self.data["records/pilot/" + n])}
                    for n in ("compute-preflight.json", "human-run-approval.json")
                ],
            },
        )
        historical = batch04_prior_inputs()
        # The historical pilot remains bound to its original research policy.
        # Read archived configuration as data; do not relax production identities.
        historical["config/research.json"] = (
            Path(__file__).parent / "fixtures/amended-research.json"
        ).read_bytes()
        for name in (*a.RUNTIME, "config/models.json"):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(historical[name] if name in historical else (a.ROOT / name).read_bytes())
        (root / a.GATE).mkdir(parents=True, exist_ok=True)
        for role, raw in self.implementations.items():
            (root / (role + ".txt")).write_bytes(raw)

    def put(self, name, value):
        self.data[name] = canonical(value)

    def generation(self, ordinal, status="completed", partial=False):
        request = self.manifest["requests"][ordinal]
        directory = f"records/pilot/generations/{digest(self.manifest)}/{ordinal:08d}"
        self.put(
            directory + "/attempt.json",
            {"request": request, "authority": {"manifest_sha256": digest(self.manifest)}},
        )
        if partial:
            return
        output: dict[str, Any] = {
            "text": "inert authored suite text; never valid Python",
            "token_ids": [],
            "finish_reason": "stop",
            "stop_reason": None,
        }
        self.put(directory + "/backend-output.json", output)
        suite = output["text"].encode()
        if status == "completed":
            self.data[directory + "/suite.py"] = suite
        self.put(
            directory + "/receipt.json",
            {
                "version": 1,
                "request_id": request["request_id"],
                "request_sha256": digest(request),
                "manifest_sha256": digest(self.manifest),
                "status": status,
                "suite_sha256": a.identity(suite) if status == "completed" else None,
                "backend_output_sha256": a.identity(self.data[directory + "/backend-output.json"]),
                "elapsed_seconds": 0.1,
            },
        )

    def terminal_absence(self):
        """Authored accounting and inert generations model the reviewed terminal case."""
        for ordinal in range(6):
            self.generation(ordinal)
        self.data["collection/status.txt"] = b"checksum_exit=0\naccounting_exit=0\nqueue_exit=1\n"
        self.data["collection/queue.txt"] = b"CLUSTER: ice-slurm\n"
        self.data["collection/queue.stderr"] = b"slurm_load_jobs error: Invalid job id specified\n"
        self.data["collection/accounting.stderr"] = b""
        self.data["collection/accounting.txt"] = (
            "JobIDRaw|JobName|User|Cluster|State|ExitCode|ElapsedRaw|AllocCPUS|ReqMem|"
            "AllocTRES|Submit|Start|End|TimelimitRaw\n"
            f"7076654|{a.RUN}|fbrunner3|ice-slurm|COMPLETED|0:0|10|8|32G|"
            "billing=8,cpu=8,gres/gpu:a100=1,gres/gpu=1,mem=32G,node=1|"
            "2026-11-15T01:00:00|2026-11-15T02:00:00|2026-11-15T02:00:10|60\n"
            "7076654.batch|batch||ice-slurm|COMPLETED|0:0|10|8||"
            "cpu=8,gres/gpu:a100=1,gres/gpu=1,mem=32G,node=1|"
            "2026-11-15T02:00:00|2026-11-15T02:00:00|2026-11-15T02:00:10|\n"
        ).encode()
        self.data["collection/missing.txt"] = b"submission-exit.txt\naccounting.txt\naccounting.stderr\n"
        self.data["records/pilot/scheduler.txt"] = b"authored scheduler metadata fixture\n"
        self.put(
            "records/pilot/pilot-outcome.json",
            {
                "run_id": a.RUN,
                "status": "completed",
                "expected_requests": 6,
                "completed_requests": 6,
                "manifest_sha256": digest(self.manifest),
                "receipts": [
                    json.loads(
                        self.data[
                            f"records/pilot/generations/{digest(self.manifest)}/{ordinal:08d}/receipt.json"
                        ]
                    )
                    for ordinal in range(6)
                ],
            },
        )

    def package(self, *, extra=None):
        output = io.BytesIO()
        with tarfile.open(fileobj=output, mode="w:gz") as archive:
            for name, raw in self.data.items():
                member = tarfile.TarInfo(name)
                member.size = len(raw)
                archive.addfile(member, io.BytesIO(raw))
            if extra:
                archive.addfile(extra, io.BytesIO(b"x" * extra.size))
        self.raw = output.getvalue()
        self.review = {
            "version": 1,
            "bindings": self.bindings,
            "archive_sha256": a.identity(self.raw),
            "manifest_sha256": a.identity(self.data["records/pilot/generation-manifest.json"]),
            "model": self.manifest["model"],
            "files": {n: {"bytes": len(v), "sha256": a.identity(v)} for n, v in self.data.items()},
            "final_snapshot": True,
            "provenance_reviewed": True,
        }
        (self.root / "archive.tar.gz").write_bytes(self.raw)
        self.review_raw = canonical(self.review)
        (self.root / "review.json").write_bytes(self.review_raw)

    def prepare(self):
        return a.prepare(
            self.root,
            self.root / "archive.tar.gz",
            self.root / "review.json",
            a.identity(self.review_raw),
            self.root / "reference.txt",
            self.root / "defect.txt",
        )

    def decision(self, prepared_sha):
        value = {
            "version": 1,
            "evidence_type": "lead_reviewed_amended_execution",
            "approved": True,
            "bindings": self.bindings,
            "prepared_sha256": prepared_sha,
            "source_head": "authored-fixture-head",
            "reviewer_session": "injected-review-session",
        }
        raw = canonical(value)
        path = self.root / "decision.json"
        path.write_bytes(raw)
        return path, a.identity(raw)


class AmendedAssessmentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.f = AmendedFixture(self.root)
        for target, value in (
            ("BINDINGS", self.f.bindings),
            ("IMPLEMENTATIONS", {k: a.identity(v) for k, v in self.f.implementations.items()}),
        ):
            patcher = patch.object(a, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.isolated = patch.object(a, "isolated")
        self.isolated.start()
        self.addCleanup(self.isolated.stop)

    def test_preparation_is_inert_exclusive_and_retains_all_six_cells(self):
        self.f.generation(0)
        self.f.generation(1, status="infrastructure_error")
        self.f.generation(2, partial=True)
        self.f.package()
        with patch(
            "src.test_anchoring.execution.request_backend.run_request",
            side_effect=AssertionError("no runtime"),
        ):
            value = self.f.prepare()
        self.assertEqual(len(json.loads((self.root / value["schedule"]["path"]).read_bytes())["requests"]), 6)
        self.assertEqual(len(value["generations"]), 2)
        self.assertEqual(len(json.loads((self.root / value["inputs"]["path"]).read_bytes())["inputs"]), 1)
        self.assertFalse(value["execution_authorized"])
        self.assertFalse((self.root / a.GATE / "execution-authorization.json").exists())
        self.assertEqual((self.root / a.BASE / "collector.tar.gz").read_bytes(), self.f.raw)
        with self.assertRaises((ValueError, FileExistsError)):
            self.f.prepare()
        index = a.record(
            self.root,
            "reviewed-index.json",
            {"version": 1, "prepared_sha256": digest(value), "assessments": []},
        )
        snap = a.snapshot(self.root, digest(value), index["path"], index["sha256"])
        result = collect(
            self.root, value["plan"]["path"], value["plan"]["sha256"], snap["path"], snap["sha256"]
        )
        self.assertEqual((result["expected_cells"], result["scored_cells"]), (6, 0))
        self.assertEqual(
            [c["status"] for c in result["cells"][:3]],
            ["assessment_missing", "generation_infrastructure_error", "generation_missing"],
        )

    def test_exact_terminal_queue_absence_preserves_original_status_and_scheduler(self):
        self.f.terminal_absence()
        original = deepcopy(self.f.data)
        self.f.package()
        with patch(
            "src.test_anchoring.execution.request_backend.run_request",
            side_effect=AssertionError("no runtime"),
        ):
            value = self.f.prepare()
        self.assertEqual(len(value["generations"]), 6)
        self.assertFalse(value["execution_authorized"])
        for name in (
            "collection/status.txt",
            "collection/queue.stderr",
            "collection/missing.txt",
            "records/pilot/scheduler.txt",
        ):
            self.assertEqual((self.root / a.BASE / "collector" / name).read_bytes(), original[name])
        for name in ("submission-exit.txt", "accounting.txt", "accounting.stderr"):
            self.assertFalse((self.root / a.BASE / "collector" / name).exists())

    def test_terminal_absence_refuses_uncorroborated_or_inconsistent_evidence(self):
        self.f.terminal_absence()
        original = deepcopy(self.f.data)
        accounting = "collection/accounting.txt"
        outcome_path = "records/pilot/pilot-outcome.json"
        mutations = (
            "queue-exit",
            "checksum",
            "queue-error",
            "queue-row",
            "accounting-error",
            "header",
            "missing-parent",
            "duplicate-parent",
            "foreign-parent",
            "principal",
            "cluster",
            "active",
            "failed",
            "exit",
            "resources",
            "resource-duplicate",
            "elapsed",
            "timing",
            "step",
            "outcome-run",
            "outcome-status",
            "outcome-count",
            "outcome-manifest",
            "receipt-order",
            "receipt-value",
            "missing-receipt",
            "outcome-type",
        )
        for mutation in mutations:
            self.f.data = deepcopy(original)
            if mutation == "queue-exit":
                self.f.data["collection/status.txt"] = original["collection/status.txt"].replace(
                    b"exit=1", b"exit=2"
                )
            elif mutation == "checksum":
                self.f.data["collection/status.txt"] = original["collection/status.txt"].replace(
                    b"checksum_exit=0", b"checksum_exit=1"
                )
            elif mutation == "queue-error":
                self.f.data["collection/queue.stderr"] = b"authentication failed\n"
            elif mutation == "queue-row":
                self.f.data["collection/queue.txt"] += b"7076654|RUNNING\n"
            elif mutation == "accounting-error":
                self.f.data["collection/accounting.stderr"] = b"accounting unavailable\n"
            elif mutation in {
                "outcome-run",
                "outcome-status",
                "outcome-count",
                "outcome-manifest",
                "receipt-order",
                "receipt-value",
                "outcome-type",
            }:
                outcome = json.loads(original[outcome_path])
                if mutation == "outcome-run":
                    outcome["run_id"] = "foreign-run"
                elif mutation == "outcome-status":
                    outcome["status"] = "running"
                elif mutation == "outcome-count":
                    outcome["completed_requests"] = True
                elif mutation == "outcome-manifest":
                    outcome["manifest_sha256"] = digest("foreign manifest")
                elif mutation == "receipt-order":
                    outcome["receipts"].reverse()
                elif mutation == "receipt-value":
                    outcome["receipts"][0]["elapsed_seconds"] = 99
                else:
                    outcome = []
                self.f.put(outcome_path, outcome)
            elif mutation == "missing-receipt":
                del self.f.data[f"records/pilot/generations/{digest(self.f.manifest)}/00000000/receipt.json"]
            else:
                lines = original[accounting].decode().splitlines()
                if mutation == "header":
                    lines[0] += "|Foreign"
                elif mutation == "missing-parent":
                    del lines[1]
                elif mutation == "duplicate-parent":
                    lines.append(lines[1])
                elif mutation == "foreign-parent":
                    lines[1] = lines[1].replace("7076654|", "7076655|", 1)
                else:
                    fields = lines[0].split("|")
                    row_index = 2 if mutation == "step" else 1
                    row = lines[row_index].split("|")
                    field, replacement = {
                        "principal": ("User", "foreign-user"),
                        "cluster": ("Cluster", "foreign-cluster"),
                        "active": ("State", "RUNNING"),
                        "failed": ("State", "FAILED"),
                        "exit": ("ExitCode", "1:0"),
                        "resources": (
                            "AllocTRES",
                            "billing=8,cpu=8,gres/gpu:a100=2,gres/gpu=2,mem=32G,node=1",
                        ),
                        "resource-duplicate": ("AllocTRES", "cpu=8,cpu=8"),
                        "elapsed": ("ElapsedRaw", "3601"),
                        "timing": ("End", "2026-11-15T02:00:11"),
                        "step": ("ElapsedRaw", "11"),
                    }[mutation]
                    row[fields.index(field)] = replacement
                    lines[row_index] = "|".join(row)
                self.f.data[accounting] = ("\n".join(lines) + "\n").encode()
            self.f.package()
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                self.f.prepare()
            self.assertFalse((self.root / a.BASE).exists())

    def test_isolation_allows_next_claimed_task_branch_after_preparation_cleanup(self):
        from src.test_anchoring.execution import request_backend

        self.isolated.stop()
        root = self.root.resolve()
        (root / ".git").write_text("inert worktree metadata fixture\n")
        with (
            patch.object(a, "ROOT", root),
            patch.object(request_backend, "ROOT", root),
        ):
            for branch in (
                "work/florinbrunner/T048-e1-e5d3878b",
                "work/florinbrunner/T049-e1-12345678",
            ):
                with patch.object(a.subprocess, "check_output", return_value=branch + "\n"):
                    a.isolated(root)
            for branch in (
                "main",
                "admin/florinbrunner/47-assessment",
                "work/AarnavSawant/T049-e1-12345678",
                "work/florinbrunner/T049-malformed",
            ):
                with (
                    self.subTest(branch=branch),
                    patch.object(a.subprocess, "check_output", return_value=branch + "\n"),
                    self.assertRaisesRegex(ValueError, "owned worker task"),
                ):
                    a.isolated(root)
            (root / ".git").unlink()
            (root / ".git").mkdir()
            with self.assertRaisesRegex(ValueError, "isolated implementation"):
                a.isolated(root)

    def test_malformed_archives_fail_before_any_materialization(self):
        for name, kind in (
            ("../escape", tarfile.REGTYPE),
            ("/absolute", tarfile.REGTYPE),
            ("SOURCE_COMMIT", tarfile.REGTYPE),
            ("link", tarfile.SYMTYPE),
            ("hard", tarfile.LNKTYPE),
            ("fifo", tarfile.FIFOTYPE),
        ):
            with self.subTest(name=name):
                extra = tarfile.TarInfo(name)
                extra.type = kind
                extra.linkname = "SOURCE_COMMIT"
                self.f.package(extra=extra)
                with self.assertRaises(ValueError):
                    self.f.prepare()
                self.assertFalse((self.root / a.BASE).exists())
        self.f.package()
        changed = deepcopy(self.f.review)
        changed["files"]["SOURCE_COMMIT"]["sha256"] = digest("substitution")
        with self.assertRaisesRegex(ValueError, "member identity"):
            a.archive_bytes(self.f.raw, changed)
        with patch.object(a, "MAX_BYTES", 1), self.assertRaises(ValueError):
            a.archive_bytes(self.f.raw, self.f.review)

    def test_pax_and_gnu_metadata_are_bounded_before_tar_parsing(self):
        for format in (tarfile.PAX_FORMAT, tarfile.GNU_FORMAT):
            output = io.BytesIO()
            with tarfile.open(fileobj=output, mode="w:gz", format=format) as archive:
                name = "SOURCE_COMMIT" if format == tarfile.PAX_FORMAT else "x" * 100000
                member = tarfile.TarInfo(name)
                member.size = 1
                if format == tarfile.PAX_FORMAT:
                    member.pax_headers = {"comment": "x" * 100000}
                archive.addfile(member, io.BytesIO(b"x"))
            raw = output.getvalue()
            review = {
                "archive_sha256": a.identity(raw),
                "files": {name: {"bytes": 1, "sha256": a.identity(b"x")}},
            }
            self.assertLess(len(raw), 1024)
            with (
                self.subTest(format=format),
                patch.object(a, "MAX_BYTES", 1024),
                patch.object(
                    a.tarfile,
                    "open",
                    side_effect=AssertionError("tar parser must not see oversized metadata"),
                ),
                self.assertRaisesRegex(ValueError, "expanded archive byte bound"),
            ):
                a.archive_bytes(raw, review)

    def test_foreign_members_missing_authority_and_changed_receipts_refused(self):
        self.f.generation(0)
        for mutation in (
            "foreign",
            "scheduler-neighbor",
            "owner",
            "receipt",
            "model",
            "job",
            "generation-authority",
        ):
            original = deepcopy(self.f.data)
            if mutation == "foreign":
                self.f.data["records/pilot/execution-authorization.json"] = b"injected gate"
            elif mutation == "scheduler-neighbor":
                self.f.data["records/pilot/scheduler.txt.extra"] = b"foreign metadata"
            elif mutation == "owner":
                self.f.data["records/pilot/owner-run-approval.json"] = b"substituted"
            elif mutation == "receipt":
                name = next(n for n in self.f.data if n.endswith("/receipt.json"))
                value = json.loads(self.f.data[name])
                value["request_id"] = "foreign"
                self.f.put(name, value)
            elif mutation == "model":
                value = deepcopy(self.f.manifest)
                value["model"]["tokenizer_revision"] = "a" * 40
                self.f.put("records/pilot/generation-manifest.json", value)
            elif mutation == "job":
                self.f.put(
                    "records/pilot/job-start.json",
                    {"job_id": "different", "cluster": "ice-slurm", "expected_requests": 6},
                )
            else:
                self.f.put("records/pilot/generation-authorization.json", {"version": 1})
            self.f.package()
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                self.f.prepare()
            self.assertFalse((self.root / a.BASE).exists())
            self.f.data = original

    def test_review_hash_flags_and_shared_checkout_fail_closed(self):
        self.f.package()
        with self.assertRaisesRegex(ValueError, "review changed"):
            a.prepare(
                self.root,
                self.root / "archive.tar.gz",
                self.root / "review.json",
                digest("unreviewed"),
                self.root / "reference.txt",
                self.root / "defect.txt",
            )
        self.f.review["final_snapshot"] = False
        self.f.review_raw = canonical(self.f.review)
        (self.root / "review.json").write_bytes(self.f.review_raw)
        with self.assertRaisesRegex(ValueError, "external collection review"):
            self.f.prepare()
        self.isolated.stop()
        with self.assertRaisesRegex(ValueError, "isolated"):
            a.isolated(self.root)

    def test_distinct_execution_decision_single_attempt_and_infra_stop(self):
        for ordinal in range(3):
            self.f.generation(ordinal)
        self.f.package()
        value = self.f.prepare()
        path, decision_sha = self.f.decision(digest(value))

        def runner(pair, *, purpose):
            self.assertEqual(purpose, "pilot")
            result = execution(
                "infrastructure_error",
                suite_sha256=a.identity(pair.suite),
                implementation_sha256=a.identity(pair.implementation),
            )
            return {"complete": False, "outcome": result.__dict__}

        with (
            patch.object(
                a.subprocess,
                "check_output",
                side_effect=lambda args, **kwargs: (
                    "authored-fixture-head\n" if args[1] == "rev-parse" else ""
                ),
            ),
            patch("src.test_anchoring.execution.request_backend.authorize") as authorize,
            patch("src.test_anchoring.execution.request_backend.run_request", side_effect=runner) as run,
        ):
            with self.assertRaisesRegex(ValueError, "lead execution decision"):
                a.execute(self.root, digest(value), path, digest("wrong decision"))
            self.assertFalse((self.root / a.BASE / "run-01").exists())
            a.execute(self.root, digest(value), path, decision_sha)
            self.assertEqual((authorize.call_count, run.call_count), (1, 1))
            index = json.loads((self.root / a.BASE / "run-01/index.json").read_bytes())
            self.assertEqual(len(index["pairs"]), 1)
            with self.assertRaises(FileExistsError):
                a.execute(self.root, digest(value), path, decision_sha)
            self.assertEqual(run.call_count, 1)

    def test_nonaffirmative_misbound_or_dirty_execution_authority_refused(self):
        self.f.generation(0)
        self.f.package()
        value = self.f.prepare()
        path, _ = self.f.decision(digest(value))
        original = json.loads(path.read_bytes())

        def git_output(args, **kwargs):
            return "authored-fixture-head\n" if args[1] == "rev-parse" else ""

        with (
            patch.object(a.subprocess, "check_output", side_effect=git_output),
            patch("src.test_anchoring.execution.request_backend.run_request") as run,
        ):
            for field, replacement in (
                ("approved", False),
                ("approved", 1),
                ("version", True),
                ("reviewer_session", ["foreign"]),
                ("source_head", "foreign-head"),
                ("prepared_sha256", digest("foreign preparation")),
            ):
                decision = original | {field: replacement}
                raw = canonical(decision)
                path.write_bytes(raw)
                with (
                    self.subTest(field=field, replacement=replacement),
                    self.assertRaisesRegex(ValueError, "lead execution decision"),
                ):
                    a.execute(self.root, digest(value), path, a.identity(raw))
                self.assertFalse((self.root / a.BASE / "run-01").exists())
            run.assert_not_called()
        path, decision_sha = self.f.decision(digest(value))
        with (
            patch.object(a.subprocess, "check_output", return_value=b" M source.py"),
            self.assertRaisesRegex(ValueError, "tracked changes"),
        ):
            a.execute(self.root, digest(value), path, decision_sha)

    def test_t042_invalid_zero_unattributed_failure_and_missing_keep_denominator(self):
        for ordinal in range(2):
            self.f.generation(ordinal)
        self.f.package()
        value = self.f.prepare()
        assessments = []
        for ordinal, generation in enumerate(value["generations"]):
            suite = json.loads((self.root / generation["directory"] / "receipt.json").read_bytes())[
                "suite_sha256"
            ]
            refs = {}
            for role in ("reference", "defect"):
                outcome = execution(
                    "passed" if role == "reference" else "failed",
                    suite_sha256=suite,
                    implementation_sha256=a.IMPLEMENTATIONS[role],
                ).__dict__
                outer = {
                    "complete": True,
                    "execution_authorized": True,
                    "outcome": outcome,
                    "probe": {"boundary_verified": True, "cleanup_confirmed": True},
                    "request": {"boundary_verified": True, "cleanup_confirmed": True, "outcome": outcome},
                }
                refs[role] = a.record(self.root, f"reviewed/{ordinal}-{role}.json", outer)
            assessment = {
                "version": 1,
                "request_id": generation["request_id"],
                "manifest_sha256": digest(self.f.manifest),
                "suite_sha256": suite,
                "permitted": False if ordinal == 0 else True,
                "invalid_reason": None,
                "reference": None if ordinal == 0 else refs["reference"],
                "defect": None if ordinal == 0 else refs["defect"],
                "attribution": None,
            }
            assessments.append(
                {
                    "request_id": generation["request_id"],
                    "artifact": a.record(self.root, f"records/pilot/reviewed/{ordinal}.json", assessment),
                }
            )
            # Keep the full trusted outer evidence under the pilot custody root.
            for role in refs:
                (self.root / "records/pilot" / refs[role]["path"]).parent.mkdir(parents=True, exist_ok=True)
                (self.root / "records/pilot" / refs[role]["path"]).write_bytes(
                    (self.root / refs[role]["path"]).read_bytes()
                )
                refs[role]["path"] = "records/pilot/" + refs[role]["path"]
            if ordinal:
                assessment.update(reference=refs["reference"], defect=refs["defect"])
                (self.root / assessments[-1]["artifact"]["path"]).write_bytes(canonical(assessment))
                assessments[-1]["artifact"]["sha256"] = digest(assessment)
        index = a.record(
            self.root,
            "reviewed-index.json",
            {"version": 1, "prepared_sha256": digest(value), "assessments": assessments},
        )
        snap = a.snapshot(self.root, digest(value), index["path"], index["sha256"])
        result = collect(
            self.root, value["plan"]["path"], value["plan"]["sha256"], snap["path"], snap["sha256"]
        )
        self.assertEqual((result["expected_cells"], result["scored_cells"]), (6, 1))
        self.assertEqual([c["score"] for c in result["cells"]], [0, None, None, None, None, None])
        self.assertEqual(result["cells"][1]["reason"], "attribution_unresolved")
        with self.assertRaises(FileExistsError):
            a.snapshot(self.root, digest(value), index["path"], index["sha256"])
