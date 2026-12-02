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
from typing import Any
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

    def test_pending_singleton_node_range_requires_exact_tres(self):
        for profile, running in (
            (job(), scheduler()),
            (
                job() | {"name": "team18-mistral-standby", "seconds": 14400},
                scheduler()
                .replace("team18-pilot-0123456789ab", "team18-mistral-standby")
                .replace("TimeLimit=01:00:00", "TimeLimit=04:00:00"),
            ),
        ):
            pending = (
                running.replace("JobState=RUNNING", "JobState=PENDING")
                .replace("NumNodes=1", "NumNodes=1-1")
                .replace("RunTime=00:01:00", "RunTime=00:00:00")
                .replace("AllocTRES=", "ReqTRES=")
            )
            pending += " Priority=0 Reason=JobHeldUser AllocTRES=(null)"
            self.assertEqual(pilot.check_job(profile, pending, running=False), profile["seconds"] - 30)
            self.assertEqual(
                pilot.check_job(profile, pending.replace("NumNodes=1-1", "NumNodes=1"), running=False),
                profile["seconds"] - 30,
            )
            for bad in (
                pending.replace("NumNodes=1-1", "NumNodes=1-2"),
                pending.replace(",node=1", ""),
                pending.replace("node=1", "node=2"),
                pending.replace("node=1", "node=2,node=1"),
                pending + " NumNodes=1-1",
                pending + "\n" + pending,
                pending.replace("NumCPUs=8", "NumCPUs=16"),
                pending.replace("gres/gpu:a100=1", "gres/gpu:h100=1"),
            ):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    pilot.check_job(profile, bad, running=False)
            for must_be_running in (True, False):
                with self.subTest(must_be_running=must_be_running), self.assertRaises(ValueError):
                    pilot.check_job(
                        profile, running.replace("NumNodes=1", "NumNodes=1-1"), running=must_be_running
                    )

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

    def development_admission(self):
        # Isolate serialization after admission; owner/source admission is tested separately.
        runtime = deepcopy(self.runtime)
        runtime.update(version=2, development_run=runtime["job"]["name"])
        state = self.course / "state" / ("development-" + runtime["development_run"])
        state.mkdir()
        return runtime, self.manifest, "a" * 64

    def test_direct_development_execute_refuses_held_course_lock_before_model_work(self):
        import fcntl

        admitted = self.development_admission()
        path = self.course / "state/evaluation.lock"
        with path.open("a+b") as other:
            fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with (
                patch.object(pilot, "admitted_runtime", return_value=admitted),
                patch.object(pilot, "observe_job") as observe,
                patch.object(pilot, "construct_backend") as build,
            ):
                with self.assertRaises(BlockingIOError):
                    pilot.execute(self.root, builder=build)
                observe.assert_not_called()
                build.assert_not_called()
        state = self.course / "state" / ("development-" + admitted[0]["development_run"])
        self.assertFalse((state / "pilot-allocation.json").exists())

    def test_development_execute_refuses_wrong_startup_descriptor(self):
        admitted = self.development_admission()
        (self.course / "state/evaluation.lock").touch()
        with (
            (self.course / "state/wrong.lock").open("a+b") as wrong,
            patch.object(pilot, "admitted_runtime", return_value=admitted),
            patch.object(pilot, "observe_job") as observe,
        ):
            with self.assertRaisesRegex(ValueError, "descriptor"):
                pilot.execute(self.root, startup_lock=wrong)
            observe.assert_not_called()
            self.assertFalse(wrong.closed)

    def test_development_execute_retains_caller_lock_and_replays_without_regeneration(self):
        import fcntl

        admitted = self.development_admission()
        backend = FakeBackend()
        path = self.course / "state/evaluation.lock"
        with (
            path.open("a+b") as startup,
            patch.object(pilot, "admitted_runtime", return_value=admitted),
            patch.dict(os.environ, {"SLURM_JOB_ID": "12345", "SLURM_CLUSTER_NAME": "ice-slurm"}),
            patch.object(pilot, "observe_job", return_value=scheduler()),
            patch.object(pilot, "verify_environment"),
            patch.object(pilot, "verify_checkpoint", return_value=Path("/inert")),
            patch.object(pilot, "cache_environment"),
            patch.object(pilot, "construct_backend", return_value=backend) as build,
        ):
            fcntl.flock(startup, fcntl.LOCK_EX | fcntl.LOCK_NB)
            first = pilot.execute(self.root, builder=build, startup_lock=startup)
            self.assertFalse(startup.closed)
            with path.open("a+b") as competing:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(competing, fcntl.LOCK_EX | fcntl.LOCK_NB)
            second = pilot.execute(self.root, builder=build, startup_lock=startup)
            self.assertEqual(first, second)
            self.assertEqual(len(backend.calls), 6)
            self.assertEqual(build.call_count, 1)
        with path.open("a+b") as released:
            fcntl.flock(released, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_failed_direct_development_call_retains_allocation_and_attempt(self):
        admitted = self.development_admission()
        with (
            patch.object(pilot, "admitted_runtime", return_value=admitted),
            patch.dict(os.environ, {"SLURM_JOB_ID": "12345", "SLURM_CLUSTER_NAME": "ice-slurm"}),
            patch.object(pilot, "observe_job", return_value=scheduler()),
            patch.object(
                pilot, "verify_environment", side_effect=ValueError("inert startup failure")
            ) as verify,
            patch.object(pilot, "construct_backend") as build,
        ):
            first = pilot.execute(self.root, builder=build)
            second = pilot.execute(self.root, builder=build)
        self.assertEqual(first, second)
        self.assertEqual(first[0]["status"], "infrastructure_error")
        self.assertEqual(verify.call_count, 1)
        build.assert_not_called()
        state = self.course / "state" / ("development-" + admitted[0]["development_run"])
        self.assertTrue((state / "pilot-allocation.json").exists())
        output = self.root / "records/pilot/generations" / digest(self.manifest)
        self.assertTrue((output / "00000000/attempt.json").exists())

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
        self.assertEqual(
            cancel.call_args.args[0], ["/opt/slurm/current/bin/scancel", "--clusters", "ice-slurm", "12345"]
        )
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

    def shared_checkpoint(self):
        root = self.course / "hub/models--meta-llama--Llama-3.1-8B-Instruct"
        blobs = root / "blobs"
        blobs.mkdir(parents=True)
        revision = self.manifest["model"]["revision"]
        snap = root / "snapshots" / revision
        snap.mkdir(parents=True)
        shard_names = [f"model-{n:05d}-of-00004.safetensors" for n in range(1, 5)]
        contents = {name: b"{}" for name in pilot.FILES}
        contents["model.safetensors.index.json"] = canonical({"weight_map": dict(enumerate(shard_names))})
        contents.update({name: f"inert shard {name}".encode() for name in shard_names})
        files, profile = {}, {}
        for name, raw in contents.items():
            kind = "lfs" if name in shard_names else "git"
            oid = (
                hashlib.sha256(raw).hexdigest()
                if kind == "lfs"
                else hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
            )
            if kind == "lfs":
                local_name = hashlib.sha256(b"local object name" + raw).hexdigest()
                relative = f"{local_name[:2]}/{local_name}"
                target = root.parent / "blobs" / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
                (blobs / oid).symlink_to(target)
                profile[name] = ("sha256:" + oid, relative)
            else:
                (blobs / oid).write_bytes(raw)
            (snap / name).symlink_to(f"../../blobs/{oid}")
            files[name] = {
                "sha256": hashlib.sha256(raw).hexdigest(),
                "bytes": len(raw),
                "kind": kind,
                "upstream_oid": oid,
            }
        return {
            "snapshot": str(snap),
            "blob_root": str(blobs),
            "files": files,
            "upstream_revision_url": f"https://huggingface.co/{pilot.PRIMARY}/tree/{revision}",
        }, profile

    def test_shared_checkpoint_streams_all_four_shards_and_refuses_corruption(self):
        checkpoint, profile = self.shared_checkpoint()
        snapshot = Path(checkpoint["snapshot"])
        with (
            patch.object(pilot, "SHARED_REVISION", self.manifest["model"]["revision"]),
            patch.object(pilot, "SHARED_SHARDS", profile),
        ):
            self.assertEqual(pilot.verify_checkpoint(checkpoint, self.manifest["model"]), snapshot)
            for name in profile:
                target = (snapshot / name).resolve()
                original = target.read_bytes()
                target.write_bytes(b"x" * len(original))
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, name + ":.*hash mismatch"):
                    pilot.verify_checkpoint(checkpoint, self.manifest["model"])
                target.write_bytes(original)

    def test_shared_checkpoint_refuses_wrong_target_raw_link_and_identity(self):
        checkpoint, profile = self.shared_checkpoint()
        snapshot, blobs = Path(checkpoint["snapshot"]), Path(checkpoint["blob_root"])
        name = next(iter(profile))
        entry = checkpoint["files"][name]
        link = snapshot / name
        with (
            patch.object(pilot, "SHARED_REVISION", self.manifest["model"]["revision"]),
            patch.object(pilot, "SHARED_SHARDS", profile),
        ):
            original = os.readlink(link)
            target = link.resolve()
            link.unlink()
            link.symlink_to(target)
            with self.assertRaisesRegex(ValueError, name + ":.*target/size"):
                pilot.verify_checkpoint(checkpoint, self.manifest["model"])
            link.unlink()
            link.symlink_to(original)
            blob_link = blobs / entry["upstream_oid"]
            blob_link.unlink()
            foreign = self.course / target.name
            foreign.write_bytes(target.read_bytes())
            blob_link.symlink_to(foreign)
            with self.assertRaisesRegex(ValueError, name + ":.*target/size"):
                pilot.verify_checkpoint(checkpoint, self.manifest["model"])
            blob_link.unlink()
            blob_link.symlink_to(target)
            for field, value in [("kind", "git"), ("upstream_oid", "0" * 64)]:
                saved = entry[field]
                entry[field] = value
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, name + ":"):
                    pilot.verify_checkpoint(checkpoint, self.manifest["model"])
                entry[field] = saved
            with patch.object(pilot, "SHARED_REVISION", "0" * 40):
                with self.assertRaisesRegex(ValueError, name + ":.*target/size"):
                    pilot.verify_checkpoint(checkpoint, self.manifest["model"])

    def test_checkpoint_refuses_link_changed_during_streaming_even_to_same_target(self):
        checkpoint = self.checkpoint()
        name = next(iter(checkpoint["files"]))
        link = Path(checkpoint["snapshot"]) / name
        original_fdopen = os.fdopen

        def changing_fdopen(*args, **kwargs):
            stream = original_fdopen(*args, **kwargs)
            original_read = stream.read
            changed = False

            def read(size):
                nonlocal changed
                result = original_read(size)
                if not changed:
                    old = os.readlink(link)
                    link.unlink()
                    link.symlink_to(old)
                    changed = True
                return result

            stream.read = read
            return stream

        with patch.object(pilot.os, "fdopen", side_effect=changing_fdopen):
            with self.assertRaisesRegex(ValueError, name + ":.*changed while hashing"):
                pilot.verify_checkpoint(checkpoint, self.manifest["model"])


if __name__ == "__main__":
    unittest.main()


class AmendedDevelopmentTests(unittest.TestCase):
    """Inert development authorization/state tests; synthetic owner records stay in temp dirs."""

    def setUp(self):
        from scripts.pilot import followup, one_task
        from scripts.pilot.test_one_task import OneTaskTests

        self.followup = followup
        self.one_task = one_task
        helper = OneTaskTests()
        helper.setUp()
        self.addCleanup(helper.doCleanups)
        self.course = helper.root
        self.root = self.course / "checkout"
        self.root.mkdir()
        for name in followup.SOURCE_MEMBERS:
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((Path(__file__).resolve().parents[2] / name).read_bytes())
        self.inventory = {name: one_task.sha_file(self.root / name) for name in followup.SOURCE_MEMBERS}
        (self.root / "source-files.json").write_bytes(canonical(self.inventory))
        (self.root / "SOURCE_COMMIT").write_text("a" * 40 + "\n")
        self.inputs_dir = self.root / "public-inputs"
        self.inputs = one_task.prepare(
            Path(__file__).resolve().parents[2], helper.metadata, helper.environment, self.inputs_dir
        )
        self.patch = patch.object(pilot, "COURSE", self.course)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        (self.course / "state").mkdir()
        (self.course / "cache").mkdir()
        (self.root / "records/pilot").mkdir(parents=True)
        self.approval = followup.scope(self.root, self.inputs_dir)
        self.approval.update(approved=True, decision_source="https://github.com/example/test/issues/1")

    def approve(self):
        (self.root / self.followup.APPROVAL).write_bytes(canonical(self.approval))

    def test_preparation_and_prompt_approval_do_not_authorize_new_launch(self):
        with self.assertRaises(ValueError):
            self.one_task.reserve_launch(self.root, self.inputs_dir, development=True)
        self.approval["approved"] = False
        self.approve()
        with self.assertRaises(ValueError):
            self.one_task.reserve_launch(self.root, self.inputs_dir, development=True)
        self.assertEqual(list((self.course / "state").iterdir()), [])

    def test_exact_source_input_and_owner_scope_must_match(self):
        self.approve()
        original = (self.inputs_dir / "inputs.json").read_bytes()
        (self.inputs_dir / "inputs.json").write_bytes(original + b"\n")
        with self.assertRaises(ValueError):
            self.followup.approved_scope(self.root, self.inputs_dir)
        (self.inputs_dir / "inputs.json").write_bytes(original)
        source = self.root / "scripts/pilot/one_task.py"
        source.write_bytes(source.read_bytes() + b"\n")
        with self.assertRaises(ValueError):
            self.followup.approved_scope(self.root, self.inputs_dir)

    def test_new_intent_preserves_every_historical_file_and_cannot_resubmit(self):
        state = self.course / "state"
        saved = {}
        for name in ("pilot-launch-intent.json", "pilot-continuation-intent.json", "pilot-allocation.json"):
            saved[name] = ("historical " + name).encode()
            (state / name).write_bytes(saved[name])
        self.approve()
        intent = self.one_task.reserve_launch(self.root, self.inputs_dir, development=True)
        self.assertEqual(intent["reserved_gpu_seconds"], 3600)
        scoped = state / ("development-" + self.inputs["run_id"])
        self.assertTrue((scoped / "pilot-launch-intent.json").is_file())
        with self.assertRaises(FileExistsError):
            self.one_task.reserve_launch(self.root, self.inputs_dir, development=True)
        for name, raw in saved.items():
            self.assertEqual((state / name).read_bytes(), raw)
        self.assertEqual(self.approval["historical_gpu_seconds"], 412)

    def test_allocation_is_run_bound_and_keeps_uncertain_reservation(self):
        self.approve()
        self.one_task.reserve_launch(self.root, self.inputs_dir, development=True)
        runtime = {
            "version": 2,
            "development_run": self.inputs["run_id"],
            "job": dict(job(), name=self.inputs["run_id"]),
            "budget": {"total_gpu_seconds": 3600, "prior_gpu_seconds": 0, "reserved_gpu_seconds": 3600},
        }
        pilot.reserve_allocation(runtime, "a" * 64)
        path = self.course / "state" / ("development-" + self.inputs["run_id"]) / "pilot-allocation.json"
        before = path.read_bytes()
        runtime["job"]["id"] = "54321"
        with self.assertRaises(ValueError):
            pilot.reserve_allocation(runtime, "b" * 64)
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse((self.course / "state/pilot-allocation.json").exists())

    def test_shared_course_lock_precedes_checkpoint_or_model_access(self):
        import fcntl

        self.approve()
        with (self.course / "state/evaluation.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with patch.object(self.one_task, "checkpoint") as checkpoint:
                with self.assertRaises(BlockingIOError):
                    self.one_task.run(self.root, self.inputs_dir, development=True)
                checkpoint.assert_not_called()

    def test_missing_approval_stops_before_scheduler_and_model_work(self):
        with (
            patch.object(pilot, "observe_job") as observe,
            patch.object(self.one_task, "checkpoint") as checkpoint,
        ):
            with self.assertRaises(ValueError):
                self.one_task.run(self.root, self.inputs_dir, development=True)
            observe.assert_not_called()
            checkpoint.assert_not_called()

    def test_deadline_is_armed_before_checkpoint_hashing_and_failure_is_retained(self):
        import sys

        env_path = self.inputs_dir / "environment.json"
        env = json.loads(env_path.read_text())
        env["prefix"] = sys.prefix
        env_path.write_bytes(canonical(env))
        self.inputs.update(
            environment_source=str(env_path), environment_sha256=self.one_task.sha_file(env_path)
        )
        (self.inputs_dir / "inputs.json").write_bytes(canonical(self.inputs))
        self.approval = self.followup.scope(self.root, self.inputs_dir)
        self.approval.update(approved=True, decision_source="https://github.com/example/test/issues/1")
        self.approve()
        self.one_task.reserve_launch(self.root, self.inputs_dir, development=True)
        observed = scheduler().replace("team18-pilot-0123456789ab", self.inputs["run_id"])
        alarm_events = []
        with (
            patch.dict(os.environ, {"SLURM_JOB_ID": "12345", "SLURM_CLUSTER_NAME": "ice-slurm"}),
            patch.object(pilot, "observe_job", return_value=observed),
            patch.object(pilot, "verify_environment"),
            patch.object(pilot, "cache_environment"),
            patch.object(self.one_task.signal, "alarm", side_effect=lambda n: alarm_events.append(n)),
            patch.object(
                self.one_task, "checkpoint", side_effect=TimeoutError("inert hashing timeout")
            ) as checkpoint,
        ):
            with self.assertRaises(TimeoutError):
                self.one_task.run(self.root, self.inputs_dir, development=True)
            checkpoint.assert_called_once()
        self.assertEqual(alarm_events[0], 3510)
        self.assertEqual(alarm_events[-1], 0)
        outcome = json.loads((self.root / "records/pilot/pilot-outcome.json").read_text())
        self.assertEqual(outcome["error_type"], "TimeoutError")
        self.assertFalse(outcome["automatic_retry"])
        self.assertTrue(
            (
                self.course / "state" / ("development-" + self.inputs["run_id"]) / "pilot-launch-intent.json"
            ).exists()
        )

    def test_pending_manual_block_refuses_without_owner_record_before_any_action(self):
        import subprocess

        script = self.course / "manual.sh"
        script.write_text(
            self.followup.manual_command(
                b"inert archive",
                {
                    "run_id": self.inputs["run_id"],
                    "archive_sha256": "a" * 64,
                    "scope": {"task_ids": ["Mbpp/4"]},
                },
            )
        )
        subprocess.run(["bash", "-n", str(script)], check=True)
        result = subprocess.run(
            ["bash", str(script)], env={"PATH": "/usr/bin:/bin"}, text=True, capture_output=True, timeout=5
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("TEAM18_OWNER_APPROVAL_BASE64", result.stderr)
        self.assertIn("pilot-allocation.json", script.read_text())
        self.assertIn("waiting for this same job", script.read_text())


class ProspectiveEnvelopeTests(AmendedDevelopmentTests):
    """Inert request bytes only; no Python syntax or execution checks."""

    def setUp(self):
        super().setUp()
        name = "src/test_anchoring/inference/response_envelope.py"
        (self.root / name).write_bytes((Path(__file__).resolve().parents[2] / name).read_bytes())
        self.inventory[name] = self.one_task.sha_file(self.root / name)
        (self.root / "source-files.json").write_bytes(canonical(self.inventory))
        self.inputs["response_policy"] = self.followup.response_policy()
        # Keep the inert installed-environment receipt inside this temporary tree.
        import sys

        env = json.loads((self.inputs_dir / "environment.json").read_text())
        env["prefix"] = sys.prefix
        (self.inputs_dir / "environment.json").write_bytes(canonical(env))
        self.inputs.update(
            environment_source=str(self.inputs_dir / "environment.json"),
            environment_sha256=self.one_task.sha_file(self.inputs_dir / "environment.json"),
        )
        (self.inputs_dir / "inputs.json").write_bytes(canonical(self.inputs))
        self.approval = self.followup.scope(self.root, self.inputs_dir)
        self.approval.update(approved=True, decision_source="https://github.com/example/test/issues/1")

    def test_new_intent_preserves_every_historical_file_and_cannot_resubmit(self):
        # The inherited legacy assertion is 412; this new scope records both runs.
        self.assertEqual(self.approval["historical_gpu_seconds"], 705)
        self.assertEqual(self.approval["historical_usage"], {"initial": 412, "job_7076654": 293})
        self.approve()
        self.one_task.reserve_launch(self.root, self.inputs_dir, development=True)
        with self.assertRaises(FileExistsError):
            self.one_task.reserve_launch(self.root, self.inputs_dir, development=True)

    def test_exact_policy_source_input_and_additional_budget_required(self):
        for key, value in (
            ("response_policy", {"policy_id": "other"}),
            ("source_inventory_sha256", "a" * 64),
            ("inputs_sha256", "b" * 64),
            ("gpu_budget_seconds", 3599),
            ("historical_gpu_seconds", 412),
            ("budget_basis", "reuse old approval"),
        ):
            with self.subTest(field=key):
                original = deepcopy(self.approval)
                self.approval[key] = value
                self.approve()
                with self.assertRaises(ValueError):
                    self.one_task.reserve_launch(self.root, self.inputs_dir, development=True)
                self.approval = original
        self.assertEqual(list((self.course / "state").iterdir()), [])
        self.inputs["response_policy"]["policy_id"] = "other"
        (self.inputs_dir / "inputs.json").write_bytes(canonical(self.inputs))
        with self.assertRaises(ValueError):
            self.followup.scope(self.root, self.inputs_dir)

    def test_manifest_policy_original_authority_precede_backend_and_replay_is_immutable(self):
        from scripts.pilot.test_one_task import InertTokenizer
        from src.test_anchoring.inference.adapter import authorize, run_shard
        from src.test_anchoring.inference.response_envelope import _context

        self.approve()
        self.one_task.reserve_launch(self.root, self.inputs_dir, development=True)
        backend = FakeBackend()
        captured: dict[str, Any] = {}

        def factory(manifest):
            gate = self.root / "records/pilot"
            policy_ref = {
                "path": "records/pilot/response-policy.json",
                "sha256": self.one_task.sha_file(gate / "response-policy.json"),
            }
            context = {
                "manifest": {
                    "path": "records/pilot/generation-manifest.json",
                    "sha256": self.one_task.sha_file(gate / "generation-manifest.json"),
                },
                "policy": policy_ref,
                "authorization": {
                    "path": "records/pilot/generation-authorization.json",
                    "sha256": self.one_task.sha_file(gate / "generation-authorization.json"),
                },
            }
            verified, authority = _context(self.root, context)
            self.assertEqual(verified["model"], manifest)
            self.assertIn(policy_ref, authority["evidence"])
            captured.update(context=context, authority=authority)
            return backend

        def execute(root, **kwargs):
            return run_shard(root, purpose="pilot", shard=0, backend_factory=factory)

        with (
            patch.dict(os.environ, {"SLURM_JOB_ID": "12345", "SLURM_CLUSTER_NAME": "ice-slurm"}),
            patch.object(
                pilot,
                "observe_job",
                return_value=scheduler().replace("team18-pilot-0123456789ab", self.inputs["run_id"]),
            ),
            patch.object(pilot, "verify_environment"),
            patch.object(pilot, "cache_environment"),
            patch.object(self.one_task, "checkpoint", return_value={"fixture": True}),
            patch.object(self.one_task, "device_check", return_value={"fixture": True}),
            patch.object(
                self.one_task.importlib,
                "import_module",
                return_value=SimpleNamespace(
                    AutoTokenizer=SimpleNamespace(from_pretrained=lambda *a, **k: InertTokenizer())
                ),
            ),
            patch.object(pilot, "execute", side_effect=execute),
        ):
            self.assertEqual(
                self.one_task.run(self.root, self.inputs_dir, development=True)["completed_requests"], 6
            )
        self.assertEqual(len(backend.calls), 6)
        attempts = list((self.root / "records/pilot/generations").rglob("attempt.json"))
        self.assertEqual(len(attempts), 6)
        for attempt in attempts:
            self.assertEqual(json.loads(attempt.read_text())["authority"], captured["authority"])
        before = {p: p.read_bytes() for p in (self.root / "records/pilot").rglob("*") if p.is_file()}
        run_shard(
            self.root,
            purpose="pilot",
            shard=0,
            backend_factory=lambda m: self.fail("replay constructed backend"),
        )
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        policy = self.root / "records/pilot/response-policy.json"
        policy.write_bytes(policy.read_bytes() + b"\n")
        with self.assertRaises(ValueError):
            authorize(self.root, "pilot")
        # Original authorization cannot be repaired by retrospective opt-in.
        self.assertEqual(
            (self.root / "records/pilot/generation-authorization.json").read_bytes(),
            before[self.root / "records/pilot/generation-authorization.json"],
        )
