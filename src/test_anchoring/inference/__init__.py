"""Preparation and manifest-gated offline generation; no model loads on import."""

from .adapter import BackendOutput, GenerationInput, run_shard
from .manifest import make_manifest, manifest_digest

__all__ = ["BackendOutput", "GenerationInput", "make_manifest", "manifest_digest", "run_shard"]
