"""Client for any OpenAI-compatible chat endpoint (Mistral, NVIDIA API catalog, Gemini)."""

from __future__ import annotations

import random
import re
import time
from typing import Any

from raapid.llm.base import LLMClient, LLMError, LLMResponse, ToolCall

_THINK_RE = re.compile(r"<think>.*?</think>\s*|^.*?</think>\s*", re.DOTALL | re.IGNORECASE)


def strip_reasoning(text: str | None) -> str | None:
    """Remove <think>...</think> reasoning blocks that some models put in the content field."""
    if text is None:
        return None
    return _THINK_RE.sub("", text).strip() if "</think>" in text.lower() else text


class OpenAICompatibleClient(LLMClient):
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        timeout_s: float = 60.0,
        max_retries: int = 2,
        backoff_base_s: float = 1.0,
        temperature: float = 0.0,
        max_tokens: int = 1500,
        sdk_client: Any | None = None,
        extra_body: dict[str, Any] | None = None,
        provider: str = "openai-compatible",
    ):
        self.extra_body = extra_body
        self.provider = provider
        if sdk_client is None:
            from openai import OpenAI

            # SDK retries disabled: we run our own backoff so retries are visible and testable.
            sdk_client = OpenAI(api_key=api_key, base_url=base_url, timeout=timeout_s, max_retries=0)
        self._client = sdk_client
        self.model = model
        self.max_retries = max_retries
        self.backoff_base_s = backoff_base_s
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.supports_json_mode = True

    @staticmethod
    def _retryable(exc: Exception) -> bool:
        try:
            import openai
        except ImportError:  # pragma: no cover
            return False
        if isinstance(exc, (openai.APIConnectionError, openai.APITimeoutError, openai.RateLimitError)):
            return True
        if isinstance(exc, openai.APIStatusError):
            return exc.status_code >= 500
        return False

    def _create(self, **kwargs: Any) -> Any:
        last: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                return self._client.chat.completions.create(**kwargs)
            except Exception as exc:  # noqa: BLE001
                last = exc
                if attempt >= self.max_retries or not self._retryable(exc):
                    break
                delay = self.backoff_base_s * (2**attempt) + random.uniform(0, 0.25)
                time.sleep(delay)
        raise LLMError(f"{type(last).__name__}: {last}") from last

    def chat(self, messages, tools=None, json_mode=False) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        if self.extra_body:
            kwargs["extra_body"] = self.extra_body
        if json_mode and not tools and self.supports_json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = self._create(**kwargs)
        except LLMError as exc:
            # Some endpoints reject response_format; retry once without it.
            if "response_format" in kwargs and "response_format" in str(exc).lower():
                self.supports_json_mode = False
                kwargs.pop("response_format")
                resp = self._create(**kwargs)
            else:
                raise
        choice = resp.choices[0]
        msg = choice.message
        calls = [
            ToolCall(id=tc.id or f"call_{i}", name=tc.function.name, arguments=tc.function.arguments or "{}")
            for i, tc in enumerate(getattr(msg, "tool_calls", None) or [])
        ]
        usage = getattr(resp, "usage", None)
        return LLMResponse(
            content=strip_reasoning(msg.content),  # reasoning never reaches the JSON parser
            tool_calls=calls,
            finish_reason=choice.finish_reason,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
            model=getattr(resp, "model", None) or self.model,
        )
