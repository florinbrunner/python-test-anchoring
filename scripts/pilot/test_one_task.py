"""Trusted inert pilot-boundary tests; no model import, download, GPU or suite execution."""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from scripts.pilot import one_task
from src.test_anchoring.inference.manifest import canonical

ROOT = Path(__file__).resolve().parents[2]


class InertTokenizer:
    """Synthetic four-byte tokens; no evidence about actual tokenizer feasibility."""

    chat_template = "inert tokenizer; no model assets"

    def apply_chat_template(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        return canonical(messages).decode()

    def encode(self, value: str, **kwargs: Any) -> list[int]:
        raw = value.encode()
        return [int.from_bytes(raw[i : i + 4], "big") for i in range(0, len(raw), 4)]


class OneTaskTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.revision = json.loads((ROOT / "config/models.json").read_text())["approved_models"][
            one_task.MODEL
        ]
        self.upstream = {"id": one_task.MODEL, "sha": self.revision, "siblings": []}
        for name in sorted(
            one_task.pilot.FILES | {f"model-{i:05d}-of-00004.safetensors" for i in range(1, 5)}
        ):
            row: dict[str, Any] = {"rfilename": name, "blobId": "a" * 40, "size": 20}
            if name.endswith("safetensors"):
                row["lfs"] = {"sha256": "b" * 64, "size": 20}
            self.upstream["siblings"].append(row)
        self.metadata = self.root / "upstream.json"
        self.metadata.write_text(json.dumps(self.upstream))
        pins = dict(
            re.findall(
                r"^([A-Za-z0-9_.-]+)==([^\s]+)",
                (ROOT / "requirements/inference.txt").read_text(),
                re.M,
            )
        )
        pins = {re.sub(r"[-_.]+", "-", k).lower(): v for k, v in pins.items()}
        self.environment = self.root / "environment.json"
        self.environment.write_text(
            json.dumps(
                {
                    "version": 1,
                    "python": "3.11.9",
                    "platform": "Linux",
                    "machine": "x86_64",
                    "glibc": "2.34",
                    "prefix": "/home/hice1/fbrunner3/python-test-anchoring/setup-fixture/inference",
                    "lock_sha256": one_task.sha_file(ROOT / "requirements/inference.txt"),
                    "packages": pins,
                }
            )
        )

    def prepare(self, name: str = "inputs") -> dict[str, Any]:
        return one_task.prepare(ROOT, self.metadata, self.environment, self.root / name)

    def test_default_human_gate_public_export_and_six_frozen_requests(self) -> None:
        inputs = self.prepare()
        self.assertEqual(
            [(r["condition"], r["bundle"]["task_id"]) for r in inputs["bundles"]],
            [("A", "Mbpp/4"), ("B", "Mbpp/4")],
        )
        remote = json.dumps(inputs)
        for forbidden in ('"reference"', '"witness"', '"expected"', '"provenance"', '"evaluator"'):
            self.assertNotIn(forbidden, remote)
        manifest = one_task.freeze_requests(inputs, InertTokenizer())
        self.assertEqual(
            [(r["condition"], r["seed"]) for r in manifest["requests"]],
            [(c, seed) for c in ("A", "B") for seed in (11, 22, 33)],
        )
        self.assertEqual(one_task.freeze_requests(inputs, InertTokenizer()), manifest)
        # Public export must never use preparation=True to bypass missing human reviews.
        from src.test_anchoring.data.contracts import DataTask

        raw = json.loads((ROOT / "records/curation/mbpp-4-development.json").read_text())
        raw["reviews"] = []
        with patch("src.test_anchoring.data.contracts.load_task", return_value=DataTask(raw)):
            with self.assertRaisesRegex(ValueError, "Two human"):
                self.prepare("unapproved")
        self.assertFalse((self.root / "unapproved").exists())
        inputs["bundles"][1]["condition"] = "D"
        with self.assertRaises(ValueError):
            one_task.freeze_requests(inputs, InertTokenizer())

    def test_future_preparation_selects_approved_shared_record(self) -> None:
        inputs = self.prepare()
        shared = ROOT / "prompts/standard-v1.json"
        self.assertEqual(
            "sha256:" + one_task.sha_file(shared),
            "sha256:d431d2bf1de8f50ca0ec8b8e5d517f08e24e742d39fa2857b4710159d7b7787d",
        )
        self.assertEqual(inputs["instructions"], json.loads(shared.read_bytes()))
        stored = json.loads((self.root / "inputs/inputs.json").read_bytes())
        self.assertEqual(stored, inputs)
        manifest = one_task.freeze_requests(stored, InertTokenizer())
        self.assertTrue(
            all(r["messages"][0]["content"] == inputs["instructions"]["base"] for r in manifest["requests"])
        )
        self.assertIn("no new run or evaluation authorization", stored["approval"])

    def test_historical_frozen_instructions_do_not_read_current_prompt(self) -> None:
        inputs = self.prepare()
        historical = json.loads((ROOT / "config/inference/prompt-contract.json").read_bytes())
        inputs["instructions"] = historical
        retained = canonical(inputs)
        with (
            patch.object(Path, "read_text", side_effect=AssertionError("Do not reload active prompts")),
            patch.object(Path, "read_bytes", side_effect=AssertionError("Do not reload active prompts")),
        ):
            manifest = one_task.freeze_requests(inputs, InertTokenizer())
            self.assertEqual(one_task.freeze_requests(inputs, InertTokenizer()), manifest)
        self.assertEqual(canonical(inputs), retained)
        self.assertTrue(all(r["messages"][0]["content"] == historical["base"] for r in manifest["requests"]))

    def test_upstream_identity_size_and_completeness_are_not_guessed(self) -> None:
        self.assertEqual(len(one_task.upstream_files(self.upstream, self.revision)), 10)
        self.upstream["sha"] = "0" * 40
        with self.assertRaises(ValueError):
            one_task.upstream_files(self.upstream, self.revision)
        self.upstream["sha"] = self.revision
        self.upstream["siblings"].pop()
        with self.assertRaises(ValueError):
            one_task.upstream_files(self.upstream, self.revision)

    def test_checkpoint_bytes_checked_against_independent_git_and_lfs_objects(self) -> None:
        cache = self.root / "cache"
        snapshot = cache / "snapshots" / self.revision
        blobs = cache / "blobs"
        snapshot.mkdir(parents=True)
        blobs.mkdir()
        expected: dict[str, dict[str, Any]] = {}
        for name in sorted(
            one_task.pilot.FILES | {f"model-{i:05d}-of-00004.safetensors" for i in range(1, 5)}
        ):
            content = (name + "\n").encode()
            if name == "model.safetensors.index.json":
                content = json.dumps(
                    {"weight_map": {str(i): f"model-{i:05d}-of-00004.safetensors" for i in range(1, 5)}}
                ).encode()
            kind = "lfs" if name.endswith("safetensors") else "git"
            oid = (
                hashlib.sha256(content).hexdigest()
                if kind == "lfs"
                else hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest()
            )
            (blobs / oid).write_bytes(content)
            (snapshot / name).symlink_to(blobs / oid)
            expected[name] = {"bytes": len(content), "kind": kind, "upstream_oid": oid}
        inputs = {
            "snapshot": str(snapshot),
            "revision": self.revision,
            "upstream_revision_url": f"https://huggingface.co/{one_task.MODEL}/tree/{self.revision}",
            "upstream_files": expected,
        }
        with patch.object(one_task, "CACHE", cache):
            self.assertEqual(len(one_task.checkpoint(inputs)["files"]), 10)
            name = "model-00001-of-00004.safetensors"
            (blobs / expected[name]["upstream_oid"]).write_bytes(b"foreign bytes")
            with self.assertRaises(ValueError):
                one_task.checkpoint(inputs)

    def test_repeated_preparation_cannot_overwrite_inputs(self) -> None:
        self.prepare()
        retained = (self.root / "inputs/inputs.json").read_bytes()
        with self.assertRaises(FileExistsError):
            self.prepare()
        self.assertEqual((self.root / "inputs/inputs.json").read_bytes(), retained)

    def test_resource_refusal_precedes_runtime_import_and_keeps_failure(self) -> None:
        inputs = self.prepare()
        source = self.root / "checkout"
        source.mkdir()
        (source / "config").mkdir()
        (source / "config/models.json").write_bytes((ROOT / "config/models.json").read_bytes())
        (source / "SOURCE_COMMIT").write_text("a" * 40 + "\n")
        observed = (
            f"JobId=123 JobName={inputs['run_id']} UserId=fbrunner3(3030262) "
            "Account=coc QOS=coc-ice Partition=coc-gpu NumNodes=1 NumCPUs=4 "
            "NumTasks=1 Requeue=0 Restarts=0 JobState=RUNNING TimeLimit=01:00:00 "
            "RunTime=00:00:01 AllocTRES=cpu=4,mem=32G,node=1,gres/gpu=1,gres/gpu:a100=1"
        )
        with (
            patch.object(one_task.pilot, "COURSE", self.root),
            patch.dict("os.environ", {"SLURM_JOB_ID": "123", "SLURM_CLUSTER_NAME": "ice-slurm"}),
            patch.object(one_task.pilot, "observe_job", return_value=observed),
            patch.object(one_task, "device_check") as device,
            patch.object(one_task.pilot, "execute") as execute,
        ):
            one_task.reserve_launch(source, self.root / "inputs")
            with self.assertRaisesRegex(ValueError, "resources"):
                one_task.run(source, self.root / "inputs")
        device.assert_not_called()
        execute.assert_not_called()
        outcome = json.loads((source / "records/pilot/pilot-outcome.json").read_text())
        self.assertEqual(outcome["status"], "incomplete")
        self.assertEqual(outcome["expected_requests"], 6)
        self.assertFalse(outcome["automatic_retry"])
        self.assertFalse((self.root / "state/pilot-allocation.json").exists())

    def test_budget_intent_precedes_cuda_and_existing_driver_allocation(self) -> None:
        inputs = self.prepare()
        source = self.root / "checkout"
        source.mkdir()
        (source / "config").mkdir()
        for name in ("models.json", "research.json"):
            (source / "config" / name).write_bytes((ROOT / "config" / name).read_bytes())
        (source / "SOURCE_COMMIT").write_text("a" * 40 + "\n")
        installed = self.root / "installed"
        installed.mkdir()
        env = json.loads(self.environment.read_text())
        env["prefix"] = str(installed / "inference")
        raw = canonical(env)
        (installed / "environment.json").write_bytes(raw)
        (self.root / "inputs/environment.json").write_bytes(raw)
        inputs["environment_sha256"] = hashlib.sha256(raw).hexdigest()
        inputs["environment_source"] = str(installed / "environment.json")
        (self.root / "inputs/inputs.json").write_bytes(canonical(inputs))
        observed = (
            f"JobId=123 JobName={inputs['run_id']} UserId=fbrunner3(3030262) "
            "Account=coc QOS=coc-ice Partition=coc-gpu NumNodes=1 NumCPUs=8 "
            "NumTasks=1 Requeue=0 Restarts=0 JobState=RUNNING TimeLimit=01:00:00 "
            "RunTime=00:00:01 AllocTRES=cpu=8,mem=32G,node=1,gres/gpu=1,gres/gpu:a100=1"
        )
        order: list[str] = []

        def verified_environment(*args: Any) -> None:
            order.append("environment")

        def device() -> dict[str, Any]:
            self.assertEqual(order, ["environment"])
            order.append("cuda")
            return {"bf16_kernel_completed": True}

        def execute(path: Path) -> list[dict[str, Any]]:
            reservation = json.loads((self.root / "state/pilot-allocation.json").read_text())
            self.assertEqual(reservation["job"]["id"], "123")
            self.assertEqual(reservation["budget"]["reserved_gpu_seconds"], 3600)
            return [{"status": "completed"} for _ in range(6)]

        with (
            patch.object(one_task.pilot, "COURSE", self.root),
            patch.dict("os.environ", {"SLURM_JOB_ID": "123", "SLURM_CLUSTER_NAME": "ice-slurm"}),
            patch.object(one_task.sys, "prefix", env["prefix"]),
            patch.object(one_task.pilot, "observe_job", return_value=observed),
            patch.object(one_task.pilot, "verify_environment", side_effect=verified_environment),
            patch.object(one_task, "checkpoint", return_value={"fixture": True}),
            patch.object(one_task, "device_check", side_effect=device),
            patch.object(
                one_task.importlib,
                "import_module",
                return_value=SimpleNamespace(
                    AutoTokenizer=SimpleNamespace(from_pretrained=lambda *a, **k: InertTokenizer())
                ),
            ),
            patch.object(one_task.pilot, "execute", side_effect=execute),
        ):
            intent = one_task.reserve_launch(source, self.root / "inputs")
            self.assertEqual(intent["reserved_gpu_seconds"], 3600)
            with self.assertRaises(FileExistsError):
                one_task.reserve_launch(source, self.root / "inputs")
            self.assertEqual(one_task.run(source, self.root / "inputs")["completed_requests"], 6)
            authority = json.loads((source / "records/pilot/generation-authorization.json").read_text())
            self.assertEqual(len(authority["evidence"]), 3)
            self.assertTrue((self.root / "state/pilot-launch-intent.json").exists())

    def continuation_fixture(self) -> tuple[Path, dict[str, Any], dict[str, Any]]:
        """Small explicitly inert reports exercise admission, never real checkpoint proof."""
        inputs = self.prepare()
        source = self.root / "continuation-source"
        source.mkdir()
        (source / "config").mkdir()
        for name in ("models.json", "research.json"):
            (source / "config" / name).write_bytes((ROOT / "config" / name).read_bytes())
        (source / "SOURCE_COMMIT").write_text("a" * 40 + "\n")
        installed = self.root / "installed"
        installed.mkdir()
        env = json.loads(self.environment.read_text())
        env["prefix"] = str(installed / "inference")
        raw = canonical(env)
        (installed / "environment.json").write_bytes(raw)
        (self.root / "inputs/environment.json").write_bytes(raw)
        inputs["environment_sha256"] = hashlib.sha256(raw).hexdigest()
        inputs["environment_source"] = str(installed / "environment.json")
        (self.root / "inputs/inputs.json").write_bytes(canonical(inputs))
        old_root = self.root / "old-source"
        (old_root / "logs").mkdir(parents=True)
        (old_root / "records/pilot").mkdir(parents=True)
        (old_root / "SOURCE_COMMIT").write_text("b" * 40 + "\n")
        (old_root / "logs/accounting.txt").write_text("inert final failed-job accounting\n")
        old = one_task.launch_intent(old_root, self.root / "inputs", inputs)
        state = self.root / "state"
        state.mkdir()
        (state / "pilot-launch-intent.json").write_bytes(canonical(old))
        report = {
            "evidence_type": "read_only_cpu_checkpoint_content_verification",
            "failed_job": "6996949;ice-slurm",
            "run_id": inputs["run_id"],
            "snapshot": inputs["snapshot"],
            "inputs_sha256": one_task.sha_file(self.root / "inputs/inputs.json"),
            "upstream_metadata_sha256": inputs["upstream_metadata_sha256"],
            "snapshot_entries": {"names": sorted(inputs["upstream_files"])},
            "prior_gpu_seconds": 2,
            "total_gpu_budget_seconds": 3600,
            "unallocated_gpu_budget_seconds": 3598,
            "pilot_retry_submitted": False,
            "files": [
                dict(
                    name=name,
                    expected=expected,
                    hash_status="complete",
                    is_symlink=True,
                    regular_file=True,
                    size_matches=True,
                    stable=True,
                    content_oid_matches=True,
                    bytes_hashed=expected["bytes"],
                    **{"sha256" if expected["kind"] == "lfs" else "git_blob_sha1": expected["upstream_oid"]},
                )
                for name, expected in inputs["upstream_files"].items()
            ],
        }
        (self.root / "inert-report.json").write_bytes(canonical(report))
        prior = json.loads((ROOT / one_task.PRIOR_ATTEMPT).read_text())
        prior.update(
            original_source={
                "checkout": old["checkout"],
                "run_id": old["run_id"],
                "commit_identity": "git:" + old["source_commit"],
                "inputs_identity": "sha256:" + old["inputs_sha256"],
                "environment_identity": "sha256:" + old["environment_sha256"],
            },
            original_launch_intent_identity="sha256:" + one_task.sha_file(state / "pilot-launch-intent.json"),
            accounting={
                "path": "old-source/logs/accounting.txt",
                "identity": "sha256:" + one_task.sha_file(old_root / "logs/accounting.txt"),
            },
            cpu_checkpoint_report={
                "path": "inert-report.json",
                "identity": "sha256:" + one_task.sha_file(self.root / "inert-report.json"),
            },
            status="Inert regression fixture, not PACE evidence",
        )
        (old_root / "records/pilot/pilot-outcome.json").write_bytes(canonical(prior["outcome"]))
        (source / "records/pilot").mkdir(parents=True)
        (source / one_task.PRIOR_ATTEMPT).write_bytes(canonical(prior))
        return source, inputs, prior

    def test_one_continuation_preserves_old_intent_and_rejects_missing_or_changed_proof(self) -> None:
        source, inputs, prior = self.continuation_fixture()
        old_raw = (self.root / "state/pilot-launch-intent.json").read_bytes()
        with patch.object(one_task.pilot, "COURSE", self.root):
            prior["cpu_checkpoint_report"] = None
            (source / one_task.PRIOR_ATTEMPT).write_bytes(canonical(prior))
            with self.assertRaisesRegex(ValueError, "Actual successful CPU"):
                one_task.reserve_launch(source, self.root / "inputs", continuation=True)
            self.assertFalse((self.root / "state/pilot-continuation-intent.json").exists())
            prior["cpu_checkpoint_report"] = {
                "path": "inert-report.json",
                "identity": "sha256:" + one_task.sha_file(self.root / "inert-report.json"),
            }
            (source / one_task.PRIOR_ATTEMPT).write_bytes(canonical(prior))
            intent = one_task.reserve_launch(source, self.root / "inputs", continuation=True)
            self.assertEqual((intent["prior_gpu_seconds"], intent["reserved_gpu_seconds"]), (2, 3540))
            with self.assertRaises(FileExistsError):
                one_task.reserve_launch(source, self.root / "inputs", continuation=True)
            self.assertEqual((self.root / "state/pilot-launch-intent.json").read_bytes(), old_raw)
            inputs["bundles"][0]["condition"] = "D"
            (self.root / "inputs/inputs.json").write_bytes(canonical(inputs))
            with patch.object(one_task, "device_check") as device:
                with self.assertRaisesRegex(ValueError, "unchanged public inputs"):
                    one_task.run(source, self.root / "inputs", continuation=True)
            device.assert_not_called()

    def test_continuation_rejects_incomplete_content_and_changed_prior_accounting(self) -> None:
        source, inputs, prior = self.continuation_fixture()
        report = json.loads((self.root / "inert-report.json").read_text())
        report["files"][0]["content_oid_matches"] = False
        (self.root / "inert-report.json").write_bytes(canonical(report))
        prior["cpu_checkpoint_report"]["identity"] = "sha256:" + one_task.sha_file(
            self.root / "inert-report.json"
        )
        (source / one_task.PRIOR_ATTEMPT).write_bytes(canonical(prior))
        with patch.object(one_task.pilot, "COURSE", self.root):
            with self.assertRaisesRegex(ValueError, "content verification failed"):
                one_task.reserve_launch(source, self.root / "inputs", continuation=True)
            (self.root / "old-source/logs/accounting.txt").write_text("changed accounting\n")
            with self.assertRaisesRegex(ValueError, "accounting changed"):
                one_task.reserve_launch(source, self.root / "inputs", continuation=True)

    def test_changed_prior_after_reservation_fails_before_cuda(self) -> None:
        source, inputs, prior = self.continuation_fixture()
        with patch.object(one_task.pilot, "COURSE", self.root):
            one_task.reserve_launch(source, self.root / "inputs", continuation=True)
            prior["attempted_requests"] = 1
            (source / one_task.PRIOR_ATTEMPT).write_bytes(canonical(prior))
            with patch.object(one_task, "device_check") as device:
                with self.assertRaisesRegex(ValueError, "zero-request failure"):
                    one_task.run(source, self.root / "inputs", continuation=True)
            device.assert_not_called()
            self.assertFalse((self.root / "state/pilot-allocation.json").exists())

    def test_continuation_carries_prior_usage_and_retains_all_six_requests(self) -> None:
        source, inputs, prior = self.continuation_fixture()
        observed = (
            f"JobId=456 JobName={inputs['run_id']} UserId=fbrunner3(3030262) "
            "Account=coc QOS=coc-ice Partition=coc-gpu NumNodes=1 NumCPUs=8 "
            "NumTasks=1 Requeue=0 Restarts=0 JobState=RUNNING TimeLimit=00:59:00 "
            "RunTime=00:00:01 AllocTRES=cpu=8,mem=32G,node=1,gres/gpu=1,gres/gpu:a100=1"
        )
        frozen = one_task.freeze_requests(inputs, InertTokenizer())

        def execute(path: Path) -> list[dict[str, Any]]:
            runtime = json.loads((source / "records/pilot/runtime-authorization.json").read_text())
            self.assertEqual(
                runtime["budget"],
                {"total_gpu_seconds": 3600, "prior_gpu_seconds": 2, "reserved_gpu_seconds": 3540},
            )
            self.assertEqual(runtime["job"]["seconds"], 3540)
            self.assertEqual(
                json.loads((source / "records/pilot/generation-manifest.json").read_text()), frozen
            )
            return [{"status": "completed"} for _ in range(6)]

        with (
            patch.object(one_task.pilot, "COURSE", self.root),
            patch.dict("os.environ", {"SLURM_JOB_ID": "456", "SLURM_CLUSTER_NAME": "ice-slurm"}),
            patch.object(
                one_task.sys,
                "prefix",
                json.loads((self.root / "installed/environment.json").read_text())["prefix"],
            ),
            patch.object(one_task.pilot, "observe_job", return_value=observed),
            patch.object(one_task.pilot, "verify_environment"),
            patch.object(one_task, "checkpoint", return_value={"fixture": True}),
            patch.object(one_task, "device_check", return_value={"fixture": True}),
            patch.object(
                one_task.importlib,
                "import_module",
                return_value=SimpleNamespace(
                    AutoTokenizer=SimpleNamespace(from_pretrained=lambda *a, **k: InertTokenizer())
                ),
            ),
            patch.object(one_task.pilot, "execute", side_effect=execute),
        ):
            one_task.reserve_launch(source, self.root / "inputs", continuation=True)
            self.assertEqual(
                one_task.run(source, self.root / "inputs", continuation=True)["completed_requests"], 6
            )
        authority = json.loads((source / "records/pilot/generation-authorization.json").read_text())
        self.assertIn(
            {"path": one_task.PRIOR_ATTEMPT, "sha256": one_task.sha_file(source / one_task.PRIOR_ATTEMPT)},
            authority["evidence"],
        )


class ProspectivePackageTests(OneTaskTests):
    def test_committed_package_is_reproducible_and_inactive(self) -> None:
        import subprocess

        from scripts.pilot import followup

        source = self.root / "repository"
        source.mkdir()
        for name in (*followup.ENVELOPE_MEMBERS, "records/curation/mbpp-4-development.json"):
            target = source / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ROOT / name).read_bytes())
        subprocess.run(["git", "init", "-q", str(source)], check=True)
        subprocess.run(["git", "add", "."], cwd=source, check=True)
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Inert fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "commit",
                "-qm",
                "fixture",
            ],
            cwd=source,
            check=True,
        )
        run_id = "team18-pilot-0123456789ab"
        manifests = [
            followup.prepare_package(
                source,
                self.metadata,
                self.environment,
                self.root / name,
                response_envelope=True,
                run_id=run_id,
            )
            for name in ("first", "second")
        ]
        self.assertEqual(manifests[0], manifests[1])
        self.assertEqual(
            (self.root / "first/source.tar.gz").read_bytes(),
            (self.root / "second/source.tar.gz").read_bytes(),
        )
        staged = self.root / "first/source"
        self.assertFalse((staged / followup.APPROVAL).exists())
        self.assertFalse((staged / "records/pilot/response-policy.json").exists())
        self.assertFalse(manifests[0]["scope"]["approved"])
        self.assertEqual(manifests[0]["scope"]["response_policy"], followup.response_policy())
        with self.assertRaises(FileExistsError):
            followup.prepare_package(
                source,
                self.metadata,
                self.environment,
                self.root / "first",
                response_envelope=True,
                run_id=run_id,
            )


if __name__ == "__main__":
    unittest.main()
