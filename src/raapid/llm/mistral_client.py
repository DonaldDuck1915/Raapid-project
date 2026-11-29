"""Mistral provider (primary): Mistral Large 4 through Mistral's OpenAI-compatible chat API."""

from __future__ import annotations

from raapid.config import ConfigError, Settings
from raapid.llm.openai_compat import OpenAICompatibleClient


class MistralClient(OpenAICompatibleClient):
    @classmethod
    def from_settings(cls, s: Settings) -> "MistralClient":
        key = s.mistral_api_key.get_secret_value().strip() if s.mistral_api_key else ""
        if not key:
            raise ConfigError(
                "MISTRAL_API_KEY is not set. Create a key at https://console.mistral.ai and put it "
                "in the .env file as MISTRAL_API_KEY=..., or choose another LLM_PROVIDER."
            )
        return cls(
            api_key=key,
            base_url=s.mistral_base_url,
            model=s.mistral_model,
            timeout_s=s.llm_timeout_s,
            max_retries=s.llm_max_retries,
            backoff_base_s=s.llm_backoff_base_s,
            temperature=s.llm_temperature,
            max_tokens=s.llm_max_tokens,
            provider="mistral",
        )
