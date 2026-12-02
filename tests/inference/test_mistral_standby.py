import unittest
from copy import deepcopy
from datetime import UTC, datetime
from unittest.mock import patch

from scripts.evaluation import launch_mistral_standby as launcher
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
