"""NVIDIA API catalog client (default provider): meta/llama-3.3-70b-instruct via the OpenAI SDK."""

from __future__ import annotations

from raapid.config import ConfigError, Settings
from raapid.llm.openai_compat import OpenAICompatibleClient


class NvidiaClient(OpenAICompatibleClient):
    @classmethod
    def from_settings(cls, s: Settings) -> "NvidiaClient":
        key = s.nvidia_api_key.get_secret_value().strip() if s.nvidia_api_key else ""
        if not key:
            raise ConfigError(
                "NVIDIA_API_KEY is not set. Create a key at https://build.nvidia.com, put it in "
                "the .env file as NVIDIA_API_KEY=nvapi-..., or run with LLM_PROVIDER=mock."
            )
        return cls(
            api_key=key,
            base_url=s.nvidia_base_url,
            model=s.nvidia_model,
            timeout_s=s.llm_timeout_s,
            max_retries=s.llm_max_retries,
            backoff_base_s=s.llm_backoff_base_s,
            temperature=s.llm_temperature,
            max_tokens=s.llm_max_tokens,
        )
