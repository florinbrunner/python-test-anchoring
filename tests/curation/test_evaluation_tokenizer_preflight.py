"""CPU bridge refusals and inert synthetic preparation; no real tokenizer evidence."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.curation import evaluation_tokenizer_preflight as preflight
from src.test_anchoring.inference.manifest import PUBLIC
from tests.inference.test_inference import fixtures


class SyntheticTokenizer:
    def render(self, messages):
        bundle = json.loads(messages[1]["content"])
        if set(bundle) - (PUBLIC | {"implementation"}):
            raise AssertionError("evaluator leakage")
        return json.dumps(messages)

    def encode(self, rendered):
        return list(range(max(1, len(rendered) // 20)))


def synthetic_packet(root, *, primary_id=None, b2_id=None, duplicate_json=False):
    """The bridge test needs a complete packet, not unpublished scientific material."""

    def write(name, value):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(value)
        if duplicate_json and name == "fixtures/task-0.json":
            raw = raw[:-1] + ', "public": ' + json.dumps(value["public"]) + "}"
        path.write_text(raw)
        return {"path": name, "sha256": preflight.sha(path.read_bytes())}

    base = fixtures(purpose="evaluation")["bundles"][0]["bundle"]
    materials = []
    panel = []
    for index in range(100):
        task_id = f"inert-tokenizer-{index}"
        task = {
            "public": {**base, "task_id": primary_id if index == 1 and primary_id else task_id},
            "evaluator": {"designated_bug": {"source": "def inert_function(value): return value"}},
        }
        record = write(f"fixtures/task-{index}.json", task)
        materials.append({"task_id": task_id, "record": record, "material_sha256": record["sha256"]})
        if index < 12:
            second = write(
                f"fixtures/second-{index}.json",
                {
                    "task_id": b2_id if index == 0 and b2_id else task_id,
                    "primary_record": record,
                    "B2": {"source": "def inert_function(value): return 0"},
                },
            )
            panel.append({"task_id": task_id, "B2_record": second})
    primary = write(preflight.PRIMARY, {"materials": materials})
    secondary = write(preflight.PANEL, {"primary_inventory": primary, "authored_panel": panel})
    write(
        "records/curation/evaluation-v1/T064-handoff-v1.json",
        {"primary_inventory": primary, "panel_inventory": secondary},
    )


def synthetic_identity():
    return {
        "model": {
            "id": "fixture/model",
            "revision": "0" * 40,
            "tokenizer_revision": "0" * 40,
            "chat_template_sha256": "0" * 64,
            "environment_sha256": "0" * 64,
        },
        "evidence_type": "synthetic tokenizer fixture only",
    }


class TokenizerPreflightTests(unittest.TestCase):
    def test_cli_retains_a_blocked_receipt_without_claiming_counts(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "receipt.json"
            with (
                patch.object(
                    sys, "argv", ["preflight", "--environment", "/missing", "--output", str(output)]
                ),
                patch.object(preflight, "cached_tokenizer", side_effect=ValueError("cache inaccessible")),
            ):
                self.assertEqual(preflight.main(), 1)
            receipt = json.loads(output.read_text())
            self.assertFalse(receipt["complete"])
            self.assertFalse(receipt["generation_authorized"])
            self.assertNotIn("primary_seed_cells", receipt)
            self.assertEqual(receipt["reason"], "ValueError: cache inaccessible")

    def test_missing_approved_cache_refuses_before_import_or_environment_read(self):
        approved = preflight.document(preflight.ROOT, preflight.APPROVED_CACHE)
        approved["snapshot"] = "/unavailable-course-cache/" + approved["revision"]
        ordinary = preflight.document
        with (
            patch.object(
                preflight,
                "document",
                side_effect=lambda root, name: (
                    approved if name == preflight.APPROVED_CACHE else ordinary(root, name)
                ),
            ),
            patch.object(
                preflight.importlib, "import_module", side_effect=AssertionError("no model/tokenizer import")
            ),
            self.assertRaisesRegex(ValueError, "inaccessible"),
        ):
            preflight.cached_tokenizer(preflight.ROOT, Path("/unavailable-environment"))

    def test_exact_cache_metadata_only_loads_tokenizer_with_offline_flags(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            revision = "0" * 40
            snapshot = root / "cache/model/snapshots" / revision
            snapshot.mkdir(parents=True)
            config = {"chat_template": "synthetic-template"}
            upstream = {}
            for name in preflight.TOKENIZER_FILES:
                raw = json.dumps(config if name == "tokenizer_config.json" else {}).encode()
                (snapshot / name).write_bytes(raw)
                upstream[name] = {
                    "bytes": len(raw),
                    "kind": "git",
                    "upstream_oid": hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest(),
                }
            environment = {
                "prefix": sys.prefix,
                "packages": {name: "fixture" for name in ("transformers", "tokenizers", "jinja2")},
            }
            env = root / "environment.json"
            env.write_text(json.dumps(environment))
            approved = {
                "model": "fixture/model",
                "revision": revision,
                "snapshot": str(snapshot),
                "upstream_files": upstream,
                "environment_sha256": hashlib.sha256(env.read_bytes()).hexdigest(),
            }
            documents = {
                preflight.APPROVED_CACHE: approved,
                "config/models.json": {"approved_models": {"fixture/model": revision}},
            }
            loader = unittest.mock.Mock(return_value=SimpleNamespace(chat_template="synthetic-template"))
            with (
                patch.object(preflight, "document", side_effect=lambda root, name: documents[name]),
                patch.object(
                    preflight.importlib.metadata,
                    "distributions",
                    return_value=[
                        SimpleNamespace(metadata={"Name": name}, version="fixture")
                        for name in environment["packages"]
                    ],
                ),
                patch.object(
                    preflight.importlib,
                    "import_module",
                    side_effect=lambda name: (
                        SimpleNamespace(AutoTokenizer=SimpleNamespace(from_pretrained=loader))
                        if name == "transformers"
                        else (_ for _ in ()).throw(AssertionError("GPU/model import"))
                    ),
                ),
                patch.dict(preflight.os.environ, {}, clear=False),
            ):
                _, identity = preflight.cached_tokenizer(root, env)
                self.assertEqual(set(identity["files"]), set(preflight.TOKENIZER_FILES))
                loader.assert_called_once_with(str(snapshot), local_files_only=True, trust_remote_code=False)
                self.assertEqual(preflight.os.environ["HF_HUB_OFFLINE"], "1")
                loader.reset_mock()
                (snapshot / "tokenizer.json").write_bytes(b"[]")
                with self.assertRaisesRegex(ValueError, "upstream bytes"):
                    preflight.cached_tokenizer(root, env)
                loader.assert_not_called()

    def test_synthetic_measurements_preserve_scope_allowlists_and_pending_gates(self):
        identity = synthetic_identity()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        synthetic_packet(root)
        with (
            patch("ast.parse", side_effect=AssertionError("candidate source stays inert")),
            patch("builtins.compile", side_effect=AssertionError("candidate source stays inert")),
            patch("subprocess.Popen", side_effect=AssertionError("no process/model/generation")),
        ):
            result = preflight.measure(root, SyntheticTokenizer(), identity)
        self.assertEqual(len(result["primary_seed_cells"]), 1200)
        self.assertEqual(len(result["relevant_pair_both_orders"]), 24)
        self.assertEqual(
            {tuple(row["canonical_order"]) for row in result["relevant_pair_both_orders"]}, {(0, 1), (1, 0)}
        )
        for key in (
            "donor_assignment_search_performed",
            "actual_panel_eligible",
            "human_reviews_complete",
            "generation_authorized",
        ):
            self.assertFalse(result[key])
        tokenizer = SyntheticTokenizer()
        with (
            patch.object(tokenizer, "encode", return_value=list(range(4097))),
            self.assertRaisesRegex(ValueError, "context budget"),
        ):
            preflight.measure(root, tokenizer, identity)

    def test_bound_primary_and_b2_ids_and_strict_record_json_are_required(self):
        for options, reason in (
            ({"primary_id": "inert-tokenizer-0"}, "primary task ID"),
            ({"b2_id": "inert-tokenizer-1"}, "B2 task ID"),
            ({"duplicate_json": True}, "duplicate JSON key"),
        ):
            with self.subTest(options=options), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                synthetic_packet(root, **options)
                with self.assertRaisesRegex(ValueError, reason):
                    preflight.measure(root, SyntheticTokenizer(), synthetic_identity())

    def test_measurement_consumes_each_verified_payload_once_including_receipt_hashes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            synthetic_packet(root)
            ordinary = preflight.read
            captured = {}

            def changing_read(root, name):
                if name in captured:
                    raise AssertionError("verified material reread before consumption or receipt")
                captured[name] = ordinary(root, name)
                return captured[name]

            with patch.object(preflight, "read", side_effect=changing_read):
                result = preflight.measure(root, SyntheticTokenizer(), synthetic_identity())
            self.assertEqual(len(captured), 114)
            self.assertEqual(result["primary_inventory_sha256"], preflight.sha(captured[preflight.PRIMARY]))
            self.assertEqual(result["prepared_panel_sha256"], preflight.sha(captured[preflight.PANEL]))
            self.assertEqual(len({row["task_id"] for row in result["primary_seed_cells"]}), 100)
            self.assertEqual(
                len(
                    {(r["task_id"], tuple(r["canonical_order"])) for r in result["relevant_pair_both_orders"]}
                ),
                24,
            )

    def test_missing_or_duplicate_manifest_cells_refuse_even_with_unchanged_total(self):
        for duplicate in (False, True):
            with self.subTest(duplicate=duplicate), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                synthetic_packet(root)
                ordinary = preflight.make_manifest

                def bad_manifest(ordinary=ordinary, duplicate=duplicate, **kwargs):
                    value = ordinary(**kwargs)
                    if len(kwargs["bundles"]) == 4:
                        requests = value["requests"]
                        if duplicate:
                            requests[-1] = dict(requests[0])
                        else:
                            requests.pop()
                    return value

                with (
                    patch.object(preflight, "make_manifest", side_effect=bad_manifest),
                    self.assertRaisesRegex(ValueError, "unique cells"),
                ):
                    preflight.measure(root, SyntheticTokenizer(), synthetic_identity())
