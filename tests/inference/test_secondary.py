from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from typing import Any
from unittest.mock import Mock

from src.test_anchoring.inference import make_manifest, run_shard
from src.test_anchoring.inference.adapter import BackendOutput, authorize
from src.test_anchoring.inference.manifest import canonical, digest, validate_manifest
from src.test_anchoring.inference.response_envelope import POLICY, PROPOSAL
from src.test_anchoring.inference.secondary import (
    GATE,
    HUMAN_APPROVAL_PATH,
    INDEX_PATH,
    METHOD,
    PRIMARY_AUTHORIZATION,
    PRIMARY_EXCLUSION_PATH,
    _preparation,
    authorize_secondary,
    make_secondary_manifest,
    run_secondary_shard,
    validate_secondary_manifest,
)
from tests.inference.test_inference import FakeBackend, activate_fixture, fixtures, record


class ChunkTokenizer:
    """Synthetic chunk IDs; no evidence about actual tokenizer feasibility."""

    def __init__(self):
        self.calls = 0

    def render(self, messages):
        self.calls += 1
        return canonical(messages).decode()

    def encode(self, text):
        self.calls += 1
        raw = text.encode()
        return [int.from_bytes(raw[i : i + 4], "big") for i in range(0, len(raw), 4)]


def panel_fixture():
    args = fixtures(purpose="evaluation")
    panel = []
    bundles = []
    for category in range(4):
        for rank in range(3):
            public = deepcopy(args["bundles"][0]["bundle"])
            public["task_id"] = f"inert-{category}-{rank}"
            material = digest({"inert": public["task_id"]})
            panel.append(
                {
                    "public": public,
                    "contexts": {
                        "B1": ["bbbb"],
                        "U1": ["uuuu"],
                        "N1": ["nnnn"],
                        "B2-context": ["bbbb", "cccc"],
                        "U2": ["uuuu", "vvvv"],
                        "N2": ["nnnn", "mmmm"],
                    },
                    "category_index": category,
                    "category_rank": rank,
                    "material_sha256": material,
                }
            )
            for condition in ("A", "B"):
                bundle = deepcopy(public)
                if condition == "B":
                    bundle["implementation"] = "bbbb"
                bundles.append({"condition": condition, "material_sha256": material, "bundle": bundle})
    args.update(
        bundles=bundles, instructions=_preparation().instructions(), tokenizer=ChunkTokenizer(), shard_size=72
    )
    primary = make_manifest(**args)
    secondary_args = {
        "run_id": "inert-secondary",
        "model": args["model"],
        "panel": panel,
        "tokenizer": ChunkTokenizer(),
        "primary_manifest": primary,
        "primary_manifest_file_sha256": digest(primary),
        "shard_size": 252,
    }
    return primary, secondary_args


def activate_secondary(root, manifest, primary):
    manifest_ref = record(root, f"{GATE}/generation-manifest.json", manifest)
    primary_approval = json.loads((root / "config/freeze/generation-authorization.json").read_text())
    sources = root / "records/runs/generations" / digest(primary)
    index = {
        "version": 1,
        "secondary_manifest_sha256": digest(manifest),
        "primary_manifest_sha256": digest(primary),
        "receipts": [
            {
                "request_id": r["request_id"],
                "receipt_sha256": hashlib.sha256(
                    (sources / f"{r['ordinal']:08d}" / "receipt.json").read_bytes()
                ).hexdigest(),
            }
            for r in primary["requests"]
        ],
    }
    evidence = deepcopy(primary_approval["evidence"]) + [
        record(
            root,
            f"{GATE}/actual-freeze.json",
            {
                "evidence_type": "secondary_freeze",
                "method_id": METHOD,
                "frozen": True,
                "manifest_sha256": manifest_ref["sha256"],
            },
        ),
        record(root, INDEX_PATH, index),
    ]
    record(
        root,
        f"{GATE}/generation-authorization.json",
        primary_approval
        | {
            "manifest_sha256": manifest_ref["sha256"],
            "evidence": evidence,
        },
    )


def freeze_primary_exclusion(root, primary):
    approval = json.loads((root / PRIMARY_AUTHORIZATION).read_text())
    evidence = record(
        root,
        PRIMARY_EXCLUSION_PATH,
        {
            "version": 1,
            "evidence_type": "primary_panel_reuse_exclusion",
            "run_id": primary["run_id"],
            "manifest_sha256": digest(primary),
        },
    )
    original = record(root, PRIMARY_AUTHORIZATION, approval | {"evidence": [*approval["evidence"], evidence]})
    return evidence | {"run_id": primary["run_id"], "authorization_sha256": original["sha256"]}


def fresh_panel(root):
    primary, args = panel_fixture()
    activate_fixture(root, primary)
    return make_secondary_manifest(
        run_id=args["run_id"],
        model=args["model"],
        panel=args["panel"],
        tokenizer=args["tokenizer"],
        shard_size=3,
        primary_exclusion=freeze_primary_exclusion(root, primary),
    )


def activate_fresh_panel(
    root, manifest, *, extra_evidence=(), include_policy=True, include_human_approval=True
):
    manifest_ref = record(root, f"{GATE}/generation-manifest.json", manifest)
    primary_approval = json.loads((root / PRIMARY_AUTHORIZATION).read_text())
    freeze = record(
        root,
        f"{GATE}/actual-freeze.json",
        {
            "evidence_type": "secondary_freeze",
            "method_id": METHOD,
            "frozen": True,
            "manifest_sha256": manifest_ref["sha256"],
        },
    )
    policy_path = f"{GATE}/response-policy.json"
    if include_policy and not any(ref["path"] == policy_path for ref in extra_evidence):
        extra_evidence = (
            *extra_evidence,
            record(
                root,
                policy_path,
                {
                    "version": 1,
                    "evidence_type": "response_policy_freeze",
                    "policy_id": POLICY,
                    "proposal_sha256": PROPOSAL,
                    "manifest": manifest_ref,
                    "scope": "all_requests_conditions_seeds_models",
                },
            ),
        )
    evidence = [
        ref
        for ref in primary_approval["evidence"]
        if ref["path"] in {"records/compute/fixture.json", PRIMARY_EXCLUSION_PATH}
    ]
    if include_human_approval:
        evidence.append(
            record(
                root,
                HUMAN_APPROVAL_PATH,
                {
                    "version": 1,
                    "evidence_type": "secondary_human_run_approval",
                    "manifest_sha256": manifest_ref["sha256"],
                    "human_validation_complete": True,
                    "run_approved": True,
                },
            )
        )
    return record(
        root,
        f"{GATE}/generation-authorization.json",
        primary_approval
        | {
            "manifest_sha256": manifest_ref["sha256"],
            "evidence": [*evidence, freeze, *extra_evidence],
        },
    )


class FreshSecondaryTests(unittest.TestCase):
    def test_a_and_b1_are_own_attempts_with_no_primary_outputs_or_reuse_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = fresh_panel(root)
            activate_fresh_panel(root, manifest)
            self.assertEqual(len(manifest["requests"]), 252)
            self.assertTrue(all(row["reuse"] is None for row in manifest["requests"]))
            self.assertNotIn("primary_manifest", manifest)
            backend = FakeBackend()
            for shard, condition in enumerate(("A", "B1")):
                receipts = run_secondary_shard(root, shard=shard, backend_factory=lambda _: backend)
                self.assertEqual(
                    [r["request_id"] for r in receipts],
                    [r["request_id"] for r in manifest["requests"] if r["condition"] == condition][:3],
                )
                self.assertEqual([r["status"] for r in receipts], ["completed"] * 3)
            self.assertEqual(len(backend.calls), 6)
            self.assertFalse((root / "records/runs/generations").exists())
            self.assertFalse((root / INDEX_PATH).exists())
            run_secondary_shard(root, shard=0, backend_factory=lambda _: backend)
            self.assertEqual(len(backend.calls), 6)

    def test_fresh_route_refuses_missing_response_policy_before_any_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = fresh_panel(root)
            activate_fresh_panel(root, manifest, include_policy=False)
            backend = FakeBackend()
            with self.assertRaisesRegex(ValueError, "original response policy"):
                run_secondary_shard(root, shard=0, backend_factory=lambda _: backend)
            self.assertEqual(backend.calls, [])
            self.assertFalse((root / "records/runs/secondary-generations").exists())

    def test_fresh_route_requires_separate_human_run_approval_bound_to_this_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = fresh_panel(root)
            auth_ref = activate_fresh_panel(root, manifest, include_human_approval=False)
            authorization = json.loads((root / auth_ref["path"]).read_text())
            self.assertEqual(len(authorization["evidence"]), 4)
            factory = Mock()
            with self.assertRaisesRegex(ValueError, "separate reviewed panel human/run"):
                run_secondary_shard(root, shard=0, backend_factory=factory)
            primary = json.loads((root / PRIMARY_AUTHORIZATION).read_text())
            wrong_approval = record(
                root,
                HUMAN_APPROVAL_PATH,
                {
                    "version": 1,
                    "evidence_type": "secondary_human_run_approval",
                    "manifest_sha256": primary["manifest_sha256"],
                    "human_validation_complete": True,
                    "run_approved": True,
                },
            )
            record(
                root,
                auth_ref["path"],
                authorization
                | {
                    "evidence": [*authorization["evidence"], wrong_approval],
                },
            )
            with self.assertRaisesRegex(ValueError, "exact eligible panel manifest"):
                run_secondary_shard(root, shard=0, backend_factory=factory)
            factory.assert_not_called()
            self.assertFalse((root / "records/runs/secondary-generations").exists())

    def test_fresh_route_refuses_rebound_material_outside_frozen_roster(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = fresh_panel(root)
            _, args = panel_fixture()
            args["panel"][0]["material_sha256"] = digest("different material")
            changed = make_secondary_manifest(
                run_id=manifest["run_id"],
                model=args["model"],
                panel=args["panel"],
                tokenizer=args["tokenizer"],
                primary_exclusion=manifest["primary_exclusion"],
            )
            activate_fresh_panel(root, changed)
            with self.assertRaisesRegex(ValueError, "frozen primary roster"):
                authorize_secondary(root)

    def test_each_comparator_dose_requires_exact_inputs_even_outside_selected_shard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = fresh_panel(root)
            for condition in ("A", "B1"):
                with self.subTest(condition=condition):
                    changed = deepcopy(manifest)
                    request = next(
                        row for row in reversed(changed["requests"]) if row["condition"] == condition
                    )
                    self.assertGreater(request["shard"], 0)
                    # The shape, prompt bytes, token count and manifest hashes all
                    # still pass locally. Only the frozen comparator inputs differ.
                    request["prompt_token_ids"][-1] += 1
                    activate_fresh_panel(root, changed)
                    factory = Mock()
                    with self.assertRaisesRegex(ValueError, "exact prompt/model/settings/seed identity"):
                        run_secondary_shard(root, shard=0, backend_factory=factory)
                    factory.assert_not_called()
                    self.assertFalse((root / "records/runs/secondary-generations").exists())

    def test_fresh_route_refuses_reuse_and_same_run_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = fresh_panel(root)
            for change in ("reuse", "same run"):
                tampered = deepcopy(manifest)
                if change == "reuse":
                    tampered["requests"][0]["reuse"] = {"request_id": "legacy", "ordinal": 0}
                else:
                    tampered["primary_exclusion"]["run_id"] = tampered["run_id"]
                with self.subTest(change=change), self.assertRaises(ValueError):
                    validate_secondary_manifest(tampered)

    def test_fresh_route_requires_original_primary_authorization_to_bind_exclusion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = fresh_panel(root)
            activate_fresh_panel(root, manifest)
            approval = json.loads((root / PRIMARY_AUTHORIZATION).read_text())
            approval["evidence"] = [
                ref for ref in approval["evidence"] if ref["path"] != PRIMARY_EXCLUSION_PATH
            ]
            record(root, PRIMARY_AUTHORIZATION, approval)
            with self.assertRaisesRegex(ValueError, "original primary authorization differs"):
                authorize_secondary(root)


class SecondaryTests(unittest.TestCase):
    base: tempfile.TemporaryDirectory[str]
    base_root: Path
    primary: dict[str, Any]
    args: dict[str, Any]
    manifest: dict[str, Any]

    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.base.cleanup)
        cls.base_root = Path(cls.base.name)
        cls.primary, cls.args = panel_fixture()
        cls.manifest = make_secondary_manifest(**cls.args)
        # Preparation succeeds before even a primary authorization/output exists.
        activate_fixture(cls.base_root, cls.primary)
        backend = FakeBackend()
        backend.behavior = lambda _: BackendOutput("", (), "stop", None)
        run_shard(cls.base_root, purpose="evaluation", shard=0, backend_factory=lambda _: backend)
        activate_secondary(cls.base_root, cls.manifest, cls.primary)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(self.base_root, self.root, dirs_exist_ok=True)
        self.backend = FakeBackend()
        self.factories = []

    def factory(self, model):
        self.factories.append(model)
        return self.backend

    def run_panel(self, shard=0):
        return run_secondary_shard(self.root, shard=shard, backend_factory=self.factory)

    @property
    def output(self):
        return self.root / "records/runs/secondary-generations" / digest(self.manifest)

    @property
    def sources(self):
        return self.root / "records/runs/generations" / digest(self.primary)

    def test_full_panel_exact_reuse_and_immutable_replay(self):
        results = self.run_panel()
        self.assertEqual(len(results), 252)
        reused = [r for r in results if r["status"] == "reused"]
        self.assertEqual(len(reused), 72)
        self.assertEqual(len({r["generation_request_id"] for r in reused}), 72)
        self.assertEqual(len({r["request_id"] for r in results}), 252)
        self.assertEqual(len(self.backend.calls), 180)
        self.assertEqual(len(self.factories), 1)
        self.assertTrue(
            all(r["source_receipt"]["suite_sha256"] == hashlib.sha256(b"").hexdigest() for r in reused)
        )
        self.assertEqual(len(list(self.output.glob("*/attempt.json"))), 180)
        self.assertFalse((self.output / "00000000").exists())
        self.assertEqual(self.run_panel(), results)
        self.assertEqual(len(self.backend.calls), 180)
        self.assertEqual(
            (self.output / "00000006/suite.py").read_bytes(), b"```python\nnot valid Python\n```\n"
        )

    def test_legacy_matching_does_not_override_primary_exclusion(self):
        freeze_primary_exclusion(self.root, self.primary)
        with self.assertRaisesRegex(ValueError, "permanently excluded"):
            self.run_panel()
        self.assertEqual(self.factories, [])
        self.assertFalse(self.output.exists())

    def test_legacy_blocks_exclusion_retained_in_attempt_authority(self):
        attempt_file = self.sources / "00000000/attempt.json"
        attempt = json.loads(attempt_file.read_text())
        attempt["authority"]["evidence"].append({"path": PRIMARY_EXCLUSION_PATH, "sha256": "a" * 64})
        attempt_file.write_bytes(canonical(attempt))
        with self.assertRaisesRegex(ValueError, "permanently excluded"):
            self.run_panel()
        self.assertEqual(self.factories, [])

    def test_missing_late_primary_completion_blocks_every_new_call(self):
        (self.sources / "00000071/receipt.json").unlink()
        with self.assertRaises(ValueError):
            self.run_panel()
        self.assertEqual(self.factories, [])
        self.assertFalse(self.output.exists())

    def test_primary_receipt_raw_attempt_and_suite_tampering_stop_admission(self):
        for name in ("receipt.json", "backend-output.json", "attempt.json", "suite.py"):
            with self.subTest(name=name):
                target = self.sources / "00000071" / name
                old = target.read_bytes()
                if name == "attempt.json":
                    changed = json.loads(old)
                    changed["request"]["seed"] = 999
                    target.write_bytes(canonical(changed))
                else:
                    target.write_bytes(old + b" ")
                with self.assertRaises(ValueError):
                    self.run_panel()
                target.write_bytes(old)
        self.assertEqual(self.factories, [])

    def test_source_infrastructure_failure_is_never_replaced(self):
        target = self.sources / "00000071/receipt.json"
        receipt = json.loads(target.read_text())
        receipt.update(status="infrastructure_error", suite_sha256=None)
        target.write_bytes(canonical(receipt))
        activate_secondary(self.root, self.manifest, self.primary)
        with self.assertRaisesRegex(ValueError, "infrastructure failure"):
            self.run_panel()
        self.assertEqual(self.factories, [])

    def test_reuse_only_shard_constructs_no_backend_and_primary_path_stays_strict(self):
        manifest = make_secondary_manifest(**(self.args | {"shard_size": 3}))
        activate_secondary(self.root, manifest, self.primary)
        # Historical reuse layouts retain source attempts and receipts without
        # necessarily copying the once-reviewed primary authorization file.
        (self.root / PRIMARY_AUTHORIZATION).unlink()
        self.assertEqual(len(self.run_panel()), 3)
        self.assertEqual(self.factories, [])
        with self.assertRaises(ValueError):
            validate_manifest(manifest)
        # Even a separately valid secondary manifest is rejected at the primary gate.
        activate_fixture(self.root, manifest)
        with self.assertRaises(ValueError):
            authorize(self.root, "evaluation")

    def test_secondary_requires_separate_authorization_actual_freeze_and_inventory(self):
        for relative in (f"{GATE}/generation-authorization.json", f"{GATE}/actual-freeze.json", INDEX_PATH):
            with self.subTest(path=relative):
                target = self.root / relative
                saved = target.read_bytes()
                target.unlink()
                with self.assertRaises(ValueError):
                    self.run_panel()
                target.write_bytes(saved)
        self.assertEqual(self.factories, [])

    def test_disabled_evaluation_and_no_go_preflight_fail_even_when_rebound(self):
        for filename, mutate in (
            ("config/research.json", lambda d: d.update(evaluation_enabled=False)),
            ("records/compute/fixture.json", lambda d: d.update(launch_authorized=False)),
        ):
            target = self.root / filename
            original = target.read_bytes()
            value = json.loads(original)
            mutate(value)
            ref = record(self.root, filename, value)
            approval_path = f"{GATE}/generation-authorization.json"
            original_approval = (self.root / approval_path).read_bytes()
            approval = json.loads(original_approval)
            if filename == "config/research.json":
                approval["research_sha256"] = ref["sha256"]
            else:
                approval["evidence"][0] = ref
            record(self.root, approval_path, approval)
            with self.assertRaises(ValueError):
                self.run_panel()
            target.write_bytes(original)
            (self.root / approval_path).write_bytes(original_approval)
        self.assertEqual(self.factories, [])

    def test_registered_second_model_cannot_replace_the_primary_panel_model(self):
        primary = deepcopy(self.primary)
        models = json.loads((self.root / "config/models.json").read_text())["approved_models"]
        model_id = next(name for name in models if name != primary["model"]["id"])
        primary["model"]["id"] = model_id
        primary["model"]["revision"] = models[model_id]
        primary["model"]["tokenizer_revision"] = models[model_id]
        manifest = make_secondary_manifest(
            **(
                self.args
                | {
                    "model": primary["model"],
                    "primary_manifest": primary,
                    "primary_manifest_file_sha256": digest(primary),
                }
            )
        )
        # Rebuild a coherent approved second-model source run and all 72 receipts;
        # only its disagreement with research.primary.model must block admission.
        activate_fixture(self.root, primary)
        run_shard(self.root, purpose="evaluation", shard=0, backend_factory=lambda _: FakeBackend())
        activate_secondary(self.root, manifest, primary)
        with self.assertRaisesRegex(ValueError, "registered primary model"):
            self.run_panel()
        self.assertEqual(self.factories, [])

    def test_every_raw_field_checked_before_tokenization(self):
        args = deepcopy(self.args)
        args["panel"][-1]["public"]["domain"]["witness"] = "private"
        tokenizer = ChunkTokenizer()
        args["tokenizer"] = tokenizer
        with self.assertRaises(ValueError):
            make_secondary_manifest(**args)
        self.assertEqual(tokenizer.calls, 0)

    def test_schedule_and_matching_cannot_be_reduced_or_rewritten(self):
        for change in (
            lambda m: m["requests"].pop(),
            lambda m: m["requests"][0].update(reuse=None),
            lambda m: m["requests"][6].update(reuse={"request_id": "fake", "ordinal": 0}),
            lambda m: m["requests"][6].update(isolated_block_tokens=[2]),
            lambda m: m["requests"][6].update(shard=99),
            lambda m: m["requests"][6].update(seed=22),
            lambda m: m["requests"][6].update(prompt_tokens=0),
            lambda m: m["requests"][6].update(prompt_token_ids=[1] * 4097, prompt_tokens=4097),
            lambda m: m["panel"].pop(),
        ):
            manifest = deepcopy(self.manifest)
            change(manifest)
            with self.assertRaises(ValueError):
                validate_secondary_manifest(manifest)

    def test_reuse_identity_and_unique_source_mapping_checked_at_admission(self):
        for field, value in (("prompt", "other bytes"), ("prompt_token_ids", [1]), ("seed", 22)):
            primary = deepcopy(self.primary)
            primary["requests"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                make_secondary_manifest(**(self.args | {"primary_manifest": primary}))
        manifest = deepcopy(self.manifest)
        manifest["requests"][1]["reuse"] = deepcopy(manifest["requests"][0]["reuse"])
        activate_secondary(self.root, manifest, self.primary)
        with self.assertRaisesRegex(ValueError, "count twice"):
            self.run_panel()
        self.assertEqual(self.factories, [])

    def test_new_failure_and_interrupted_attempts_stop_without_resampling(self):
        def fail(_):
            raise RuntimeError("inert failure")

        self.backend.behavior = fail
        first = self.run_panel()
        self.assertEqual(len(first), 7)
        self.assertEqual(first[-1]["status"], "infrastructure_error")
        self.assertEqual(self.run_panel(), first)
        self.assertEqual(len(self.backend.calls), 1)
        (self.output / "00000006/receipt.json").unlink()
        with self.assertRaises(ValueError):
            self.run_panel()
        self.assertEqual(len(self.backend.calls), 1)

    def test_authorization_is_rechecked_before_each_new_call(self):
        def revoke(_):
            (self.root / f"{GATE}/generation-authorization.json").unlink()
            return BackendOutput("raw", (1,), "stop", None)

        self.backend.behavior = revoke
        with self.assertRaises(ValueError):
            self.run_panel()
        self.assertEqual(len(self.backend.calls), 1)
        self.assertTrue((self.output / "00000006/receipt.json").is_file())

    def test_source_parent_symlink_and_evidence_path_alias_are_rejected(self):
        target = self.sources / "00000071"
        target.rename(self.sources / "retained-source")
        target.symlink_to(self.sources / "retained-source", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlinked"):
            self.run_panel()
        target.unlink()
        (self.sources / "retained-source").rename(target)
        path = f"{GATE}/generation-authorization.json"
        approval = json.loads((self.root / path).read_text())
        approval["evidence"][1]["path"] = "records/pilot/./human-run-fixture.json"
        record(self.root, path, approval)
        with self.assertRaisesRegex(ValueError, "noncanonical"):
            authorize_secondary(self.root)
        self.assertEqual(self.factories, [])
