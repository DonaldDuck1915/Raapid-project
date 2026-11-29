"""Primary/backup LLM wrapper: if the primary fails after its own retries, the backup answers.

Every call records which model actually served it, so the audit log and the response's
`model` field always show the truth (for example after a mid-request switch).
"""

from __future__ import annotations

from raapid.llm.base import LLMClient, LLMError, LLMResponse


class FallbackLLMClient(LLMClient):
    def __init__(self, primary: LLMClient, backup: LLMClient):
        self.primary = primary
        self.backup = backup
        self.model = f"{primary.model} (backup: {backup.model})"
        self.fallback_events: list[str] = []

    def chat(self, messages, tools=None, json_mode=False) -> LLMResponse:
        try:
            resp = self.primary.chat(messages, tools=tools, json_mode=json_mode)
        except LLMError as exc:
            self.fallback_events.append(f"{self.primary.model} failed ({exc}); used {self.backup.model}")
            try:
                resp = self.backup.chat(messages, tools=tools, json_mode=json_mode)
            except LLMError as exc2:
                raise LLMError(f"primary and backup both failed: {exc} | {exc2}") from exc2
            resp.model = resp.model or self.backup.model
            return resp
        resp.model = resp.model or self.primary.model
        return resp
