"""Native Mistral checkpoint metadata and read-only filesystem checks."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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
