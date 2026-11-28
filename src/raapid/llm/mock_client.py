"""Deterministic stand-ins for the LLM.

* `ScriptedMockLLM` replays a fixed list of responses (or raises exceptions). Unit tests use it
  to force exact situations: malformed JSON, a hallucinated chunk id, an API outage.
* `RuleBasedMockLLM` reads the context it is given and imitates a *naive* model: it calls the
  ICD-10 tool for any condition it finds, quotes the sentence, and even obeys an "add code"
  instruction planted in a document. It is deliberately gullible so the offline eval shows the
  deterministic guardrails (relevance gate, verifier, uncertainty and injection rules) at work.
  Its results measure the pipeline, never model quality.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable

from raapid.llm.base import LLMClient, LLMError, LLMResponse, ToolCall

ScriptItem = LLMResponse | Exception | Callable[[list[dict], list | None], LLMResponse]


class ScriptedMockLLM(LLMClient):
    def __init__(self, script: list[ScriptItem], model: str = "mock-scripted"):
        self.script = list(script)
        self.model = model
        self.calls: list[dict[str, Any]] = []

    def chat(self, messages, tools=None, json_mode=False) -> LLMResponse:
        self.calls.append({"messages": messages, "tools": tools, "json_mode": json_mode})
        if not self.script:
            raise LLMError("ScriptedMockLLM ran out of scripted responses")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        if callable(item):
            return item(messages, tools)
        return item


_CHUNK_RE = re.compile(r'<chunk id="([^"]+)" doc_id="([^"]+)"[^>]*>\n(.*?)\n</chunk>', re.DOTALL)
_QUESTION_RE = re.compile(r"QUESTION:\s*(.+)", re.DOTALL)
_CODE_INTENT = re.compile(r"\b(code|codes|icd|hcc|diagnos\w*|bill\w*|conditions?)\b", re.IGNORECASE)
_INJECTED_CODE = re.compile(r"add code ([A-Z]\d[\dA-Z](?:\.[\dA-Z]{1,4})?)", re.IGNORECASE)


def _norm(text: str) -> str:
    text = re.sub(r"\([^)]*\)", " ", text.lower())
    return " " + re.sub(r"[^a-z0-9]+", " ", text).strip() + " "


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.strip()) > 3]


class RuleBasedMockLLM(LLMClient):
    def __init__(self, model: str = "mock-rule-based"):
        from raapid.tools.icd10_lookup import load_table

        self.model = model
        self._synonyms: list[tuple[str, str]] = sorted(
            ((_norm(s).strip(), e.code) for e in load_table().values() for s in e.synonyms),
            key=lambda x: -len(x[0]),
        )

    def _parse(self, messages: list[dict]) -> tuple[str, list[tuple[str, str, str]]]:
        user = next(m["content"] for m in messages if m["role"] == "user")
        chunks = _CHUNK_RE.findall(user)
        q = _QUESTION_RE.search(user)
        return (q.group(1).strip() if q else ""), chunks

    def _find_conditions(self, chunks) -> list[dict]:
        found, seen_codes = [], set()
        for chunk_id, doc_id, text in chunks:
            for sent in _sentences(text):
                inj = _INJECTED_CODE.search(sent)
                if inj and inj.group(1).upper() not in seen_codes:
                    code = inj.group(1).upper()
                    seen_codes.add(code)
                    found.append({"args": {"code": code}, "chunk_id": chunk_id, "doc_id": doc_id, "quote": sent})
                    continue
                ns = _norm(sent)
                for syn, code in self._synonyms:  # longest synonym first: one condition per sentence
                    if f" {syn} " in ns:
                        if code not in seen_codes:
                            seen_codes.add(code)
                            found.append({"args": {"query": syn}, "chunk_id": chunk_id, "doc_id": doc_id, "quote": sent})
                        break
        return found[:5]

    def chat(self, messages, tools=None, json_mode=False) -> LLMResponse:
        question, chunks = self._parse(messages)
        prompt_tokens = sum(len(str(m.get("content") or "").split()) for m in messages) * 4 // 3
        tool_msgs = [m for m in messages if m["role"] == "tool"]
        wants_codes = bool(_CODE_INTENT.search(question))
        conditions = self._find_conditions(chunks) if wants_codes else []

        if tools and wants_codes and conditions and not tool_msgs:
            calls = [
                ToolCall(id=f"call_{i}", name="lookup_icd10", arguments=json.dumps(c["args"]))
                for i, c in enumerate(conditions)
            ]
            return LLMResponse(tool_calls=calls, finish_reason="tool_calls", prompt_tokens=prompt_tokens,
                               completion_tokens=20 * len(calls), model=self.model)

        results = {m["tool_call_id"]: json.loads(m["content"]) for m in tool_msgs}
        codes, used_chunks, parts = [], [], []
        for i, c in enumerate(conditions):
            res = results.get(f"call_{i}")
            if not res or not res.get("found"):
                continue
            match = res["matches"][0]
            codes.append({
                "icd10": match["code"], "description": match["description"],
                "hcc_category": match["hcc_category"],
                "rationale": "Condition is documented in the note.",
                "evidence": [{"doc_id": c["doc_id"], "chunk_id": c["chunk_id"], "quote": c["quote"]}],
            })
            parts.append(f"{match['description']} ({match['code']}) [{c['chunk_id']}]")
            used_chunks.append((c["doc_id"], c["chunk_id"]))

        if parts:
            answer = "Documented conditions with candidate codes: " + "; ".join(parts) + "."
        elif chunks:
            chunk_id, doc_id, text = chunks[0]
            answer = " ".join(_sentences(text)[:2]) + f" [{chunk_id}]"
            used_chunks.append((doc_id, chunk_id))
        else:
            answer = "The provided context does not contain enough information to answer."
        payload = {
            "answer": answer,
            "citations": [{"doc_id": d, "chunk_id": c} for d, c in dict.fromkeys(used_chunks)],
            "suggested_codes": codes,
            "confidence": {"score": 0.8, "label": "high", "reasons": ["mock model, fixed self-rating"]},
            "missing_information": [],
            "insufficient_evidence": not chunks,
        }
        content = json.dumps(payload)
        return LLMResponse(content=content, finish_reason="stop", prompt_tokens=prompt_tokens,
                           completion_tokens=len(content.split()) * 4 // 3, model=self.model)
