"""Output schemas. One Pydantic definition is the single source of truth: it generates the JSON
schema shown to the model (prompt + repair) and validates what comes back."""

from __future__ import annotations

import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_ICD_RE = re.compile(r"^[A-Z][0-9][0-9A-Z](\.[0-9A-Z]{1,4})?$")

Status = Literal["answered", "needs_review", "refused", "error"]


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_id: str
    chunk_id: str


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_id: str
    chunk_id: str
    quote: str = Field(min_length=3, description="Verbatim text copied from the chunk")


class SuggestedCode(BaseModel):
    model_config = ConfigDict(extra="forbid")
    icd10: str
    description: str
    hcc_category: str | None = None
    rationale: str
    evidence: list[Evidence] = Field(min_length=1)

    @field_validator("icd10")
    @classmethod
    def _icd_format(cls, v: str) -> str:
        v = v.strip().upper()
        if not _ICD_RE.match(v):
            raise ValueError(f"'{v}' is not a valid ICD-10-CM code format")
        return v


class Confidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    score: float = Field(ge=0.0, le=1.0)
    label: Literal["high", "medium", "low"]
    reasons: list[str] = Field(default_factory=list)


class ModelOutput(BaseModel):
    """What the LLM must return. Strict: unknown fields fail validation and trigger repair."""

    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1)
    citations: list[Citation] = Field(default_factory=list)
    suggested_codes: list[SuggestedCode] = Field(default_factory=list)
    confidence: Confidence
    missing_information: list[str] = Field(default_factory=list)
    insufficient_evidence: bool = False


class DroppedItem(BaseModel):
    item: str
    reason: str


class VerificationReport(BaseModel):
    passed: bool = True
    dropped_citations: list[DroppedItem] = Field(default_factory=list)
    dropped_codes: list[DroppedItem] = Field(default_factory=list)
    dropped_evidence: list[DroppedItem] = Field(default_factory=list)
    invalid_inline_refs: list[str] = Field(default_factory=list)
    tool_errors: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class RetrievedRef(BaseModel):
    chunk_id: str
    doc_id: str
    section: str
    score: float


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    llm_calls: int = 0

    def add(self, prompt: int, completion: int) -> None:
        self.prompt_tokens += prompt
        self.completion_tokens += completion
        self.llm_calls += 1


class ResponseMeta(BaseModel):
    retrieved: list[RetrievedRef] = Field(default_factory=list)
    best_retrieval_score: float = 0.0
    relevance_threshold: float = 0.0
    filters: dict[str, str] = Field(default_factory=dict)
    tool_calls: list[dict] = Field(default_factory=list)
    repair_attempts: int = 0
    repair_mode: str | None = None  # "repair" (fix bad JSON) or "regenerate" (no JSON returned)
    shape_fixes: list[str] = Field(default_factory=list)  # deterministic, meaning-preserving fixes applied
    usage: Usage = Field(default_factory=Usage)
    estimated_cost_usd: float = 0.0
    latency_ms: dict[str, float] = Field(default_factory=dict)
    llm_fallbacks: list[str] = Field(default_factory=list)  # primary-to-backup switches in this request
    error: str | None = None


class GroundedAnswer(BaseModel):
    """Final service response."""

    request_id: str
    status: Status
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    suggested_codes: list[SuggestedCode] = Field(default_factory=list)
    confidence: Confidence
    missing_information: list[str] = Field(default_factory=list)
    requires_human_review: bool = True
    review_reason: str = ""
    prompt_version: str
    model: str
    verification: VerificationReport = Field(default_factory=VerificationReport)
    meta: ResponseMeta = Field(default_factory=ResponseMeta)


def model_output_schema_text() -> str:
    """Compact JSON schema for prompts and the repair call."""
    return json.dumps(ModelOutput.model_json_schema(), separators=(",", ":"))
