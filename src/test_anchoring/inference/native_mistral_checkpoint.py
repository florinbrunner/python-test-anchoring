"""Verify the native files measured by the reviewed Mistral PACE preflight."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path
from typing import Any

from .manifest import keys, sha
from .native_mistral_backend import MODEL, REVISION

FORMAT = "mistral-pinned-native-cache-v1"
HUB = Path("/storage/ice1/6/2/fbrunner3/tid-lab/cache/huggingface/hub")
CACHE = HUB / "models--mistralai--Mistral-7B-Instruct-v0.3"
SNAPSHOT = CACHE / "snapshots" / REVISION
SIZES = {
    "config.json": 601,
    "generation_config.json": 116,
    "params.json": 202,
    "tokenizer.model.v3": 587404,
    "consolidated.safetensors": 14496078512,
}


def checkpoint_layout(checkpoint: dict[str, Any], model: dict[str, Any]) -> None:
    keys(
        checkpoint,
        {"format", "snapshot", "upstream_revision_url", "files", "weights_target"},
        "native Mistral checkpoint",
    )
    files = checkpoint["files"]
    if (
        checkpoint["format"] != FORMAT
        or (model["id"], model["revision"], model["tokenizer_revision"]) != (MODEL, REVISION, REVISION)
        or checkpoint["snapshot"] != str(SNAPSHOT)
        or checkpoint["upstream_revision_url"] != f"https://huggingface.co/{MODEL}/tree/{REVISION}"
        or type(files) is not dict
        or files.keys() != SIZES.keys()
    ):
        raise ValueError("native Mistral checkpoint layout differs from the preflight")
    for name, item in files.items():
        keys(item, {"bytes", "sha256", "kind", "upstream_oid"}, f"native Mistral {name}")
        sha(item["sha256"])
        weight = name == "consolidated.safetensors"
        oid = item["upstream_oid"]
        if (
            type(item["bytes"]) is not int
            or item["bytes"] != SIZES[name]
            or item["kind"] != ("lfs" if weight else "git")
            or not isinstance(oid, str)
            or len(oid) != (64 if weight else 40)
            or any(c not in "0123456789abcdef" for c in oid)
            or (weight and oid != item["sha256"])
        ):
            raise ValueError(f"native Mistral provenance differs for {name}")
    target = Path(checkpoint["weights_target"])
    if (
        not target.is_relative_to(HUB / "blobs")
        or target.parent.parent != HUB / "blobs"
        or len(target.parent.name) != 2
        or len(target.name) != 64
        or not target.name.startswith(target.parent.name)
        or any(c not in "0123456789abcdef" for c in target.name)
    ):
        raise ValueError("native Mistral consolidated weights target escaped the qualified cache")


def _identity(info: os.stat_result) -> tuple[int, ...]:
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def verify_checkpoint(checkpoint: dict[str, Any], model: dict[str, Any]) -> Path:
    checkpoint_layout(checkpoint, model)
    blobs = CACHE / "blobs"
    if (
        SNAPSHOT.resolve(strict=True) != SNAPSHOT
        or blobs.resolve(strict=True) != blobs
        or {p.name for p in SNAPSHOT.iterdir()} != SIZES.keys()
    ):
        raise ValueError("native Mistral cached snapshot membership changed")
    identities: dict[Path, tuple[Path, tuple[int, ...]]] = {}
    for name, item in checkpoint["files"].items():
        link = SNAPSHOT / name
        path = link.resolve(strict=True)
        weight = name == "consolidated.safetensors"
        expected = {Path(checkpoint["weights_target"])} if weight else {link, blobs / item["upstream_oid"]}
        if path not in expected:
            raise ValueError(f"native Mistral cached target changed: {name}")
        git = hashlib.sha1(f"blob {item['bytes']}\0".encode())
        content = hashlib.sha256()
        metadata = b""
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            first = os.fstat(stream.fileno())
            if not stat.S_ISREG(first.st_mode) or first.st_size != item["bytes"]:
                raise ValueError(f"native Mistral cached type or size differs: {name}")
            before = _identity(first)
            if weight:
                count = 0
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    count += len(block)
                    if count > item["bytes"]:
                        raise ValueError("native Mistral cached weights grew while hashed")
                    content.update(block)
                if count != item["bytes"]:
                    raise ValueError("native Mistral cached weights changed size while hashed")
            else:
                metadata = stream.read(item["bytes"] + 1)
                content.update(metadata)
                git.update(metadata)
                if len(metadata) != item["bytes"]:
                    raise ValueError(f"native Mistral cached file changed size: {name}")
            if _identity(os.fstat(stream.fileno())) != before:
                raise ValueError(f"native Mistral cached file changed while hashed: {name}")
        if content.hexdigest() != item["sha256"] or (not weight and git.hexdigest() != item["upstream_oid"]):
            raise ValueError(f"native Mistral cached bytes differ: {name}")
        if name == "config.json" and json.loads(metadata).get("model_type") != "mistral":
            raise ValueError("native Mistral architecture differs")
        if name == "params.json" and (
            json.loads(metadata).get("vocab_size"),
            json.loads(metadata).get("n_layers"),
        ) != (32768, 32):
            raise ValueError("native Mistral vocabulary or layer count differs")
        identities[link] = (path, before)
    if {p.name for p in SNAPSHOT.iterdir()} != SIZES.keys() or any(
        link.resolve(strict=True) != path or _identity(path.stat()) != before
        for link, (path, before) in identities.items()
    ):
        raise ValueError("native Mistral cache changed during verification")
    return SNAPSHOT
