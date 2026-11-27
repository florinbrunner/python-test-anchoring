from __future__ import annotations

import hashlib
import os
import tempfile
import time
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from src.test_anchoring.inference import evaluation_runtime as runtime
from src.test_anchoring.inference import make_manifest, run_shard
from src.test_anchoring.inference.adapter import BackendOutput, read_record
from src.test_anchoring.inference.manifest import CONDITIONS, canonical, digest
from src.test_anchoring.inference.secondary import GATE, make_secondary_manifest
from tests.inference.test_inference import FakeBackend, activate_fixture, fixtures, record
from tests.inference.test_secondary import activate_secondary, panel_fixture


class EvaluationRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.course = Path(self.temp.name).resolve() / "course"
        self.root = self.course / "checkouts/evaluation-inert"
        self.root.mkdir(parents=True)
        (self.course / "state").mkdir()
        self.addCleanup(patch.stopall)
        patch.object(runtime, "COURSE", self.course).start()
        patch.object(runtime, "verify_environment").start()
        patch("scripts.slurm.pilot.cache_environment").start()
        self.observer = patch.object(runtime, "observe_job", return_value=self.job_observation()).start()
        patch.dict(
            os.environ,
            {
                "SLURM_JOB_ID": "123",
                "SLURM_CLUSTER_NAME": "ice-slurm",
                "SLURM_JOB_USER": "fbrunner3",
                "SLURM_JOB_NAME": "team18-evaluation",
            },
        ).start()
        self.backend = FakeBackend()
        self.models = []
        self.manifest = make_manifest(**fixtures(conditions=CONDITIONS, purpose="evaluation"))

    @staticmethod
    def job_observation(**changes):
        fields = {
            "JobId": "123",
            "JobName": "team18-evaluation",
            "Account": "coc",
            "QOS": "coc-ice",
            "Partition": "coc-gpu",
            "NumNodes": "1",
            "NumCPUs": "8",
            "NumTasks": "1",
            "Requeue": "0",
            "Restarts": "0",
            "UserId": "fbrunner3(1234)",
            "JobState": "RUNNING",
            "AllocTRES": "cpu=8,mem=32G,node=1,gres/gpu=1,gres/gpu:a100=1",
            "TimeLimit": "01:00:00",
            "RunTime": "00:00:01",
        } | changes
        return " ".join(f"{key}={value}" for key, value in fields.items())

    def builder(self, snapshot, model):
        self.models.append(model)
        return self.backend

    def snapshot(self, model):
        path = self.course / "checkpoints" / model["revision"]
        path.mkdir(parents=True, exist_ok=True)
        raw = {
            "config.json": canonical(
                {"model_type": "mistral" if model["id"] == runtime.MISTRAL else "llama"}
            ),
            "tokenizer.json": b'{"inert":true}',
            "tokenizer_config.json": b'{"inert":true}',
            "model.safetensors.index.json": canonical({"weight_map": {"inert": "model-1.safetensors"}}),
            "model-1.safetensors": b"trusted inert bytes, not actual weights",
        }
        entries = {}
        for name, data in raw.items():
            (path / name).write_bytes(data)
            lfs = name.endswith(".safetensors")
            entries[name] = {
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "upstream_oid": hashlib.sha256(data).hexdigest()
                if lfs
                else hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest(),
                "kind": "lfs" if lfs else "git",
            }
        return {
            "format": "huggingface-safetensors-export-v1",
            "snapshot": str(path),
            "upstream_revision_url": f"https://huggingface.co/{model['id']}/tree/{model['revision']}",
            "files": entries,
        }

    def activate(self, route="primary", *, manifest=None):
        self.manifest = manifest or self.manifest
        if route != "secondary":
            activate_fixture(self.root, self.manifest)
        gate = GATE if route == "secondary" else "config/freeze"
        research, _ = read_record(self.root, "config/research.json")
        research["primary"]["evaluation_tasks"] = len({r["task_id"] for r in self.manifest["requests"]})
        research_ref = record(self.root, "config/research.json", research)
        job = {
            "id": "123",
            "cluster": "ice-slurm",
            "principal": "fbrunner3",
            "name": "team18-evaluation",
            "partition": "coc-gpu",
            "account": "coc",
            "qos": "coc-ice",
            "seconds": 3600,
        } | runtime.HARDWARE
        budget = record(
            self.root,
            "config/freeze/evaluation-budget.json",
            {
                "version": 1,
                "evidence_type": "evaluation_budget",
                "approved": True,
                "inclusive": True,
                "total_gpu_seconds": 7200,
                "prior_gpu_seconds": 0,
            },
        )
        environment = {
            "path": "config/freeze/environment.json",
            "sha256": self.manifest["model"]["environment_sha256"],
        }
        checkpoint = self.snapshot(self.manifest["model"])
        compatibility = record(
            self.root,
            "config/freeze/evaluation-compatibility.json",
            {
                "version": 1,
                "evidence_type": "evaluation_runtime_compatibility",
                "verified": True,
                "model": self.manifest["model"],
                "checkpoint": checkpoint,
                "environment": environment,
                "hardware": runtime.HARDWARE,
            },
        )
        self.settings = {
            "version": 1,
            "approved": True,
            "route": route,
            "course_root": str(self.course),
            "checkout": str(self.root),
            "environment": environment,
            "checkpoint": checkpoint,
            "compatibility": compatibility,
            "budget": budget,
            "job": job,
            "expires_at": int(time.time()) + 600,
            "shards": sorted({r["shard"] for r in self.manifest["requests"]}),
        }
        runtime_ref = record(self.root, runtime.RUNTIME, self.settings)
        approval, _ = read_record(self.root, f"{gate}/generation-authorization.json")
        approval["research_sha256"] = research_ref["sha256"]
        approval["evidence"] += [budget, compatibility, runtime_ref]
        record(self.root, f"{gate}/generation-authorization.json", approval)
        self.gate = gate

    def rebind(self):
        ref = record(self.root, runtime.RUNTIME, self.settings)
        approval, _ = read_record(self.root, f"{self.gate}/generation-authorization.json")
        approval["evidence"] = [r for r in approval["evidence"] if r["path"] != runtime.RUNTIME] + [ref]
        record(self.root, f"{self.gate}/generation-authorization.json", approval)

    def execute(self):
        return runtime.execute(self.root, builder=self.builder)

    def startup(self):
        self.activate()
        self.settings["version"] = 2
        self.settings["job"]["id"] = runtime.STARTUP
        self.rebind()

    def test_startup_binding_retains_frozen_authority_and_stable_identity(self):
        self.startup()
        frozen = (self.root / runtime.RUNTIME).read_bytes()
        authority = (self.root / f"{self.gate}/generation-authorization.json").read_bytes()
        result = self.execute()
        binding, _ = read_record(self.root, runtime.BINDING)
        self.assertEqual(binding["job"]["id"], "123")
        self.assertEqual(binding["runtime_sha256"], hashlib.sha256(frozen).hexdigest())
        self.assertEqual(binding["generation_authorization_sha256"], hashlib.sha256(authority).hexdigest())
        self.assertEqual(result["runtime_sha256"], binding["runtime_sha256"])
        self.assertEqual((self.root / runtime.RUNTIME).read_bytes(), frozen)
        self.assertEqual((self.root / f"{self.gate}/generation-authorization.json").read_bytes(), authority)
        saved = (self.root / runtime.BINDING).read_bytes()
        for job_id in ("123", "124"):
            with patch.dict(os.environ, {"SLURM_JOB_ID": job_id}):
                with self.assertRaisesRegex(ValueError, "already bound"):
                    self.execute()
        self.assertEqual((self.root / runtime.BINDING).read_bytes(), saved)
        self.assertEqual(len(self.backend.calls), 12)

    def test_startup_scheduler_substitution_restart_and_expiry_refuse(self):
        self.startup()
        self.observer.return_value = self.job_observation(JobId="124")
        with self.assertRaisesRegex(ValueError, "ownership/resources"):
            self.execute()
        self.assertTrue((self.root / runtime.BINDING).exists())
        self.assertTrue((self.course / "state/evaluation-job-123.json").exists())
        self.assertEqual(self.models, [])
        # The same scheduler verifier rejects a restarted allocation.
        self.assertRaises(
            ValueError,
            runtime.check_job,
            self.settings["job"] | {"id": "123"},
            self.job_observation(Restarts="1"),
        )
        self.settings["expires_at"] = 0
        self.rebind()
        with self.assertRaisesRegex(ValueError, "expired"):
            runtime.admitted_runtime(self.root)

    def test_startup_partial_publication_is_charged_and_cannot_rebind(self):
        self.startup()
        original = runtime.write_once

        def interrupt_binding(path, raw):
            if path == self.root / runtime.BINDING:
                raise OSError("inert publication interruption")
            original(path, raw)

        with patch.object(runtime, "write_once", side_effect=interrupt_binding):
            with self.assertRaisesRegex(OSError, "publication interruption"):
                self.execute()
        charge = (self.course / "state/evaluation-job-123.json").read_bytes()
        with patch.dict(os.environ, {"SLURM_JOB_ID": "124"}):
            with self.assertRaisesRegex(ValueError, "already reserved"):
                self.execute()
        self.assertEqual((self.course / "state/evaluation-job-123.json").read_bytes(), charge)
        self.assertFalse((self.course / "state/evaluation-job-124.json").exists())

    def test_startup_binding_mutation_between_requests_preserves_first_receipt(self):
        self.startup()

        def change(_):
            binding, _ = read_record(self.root, runtime.BINDING)
            binding["job"]["id"] = "124"
            record(self.root, runtime.BINDING, binding)
            return BackendOutput("retained inert text", (1,), "stop", None)

        self.backend.behavior = change
        result = self.execute()
        self.assertEqual(result["infrastructure_errors"], 1)
        self.assertEqual(result["completed_cells"], 1)
        self.assertEqual(len(self.backend.calls), 1)
        self.assertTrue(
            (
                self.root / "records/runs/generations" / digest(self.manifest) / "00000000/receipt.json"
            ).exists()
        )

    def test_startup_missing_t013_binding_and_expired_queue_refuse_without_effects(self):
        self.startup()
        self.settings["shards"] = [0]
        record(self.root, runtime.RUNTIME, self.settings)
        with self.assertRaisesRegex(ValueError, "reviewed evidence changed"):
            self.execute()
        self.rebind()
        self.settings["expires_at"] = 0
        self.rebind()
        with self.assertRaisesRegex(ValueError, "expired"):
            self.execute()
        self.assertFalse((self.root / runtime.BINDING).exists())
        self.assertFalse((self.course / "state/evaluation-job-123.json").exists())
        self.assertEqual(self.models, [])

    def test_scheduler_and_checkpoint_startup_time_cannot_extend_allocation(self):
        self.startup()
        with patch.object(runtime.time, "monotonic", return_value=0) as clock:

            def delay_observation(_):
                clock.return_value = 3500
                return self.job_observation(RunTime="00:01:00")

            def delay_checkpoint(*_):
                clock.return_value = 3520
                return Path(self.settings["checkpoint"]["snapshot"])

            self.observer.side_effect = delay_observation
            with patch.object(runtime, "verify_checkpoint", side_effect=delay_checkpoint):
                result = self.execute()
        self.assertEqual(result["infrastructure_errors"], 1)
        self.assertEqual(result["charged_gpu_seconds"], 3600)
        self.assertEqual(self.models, [])
        self.assertTrue((self.root / runtime.BINDING).exists())

    def test_environment_expiry_refuses_checkpoint_verification(self):
        self.startup()
        with patch.object(runtime.time, "monotonic", return_value=0) as clock:

            def exhaust_allocation(*_):
                clock.return_value = 4000

            with (
                patch.object(runtime, "verify_environment", side_effect=exhaust_allocation),
                patch.object(runtime, "verify_checkpoint") as checkpoint,
            ):
                result = self.execute()
        checkpoint.assert_not_called()
        self.assertEqual(self.models, [])
        self.assertEqual(result["infrastructure_errors"], 1)
        self.assertEqual(result["charged_gpu_seconds"], 3600)
        self.assertTrue((self.root / runtime.BINDING).exists())
        self.assertTrue((self.course / "state/evaluation-job-123.json").exists())

    def test_shared_lock_symlink_refused_before_reservation_or_backend(self):
        self.startup()
        target = self.course / "other.lock"
        target.touch()
        (self.course / "state/evaluation.lock").symlink_to(target)
        with self.assertRaisesRegex(ValueError, "symlinked course path"):
            self.execute()
        self.assertFalse((self.root / runtime.BINDING).exists())
        self.assertFalse((self.course / "state/evaluation-job-123.json").exists())

    def native_snapshot(self):
        model = self.manifest["model"]
        self.assertEqual(model["revision"], runtime.SHARED_REVISION)
        base = self.course / "readonly-hub/models--meta-llama--Llama-3.1-8B-Instruct"
        patch.object(runtime, "LLAMA_CACHE", base).start()
        snapshot = base / "snapshots" / model["revision"]
        blobs = base / "blobs"
        snapshot.mkdir(parents=True)
        blobs.mkdir()
        raw = {name: canonical({"inert": name}) for name in runtime.FILES}
        raw.update({name: b"trusted inert shard " + name.encode() for name in runtime.SHARED_SHARDS})
        raw["config.json"] = canonical({"model_type": "llama"})
        raw["model.safetensors.index.json"] = canonical(
            {"weight_map": {str(i): name for i, name in enumerate(runtime.SHARED_SHARDS)}}
        )
        entries = {}
        for name, data in raw.items():
            lfs = name.endswith(".safetensors")
            sha256 = hashlib.sha256(data).hexdigest()
            oid = sha256 if lfs else hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
            (blobs / oid).write_bytes(data)
            (snapshot / name).symlink_to(f"../../blobs/{oid}")
            entries[name] = {
                "bytes": len(data),
                "sha256": sha256,
                "upstream_oid": oid,
                "kind": "lfs" if lfs else "git",
            }
        return {
            "format": runtime.NATIVE,
            "snapshot": str(snapshot),
            "blob_root": str(blobs),
            "upstream_revision_url": f"https://huggingface.co/{model['id']}/tree/{model['revision']}",
            "files": entries,
        }

    def test_native_primary_admission_requires_bound_compatibility_before_real_verifier(self):
        self.activate()
        checkpoint = self.native_snapshot()
        self.settings["checkpoint"] = checkpoint
        self.rebind()
        with self.assertRaisesRegex(ValueError, "compatibility evidence"):
            self.execute()
        compatibility, _ = read_record(self.root, self.settings["compatibility"]["path"])
        compatibility["checkpoint"] = checkpoint
        ref = record(self.root, self.settings["compatibility"]["path"], compatibility)
        self.settings["compatibility"] = ref
        authority, _ = read_record(self.root, f"{self.gate}/generation-authorization.json")
        authority["evidence"] = [r for r in authority["evidence"] if r["path"] != ref["path"]] + [ref]
        record(self.root, f"{self.gate}/generation-authorization.json", authority)
        self.rebind()
        result = self.execute()
        self.assertEqual(result["completed_cells"], 12)
        self.assertEqual(self.models, [self.manifest["model"]])

    def test_native_llama_uses_complete_verifier_and_refuses_corruption_escape_and_changed_link(self):
        checkpoint = self.native_snapshot()
        model = self.manifest["model"]
        snapshot = Path(checkpoint["snapshot"])
        self.assertEqual(runtime.verify_checkpoint(checkpoint, model), snapshot)
        with patch.object(runtime, "LLAMA_CACHE", self.course / "other-hub"):
            with self.assertRaisesRegex(ValueError, "exact observed"):
                runtime.verify_checkpoint(checkpoint, model)
        name = next(iter(runtime.SHARED_SHARDS))
        link = snapshot / name
        target = link.resolve()
        raw = target.read_bytes()
        target.write_bytes(b"x" * len(raw))
        with self.assertRaisesRegex(ValueError, "content hash"):
            runtime.verify_checkpoint(checkpoint, model)
        target.write_bytes(raw)
        link.unlink()
        escaped = self.course / "outside-blob"
        escaped.write_bytes(raw)
        link.symlink_to(escaped)
        with self.assertRaisesRegex(ValueError, "target/size"):
            runtime.verify_checkpoint(checkpoint, model)
        link.unlink()
        link.symlink_to(f"../../blobs/{target.name}")
        # Create the replacement while the original inode is still allocated.
        replacement = self.course / "replacement-checkpoint-link"
        replacement.symlink_to(os.readlink(link))
        target_stat = target.stat()
        target_identity = (target_stat.st_dev, target_stat.st_ino)
        original = runtime.os.fstat
        changed = False

        def relink(fd):
            nonlocal changed
            observed = original(fd)
            if not changed and (observed.st_dev, observed.st_ino) == target_identity:
                replacement.replace(link)
                changed = True
            return observed

        with patch.object(runtime.os, "fstat", side_effect=relink):
            with self.assertRaisesRegex(ValueError, "changed"):
                runtime.verify_checkpoint(checkpoint, model)
        self.assertTrue(changed)
        for altered_model in (model | {"id": runtime.MISTRAL}, model | {"tokenizer_revision": "0" * 40}):
            with self.assertRaisesRegex(ValueError, "exact observed"):
                runtime.verify_checkpoint(checkpoint, altered_model)

    def test_exact_primary_and_second_family_routes_retain_every_raw_output(self):
        for model_id in (runtime.LLAMA, runtime.MISTRAL):
            with self.subTest(model=model_id):
                if model_id == runtime.MISTRAL:
                    (self.course / "state/evaluation-job-123.json").unlink()
                    (self.course / "state/evaluation-result-123.json").unlink()
                    self.models.clear()
                    self.backend.calls.clear()
                    self.manifest = make_manifest(**fixtures(conditions=CONDITIONS, purpose="evaluation"))
                    models, _ = read_record(self.root, "config/models.json")
                    self.manifest["model"].update(
                        id=model_id,
                        revision=models["approved_models"][model_id],
                        tokenizer_revision=models["approved_models"][model_id],
                    )
                self.activate("primary" if model_id == runtime.LLAMA else "second-model")
                result = self.execute()
                self.assertEqual(
                    (result["expected_cells"], result["completed_cells"], result["missing_cells"]),
                    (12, 12, 0),
                )
                self.assertEqual(self.models, [self.manifest["model"]])
                self.assertEqual(
                    [call.request_id for call in self.backend.calls],
                    [r["request_id"] for r in self.manifest["requests"]],
                )
                output = self.root / "records/runs/generations" / digest(self.manifest)
                self.assertEqual(
                    (output / "00000000/suite.py").read_bytes(), b"```python\nnot valid Python\n```\n"
                )
                before = {p: p.read_bytes() for p in output.glob("*/*")}
                for shard in (0, 1, 2, 3):
                    run_shard(
                        self.root,
                        purpose="evaluation",
                        shard=shard,
                        backend_factory=lambda _: self.fail("replay loaded backend"),
                    )
                self.assertEqual(before, {p: p.read_bytes() for p in output.glob("*/*")})
                self.assertEqual(len(self.backend.calls), 12)

    def test_headline_contrast_and_complete_generation_population_are_distinct(self):
        fixture = fixtures(conditions=CONDITIONS, purpose="evaluation")
        templates = fixture["bundles"]
        bundles = []
        for index in range(100):
            for template in templates:
                row = deepcopy(template)
                row["bundle"]["task_id"] = f"fixture-{index:03}"
                row["material_sha256"] = digest({"fixture": index})
                bundles.append(row)
        fixture["shard_size"] = 12
        for conditions, expected in ((CONDITIONS, 1200), (("A", "B"), 600), (("A", "B", "C"), 900)):
            with self.subTest(conditions=conditions):
                fixture["bundles"] = [row for row in bundles if row["condition"] in conditions]
                manifest = make_manifest(**fixture)
                self.assertEqual(len(manifest["requests"]), expected)
                self.activate(manifest=manifest)
                research, _ = read_record(self.root, "config/research.json")
                self.assertEqual(research["primary"]["conditions"], ["A", "B"])
                self.settings["shards"] = [0]
                self.rebind()
                if conditions == CONDITIONS:
                    settings, admitted, _ = runtime.admitted_runtime(self.root)
                    self.assertEqual(admitted, manifest)
                    self.assertEqual(settings["shards"], [0])
                else:
                    with self.assertRaisesRegex(ValueError, "entire frozen evaluation population"):
                        self.execute()
        self.assertEqual(self.models, [])
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(list((self.course / "state").iterdir()), [])

    def test_full_secondary_panel_has_72_exact_reuses_and_180_calls(self):
        primary, args = panel_fixture()
        panel = make_secondary_manifest(**args)
        activate_fixture(self.root, primary)
        run_shard(self.root, purpose="evaluation", shard=0, backend_factory=lambda _: FakeBackend())
        activate_secondary(self.root, panel, primary)
        sources = self.root / "records/runs/generations" / digest(primary)
        before = {p: p.read_bytes() for p in sources.glob("*/*")}
        self.activate("secondary", manifest=panel)
        result = self.execute()
        self.assertEqual(
            (result["expected_cells"], result["reused_cells"], result["completed_cells"]), (252, 72, 180)
        )
        self.assertEqual(result["missing_cells"], 0)
        self.assertEqual(len(self.backend.calls), 180)
        self.assertEqual(
            len({r["generation_request_id"] for r in result["receipts"] if r["status"] == "reused"}), 72
        )
        self.assertEqual(before, {p: p.read_bytes() for p in sources.glob("*/*")})

    def test_completed_cells_replay_in_new_approved_allocation_without_backend(self):
        self.activate()
        first = self.execute()
        self.settings["job"]["id"] = "124"
        self.rebind()
        self.observer.return_value = self.job_observation(JobId="124")
        with patch.dict(os.environ, {"SLURM_JOB_ID": "124"}):
            replay = runtime.execute(self.root, builder=lambda *_: self.fail("replay constructed backend"))
        self.assertEqual(replay["receipts"], first["receipts"])
        self.assertEqual(replay["completed_cells"], 12)
        self.assertEqual(len(self.backend.calls), 12)
        self.assertEqual(len(list((self.course / "state").glob("evaluation-job-*.json"))), 2)

    def test_missing_no_go_and_unapproved_budget_stop_before_heavy_import(self):
        with patch.object(runtime.importlib, "import_module", side_effect=AssertionError("heavy import")):
            with self.assertRaises(ValueError):
                runtime.execute(self.root)
            for field, value in (("approved", False), ("inclusive", False), ("total_gpu_seconds", 3599)):
                self.activate()
                budget, _ = read_record(self.root, self.settings["budget"]["path"])
                budget[field] = value
                ref = record(self.root, self.settings["budget"]["path"], budget)
                self.settings["budget"] = ref
                approval, _ = read_record(self.root, f"{self.gate}/generation-authorization.json")
                approval["evidence"] = [r for r in approval["evidence"] if r["path"] != ref["path"]] + [ref]
                record(self.root, f"{self.gate}/generation-authorization.json", approval)
                self.rebind()
                with self.assertRaisesRegex(ValueError, "inclusive evaluation budget"):
                    runtime.execute(self.root)
        self.assertEqual(self.models, [])
        self.assertFalse((self.course / "state/evaluation-job-123.json").exists())

    def test_unknown_native_layout_family_and_partial_population_fail_closed(self):
        for mutate in (
            lambda s: s["checkpoint"].update(format="mistral-native-cache"),
            lambda s: s.update(route="second-model"),
            lambda s: s.update(expires_at=0),
            lambda s: s.update(checkout="/other-project/T+ID"),
            lambda s: s["job"].update(gpus=2),
        ):
            self.activate()
            mutate(self.settings)
            self.rebind()
            with self.assertRaises(ValueError):
                self.execute()
        self.activate()
        research, _ = read_record(self.root, "config/research.json")
        research["primary"]["evaluation_tasks"] = 100
        ref = record(self.root, "config/research.json", research)
        approval, _ = read_record(self.root, f"{self.gate}/generation-authorization.json")
        approval["research_sha256"] = ref["sha256"]
        record(self.root, f"{self.gate}/generation-authorization.json", approval)
        with self.assertRaisesRegex(ValueError, "entire frozen"):
            self.execute()
        self.assertEqual(self.models, [])

    def test_changed_or_unverified_compatibility_blocks_before_builder(self):
        self.activate()
        compatibility, _ = read_record(self.root, self.settings["compatibility"]["path"])
        compatibility["verified"] = False
        ref = record(self.root, self.settings["compatibility"]["path"], compatibility)
        self.settings["compatibility"] = ref
        approval, _ = read_record(self.root, f"{self.gate}/generation-authorization.json")
        approval["evidence"] = [r for r in approval["evidence"] if r["path"] != ref["path"]] + [ref]
        record(self.root, f"{self.gate}/generation-authorization.json", approval)
        self.rebind()
        with self.assertRaisesRegex(ValueError, "compatibility evidence"):
            self.execute()
        self.assertEqual(self.models, [])

    def test_startup_failure_full_denominator_and_charge_are_retained_without_retry(self):
        self.activate()
        with patch.object(runtime, "verify_checkpoint", side_effect=ValueError("inert startup failure")):
            result = self.execute()
        self.assertEqual(
            (result["expected_cells"], result["returned_cells"], result["missing_cells"]), (12, 1, 11)
        )
        self.assertEqual(result["infrastructure_errors"], 1)
        self.assertEqual(result["charged_gpu_seconds"], 3600)
        charge = self.course / "state/evaluation-job-123.json"
        saved = charge.read_bytes()
        with self.assertRaises(FileExistsError):
            self.execute()
        self.assertEqual(charge.read_bytes(), saved)
        self.assertEqual(self.models, [])

    def test_authority_change_between_requests_retains_failure_and_never_calls_again(self):
        self.activate()

        def revoke(_):
            self.settings["expires_at"] = 0
            # A changed record with unchanged authorization also fails its hash.
            record(self.root, runtime.RUNTIME, self.settings)
            return BackendOutput("retained inert text", (1,), "stop", None)

        self.backend.behavior = revoke
        with self.assertRaises(ValueError):
            self.execute()
        self.assertEqual(len(self.backend.calls), 1)
        output = self.root / "records/runs/generations" / digest(self.manifest)
        self.assertTrue((output / "00000000/receipt.json").exists())
        self.assertTrue((self.course / "state/evaluation-job-123.json").exists())

    def test_scheduler_mismatch_is_charged_without_model_calls(self):
        self.activate()
        self.observer.return_value = self.job_observation(AllocTRES="gres/gpu=2,gres/gpu:a100=2,mem=32G")
        with self.assertRaisesRegex(ValueError, "one-GPU"):
            self.execute()
        self.assertTrue((self.course / "state/evaluation-job-123.json").exists())
        self.assertEqual(self.models, [])

    def test_reviewed_subset_keeps_full_population_and_stops_at_actual_deadline(self):
        self.activate()
        self.settings["shards"] = [0]
        self.rebind()
        with patch.object(runtime.time, "monotonic", return_value=0) as clock:

            def expire(_):
                clock.return_value = 4000
                return BackendOutput("inert first call", (1,), "stop", None)

            self.backend.behavior = expire
            result = self.execute()
        self.assertEqual(result["expected_cells"], 12)
        self.assertEqual(result["selected_cells"], 3)
        self.assertEqual(result["returned_cells"], 2)
        self.assertEqual(result["missing_selected_cells"], 1)
        self.assertEqual(result["missing_cells"], 10)
        self.assertEqual(result["infrastructure_errors"], 1)
        self.assertEqual(len(self.backend.calls), 1)
        self.assertEqual(result["charged_gpu_seconds"], 3600)

    def test_actual_no_go_compute_disabled_evaluation_and_missing_authorization_block(self):
        for path in (
            "records/compute/fixture.json",
            "config/research.json",
            "config/freeze/generation-authorization.json",
        ):
            self.activate()
            if path.endswith("generation-authorization.json"):
                (self.root / path).unlink()
            else:
                value, _ = read_record(self.root, path)
                value["launch_authorized" if path.startswith("records/") else "evaluation_enabled"] = False
                ref = record(self.root, path, value)
                approval, _ = read_record(self.root, f"{self.gate}/generation-authorization.json")
                if path.startswith("records/"):
                    approval["evidence"] = [r for r in approval["evidence"] if r["path"] != path] + [ref]
                else:
                    approval["research_sha256"] = ref["sha256"]
                record(self.root, f"{self.gate}/generation-authorization.json", approval)
            with patch.object(runtime.importlib, "import_module", side_effect=AssertionError("heavy import")):
                with self.assertRaises(ValueError):
                    runtime.execute(self.root)
        self.assertEqual(self.models, [])

    def test_existing_reservations_exhaust_budget_and_exclusive_writer_blocks(self):
        self.activate()
        for job_id in ("100", "101"):
            record(
                self.course / "state",
                f"evaluation-job-{job_id}.json",
                {
                    "version": 1,
                    "runtime_sha256": digest({"inert": job_id}),
                    "budget_sha256": self.settings["budget"]["sha256"],
                    "job": self.settings["job"] | {"id": job_id},
                },
            )
        with self.assertRaisesRegex(ValueError, "budget exhausted"):
            self.execute()
        (self.course / "state/evaluation-job-100.json").unlink()
        (self.course / "state/evaluation-job-101.json").unlink()
        import fcntl

        with (self.course / "state/evaluation.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                self.execute()
            with self.assertRaises(BlockingIOError):
                runtime.check_reservations(self.root)
        self.assertEqual(self.models, [])

    def retain_predecessor(self, job_id="100"):
        state = self.course / "state"
        path = state / f"evaluation-job-{job_id}.json"
        saved = record(
            state,
            path.name,
            {
                "version": 1,
                "runtime_sha256": digest("earlier runtime"),
                "budget_sha256": digest("earlier approved budget"),
                "job": self.settings["job"] | {"id": job_id},
            },
        )
        (state / "evaluation.lock").touch()
        return path, {
            "version": 1,
            "evidence_type": "evaluation_reservation_accounting",
            "approved": True,
            "job_id": job_id,
            "reservation_sha256": saved["sha256"],
            "scheduler_accounting_sha256": digest("retained inert accounting"),
            "terminal_state": "COMPLETED",
            "exit_code": "0:0",
            "elapsed_seconds": 384,
            "reserved_gpu_seconds": 3600,
        }

    def successor_budget(self, receipts, *, prior=0, cap=7200, bind=True):
        refs = [
            record(self.root, f"records/compute/predecessor-{index}.json", receipt)
            for index, receipt in enumerate(receipts)
        ]
        path = self.settings["budget"]["path"]
        value, _ = read_record(self.root, path)
        budget = record(
            self.root,
            path,
            value
            | {
                "version": 2,
                "prior_gpu_seconds": prior,
                "total_gpu_seconds": cap,
                "predecessor_accounting": refs,
            },
        )
        authority_path = f"{self.gate}/generation-authorization.json"
        authority, _ = read_record(self.root, authority_path)
        authority["evidence"] = (
            [
                ref
                for ref in authority["evidence"]
                if ref["path"] != path and not ref["path"].startswith("records/compute/predecessor-")
            ]
            + [budget]
            + (refs if bind else [])
        )
        record(self.root, authority_path, authority)
        self.settings["budget"] = budget
        self.rebind()

    def test_successor_counts_exact_terminal_predecessor_once_and_retains_bytes(self):
        self.startup()
        old, receipt = self.retain_predecessor()
        frozen = old.read_bytes()
        self.successor_budget([receipt])
        summary = runtime.check_reservations(self.root)
        self.assertEqual(
            {k: v for k, v in summary.items() if k != "runtime_sha256"},
            {
                "prior_gpu_seconds": 0,
                "retained_gpu_seconds": 3600,
                "proposed_gpu_seconds": 3600,
                "total_gpu_seconds": 7200,
            },
        )
        self.observer.assert_not_called()
        self.assertFalse((self.root / runtime.BINDING).exists())
        self.assertEqual(list(old.parent.glob("evaluation-job-*.json")), [old])
        self.assertEqual(self.execute()["infrastructure_errors"], 0)
        self.assertEqual(old.read_bytes(), frozen)
        self.assertTrue((old.parent / "evaluation-job-123.json").is_file())
        with self.assertRaisesRegex(ValueError, "already bound"):
            runtime.check_reservations(self.root)
        with self.assertRaisesRegex(ValueError, "already bound"):
            self.execute()

    def test_successor_requires_independent_terminal_and_unique_accounting(self):
        self.startup()
        old, receipt = self.retain_predecessor()
        for refs, bind, error in (
            ([receipt], False, "separately bind"),
            ([receipt, receipt], True, "duplicate predecessor"),
            ([receipt | {"terminal_state": "RUNNING"}], True, "approved terminal"),
            ([receipt | {"approved": False}], True, "approved terminal"),
            ([receipt | {"reserved_gpu_seconds": 3599}], True, "differs from the retained"),
            ([receipt | {"reservation_sha256": digest("other bytes")}], True, "differs from the retained"),
        ):
            with self.subTest(error=error, refs=refs, bind=bind):
                self.successor_budget(refs, bind=bind)
                with self.assertRaisesRegex(ValueError, error):
                    runtime.check_reservations(self.root)
                with self.assertRaisesRegex(ValueError, error):
                    self.execute()
        self.observer.assert_not_called()
        self.assertEqual(list(old.parent.glob("evaluation-job-*.json")), [old])
        self.assertFalse((self.root / runtime.BINDING).exists())

    def test_successor_refuses_missing_extra_and_over_budget_reservations(self):
        self.startup()
        old, receipt = self.retain_predecessor()
        self.successor_budget([receipt])
        extra, _ = self.retain_predecessor("101")
        with self.assertRaisesRegex(ValueError, "requires lead reconciliation"):
            self.execute()
        extra.unlink()
        original = old.read_bytes()
        old.unlink()
        with self.assertRaisesRegex(ValueError, "approved predecessor is missing"):
            self.execute()
        old.write_bytes(original)
        for prior, cap in ((0, 7199), (3600, 7200)):
            self.successor_budget([receipt], prior=prior, cap=cap)
            with self.assertRaisesRegex(ValueError, "budget exhausted"):
                runtime.check_reservations(self.root)
            with self.assertRaisesRegex(ValueError, "budget exhausted"):
                self.execute()
        self.observer.assert_not_called()
        self.assertEqual(list(old.parent.glob("evaluation-job-*.json")), [old])
        self.assertFalse((self.root / runtime.BINDING).exists())

    def test_successor_rechecks_budget_bytes_at_use_time(self):
        self.startup()
        old, receipt = self.retain_predecessor()
        self.successor_budget([receipt])
        admit = runtime.admitted_runtime
        budget_path = self.root / self.settings["budget"]["path"]
        frozen = budget_path.read_bytes()

        def after_admission(root, **options):
            result = admit(root, **options)
            budget_path.write_bytes(frozen + b"\n")
            return result

        with patch.object(runtime, "admitted_runtime", side_effect=after_admission):
            for action in (runtime.check_reservations, runtime.execute):
                budget_path.write_bytes(frozen)
                with self.assertRaisesRegex(ValueError, "reviewed budget changed before"):
                    action(self.root)
        self.observer.assert_not_called()
        self.assertEqual(list(old.parent.glob("evaluation-job-*.json")), [old])
        self.assertFalse((self.root / runtime.BINDING).exists())

    def test_reservation_metadata_check_refuses_panel_before_authorizing_reuse(self):
        self.startup()
        record(self.root, runtime.RUNTIME, self.settings | {"route": "secondary"})
        with patch.object(
            runtime, "authorize_secondary", side_effect=AssertionError("panel data read")
        ) as gate:
            with self.assertRaisesRegex(ValueError, "limited to primary and second-model"):
                runtime.check_reservations(self.root)
        gate.assert_not_called()

    def test_checkpoint_bytes_upstream_index_and_symlinks_are_verified(self):
        self.activate()
        checkpoint = self.settings["checkpoint"]
        model = self.manifest["model"]
        self.assertEqual(runtime.verify_checkpoint(checkpoint, model), Path(checkpoint["snapshot"]))
        shard = Path(checkpoint["snapshot"]) / "model-1.safetensors"
        raw = shard.read_bytes()
        shard.write_bytes(b"x" * len(raw))
        with self.assertRaisesRegex(ValueError, "content/upstream"):
            runtime.verify_checkpoint(checkpoint, model)
        shard.write_bytes(raw)
        altered = deepcopy(checkpoint)
        altered["files"][shard.name]["upstream_oid"] = "other"
        with self.assertRaisesRegex(ValueError, "content/upstream"):
            runtime.verify_checkpoint(altered, model)
        target = shard.with_suffix(".retained")
        shard.rename(target)
        shard.symlink_to(target)
        altered["files"] = checkpoint["files"] | {target.name: checkpoint["files"][shard.name]}
        with self.assertRaises(ValueError):
            runtime.verify_checkpoint(altered, model)

    def test_checkpoint_atime_only_change_is_accepted_but_content_change_is_refused(self):
        self.activate()
        checkpoint = self.settings["checkpoint"]
        original = runtime.os.fstat

        def atime_only(fd):
            observed = original(fd)
            values = list(observed)
            values[7] += 100
            # Preserve ns fields: os.stat_result cannot construct these from its
            # tuple alone. Simulate the ordinary relatime effect on fstat only.
            return os.stat_result(
                values,
                {
                    "st_atime_ns": observed.st_atime_ns + 100_000_000_000,
                    "st_mtime_ns": observed.st_mtime_ns,
                    "st_ctime_ns": observed.st_ctime_ns,
                },
            )

        with patch.object(runtime.os, "fstat", side_effect=atime_only):
            self.assertEqual(
                runtime.verify_checkpoint(checkpoint, self.manifest["model"]), Path(checkpoint["snapshot"])
            )

        changed = False

        def change_content(fd):
            nonlocal changed
            if not changed:
                changed = True
                path = Path(checkpoint["snapshot"]) / "config.json"
                data = path.read_bytes()
                path.write_bytes(b"x" * len(data))
            return original(fd)

        with patch.object(runtime.os, "fstat", side_effect=change_content):
            with self.assertRaisesRegex(ValueError, "changed before hashing"):
                runtime.verify_checkpoint(checkpoint, self.manifest["model"])


if __name__ == "__main__":
    unittest.main()
