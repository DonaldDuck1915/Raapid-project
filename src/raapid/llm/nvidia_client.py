"""NVIDIA API catalog client (backup provider).

Default model: nvidia/nemotron-3.5-lightning-30b-a3b, a reasoning model. Reasoning is turned off
through `chat_template_kwargs.enable_thinking=false` (the switch shown in NVIDIA's sample code),
and any leftover <think> block is stripped from the content, so the JSON answer stays strict.
Set NVIDIA_MODEL=meta/llama-3.3-70b-instruct to use Llama 3.3 70B instead.
"""

from __future__ import annotations

from raapid.config import ConfigError, Settings
from raapid.llm.openai_compat import OpenAICompatibleClient


def _is_reasoning_model(model: str) -> bool:
    return "nemotron" in model.lower()


class NvidiaClient(OpenAICompatibleClient):
    @classmethod
    def from_settings(cls, s: Settings) -> "NvidiaClient":
        key = s.nvidia_api_key.get_secret_value().strip() if s.nvidia_api_key else ""
        if not key:
            raise ConfigError(
                "NVIDIA_API_KEY is not set. Create a key at https://build.nvidia.com, put it in "
                "the .env file as NVIDIA_API_KEY=nvapi-..., or run with LLM_PROVIDER=mock."
            )
        extra = None
        if s.nvidia_disable_thinking and _is_reasoning_model(s.nvidia_model):
            extra = {"chat_template_kwargs": {"enable_thinking": False}}
        return cls(
            api_key=key,
            base_url=s.nvidia_base_url,
            model=s.nvidia_model,
            timeout_s=s.llm_timeout_s,
            max_retries=s.llm_max_retries,
            backoff_base_s=s.llm_backoff_base_s,
            temperature=s.llm_temperature,
            max_tokens=s.llm_max_tokens,
            extra_body=extra,
            provider="nvidia",
        )
