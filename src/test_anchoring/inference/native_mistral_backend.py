"""Native Mistral prompt handling for an already admitted one-A100 backend."""

from __future__ import annotations

from collections.abc import Callable
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from typing import Any

from .vllm_backend import VllmBackend

MODEL = "mistralai/Mistral-7B-Instruct-v0.3"
REVISION = "c170c708c41dac9275d15a8fff4eca08d52bab71"
TOKENIZER_VERSION = "1.13.1"


def native_prepare(tokenizer: Any) -> Callable[[list[dict[str, str]]], tuple[str, list[int]]]:
    """Encode the original system/user pair without re-encoding the display text."""
    messages = import_module("mistral_common.protocol.instruct.messages")
    request = import_module("mistral_common.protocol.instruct.request").ChatCompletionRequest
    keep = import_module("mistral_common.tokens.tokenizers.base").SpecialTokenPolicy.KEEP

    def prepare(items: list[dict[str, str]]) -> tuple[str, list[int]]:
        if [item["role"] for item in items] != ["system", "user"]:
            raise ValueError("native Mistral A/B uses one system message and one user message")
        chat = request(
            messages=[
                messages.SystemMessage(content=items[0]["content"]),
                messages.UserMessage(content=items[1]["content"]),
            ]
        )
        ids = list(tokenizer.encode_chat_completion(chat).tokens)
        if (
            not ids
            or len(ids) > 4096
            or any(type(token) is not int or not 0 <= token < 32768 for token in ids)
        ):
            raise ValueError("invalid native Mistral prompt token sequence")
        rendered = tokenizer.decode(ids, special_token_policy=keep)
        if type(rendered) is not str or not rendered.strip():
            raise ValueError("native Mistral prompt did not render")
        return rendered, ids

    return prepare


def construct_native_mistral(snapshot: Path, model: dict[str, str], vllm: Any) -> VllmBackend:
    """Use only the validated local snapshot supplied by the runtime admission gate."""
    if (
        (model["id"], model["revision"], model["tokenizer_revision"]) != (MODEL, REVISION, REVISION)
        or version("mistral-common") != TOKENIZER_VERSION
        or not snapshot.is_absolute()
        or not snapshot.is_dir()
        or not (snapshot / "tokenizer.model.v3").is_file()
    ):
        raise ValueError("native Mistral backend model, tokenizer or runtime differs")
    factory = import_module("mistral_common.tokens.tokenizers.mistral").MistralTokenizer
    tokenizer = factory.from_file(str(snapshot / "tokenizer.model.v3"))
    engine = vllm.LLM(
        model=str(snapshot),
        tokenizer=str(snapshot),
        tokenizer_mode="mistral",
        config_format="mistral",
        load_format="mistral",
        trust_remote_code=False,
        dtype="bfloat16",
        quantization=None,
        max_model_len=8192,
        generation_config="vllm",
        tensor_parallel_size=1,
        seed=11,
        max_num_seqs=1,
        enforce_eager=True,
        enable_prefix_caching=False,
        gpu_memory_utilization=0.8,
    )
    return VllmBackend(engine, None, vllm.SamplingParams, prepare_prompt=native_prepare(tokenizer))
