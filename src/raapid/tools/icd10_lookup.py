"""Mock ICD-10-CM lookup tool, exposed to the LLM through real function calling.

The tool is the only allowed source of codes: the verifier rejects any code in the final
answer that did not come back from a successful call to this tool in the same request.
"""

from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

_DATA_PATH = Path(__file__).with_name("icd10_data.json")
_CODE_RE = re.compile(r"^[A-Z][0-9][0-9A-Z](\.[0-9A-Z]{1,4})?$")
_STOPWORDS = {"with", "without", "of", "the", "and", "a", "an", "type", "unspecified", "disease", "for"}

# Shared executor so a hung tool call cannot block the request thread beyond the timeout.
_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="tool")


class ICD10Entry(BaseModel):
    code: str
    description: str
    hcc_category: str | None
    hcc_v28: bool
    billable: bool
    synonyms: list[str] = Field(default_factory=list)


class LookupArgs(BaseModel):
    """Validated tool input. At least one of query / code is required."""

    model_config = {"extra": "forbid"}

    query: str | None = Field(default=None, max_length=200)
    code: str | None = Field(default=None, max_length=10)

    @field_validator("code")
    @classmethod
    def _code_format(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        v = v.strip().upper()
        if not _CODE_RE.match(v):
            raise ValueError(f"'{v}' is not a valid ICD-10-CM code format")
        return v

    @field_validator("query")
    @classmethod
    def _query_clean(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @model_validator(mode="after")
    def _one_required(self) -> "LookupArgs":
        if not self.query and not self.code:
            raise ValueError("provide 'query' (condition text) or 'code' (ICD-10 code)")
        return self


class CodeMatch(BaseModel):
    code: str
    description: str
    hcc_category: str | None
    hcc_v28: bool
    billable: bool
    match_score: float


class ToolError(BaseModel):
    type: Literal["invalid_arguments", "timeout", "exception", "unknown_tool"]
    message: str


class LookupResult(BaseModel):
    found: bool
    matches: list[CodeMatch] = Field(default_factory=list)
    error: ToolError | None = None
    source: str = "mock_icd10_v1"
    note: str = "Mock data. A certified coder must confirm every code."


@lru_cache(maxsize=1)
def load_table() -> dict[str, ICD10Entry]:
    payload = json.loads(_DATA_PATH.read_text(encoding="utf-8"))
    return {e["code"]: ICD10Entry(**e) for e in payload["codes"]}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOPWORDS}


def _score(query: str, entry: ICD10Entry) -> float:
    q = query.lower().strip()
    if any(q == s for s in entry.synonyms) or q == entry.description.lower():
        return 1.0
    qt = _tokens(q)
    if not qt:
        return 0.0
    best = 0.0
    for cand in [entry.description, *entry.synonyms]:
        ct = _tokens(cand)
        if not ct:
            continue
        overlap = len(qt & ct)
        # F1-style overlap: rewards matching all of the candidate's key words
        p, r = overlap / len(qt), overlap / len(ct)
        if p + r:
            best = max(best, 2 * p * r / (p + r))
    return round(best, 3)


def lookup_icd10(query: str | None = None, code: str | None = None, max_results: int = 3) -> LookupResult:
    """Pure lookup against the mock table. Raises ValidationError on bad arguments."""
    args = LookupArgs(query=query, code=code)
    table = load_table()
    if args.code:
        entry = table.get(args.code)
        if entry is None:
            return LookupResult(found=False)
        return LookupResult(found=True, matches=[CodeMatch(**entry.model_dump(exclude={"synonyms"}), match_score=1.0)])
    scored = sorted(((_score(args.query or "", e), e) for e in table.values() if e.billable), key=lambda x: -x[0])
    matches = [
        CodeMatch(**e.model_dump(exclude={"synonyms"}), match_score=s) for s, e in scored[:max_results] if s >= 0.5
    ]
    return LookupResult(found=bool(matches), matches=matches)


def _run_with_fault(args: dict, fault: str, timeout_s: float) -> LookupResult:
    if fault == "timeout":
        time.sleep(timeout_s + 0.5)  # simulated slow dependency; the caller's timeout fires first
    if fault == "error":
        raise RuntimeError("simulated ICD-10 service failure (HTTP 503)")
    return lookup_icd10(**args)


def execute_tool_call(
    name: str, raw_arguments: str | dict | None, timeout_s: float = 2.0, fault: str = "none"
) -> LookupResult:
    """Validate arguments, run the tool with a timeout, and always return a LookupResult.

    Errors are returned as structured results (never raised) so the model and the verifier
    can see them and the request can be downgraded instead of crashing.
    """
    if name != "lookup_icd10":
        return LookupResult(found=False, error=ToolError(type="unknown_tool", message=f"No tool named '{name}'"))
    try:
        args = json.loads(raw_arguments) if isinstance(raw_arguments, str) else dict(raw_arguments or {})
        if not isinstance(args, dict):
            raise ValueError("arguments must be a JSON object")
        validated = LookupArgs(**args).model_dump()
    except (json.JSONDecodeError, ValueError, ValidationError, TypeError) as exc:
        return LookupResult(found=False, error=ToolError(type="invalid_arguments", message=str(exc)[:300]))
    future = _EXECUTOR.submit(_run_with_fault, validated, fault, timeout_s)
    try:
        result = future.result(timeout=timeout_s)
    except FutureTimeout:
        future.cancel()
        return LookupResult(found=False, error=ToolError(type="timeout", message=f"lookup exceeded {timeout_s}s"))
    except Exception as exc:  # noqa: BLE001 - any tool failure becomes a structured error
        return LookupResult(found=False, error=ToolError(type="exception", message=str(exc)[:300]))
    return LookupResult.model_validate(result.model_dump())  # validate output shape too


ICD10_TOOL_SPEC = {
    "type": "function",
    "function": {
        "name": "lookup_icd10",
        "description": (
            "Look up ICD-10-CM diagnosis codes in RAAPID's reference table. Pass the documented "
            "condition as 'query' (for example 'type 2 diabetes with diabetic polyneuropathy') or "
            "an exact code as 'code'. Returns matching codes with descriptions and HCC categories. "
            "This is the only permitted source of ICD-10 codes."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Condition text exactly as documented."},
                "code": {"type": "string", "description": "An ICD-10-CM code to verify, e.g. E11.42."},
            },
            "additionalProperties": False,
        },
    },
}
