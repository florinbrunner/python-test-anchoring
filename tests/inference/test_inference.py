from __future__ import annotations

import fcntl
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from src.test_anchoring.inference import BackendOutput, make_manifest, manifest_digest, run_shard
from src.test_anchoring.inference.adapter import GenerationInput, authorize, write_once
from src.test_anchoring.inference.manifest import canonical, digest, sha_text, validate_manifest
from src.test_anchoring.inference.vllm_backend import ChatTokenizer, VllmBackend

ROOT = Path(__file__).resolve().parents[2]


class FakeTokenizer:
    chat_template = "inert character-token fixture"

    def render(self, messages):
        return canonical(messages).decode()

    def encode(self, text, *, add_special_tokens=False):
        assert not add_special_tokens
        return [ord(char) for char in text]

    def apply_chat_template(self, messages, *, tokenize, add_generation_prompt):
        assert tokenize is False and add_generation_prompt is True
        return self.render(messages)


class FakeBackend:
    def __init__(self, behavior=None):
        self.calls = []
        self.behavior = behavior

    def generate(self, request):
        self.calls.append(request)
        if self.behavior:
            return self.behavior(request)
        # Inert text deliberately fails Python syntax; it must still be retained.
        return BackendOutput("```python\nnot valid Python\n```\n", (9, 8), "stop", None)


def fixtures(conditions=("A", "B"), purpose="pilot"):
    model_id, revision = next(
        iter(json.loads((ROOT / "config/models.json").read_text())["approved_models"].items())
    )
    model = {
        "id": model_id,
        "revision": revision,
        "tokenizer_revision": revision,
        "chat_template_sha256": sha_text(FakeTokenizer.chat_template),
        "environment_sha256": digest({"environment": "inert fixture, not runtime verification"}),
    }
    common = {
        "task_id": "fixture-1",
        "split": "development" if purpose == "pilot" else "evaluation",
        "specification": "Return the integer argument unchanged.",
        "entry_point": "identity",
        "signature": "identity(value: int) -> int",
        "imports": ["from implementation import identity"],
        "domain": {"id": "integers", "description": "An integer argument."},
        "output": "The integer.",
    }
    bundles = []
    for condition in conditions:
        bundle = deepcopy(common)
        if condition in {"B", "D"}:
            bundle["implementation"] = "def identity(value):\n    return value + 1\n"
        bundles.append({"condition": condition, "material_sha256": digest({"fixture": 1}), "bundle": bundle})
    return {
        "run_id": "inert-fixture",
        "purpose": purpose,
        "model": model,
        "bundles": bundles,
        "instructions": {
            "version": 1,
            "base": "Generate a test.",
            "critical": "Check against specification.",
        },
        "tokenizer": FakeTokenizer(),
        "shard_size": 3,
    }


def record(root, path, value):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(canonical(value))
    return {"path": path, "sha256": digest(value)}


def activate_fixture(root, manifest, *, launch=True):
    """Synthetic test-only gate; no production authorization files are created."""
    scope = "records/pilot" if manifest["purpose"] == "pilot" else "config/freeze"
    research = json.loads((ROOT / "config/research.json").read_text())
    research["evaluation_enabled"] = manifest["purpose"] == "evaluation"
    research_ref = record(root, "config/research.json", research)
    record(root, "config/models.json", json.loads((ROOT / "config/models.json").read_text()))
    manifest_ref = record(root, f"{scope}/generation-manifest.json", manifest)
    evidence = [
        record(
            root,
            "records/compute/fixture.json",
            {"evidence_type": "compute_preflight", "launch_authorized": launch},
        ),
        record(root, "records/pilot/human-run-fixture.json", {"evidence_type": "inert_test_fixture"}),
    ]
    record(
        root,
        f"{scope}/generation-authorization.json",
        {
            "version": 1,
            "purpose": manifest["purpose"],
            "manifest_sha256": manifest_ref["sha256"],
            "research_sha256": research_ref["sha256"],
            "evidence": evidence,
        },
    )


class ManifestTests(unittest.TestCase):
    def test_schedule_is_deterministic_and_context_is_fresh(self):
        args = fixtures(("D", "C", "B", "A"))
        manifest = make_manifest(**args)
        args["bundles"].reverse()
        self.assertEqual(manifest, make_manifest(**args))
        self.assertEqual([r["seed"] for r in manifest["requests"]], [11, 22, 33] * 4)
        self.assertEqual([r["shard"] for r in manifest["requests"]], [0] * 3 + [1] * 3 + [2] * 3 + [3] * 3)
        self.assertEqual(len(set(r["request_id"] for r in manifest["requests"])), 12)
        self.assertEqual(manifest["requests"][0]["messages"][1], manifest["requests"][6]["messages"][1])
        self.assertEqual(manifest["requests"][3]["messages"][1], manifest["requests"][9]["messages"][1])
        self.assertEqual(manifest["requests"][6]["messages"][0], manifest["requests"][9]["messages"][0])
        args["bundles"][0]["bundle"]["specification"] = "Changed after preparation"
        validate_manifest(manifest)

    def test_evaluator_material_and_wrong_interface_are_rejected(self):
        for change in ({"reference": "hidden"}, {"imports": ["from target import identity"]}):
            with self.subTest(change=change):
                args = fixtures()
                args["bundles"][0]["bundle"].update(change)
                with self.assertRaises(ValueError):
                    make_manifest(**args)

    def test_cross_condition_changes_are_rejected(self):
        for field, value in (("specification", "Different"), ("implementation", "Different defect")):
            args = fixtures(("A", "B", "C", "D"))
            args["bundles"][-1]["bundle"][field] = value
            with self.assertRaises(ValueError):
                make_manifest(**args)

    def test_missing_seed_duplicate_and_prompt_tampering_are_rejected(self):
        for mutate in (
            lambda m: m["requests"].pop(),
            lambda m: m["requests"].append(m["requests"][-1]),
            lambda m: m["requests"][0].update(prompt="replaced"),
            lambda m: m["requests"][0].update(prompt_tokens=0),
            lambda m: m["requests"][0].update(shard=100),
        ):
            manifest = make_manifest(**fixtures())
            mutate(manifest)
            with self.assertRaises(ValueError):
                validate_manifest(manifest)

    def test_duplicate_cell_and_context_overflow_are_rejected_without_truncation(self):
        args = fixtures()
        args["bundles"].append(deepcopy(args["bundles"][0]))
        with self.assertRaises(ValueError):
            make_manifest(**args)
        args = fixtures(("A",))
        args["bundles"][0]["bundle"]["specification"] = "x" * 5000
        with self.assertRaisesRegex(ValueError, "never truncate"):
            make_manifest(**args)


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.manifest = make_manifest(**fixtures())
        self.backend = FakeBackend()
        self.factory_calls = []

    def factory(self, model):
        self.factory_calls.append(model)
        return self.backend

    def run_fixture(self, shard=0):
        return run_shard(self.root, purpose="pilot", shard=shard, backend_factory=self.factory)

    @property
    def output(self):
        return self.root / "records/pilot/generations" / manifest_digest(self.manifest)

    def test_missing_authorization_and_no_go_stop_before_backend(self):
        with self.assertRaises(ValueError):
            self.run_fixture()
        activate_fixture(self.root, self.manifest, launch=False)
        with self.assertRaisesRegex(ValueError, "affirmative compute preflight"):
            self.run_fixture()
        self.assertEqual(self.factory_calls, [])
        self.assertFalse(self.output.exists())

    def test_evidence_and_configuration_changes_fail_closed(self):
        for path in (
            "records/compute/fixture.json",
            "config/research.json",
            "records/pilot/generation-manifest.json",
        ):
            activate_fixture(self.root, self.manifest)
            with (self.root / path).open("ab") as stream:
                stream.write(b" ")
            with self.assertRaises(ValueError):
                self.run_fixture()
        self.assertEqual(self.factory_calls, [])

    def test_raw_text_preserved_and_replay_makes_no_new_calls(self):
        activate_fixture(self.root, self.manifest)
        first = self.run_fixture()
        second = self.run_fixture()
        self.assertEqual(first, second)
        self.assertEqual(len(self.backend.calls), 3)
        self.assertEqual(len(self.factory_calls), 1)
        self.assertEqual([r.seed for r in self.backend.calls], [11, 22, 33])
        raw = (self.output / "00000000/suite.py").read_bytes()
        self.assertEqual(raw, b"```python\nnot valid Python\n```\n")
        self.assertEqual(first[0]["suite_sha256"], sha_text(raw.decode()))
        self.assertTrue(all(r["status"] == "completed" for r in first))
        self.run_fixture(shard=1)
        self.assertEqual(len(self.backend.calls), 6)

    def test_empty_generation_is_completed_not_repaired(self):
        activate_fixture(self.root, self.manifest)
        self.backend.behavior = lambda _: BackendOutput("", (), "stop", None)
        self.assertEqual(len(self.run_fixture()), 3)
        self.assertEqual((self.output / "00000000/suite.py").read_bytes(), b"")

    def test_infrastructure_failure_retained_without_retry(self):
        activate_fixture(self.root, self.manifest)

        def fail(_):
            raise RuntimeError("synthetic backend outage")

        self.backend.behavior = fail
        first = self.run_fixture()
        self.assertEqual(first[0]["status"], "infrastructure_error")
        self.assertEqual(self.run_fixture(), first)
        self.assertEqual(len(self.backend.calls), 1)
        self.assertFalse((self.output / "00000000/suite.py").exists())
        self.assertIn("synthetic backend outage", (self.output / "00000000/failure.json").read_text())

    def test_interrupted_attempt_is_never_implicitly_resampled(self):
        activate_fixture(self.root, self.manifest)

        def interrupt(_):
            raise KeyboardInterrupt

        self.backend.behavior = interrupt
        with self.assertRaises(KeyboardInterrupt):
            self.run_fixture()
        with self.assertRaises(ValueError):
            self.run_fixture()
        self.assertEqual(len(self.backend.calls), 1)
        self.assertTrue((self.output / "00000000/attempt.json").exists())

    def test_tampered_output_prevents_replay(self):
        activate_fixture(self.root, self.manifest)
        self.run_fixture()
        (self.output / "00000000/suite.py").write_text("repaired")
        with self.assertRaisesRegex(ValueError, "raw suite changed"):
            self.run_fixture()
        self.assertEqual(len(self.backend.calls), 3)

    def test_authorization_rechecked_between_requests(self):
        activate_fixture(self.root, self.manifest)

        def revoke(_):
            (self.root / "records/pilot/generation-authorization.json").unlink()
            return BackendOutput("raw", (1,), "stop", None)

        self.backend.behavior = revoke
        with self.assertRaises(ValueError):
            self.run_fixture()
        self.assertEqual(len(self.backend.calls), 1)
        self.assertTrue((self.output / "00000000/receipt.json").exists())

    def test_duplicate_writer_and_atomic_publication_cannot_replace_evidence(self):
        activate_fixture(self.root, self.manifest)
        self.output.mkdir(parents=True)
        with (self.output / ".writer.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                self.run_fixture()
        self.assertEqual(self.factory_calls, [])
        path = self.output / "existing"
        write_once(path, b"original")
        with self.assertRaises(FileExistsError):
            write_once(path, b"replacement")
        self.assertEqual(path.read_bytes(), b"original")

    def test_symlinked_output_cannot_write_outside_repo(self):
        activate_fixture(self.root, self.manifest)
        with tempfile.TemporaryDirectory() as elsewhere:
            (self.root / "records/pilot/generations").symlink_to(elsewhere)
            with self.assertRaises(ValueError):
                self.run_fixture()
            self.assertEqual(list(Path(elsewhere).iterdir()), [])
        self.assertEqual(self.factory_calls, [])

    def test_evaluation_requires_explicit_enable_even_with_matching_hash(self):
        manifest = make_manifest(**fixtures(purpose="evaluation"))
        activate_fixture(self.root, manifest)
        research = json.loads((self.root / "config/research.json").read_text())
        research["evaluation_enabled"] = False
        ref = record(self.root, "config/research.json", research)
        path = "config/freeze/generation-authorization.json"
        approval = json.loads((self.root / path).read_text())
        approval["research_sha256"] = ref["sha256"]
        record(self.root, path, approval)
        with self.assertRaisesRegex(ValueError, "not frozen"):
            authorize(self.root, "evaluation")


class VllmTests(unittest.TestCase):
    def test_returned_outputs_survive_contract_failures_without_resampling(self):
        for failure in (
            "prompt_ids",
            "no_prompt_ids",
            "no_output_ids",
            "multiple_outputs",
            "multiple_results",
        ):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                tokenizer = ChatTokenizer(FakeTokenizer(), sha_text(FakeTokenizer.chat_template))
                manifest = make_manifest(**(fixtures() | {"tokenizer": tokenizer}))
                activate_fixture(root, manifest)
                calls: list[Any] = []
                outputs = [
                    SimpleNamespace(
                        text="retained-output-sentinel",
                        token_ids=[7],
                        finish_reason="length",
                        stop_reason=None,
                    )
                ]
                if failure == "multiple_outputs":
                    outputs.append(
                        SimpleNamespace(
                            text="second-output-sentinel",
                            token_ids=[8],
                            finish_reason="stop",
                            stop_reason=9,
                        )
                    )
                result = SimpleNamespace(
                    prompt_token_ids=[999]
                    if failure == "prompt_ids"
                    else manifest["requests"][0]["prompt_token_ids"],
                    outputs=outputs,
                )
                if failure == "no_prompt_ids":
                    result.prompt_token_ids = None
                if failure == "no_output_ids":
                    outputs[0].token_ids = None
                returned = [result, deepcopy(result)] if failure == "multiple_results" else [result]

                def generate(*args, _calls=calls, _returned=returned, **kwargs):
                    _calls.append((args, kwargs))
                    return _returned

                backend = VllmBackend(SimpleNamespace(generate=generate), tokenizer, lambda **kw: kw)

                def factory(_: dict[str, Any], value: VllmBackend = backend) -> VllmBackend:
                    return value

                receipts = run_shard(root, purpose="pilot", shard=0, backend_factory=factory)
                self.assertEqual(receipts[0]["status"], "infrastructure_error")
                directory = root / "records/pilot/generations" / manifest_digest(manifest) / "00000000"
                raw = json.loads((directory / "backend-output.json").read_text())
                expected = [
                    {
                        "prompt_token_ids": item.prompt_token_ids,
                        "outputs": [vars(output) for output in item.outputs],
                    }
                    for item in returned
                ]
                self.assertEqual(raw["returned"], {"results": expected})
                self.assertFalse((directory / "suite.py").exists())
                self.assertEqual(
                    run_shard(
                        root,
                        purpose="pilot",
                        shard=0,
                        backend_factory=lambda _: self.fail("replay constructed backend"),
                    ),
                    receipts,
                )
                self.assertEqual(len(calls), 1)

    def test_tokenizer_and_sampling_contract_without_loading_runtime(self):
        tokenizer = ChatTokenizer(FakeTokenizer(), sha_text(FakeTokenizer.chat_template))
        manifest = make_manifest(**(fixtures() | {"tokenizer": tokenizer}))
        row = manifest["requests"][0]
        request = GenerationInput(
            row["request_id"],
            row["prompt"],
            tuple(row["prompt_token_ids"]),
            tuple((m["role"], m["content"]) for m in row["messages"]),
            11,
            0.7,
            0.95,
            4096,
        )
        calls: list[Any] = []

        def generate(prompts, **kwargs):
            calls.append((prompts, kwargs))
            return [
                SimpleNamespace(
                    prompt_token_ids=row["prompt_token_ids"],
                    outputs=[
                        SimpleNamespace(text="raw", token_ids=[7], finish_reason="length", stop_reason=None)
                    ],
                )
            ]

        backend = VllmBackend(SimpleNamespace(generate=generate), tokenizer, lambda **kw: kw)
        self.assertEqual(backend.generate(request), BackendOutput("raw", (7,), "length", None))
        self.assertEqual(calls[0][0], [{"prompt_token_ids": row["prompt_token_ids"]}])
        self.assertEqual(
            calls[0][1]["sampling_params"],
            {
                "n": 1,
                "temperature": 0.7,
                "top_p": 0.95,
                "max_tokens": 4096,
                "seed": 11,
            },
        )
        bad = GenerationInput(
            request.request_id, "changed", request.prompt_token_ids, request.messages, 11, 0.7, 0.95, 4096
        )
        with self.assertRaises(ValueError):
            backend.generate(bad)
        self.assertEqual(len(calls), 1)
        with self.assertRaises(ValueError):
            ChatTokenizer(FakeTokenizer(), "0" * 64)
