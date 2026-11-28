"""Optional Gemini provider, through Google's OpenAI-compatible endpoint.

Using the OpenAI-compatible endpoint (instead of the google-genai SDK) keeps one code path for
tool calling and message formats across providers. See docs/DECISIONS.md.
"""

from __future__ import annotations

from raapid.config import ConfigError, Settings
from raapid.llm.openai_compat import OpenAICompatibleClient


class GeminiClient(OpenAICompatibleClient):
    @classmethod
    def from_settings(cls, s: Settings) -> "GeminiClient":
        key = s.gemini_api_key.get_secret_value().strip() if s.gemini_api_key else ""
        if not key:
            raise ConfigError(
                "GEMINI_API_KEY is not set. Create a key at https://aistudio.google.com and put it "
                "in .env, or choose another LLM_PROVIDER."
            )
        return cls(
            api_key=key,
            base_url=s.gemini_base_url,
            model=s.gemini_model,
            timeout_s=s.llm_timeout_s,
            max_retries=s.llm_max_retries,
            backoff_base_s=s.llm_backoff_base_s,
            temperature=s.llm_temperature,
            max_tokens=s.llm_max_tokens,
        )
