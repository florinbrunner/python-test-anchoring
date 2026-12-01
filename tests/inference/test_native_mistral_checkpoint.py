"""Native Mistral checkpoint metadata and read-only filesystem checks."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.test_anchoring.inference import adapter, response_envelope
from src.test_anchoring.inference import mistral_replication as mistral
from src.test_anchoring.inference import native_mistral_checkpoint as native


class NativeCheckpointTests(unittest.TestCase):
    def test_local_snapshot_reads_exact_bytes_and_refuses_substitution(self) -> None:
        content = {
            "config.json": b'{"model_type":"mistral"}',
            "generation_config.json": b"{}",
            "params.json": b'{"vocab_size":32768,"n_layers":32}',
            "tokenizer.model.v3": b"inert tokenizer fixture",
            "consolidated.safetensors": b"inert weights fixture",
        }
        with tempfile.TemporaryDirectory() as directory:
            hub = Path(directory).resolve()
            cache = hub / native.CACHE.name
            snapshot = cache / "snapshots" / native.REVISION
            snapshot.mkdir(parents=True)
            (cache / "blobs").mkdir()
            shared = hub / "blobs" / "ab"
            shared.mkdir(parents=True)
            weight_target = shared / ("ab" + "0" * 62)
            files = {}
            for name, raw in content.items():
                file_hash = hashlib.sha256(raw).hexdigest()
                weight = name == "consolidated.safetensors"
                oid = file_hash if weight else hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
                files[name] = {
                    "bytes": len(raw),
                    "sha256": file_hash,
                    "upstream_oid": oid,
                    "kind": "lfs" if weight else "git",
                }
                local = snapshot / name
                if weight:
                    weight_target.write_bytes(raw)
                    local.symlink_to(weight_target)
                elif name == "tokenizer.model.v3":
                    blob = cache / "blobs" / oid
                    blob.write_bytes(raw)
                    local.symlink_to(blob)
                else:
                    local.write_bytes(raw)
            checkpoint = {
                "format": native.FORMAT,
                "snapshot": str(snapshot),
                "upstream_revision_url": f"https://huggingface.co/{native.MODEL}/tree/{native.REVISION}",
                "files": files,
                "weights_target": str(weight_target),
            }
            model = {"id": native.MODEL, "revision": native.REVISION, "tokenizer_revision": native.REVISION}
            with (
                patch.object(native, "SIZES", {k: len(v) for k, v in content.items()}),
                patch.object(native, "HUB", hub),
                patch.object(native, "CACHE", cache),
                patch.object(native, "SNAPSHOT", snapshot),
            ):
                self.assertEqual(native.verify_checkpoint(checkpoint, model), snapshot)
                wrong_target = shared / ("ab" + "1" * 62)
                wrong_target.write_bytes(content["consolidated.safetensors"])
                (snapshot / "consolidated.safetensors").unlink()
                (snapshot / "consolidated.safetensors").symlink_to(wrong_target)
                with self.assertRaisesRegex(ValueError, "cached target changed"):
                    native.verify_checkpoint(checkpoint, model)
                (snapshot / "consolidated.safetensors").unlink()
                (snapshot / "consolidated.safetensors").symlink_to(weight_target)
                weight_target.write_bytes(b"X" * len(content["consolidated.safetensors"]))
                with self.assertRaisesRegex(ValueError, "cached bytes differ"):
                    native.verify_checkpoint(checkpoint, model)


class MistralPreflightTests(unittest.TestCase):
    def test_only_exact_affirmative_preflight_can_authorize_live_generation(self) -> None:
        manifest_ref = {"path": mistral.MANIFEST, "sha256": "a" * 64}
        preflight = {
            "evidence_type": "compute_preflight",
            "launch_authorized": True,
            "task": "T098",
            "owner_approval_sha256": mistral.OWNER_SHA256,
            "manifest": manifest_ref,
            "scope_complete_by": mistral.INCLUSION,
            "approved_go_at": mistral.GO_NO_GO,
            "readiness_verified": True,
        }
        evidence = [
            {"path": path, "sha256": mistral.OWNER_SHA256 if path == mistral.OWNER else "b" * 64}
            for path in (
                mistral.OWNER,
                mistral.PREFLIGHT,
                mistral.RELEASE,
                mistral.RUNTIME,
                mistral.POLICY,
                mistral.NATIVE_REVIEW,
                mistral.COMPARATOR,
                "records/other-preflight.json",
            )
        ]
        authority = {"manifest_file_sha256": manifest_ref["sha256"], "evidence": evidence}
        owner = {"status": "conditional_owner_approval_pending_production_readiness"}
        with patch.object(adapter, "_authorize_records", return_value=({}, authority)):
            for changed in (
                {"evidence_type": "unrelated_readiness"},
                {"launch_authorized": False},
            ):
                with (
                    patch.object(response_envelope, "pinned", side_effect=(owner, preflight | changed)),
                    self.assertRaisesRegex(ValueError, "production readiness and timing approval required"),
                ):
                    mistral.authorize(Path.cwd(), live=True)
            with (
                patch.object(response_envelope, "pinned", side_effect=(owner, preflight)),
                patch.object(mistral.time, "time", return_value=mistral.GO_NO_GO - 1),
                self.assertRaisesRegex(ValueError, "production approval is not yet effective"),
            ):
                mistral.authorize(Path.cwd(), live=True)

    def test_revised_owner_timing_binds_the_manifest_and_rejects_stale_or_mixed_evidence(self) -> None:
        manifest = {"path": mistral.MANIFEST, "sha256": "a" * 64}
        decision = {
            "run_id": mistral.RUN_ID,
            "decision": "launch_without_verified_completion_forecast",
            "manifest_sha256": manifest["sha256"],
            "prior_owner_approval_sha256": mistral.OWNER_SHA256,
            "inclusion_cutoff": mistral.INCLUSION,
        }
        raw = json.dumps(decision).encode()
        reference = {"path": mistral.OWNER_TIMING, "sha256": hashlib.sha256(raw).hexdigest()}
        preflight = {
            "owner_launch_timing": reference,
            "manifest": manifest,
            "owner_approval_sha256": mistral.OWNER_SHA256,
            "scope_complete_by": mistral.INCLUSION,
        }
        refs = {mistral.OWNER_TIMING: reference}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            timing = root / mistral.OWNER_TIMING
            timing.parent.mkdir(parents=True)
            timing.write_bytes(raw)
            with patch.object(mistral, "OWNER_TIMING_SHA256", reference["sha256"]):
                mistral.verify_launch_timing(root, refs, preflight, mistral.GO_NO_GO)
                for evidence, fields, error in (
                    ({}, preflight, "requires the exact owner amendment"),
                    (refs, preflight | {"forecast": {}}, "requires the exact owner amendment"),
                    (
                        refs | {mistral.FORECAST: {}},
                        preflight,
                        "requires the exact owner amendment",
                    ),
                    (
                        refs,
                        preflight | {"scope_complete_by": mistral.INCLUSION + 1},
                        "does not bind this launch",
                    ),
                ):
                    with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                        mistral.verify_launch_timing(root, evidence, fields, mistral.GO_NO_GO)
                timing.write_bytes(raw + b"\n")
                with self.assertRaisesRegex(ValueError, "size/hash mismatch"):
                    mistral.verify_launch_timing(root, refs, preflight, mistral.GO_NO_GO)
