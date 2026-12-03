import base64
import hashlib
import unittest
from contextlib import ExitStack
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from subprocess import CalledProcessError
from tempfile import TemporaryDirectory
from unittest import mock
from unittest.mock import patch

from scripts.evaluation import launch_mistral_standby as launcher
from scripts.evaluation import migrate_mistral_deadline as migration
from scripts.evaluation.mistral_release import _terminal
from scripts.evaluation.run_mistral_standby import FIELDS, parse_rows
from src.test_anchoring.inference import mistral_replication as original
from src.test_anchoring.inference import mistral_standby as standby
from src.test_anchoring.inference.evaluation_runtime import validate_job as validate_original_job


class StandbyCutoverTests(unittest.TestCase):
    def setUp(self) -> None:
        self.manifest = {
            "requests": [
                {"request_id": f"{shard}:{i}", "shard": shard} for shard in range(100) for i in range(6)
            ]
        }
        self.job_id = "7490001"
        self.go = int(datetime(2026, 12, 2, 3, 17, tzinfo=UTC).timestamp())
        self.proof = self.proof_for_prefix(5)

    def proof_for_prefix(self, count: int) -> dict:
        rows, released, held = {}, {}, {}
        for i, (job, shards) in enumerate(zip(standby.ORIGINAL_JOBS, original.ALLOCATIONS, strict=True)):
            done = i < count
            rows[job] = {
                "State": "COMPLETED" if done else "PENDING",
                "JobIDRaw": job,
                "Cluster": "ice-slurm",
                "User": "fbrunner3",
                "Account": "coc",
                "JobName": "team18-evaluation",
                "Partition": "coc-gpu",
                "TimelimitRaw": "60",
                "Submit": standby.ORIGINAL_SUBMIT,
                "ExitCode": "0:0",
                "Start": "2026-12-02T02:00:00" if done else "Unknown",
                "End": "2026-12-02T02:10:00" if done else "Unknown",
                "ElapsedRaw": "600" if done else "0",
                "AllocTRES": "gres/gpu=1" if done else "",
            }
            if done:
                released[job] = [r["request_id"] for r in self.manifest["requests"] if r["shard"] in shards]
            else:
                held[job] = {"priority": 0, "reason": "JobHeldUser", "original_attempts": []}
        return {
            "version": 1,
            "evidence_type": "mistral_standby_cutover",
            "manifest_sha256": standby.MANIFEST_SHA256,
            "original_journal_sha256": standby.ORIGINAL_JOURNAL_SHA256,
            "standby_job_id": self.job_id,
            "standby_started_utc": "2026-12-02T03:18:00+00:00",
            "observed_utc": "2026-12-02T03:20:00+00:00",
            "original_rows": rows,
            "released": released,
            "held": held,
        }

    def test_shift_scope_after_racing_original_completes(self) -> None:
        for completed in range(5, 17):
            with self.subTest(completed=completed):
                shards = standby.verify_cutover(
                    self.proof_for_prefix(completed), self.manifest, self.job_id, self.go
                )
                self.assertEqual(shards, [s for group in original.ALLOCATIONS[completed:] for s in group])

    def test_refuses_ambiguous_holds_and_incomplete_original_outcomes(self) -> None:
        sixth = standby.ORIGINAL_JOBS[5]
        for field, key, value in (
            ("original_rows", sixth, self.proof["original_rows"][sixth] | {"State": "RUNNING"}),
            ("original_rows", sixth, self.proof["original_rows"][sixth] | {"ElapsedRaw": "1"}),
            ("held", sixth, {"priority": 0, "reason": "JobHeldAdmin", "original_attempts": []}),
            ("held", sixth, {"priority": 0, "reason": "JobHeldUser", "original_attempts": ["old"]}),
            ("released", standby.ORIGINAL_JOBS[0], ["foreign"]),
        ):
            with self.subTest(field=field, value=value):
                bad = deepcopy(self.proof)
                bad[field][key] = value
                with self.assertRaises(ValueError):
                    standby.verify_cutover(bad, self.manifest, self.job_id, self.go)

    def test_deadline_amendment_is_bound_to_remaining_first_allocations(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / original.DEADLINE_EXTENSION
            self.assertIsNone(original.deadline_amendment(root, "7446364", standby.MANIFEST_SHA256))
            path.parent.mkdir(parents=True)
            path.write_bytes(b'{"reviewed_test_amendment":true}')
            with patch.object(
                original, "DEADLINE_EXTENSION_SHA256", hashlib.sha256(path.read_bytes()).hexdigest()
            ):
                for job_id in ("7446364", "7446371", "7476758"):
                    amendment = original.deadline_amendment(root, job_id, standby.MANIFEST_SHA256)
                    self.assertIsNotNone(amendment)
                    assert amendment is not None
                    self.assertEqual((amendment["job_id"], amendment["expires_at"]), (job_id, 1796266800))
                for job_id, manifest in (
                    ("7446363", standby.MANIFEST_SHA256),
                    ("7476759", standby.MANIFEST_SHA256),
                    ("7446364", "0" * 64),
                ):
                    with self.assertRaises(ValueError):
                        original.deadline_amendment(root, job_id, manifest)
                path.write_bytes(b"{}")
                with self.assertRaises(ValueError):
                    original.deadline_amendment(root, "7446364", standby.MANIFEST_SHA256)

    def test_midnight_amendment_requires_previous_pin_and_exact_standby(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            prior = root / original.DEADLINE_EXTENSION
            later = root / original.STANDBY_MIDNIGHT_EXTENSION
            prior.parent.mkdir(parents=True)
            later.write_bytes(b'{"new":"midnight"}')
            manifest = standby.MANIFEST_SHA256
            job = standby.RECOVERY_JOB
            with (
                patch.object(original, "DEADLINE_EXTENSION_SHA256", hashlib.sha256(b"{}").hexdigest()),
                patch.object(
                    original, "STANDBY_MIDNIGHT_SHA256", hashlib.sha256(later.read_bytes()).hexdigest()
                ),
            ):
                with self.assertRaisesRegex(ValueError, "prior 10 p.m."):
                    original.deadline_amendment(root, job, manifest)
                prior.write_bytes(b"{}")
                amendment = original.deadline_amendment(root, job, manifest)
                assert amendment is not None
                self.assertEqual(amendment["expires_at"], 1796274000)
                self.assertEqual(amendment["approval"]["path"], original.STANDBY_MIDNIGHT_EXTENSION)
                self.assertEqual(amendment["previous_approval"]["path"], original.DEADLINE_EXTENSION)
                with self.assertRaises(ValueError):
                    original.deadline_amendment(root, "7446364", manifest)
                with self.assertRaises(ValueError):
                    original.deadline_amendment(root, job, "0" * 64)
                later.write_bytes(b"{}")
                with self.assertRaises(ValueError):
                    original.deadline_amendment(root, job, manifest)

    def test_next_noon_amendment_accepts_either_exact_predecessor(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / original.DEADLINE_EXTENSION
            middle = root / original.STANDBY_MIDNIGHT_EXTENSION
            latest = root / original.STANDBY_NOON_EXTENSION
            first.parent.mkdir(parents=True)
            latest.write_bytes(b'"noon"')
            with (
                patch.object(original, "DEADLINE_EXTENSION_SHA256", hashlib.sha256(b'"first"').hexdigest()),
                patch.object(original, "STANDBY_MIDNIGHT_SHA256", hashlib.sha256(b'"middle"').hexdigest()),
                patch.object(original, "STANDBY_NOON_SHA256", hashlib.sha256(b'"noon"').hexdigest()),
            ):
                with self.assertRaises(ValueError):
                    original.deadline_amendment(root, standby.RECOVERY_JOB, standby.MANIFEST_SHA256)
                first.write_bytes(b'"first"')
                direct = original.deadline_amendment(root, standby.RECOVERY_JOB, standby.MANIFEST_SHA256)
                assert direct is not None
                self.assertEqual(direct["expires_at"], 1796317200)
                self.assertEqual(direct["previous_approval"]["path"], original.DEADLINE_EXTENSION)
                self.assertNotIn("initial_approval", direct)
                middle.write_bytes(b'"middle"')
                chained = original.deadline_amendment(root, standby.RECOVERY_JOB, standby.MANIFEST_SHA256)
                assert chained is not None
                self.assertEqual(chained["previous_approval"]["path"], original.STANDBY_MIDNIGHT_EXTENSION)
                self.assertEqual(chained["initial_approval"]["path"], original.DEADLINE_EXTENSION)
                with self.assertRaises(ValueError):
                    original.deadline_amendment(root, "7446364", standby.MANIFEST_SHA256)
                middle.write_bytes(b"corrupted")
                with self.assertRaises(ValueError):
                    original.deadline_amendment(root, standby.RECOVERY_JOB, standby.MANIFEST_SHA256)

    def test_late_standby_cutover_still_refuses_attempted_tail(self) -> None:
        proof = self.proof_for_prefix(9)
        proof["standby_started_utc"] = "2026-12-02T18:00:00+00:00"
        proof["observed_utc"] = "2026-12-02T18:01:00+00:00"
        with self.assertRaises(ValueError):
            standby.verify_cutover(proof, self.manifest, self.job_id, self.go)
        self.assertEqual(
            standby.verify_cutover(
                proof, self.manifest, self.job_id, self.go, expires_at=original.EXTENDED_INCLUSION
            ),
            [shard for group in original.ALLOCATIONS[9:] for shard in group],
        )
        proof["held"]["7446364"]["original_attempts"] = ["prior"]
        with self.assertRaises(ValueError):
            standby.verify_cutover(
                proof, self.manifest, self.job_id, self.go, expires_at=original.EXTENDED_INCLUSION
            )

    def test_recover_only_exact_expired_original_suffix(self) -> None:
        proof = self.proof_for_prefix(9)
        proof["standby_job_id"] = standby.RECOVERY_JOB
        proof["standby_started_utc"] = "2026-12-02T21:00:00+00:00"
        proof["observed_utc"] = "2026-12-02T21:01:00+00:00"
        proof["held"] = {}
        proof["expired"] = standby.EXPIRED_LOG_SHA256.copy()
        for job, (start, end, elapsed) in zip(standby.EXPIRED_ORIGINALS, standby.EXPIRED_TIMES, strict=True):
            proof["original_rows"][job].update(
                State="FAILED",
                ExitCode="1:0",
                Start=f"2026-12-02T{start}",
                End=f"2026-12-02T{end}",
                ElapsedRaw=elapsed,
                AllocTRES=standby.EXPIRED_ALLOC_TRES,
            )
        shards = standby.verify_cutover(
            proof, self.manifest, standby.RECOVERY_JOB, self.go, expires_at=original.EXTENDED_INCLUSION
        )
        self.assertEqual(len(shards) * 6, 276)
        with self.assertRaises(ValueError):
            standby.verify_cutover(proof, self.manifest, standby.RECOVERY_JOB, self.go)
        late = proof | {
            "standby_started_utc": "2026-12-03T04:00:00+00:00",
            "observed_utc": "2026-12-03T04:01:00+00:00",
        }
        with self.assertRaises(ValueError):
            standby.verify_cutover(
                late, self.manifest, standby.RECOVERY_JOB, self.go, expires_at=original.EXTENDED_INCLUSION
            )
        self.assertEqual(
            standby.verify_cutover(
                late, self.manifest, standby.RECOVERY_JOB, self.go, expires_at=original.STANDBY_MIDNIGHT
            ),
            shards,
        )
        for altered in (
            proof | {"standby_job_id": self.job_id},
            proof | {"expired": {}},
            proof | {"held": {"7446364": {}}},
            proof | {"expired": proof["expired"] | {"7446364": "unknown"}},
            proof
            | {
                "original_rows": proof["original_rows"]
                | {"7446364": proof["original_rows"]["7446364"] | {"ElapsedRaw": "5"}}
            },
        ):
            with self.assertRaises(ValueError):
                standby.verify_cutover(
                    altered,
                    self.manifest,
                    altered["standby_job_id"],
                    self.go,
                    expires_at=original.EXTENDED_INCLUSION,
                )

    def test_extended_terminal_receipt_preserves_historical_and_wall_limits(self) -> None:
        proof = self.proof_for_prefix(9)
        job = {
            "id": "7446364",
            "name": "team18-evaluation",
            "principal": "fbrunner3",
            "account": "coc",
            "partition": "coc-gpu",
            "cluster": "ice-slurm",
            "seconds": 3600,
        }
        row = proof["original_rows"]["7446364"] | {
            "AllocTRES": "billing=8,cpu=8,gres/gpu:a100=1,gres/gpu=1,mem=32G,node=1",
            "Start": "2026-12-03T02:50:00",
            "State": "COMPLETED",
            "ElapsedRaw": "600",
            "End": "2026-12-03T03:00:00",
        }
        go = original.GO_NO_GO - 86400
        with self.assertRaises(ValueError):
            _terminal(row, job, go)
        self.assertEqual(_terminal(row, job, go, expires_at=original.EXTENDED_INCLUSION)[1], 1796266800)
        with self.assertRaises(ValueError):
            _terminal(
                row | {"End": "2026-12-03T03:00:01", "ElapsedRaw": "601"},
                job,
                go,
                expires_at=original.EXTENDED_INCLUSION,
            )

    def test_standby_profile_cannot_activate_original_runner(self) -> None:
        job = standby.job_profile(self.job_id)
        standby.validate_job(job)
        with self.assertRaises(ValueError):
            validate_original_job(job)
        with self.assertRaises(ValueError):
            standby.validate_job(job | {"id": standby.ORIGINAL_JOBS[0]})

    def test_scheduler_parser_handles_cluster_banner_and_refuses_duplicate_id(self) -> None:
        row = ["value"] * len(FIELDS)
        row[FIELDS.index("JobIDRaw")] = self.job_id
        line = " | ".join(row)
        result = parse_rows(f"CLUSTER: ice-slurm\n{line}\n")
        self.assertEqual(result[self.job_id]["Partition"], "value")
        with self.assertRaises(ValueError):
            parse_rows(f"{line}\n{line}\n")

    def test_launch_accounting_queries_only_missing_originals(self) -> None:
        missing = standby.ORIGINAL_JOBS[-10:]
        originals = self.proof["original_rows"]
        retained = "7337954"
        retained_row = originals[standby.ORIGINAL_JOBS[0]] | {"JobIDRaw": retained}
        discovered = [retained_row, *(row for job, row in originals.items() if job not in missing)]

        def render(rows: list[dict[str, str]]) -> str:
            names = [field.split("%")[0] for field in FIELDS]
            return "CLUSTER: ice-slurm\n" + "\n".join("|".join(row[name] for name in names) for row in rows)

        active = sorted(self.proof["held"])
        queue = "\n".join(f"{job}|team18-evaluation|coc-gpu|gpu:a100:1" for job in active)
        broad = render(discovered)
        targeted = [originals[job] for job in missing]
        with (
            patch.object(launcher, "slurm", side_effect=(broad, queue)) as discovery,
            patch("scripts.evaluation.run_mistral_standby.slurm", return_value=render(targeted)) as query,
        ):
            snapshot = launcher.live_budget()

        self.assertEqual(snapshot["rows"], originals | {retained: retained_row})
        self.assertEqual(snapshot["active"], active)
        self.assertEqual(discovery.call_count, 2)
        query.assert_called_once_with(
            "sacct",
            "--allocations",
            "--noheader",
            "--parsable2",
            "--jobs=" + ",".join(missing),
            "--format=" + ",".join(FIELDS),
        )
        with (
            patch.object(launcher, "slurm", return_value=broad),
            patch("scripts.evaluation.run_mistral_standby.slurm", return_value=render(targeted[:-1])),
            self.assertRaisesRegex(ValueError, "accounting does not match the requested allocations"),
        ):
            launcher.live_budget()


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.state = self.root / "state"
        self.state.mkdir()
        self.lock = self.state / "evaluation.lock"
        self.lock.touch()
        self.roots = {job: self.root / job for job in migration.JOBS}
        self.active = dict.fromkeys(migration.JOBS, False)
        self.actions = []
        self.jobs = {job: {"id": job} for job in migration.JOBS}
        self.standby = migration.STANDBY_ID
        self.release_error = None
        self.hold_error = None
        self.old_file = "runner.py"
        for root in self.roots.values():
            root.mkdir()
            (root / self.old_file).write_bytes(b"prior-runner")
            (root / migration.DEADLINE_EXTENSION).parent.mkdir(parents=True)
        payload = {
            self.old_file: {
                "old_sha256": hashlib.sha256(b"prior-runner").hexdigest(),
                "new_sha256": hashlib.sha256(b"amended-runner").hexdigest(),
                "bytes": base64.b64encode(b"amended-runner").decode(),
            }
        }
        self.plan = {"source": "a" * 40, "original": payload, "standby": payload}
        patch = mock.patch
        stack = ExitStack()
        self.addCleanup(stack.close)
        for name, value in {
            "COURSE": self.root,
            "reservation_lock": lambda: (self.state, self.lock),
            "checkout": self.roots.__getitem__,
            "original_jobs": lambda: self.jobs,
            "read_record": lambda *args, **kwargs: (
                {
                    "job": self.jobs[self.standby],
                    "approval": {},
                    "reviewed_accounting": {},
                    "approved_go_at": 1,
                },
                "a" * 64,
            ),
            "accounting": lambda ids: {job: {"job": job} for job in ids},
            "ensure_unstarted": mock.Mock(),
            "pending": self.require_pending,
            "slurm": self.control,
            "observe_job": self.observe,
        }.items():
            stack.enter_context(patch.object(migration, name, value))
        stack.enter_context(
            patch.object(migration.time, "time", return_value=migration.original.INCLUSION + 1)
        )
        for name in ("validate_job", "verify_owner", "verify_launch_accounting"):
            stack.enter_context(patch.object(migration.standby, name))
        stack.enter_context(patch.object(migration.standby, "job_profile", side_effect=self.jobs.__getitem__))

    def control(self, command, action, job):
        self.assertEqual(command, "scontrol")
        self.actions.append((action, job))
        if (action == "release" and self.release_error == job) or (
            action == "hold" and self.hold_error == job
        ):
            raise CalledProcessError(2, command)
        self.active[job] = action == "hold"
        return ""

    def require_pending(self, job, root, row, *, held):
        if self.active[job["id"]] != held:
            raise ValueError("wrong hold state")
        return row

    def observe(self, job):
        job = job["id"]
        reason = "JobHeldUser" if self.active[job] else "Priority"
        return f"JobId={job} JobState=PENDING Reason={reason}"

    def test_inert_preflight_and_ordered_release(self):
        self.assertEqual(
            migration.migrate(self.plan, b"owner", apply=False)["status"], "preflight_pending_first_attempts"
        )
        self.assertEqual(self.actions, [])
        self.assertEqual(migration.migrate(self.plan, b"owner", apply=True)["status"], "deadline_installed")
        self.assertEqual(self.actions[0], ("hold", self.standby))
        self.assertEqual(self.actions[-1], ("release", self.standby))
        self.assertFalse(any(self.active.values()))
        for root in self.roots.values():
            self.assertEqual((root / self.old_file).read_bytes(), b"amended-runner")
            self.assertEqual((root / migration.DEADLINE_EXTENSION).read_bytes(), b"owner")

    def test_expiry_recovery_touches_only_existing_standby(self):
        witness = mock.Mock(return_value="a" * 64)
        with mock.patch.object(migration, "reviewed_expiry_witness", return_value=witness):
            self.assertEqual(
                migration.migrate(self.plan, b"owner", apply=True, recover_standby=True)["jobs"],
                [self.standby],
            )
        self.assertEqual(witness.call_count, 16)
        self.assertEqual(self.actions, [("hold", self.standby), ("release", self.standby)])
        for job, root in self.roots.items():
            self.assertEqual((root / migration.DEADLINE_EXTENSION).exists(), job == self.standby)
            expected = b"amended-runner" if job == self.standby else b"prior-runner"
            self.assertEqual((root / self.old_file).read_bytes(), expected)

    def test_midnight_recovery_preserves_previous_marker_and_changes_only_standby(self):
        root = self.roots[self.standby]
        prior = root / migration.DEADLINE_EXTENSION
        prior.write_bytes(b"previous-owner")
        with mock.patch.object(
            migration, "reviewed_expiry_witness", return_value=mock.Mock(return_value="a" * 64)
        ):
            self.assertEqual(
                migration.migrate(self.plan, b"new-owner", apply=True, midnight=True)["jobs"], [self.standby]
            )
        self.assertEqual(prior.read_bytes(), b"previous-owner")
        self.assertEqual((root / migration.MIDNIGHT_EXTENSION).read_bytes(), b"new-owner")
        self.assertEqual(self.actions, [("hold", self.standby), ("release", self.standby)])
        self.assertTrue((self.state / "mistral-standby-midnight-20261202" / "installed.json").exists())
        self.assertFalse((self.state / "mistral-deadline-migration-20261202").exists())

    def test_noon_recovery_reads_exact_predecessor_before_and_after_hold(self):
        root = self.roots[self.standby]
        prior = root / migration.DEADLINE_EXTENSION
        prior.write_bytes(b"previous-owner")
        entry = {
            "old_sha256": {
                "2200": hashlib.sha256(b"prior-runner").hexdigest(),
                "midnight": hashlib.sha256(b"other").hexdigest(),
            },
            "new_sha256": hashlib.sha256(b"amended-runner").hexdigest(),
            "bytes": base64.b64encode(b"amended-runner").decode(),
        }
        plan = self.plan | {"standby": {self.old_file: entry}}
        with (
            mock.patch.object(
                migration, "reviewed_expiry_witness", return_value=mock.Mock(return_value="a" * 64)
            ),
            mock.patch.object(migration, "ensure_unstarted", return_value="2200") as unstarted,
        ):
            self.assertEqual(
                migration.migrate(plan, b"new-owner", apply=True, noon=True)["jobs"], [self.standby]
            )
            self.assertEqual(unstarted.call_count, 2)
        self.assertEqual(prior.read_bytes(), b"previous-owner")
        self.assertEqual((root / migration.NOON_EXTENSION).read_bytes(), b"new-owner")
        self.assertEqual(self.actions, [("hold", self.standby), ("release", self.standby)])
        self.assertTrue((self.state / "mistral-standby-next-noon-20261202" / "installed.json").exists())

    def test_expiry_recovery_refuses_unproven_original_without_scheduler_action(self):
        with (
            mock.patch.object(
                migration,
                "reviewed_expiry_witness",
                return_value=mock.Mock(side_effect=ValueError("uncertain")),
            ),
            self.assertRaisesRegex(ValueError, "uncertain"),
        ):
            migration.migrate(self.plan, b"owner", apply=True, recover_standby=True)
        self.assertEqual(self.actions, [])
        self.assertFalse((self.state / "mistral-deadline-migration-20261202").exists())

    def test_failed_original_release_preserves_standby_and_releases_others(self):
        self.release_error = migration.JOBS[4]
        with self.assertRaisesRegex(ValueError, "reconcile migration holds"):
            migration.migrate(self.plan, b"owner", apply=True)
        self.assertEqual({job for job in self.active if self.active[job]}, {self.standby, self.release_error})
        self.assertNotIn(("release", self.standby), self.actions)

    def test_uncertain_original_hold_preserves_standby_and_old_bytes(self):
        self.hold_error = migration.JOBS[3]
        with self.assertRaisesRegex(ValueError, "reconcile migration holds"):
            migration.migrate(self.plan, b"owner", apply=True)
        self.assertTrue(
            (
                self.state / "mistral-deadline-migration-20261202" / f"{self.hold_error}.hold-uncertain.json"
            ).is_file()
        )
        self.assertTrue(self.active[self.standby])
        for root in self.roots.values():
            self.assertEqual((root / self.old_file).read_bytes(), b"prior-runner")
            self.assertFalse((root / migration.DEADLINE_EXTENSION).exists())

    def test_partial_install_restores_old_bytes_before_release(self):
        write = migration.atomic_replace
        failed = False
        failure_path = self.roots[migration.JOBS[4]] / self.old_file

        def fail_once(path, data):
            nonlocal failed
            if path == failure_path and data == b"amended-runner" and not failed:
                failed = True
                raise OSError("mocked write failure")
            write(path, data)

        with mock.patch.object(migration, "atomic_replace", side_effect=fail_once):
            with self.assertRaisesRegex(OSError, "mocked write"):
                migration.migrate(self.plan, b"owner", apply=True)
        self.assertFalse(any(self.active.values()))
        self.assertEqual(self.actions[-1], ("release", self.standby))
        for root in self.roots.values():
            self.assertEqual((root / self.old_file).read_bytes(), b"prior-runner")
            self.assertFalse((root / migration.DEADLINE_EXTENSION).exists())
