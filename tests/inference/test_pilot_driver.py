from __future__ import annotations

import hashlib
import io
import json
import os
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.slurm import pilot
from src.test_anchoring.inference import BackendOutput, make_manifest
from src.test_anchoring.inference.manifest import canonical, digest
from tests.inference.test_inference import FakeBackend, activate_fixture, fixtures, record


def job():
    return {
        "id": "12345",
        "name": "team18-pilot-0123456789ab",
        "principal": "fbrunner3",
        "cluster": "ice-slurm",
        "partition": "coc-gpu",
        "account": "coc",
        "qos": "coc-ice",
        "gpu_type": "a100",
        "gpus": 1,
        "cpus": 8,
        "memory_mb": 32768,
        "seconds": 3600,
    }


def scheduler():
    return (
        "JobId=12345 JobName=team18-pilot-0123456789ab UserId=fbrunner3(1234) "
        "Account=coc QOS=coc-ice Partition=coc-gpu NumNodes=1 NumCPUs=8 NumTasks=1 "
        "Requeue=0 Restarts=0 JobState=RUNNING TimeLimit=01:00:00 RunTime=00:01:00 "
        "AllocTRES=cpu=8,mem=32G,node=1,gres/gpu=1,gres/gpu:a100=1"
    )


def held_scheduler(reason="JobHeldUser"):
    return (
        scheduler()
        .replace("JobState=RUNNING", f"JobState=PENDING Reason={reason}")
        .replace("AllocTRES=", "ReqTRES=")
    )


class PilotHomeNamespaceTests(unittest.TestCase):
    def test_driver_and_batch_template_use_approved_home_layout(self):
        course = Path("/home/hice1/fbrunner3/python-test-anchoring")
        self.assertEqual(pilot.COURSE, course)
        script = Path("scripts/slurm/pilot.sbatch").read_text()
        self.assertIn(f"#SBATCH --output={course}/logs/pilot-%j.out", script)
        self.assertIn(f"#SBATCH --error={course}/logs/pilot-%j.err", script)
        self.assertIn(f"cd {course}/checkouts/pilot-home-v1", script)
        self.assertIn(f"exec {course}/venvs/inference/bin/python -s", script)
        self.assertIn(f"--root {course}/checkouts/pilot-home-v1", script)


class PilotDriverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.course = Path(self.temp.name).resolve()
        self.root = self.course / "checkout"
        self.root.mkdir()
        (self.course / "state").mkdir()
        (self.course / "cache").mkdir()
        self.patch = patch.object(pilot, "COURSE", self.course)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.manifest = make_manifest(**fixtures())
        self.runtime = {
            "version": 1,
            "approved": True,
            "course_root": str(self.course),
            "checkout": str(self.root),
            "environment": {},
            "checkpoint": {},
            "job": job(),
            "budget": {"total_gpu_seconds": 3600, "prior_gpu_seconds": 0, "reserved_gpu_seconds": 3600},
            "shards": [0, 1],
            "expires_at": 4102444800,
        }
        self.activate()

    def activate(self):
        activate_fixture(self.root, self.manifest)
        ref = record(self.root, pilot.RUNTIME, self.runtime)
        path = self.root / "records/pilot/generation-authorization.json"
        value = json.loads(path.read_text())
        value["evidence"].append(ref)
        path.write_bytes(canonical(value))

    def test_obsolete_and_unapproved_namespaces_refused_before_scheduler(self):
        for course in (
            "/storage/ice1/6/2/fbrunner3/python-test-anchoring",
            "/home/hice1/fbrunner3/other-project",
        ):
            with self.subTest(course=course):
                self.runtime["course_root"] = course
                self.activate()
                with (
                    patch.object(pilot, "observe_job") as observe,
                    patch.object(pilot, "construct_backend") as build,
                ):
                    with self.assertRaisesRegex(ValueError, "course namespace"):
                        pilot.execute(self.root, builder=build)
                observe.assert_not_called()
                build.assert_not_called()
                self.assertFalse((self.course / "state/pilot-allocation.json").exists())

    def test_authorization_precedes_scheduler_and_factory(self):
        (self.root / "records/pilot/generation-authorization.json").unlink()
        with patch.object(pilot, "observe_job") as observe, patch.object(pilot, "construct_backend") as build:
            with self.assertRaises(ValueError):
                pilot.execute(self.root, builder=build)
        observe.assert_not_called()
        build.assert_not_called()
        self.assertFalse((self.course / "state/pilot-allocation.json").exists())

    def test_unbound_changed_expired_and_exhausted_runtime_refused(self):
        for change in (
            {"approved": False},
            {"expires_at": 0},
            {"shards": [0]},
            {"budget": {"total_gpu_seconds": 3600, "prior_gpu_seconds": 1, "reserved_gpu_seconds": 3600}},
        ):
            saved = deepcopy(self.runtime)
            self.runtime.update(change)
            self.activate()
            with self.assertRaises(ValueError):
                pilot.admitted_runtime(self.root)
            self.runtime = saved
        self.activate()
        (self.root / pilot.RUNTIME).write_text("{}")
        with self.assertRaises(ValueError):
            pilot.admitted_runtime(self.root)

    def test_scheduler_metadata_not_environment_alone(self):
        self.assertEqual(pilot.check_job(job(), scheduler()), 3510)
        for old, new in [
            ("UserId=fbrunner3", "UserId=other"),
            ("JobId=12345", "JobId=12346"),
            ("Requeue=0", "Requeue=1"),
            ("Restarts=0", "Restarts=1"),
            ("01:00:00", "02:00:00"),
            ("gres/gpu=1", "gres/gpu=2"),
            ("gres/gpu:a100", "gres/gpu:v100"),
            ("mem=32G", "mem=64G"),
            ("RunTime=00:01:00", "RunTime=01:00:00"),
        ]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                pilot.check_job(job(), scheduler().replace(old, new))
        with self.assertRaises(ValueError):
            pilot.check_job(job(), scheduler() + "\n" + scheduler())

    def test_held_job_requires_exact_pending_user_hold_and_requested_resources(self):
        self.assertEqual(pilot.check_job(job(), held_scheduler(), running=False, held=True), 3510)
        for output in (
            held_scheduler("Resources"),
            held_scheduler().replace("JobState=PENDING", "JobState=RUNNING"),
            held_scheduler().replace(
                "ReqTRES=cpu=8,mem=32G,node=1,gres/gpu=1", "ReqTRES=cpu=8,mem=32G,node=1,gres/gpu=2"
            ),
            held_scheduler() + "\n" + held_scheduler(),
        ):
            with self.subTest(output=output), self.assertRaises(ValueError):
                pilot.check_job(job(), output, running=False, held=True)

    def test_allocation_replay_same_identity_only_and_partial_record_is_not_retry(self):
        pilot.reserve_allocation(self.runtime, "a" * 64)
        pilot.reserve_allocation(self.runtime, "a" * 64)
        different = deepcopy(self.runtime)
        different["job"]["id"] = "12346"
        with self.assertRaisesRegex(ValueError, "reconciliation"):
            pilot.reserve_allocation(different, "b" * 64)
        path = self.course / "state/pilot-allocation.json"
        for content in [b"", b"{}", b'{"version":1}']:
            path.write_bytes(content)
            with self.assertRaises((ValueError, json.JSONDecodeError)):
                pilot.reserve_allocation(self.runtime, "a" * 64)

    def test_bind_persists_exact_job_and_budget_before_held_state_check_and_is_idempotent(self):
        path = self.course / "state/pilot-allocation.json"

        def observe(job_value):
            self.assertTrue(path.is_file())
            self.assertEqual(json.loads(path.read_text())["job"], job_value)
            return held_scheduler()

        with (
            patch.object(pilot, "observe_job", side_effect=observe),
            patch.object(pilot.subprocess, "run") as submit_or_release,
        ):
            pilot.bind_recorded(self.root)
            first = path.read_bytes()
            pilot.bind_recorded(self.root)

        self.assertEqual(path.read_bytes(), first)
        value = json.loads(first)
        self.assertEqual(value["budget"], self.runtime["budget"])
        self.assertEqual(
            value["runtime_sha256"], hashlib.sha256((self.root / pilot.RUNTIME).read_bytes()).hexdigest()
        )
        submit_or_release.assert_not_called()

    def test_failed_held_check_retains_record_for_cancellation(self):
        path = self.course / "state/pilot-allocation.json"
        with patch.object(pilot, "observe_job", return_value=held_scheduler("Resources")):
            with self.assertRaisesRegex(ValueError, "user hold"):
                pilot.bind_recorded(self.root)

        self.assertTrue(path.is_file())
        with (
            patch.object(pilot, "observe_job", return_value=held_scheduler("Resources")),
            patch.object(pilot.subprocess, "run") as cancel,
        ):
            pilot.cancel_recorded()
        self.assertEqual(cancel.call_args.args[0], ["/usr/bin/scancel", "--clusters", "ice-slurm", "12345"])

    def test_complete_replay_does_not_rehash_or_construct_model(self):
        backend = FakeBackend()
        environment = {"SLURM_JOB_ID": "12345", "SLURM_CLUSTER_NAME": "ice-slurm"}
        with (
            patch.dict(os.environ, environment),
            patch.object(pilot, "observe_job", return_value=scheduler()),
            patch.object(pilot, "verify_environment") as verify_env,
            patch.object(pilot, "verify_checkpoint", return_value=Path("/inert")) as verify_model,
            patch.object(pilot, "cache_environment"),
            patch.object(pilot, "construct_backend", return_value=backend) as build,
        ):
            first = pilot.execute(self.root, builder=build)
            second = pilot.execute(self.root, builder=build)
        self.assertEqual(first, second)
        self.assertEqual(len(backend.calls), 6)
        self.assertEqual(build.call_count, 1)
        self.assertEqual(verify_env.call_count, 1)
        self.assertEqual(verify_model.call_count, 1)
        output = self.root / "records/pilot/generations" / digest(self.manifest)
        self.assertTrue((output / "00000000/attempt.json").exists())

    def test_factory_failure_retained_and_never_retried(self):
        with (
            patch.dict(os.environ, {"SLURM_JOB_ID": "12345", "SLURM_CLUSTER_NAME": "ice-slurm"}),
            patch.object(pilot, "observe_job", return_value=scheduler()),
            patch.object(pilot, "verify_environment", side_effect=ValueError("wrong environment")) as verify,
            patch.object(pilot, "construct_backend") as build,
        ):
            first = pilot.execute(self.root, builder=build)
            second = pilot.execute(self.root, builder=build)
        self.assertEqual(first, second)
        self.assertEqual(first[0]["status"], "infrastructure_error")
        self.assertEqual(len(first), 1)
        self.assertEqual(verify.call_count, 1)
        build.assert_not_called()

    def test_environment_matches_frozen_interpreter_and_every_target_pin(self):
        prefix = self.course / "venvs/inference"
        prefix.mkdir(parents=True)
        (self.root / "requirements").mkdir()
        lock = self.root / "requirements/inference.txt"
        lock.write_text("inert-package==1.2.3 \\n    --hash=sha256:" + "a" * 64 + "\n")
        environment = {
            "version": 1,
            "python": "3.11.99",
            "platform": "Linux",
            "machine": "x86_64",
            "prefix": str(prefix),
            "glibc": "2.31",
            "lock_sha256": hashlib.sha256(lock.read_bytes()).hexdigest(),
            "packages": {"inert-package": "1.2.3"},
        }
        ref = record(self.root, "records/compute/environment.json", environment)
        model = dict(self.manifest["model"], environment_sha256=ref["sha256"])
        installed = [SimpleNamespace(metadata={"Name": "inert_package"}, version="1.2.3")]
        with (
            patch.object(pilot.platform, "python_version", return_value="3.11.99"),
            patch.object(pilot.platform, "system", return_value="Linux"),
            patch.object(pilot.platform, "machine", return_value="x86_64"),
            patch.object(pilot.platform, "libc_ver", return_value=("glibc", "2.31")),
            patch.object(pilot.sys, "prefix", str(prefix)),
            patch.object(pilot.sys, "version_info", (3, 11, 99)),
            patch.object(pilot.importlib.metadata, "distributions", return_value=installed),
        ):
            pilot.verify_environment(self.root, ref, model)
            installed[0].version = "1.2.4"
            with self.assertRaisesRegex(ValueError, "installed distributions"):
                pilot.verify_environment(self.root, ref, model)
            installed[0].version = "1.2.3"
            model["environment_sha256"] = "b" * 64
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                pilot.verify_environment(self.root, ref, model)

    def test_expiry_stops_next_request_in_same_shard_and_bounds_alarm(self):
        clock = [100]
        self.runtime["expires_at"] = 120
        self.activate()

        def expire_after_first(request):
            clock[0] = 121
            return BackendOutput("inert raw text", (1,), "stop", None)

        backend = FakeBackend(expire_after_first)
        with (
            patch.dict(os.environ, {"SLURM_JOB_ID": "12345", "SLURM_CLUSTER_NAME": "ice-slurm"}),
            patch.object(pilot.time, "time", side_effect=lambda: clock[0]),
            patch.object(pilot, "observe_job", return_value=scheduler()),
            patch.object(pilot, "verify_environment"),
            patch.object(pilot, "verify_checkpoint", return_value=Path("/inert")),
            patch.object(pilot, "cache_environment"),
            patch.object(pilot.signal, "alarm") as alarm,
        ):
            receipts = pilot.execute(self.root, builder=lambda path, model: backend)
        self.assertEqual(len(backend.calls), 1)
        self.assertEqual([r["status"] for r in receipts], ["completed", "infrastructure_error"])
        self.assertEqual(alarm.call_args_list[0].args, (20,))
        self.assertEqual(alarm.call_args_list[-1].args, (0,))

    def test_revocation_does_not_prevent_exact_owned_job_cancellation(self):
        pilot.reserve_allocation(self.runtime, "a" * 64)
        (self.root / "records/pilot/generation-authorization.json").unlink()
        changed_resources = scheduler().replace("01:00:00", "02:00:00").replace("gres/gpu=1", "gres/gpu=2")
        with (
            patch.object(pilot, "observe_job", return_value=changed_resources),
            patch.object(pilot.subprocess, "run") as cancel,
        ):
            pilot.cancel_recorded()
        self.assertEqual(cancel.call_args.args[0], ["/usr/bin/scancel", "--clusters", "ice-slurm", "12345"])
        for output in [
            scheduler().replace("JobId=12345", "JobId=12346"),
            scheduler().replace("UserId=fbrunner3", "UserId=other"),
            scheduler().replace("team18-pilot-0123456789ab", "tid-job"),
        ]:
            with (
                patch.object(pilot, "observe_job", return_value=output),
                patch.object(pilot.subprocess, "run") as cancel,
                self.assertRaises(ValueError),
            ):
                pilot.cancel_recorded()
            cancel.assert_not_called()

    def test_cli_reports_retained_infrastructure_failure_as_failure(self):
        with (
            patch.object(pilot.sys, "argv", ["pilot", "run", "--root", str(self.root)]),
            patch.object(pilot, "execute", return_value=[{"status": "infrastructure_error"}]),
            patch("sys.stdout", new_callable=io.StringIO),
            self.assertRaises(SystemExit) as stopped,
        ):
            pilot.main()
        self.assertEqual(stopped.exception.code, 1)

    def test_symlinked_course_writable_paths_refused(self):
        path = self.course / "cache"
        path.rmdir()
        path.symlink_to(self.course / "state", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlinked"):
            pilot.cache_environment()

    def test_every_configured_writable_cache_is_course_confined(self):
        with patch.dict(os.environ, {}, clear=True):
            pilot.cache_environment()
            for name in (
                "HF_HOME",
                "HF_HUB_CACHE",
                "TRANSFORMERS_CACHE",
                "TORCH_HOME",
                "TRITON_CACHE_DIR",
                "CUDA_CACHE_PATH",
                "TORCHINDUCTOR_CACHE_DIR",
                "VLLM_CACHE_ROOT",
                "VLLM_CONFIG_ROOT",
                "XDG_CONFIG_HOME",
                "XDG_CACHE_HOME",
                "TMPDIR",
            ):
                path = Path(os.environ[name])
                self.assertTrue(path.is_relative_to(self.course / "cache"))
                self.assertTrue(path.is_dir())
            self.assertEqual(os.environ["HF_HUB_OFFLINE"], "1")

    def checkpoint(self):
        root = self.course / "cache-copy"
        blobs = root / "blobs"
        blobs.mkdir(parents=True)
        revision = self.manifest["model"]["revision"]
        snap = root / "snapshots" / revision
        snap.mkdir(parents=True)
        contents = {name: b"{}" for name in pilot.FILES}
        contents["model-00001-of-00001.safetensors"] = b"inert weight bytes"
        contents["model.safetensors.index.json"] = canonical(
            {"weight_map": {"inert": "model-00001-of-00001.safetensors"}}
        )
        files = {}
        for name, raw in contents.items():
            oid = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
            (blobs / oid).write_bytes(raw)
            (snap / name).symlink_to(blobs / oid)
            files[name] = {
                "sha256": hashlib.sha256(raw).hexdigest(),
                "bytes": len(raw),
                "kind": "git",
                "upstream_oid": oid,
            }
        return {
            "snapshot": str(snap),
            "blob_root": str(blobs),
            "files": files,
            "upstream_revision_url": f"https://huggingface.co/{pilot.PRIMARY}/tree/{revision}",
        }

    def test_checkpoint_checks_upstream_identity_targets_content_and_index(self):
        checkpoint = self.checkpoint()
        snapshot = Path(checkpoint["snapshot"])
        self.assertEqual(pilot.verify_checkpoint(checkpoint, self.manifest["model"]), snapshot)
        original = checkpoint["files"]["tokenizer.json"]["sha256"]
        checkpoint["files"]["tokenizer.json"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            pilot.verify_checkpoint(checkpoint, self.manifest["model"])
        checkpoint["files"]["tokenizer.json"]["sha256"] = original
        target = snapshot / "tokenizer.json"
        target.unlink()
        outside = self.course / checkpoint["files"]["tokenizer.json"]["upstream_oid"]
        outside.write_text("{}")
        target.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "target/size"):
            pilot.verify_checkpoint(checkpoint, self.manifest["model"])
        target.unlink()
        with self.assertRaisesRegex(ValueError, "missing snapshot"):
            pilot.verify_checkpoint(checkpoint, self.manifest["model"])


if __name__ == "__main__":
    unittest.main()
