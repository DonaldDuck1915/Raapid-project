"""Provider-neutral LLM interface. Messages and tools use the OpenAI chat format."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field


class LLMError(RuntimeError):
    """The LLM call failed after retries (network, timeout, rate limit, server error)."""


class ToolCall(BaseModel):
    id: str
    name: str
    arguments: str  # raw JSON string as produced by the model


class LLMResponse(BaseModel):
    content: str | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    finish_reason: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str = ""


class LLMClient(ABC):
    model: str = "unknown"

    @abstractmethod
    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        """Run one chat completion. Must raise LLMError on unrecoverable failure."""
