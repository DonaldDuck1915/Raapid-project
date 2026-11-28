"""LLM provider abstraction. Select with the LLM_PROVIDER env var: nvidia | gemini | mock."""

from __future__ import annotations

from raapid.config import Settings
from raapid.llm.base import LLMClient, LLMError, LLMResponse, ToolCall


def build_llm_client(settings: Settings) -> LLMClient:
    provider = settings.llm_provider
    if provider == "nvidia":
        from raapid.llm.nvidia_client import NvidiaClient

        return NvidiaClient.from_settings(settings)
    if provider == "gemini":
        from raapid.llm.gemini_client import GeminiClient

        return GeminiClient.from_settings(settings)
    from raapid.llm.mock_client import RuleBasedMockLLM

    return RuleBasedMockLLM()


__all__ = ["LLMClient", "LLMError", "LLMResponse", "ToolCall", "build_llm_client"]
