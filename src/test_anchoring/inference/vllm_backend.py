"""An injected vLLM adapter: importing this module never imports or loads a model."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .adapter import BackendContractError, BackendOutput, GenerationInput
from .manifest import sha_text


class ChatTokenizer:
    """Use one pinned tokenizer, without adding special tokens a second time."""

    def __init__(self, tokenizer: Any, template_sha256: str) -> None:
        if type(tokenizer.chat_template) is not str or sha_text(tokenizer.chat_template) != template_sha256:
            raise ValueError("tokenizer chat template differs from manifest")
        self.tokenizer = tokenizer

    def render(self, messages: list[dict[str, str]]) -> str:
        value: str = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        return value

    def encode(self, rendered: str) -> list[int]:
        value: list[int] = self.tokenizer.encode(rendered, add_special_tokens=False)
        return value


class VllmBackend:
    """The approved driver constructs engine/tokenizer only inside the admitted factory.

    Engine construction must use the pinned local snapshot, frozen environment,
    bfloat16, no quantization, max_model_len=8192 and generation_config='vllm'.
    This adapter does not download models, select devices or create GPU jobs.
    """

    def __init__(
        self,
        engine: Any,
        tokenizer: ChatTokenizer | None,
        sampling_params: Callable[..., Any],
        *,
        prepare_prompt: Callable[[list[dict[str, str]]], tuple[str, list[int]]] | None = None,
    ) -> None:
        if (tokenizer is None) == (prepare_prompt is None):
            raise ValueError("exactly one prompt tokenizer is required")
        self.prepare_prompt = prepare_prompt
        self.engine = engine
        self.tokenizer = tokenizer
        self.sampling_params = sampling_params

    def generate(self, request: GenerationInput) -> BackendOutput:
        messages = [{"role": role, "content": content} for role, content in request.messages]
        if self.prepare_prompt is not None:
            rendered, token_ids = self.prepare_prompt(messages)
        else:
            assert self.tokenizer is not None
            rendered = self.tokenizer.render(messages)
            token_ids = self.tokenizer.encode(rendered)
        if rendered != request.prompt or tuple(token_ids) != request.prompt_token_ids:
            raise ValueError("live tokenizer differs from frozen rendered prompt or token IDs")
        params = self.sampling_params(
            n=1,
            temperature=request.temperature,
            top_p=request.top_p,
            max_tokens=request.max_tokens,
            seed=request.seed,
        )
        results = self.engine.generate(
            [{"prompt_token_ids": list(request.prompt_token_ids)}],
            sampling_params=params,
            use_tqdm=False,
        )
        # Capture every returned output before checking cardinality or identity.
        # A runtime contract failure must not discard text already generated.
        returned = {
            "results": [
                {
                    "prompt_token_ids": None
                    if result.prompt_token_ids is None
                    else list(result.prompt_token_ids),
                    "outputs": [
                        {
                            "text": output.text,
                            "token_ids": None if output.token_ids is None else list(output.token_ids),
                            "finish_reason": output.finish_reason,
                            "stop_reason": output.stop_reason,
                        }
                        for output in result.outputs
                    ],
                }
                for result in results
            ]
        }
        if len(results) != 1 or len(results[0].outputs) != 1:
            raise BackendContractError("backend must return exactly one output for one request", returned)
        if (
            results[0].prompt_token_ids is None
            or tuple(results[0].prompt_token_ids) != request.prompt_token_ids
        ):
            raise BackendContractError("backend changed prompt token IDs", returned)
        output = results[0].outputs[0]
        if output.token_ids is None:
            raise BackendContractError("backend omitted output token IDs", returned)
        return BackendOutput(output.text, tuple(output.token_ids), output.finish_reason, output.stop_reason)
