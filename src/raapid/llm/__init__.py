"""LLM provider abstraction.

LLM_PROVIDER picks the primary (mistral | nvidia | gemini | mock); LLM_FALLBACK_PROVIDER picks
the backup (nvidia by default, or none). If the primary's key is missing but the backup's is
present, the backup is used on its own and a warning is printed.
"""

from __future__ import annotations

import sys

from raapid.config import ConfigError, Settings
from raapid.llm.base import LLMClient, LLMError, LLMResponse, ToolCall


def _build_one(provider: str, settings: Settings) -> LLMClient:
    if provider == "mistral":
        from raapid.llm.mistral_client import MistralClient

        return MistralClient.from_settings(settings)
    if provider == "nvidia":
        from raapid.llm.nvidia_client import NvidiaClient

        return NvidiaClient.from_settings(settings)
    if provider == "gemini":
        from raapid.llm.gemini_client import GeminiClient

        return GeminiClient.from_settings(settings)
    if provider == "mock":
        from raapid.llm.mock_client import RuleBasedMockLLM

        return RuleBasedMockLLM()
    raise ConfigError(f"Unknown LLM provider '{provider}'")


def build_llm_client(settings: Settings) -> LLMClient:
    primary_name = settings.llm_provider
    backup_name = settings.llm_fallback_provider
    if primary_name == "mock" or backup_name in ("none", primary_name):
        return _build_one(primary_name, settings)

    primary_err = backup_err = None
    primary = backup = None
    try:
        primary = _build_one(primary_name, settings)
    except ConfigError as exc:
        primary_err = exc
    try:
        backup = _build_one(backup_name, settings)
    except ConfigError as exc:
        backup_err = exc

    if primary and backup:
        from raapid.llm.fallback import FallbackLLMClient

        return FallbackLLMClient(primary, backup)
    if primary:
        return primary
    if backup:
        print(f"Warning: {primary_err} Using the backup provider '{backup_name}' ({backup.model}) only.",
              file=sys.stderr)
        return backup
    raise ConfigError(f"No LLM provider is configured. {primary_err} {backup_err}")


__all__ = ["LLMClient", "LLMError", "LLMResponse", "ToolCall", "build_llm_client"]
