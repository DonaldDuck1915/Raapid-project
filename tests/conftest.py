from __future__ import annotations

import json
from pathlib import Path

import pytest

from raapid.chunking import chunk_corpus
from raapid.config import PROJECT_ROOT, Settings
from raapid.embeddings import HashingEmbedder
from raapid.ingest import load_corpus
from raapid.llm.base import LLMResponse, ToolCall
from raapid.logging_utils import AuditLogger
from raapid.pipeline import Pipeline
from raapid.retrieval import Retriever
from raapid.vector_store import VectorStore

DATA_DIR = PROJECT_ROOT / "data" / "raw"

DIABETES_Q = "What ICD-10 code is supported for patient P-001's diabetes?"
DIABETES_CHUNK = "NOTE-P001-008"
DIABETES_QUOTE = "Type 2 diabetes mellitus with diabetic polyneuropathy"


@pytest.fixture(scope="session")
def docs():
    return load_corpus(DATA_DIR)


@pytest.fixture(scope="session")
def chunks(docs):
    return chunk_corpus(docs, 400, 60)


@pytest.fixture(scope="session")
def hash_store(chunks):
    emb = HashingEmbedder()
    return VectorStore(chunks, emb.encode([c.embedding_text() for c in chunks]), emb.name), emb


def test_settings(**overrides) -> Settings:
    base = dict(
        _env_file=None,
        llm_provider="mock",
        llm_backoff_base_s=0.0,
        llm_max_retries=2,
        tool_timeout_s=0.3,
        tool_fault="none",
        relevance_threshold=0.05,
        price_input_per_m=0.0,
        price_output_per_m=0.0,
    )
    base.update(overrides)
    return Settings(**base)


test_settings.__test__ = False  # not a pytest test


@pytest.fixture
def make_pipeline(hash_store, tmp_path):
    store, emb = hash_store

    def _make(llm, **overrides) -> Pipeline:
        s = test_settings(**overrides)
        retriever = Retriever(store, emb, top_k=s.top_k, threshold=s.relevance_threshold)
        return Pipeline(retriever, llm, s, AuditLogger(tmp_path / "audit.jsonl"))

    return _make


def output_json(**overrides) -> str:
    payload = {
        "answer": f"The note documents type 2 diabetes with diabetic polyneuropathy [{DIABETES_CHUNK}].",
        "citations": [{"doc_id": "NOTE-P001", "chunk_id": DIABETES_CHUNK}],
        "suggested_codes": [
            {
                "icd10": "E11.42",
                "description": "Type 2 diabetes mellitus with diabetic polyneuropathy",
                "hcc_category": "HCC 37",
                "rationale": "Assessed with A1c and treated with metformin and gabapentin.",
                "evidence": [{"doc_id": "NOTE-P001", "chunk_id": DIABETES_CHUNK, "quote": DIABETES_QUOTE}],
            }
        ],
        "confidence": {"score": 0.9, "label": "high", "reasons": ["explicit assessment"]},
        "missing_information": [],
        "insufficient_evidence": False,
    }
    payload.update(overrides)
    return json.dumps(payload)


def tool_call_response(arguments: dict, call_id: str = "call_1") -> LLMResponse:
    return LLMResponse(
        tool_calls=[ToolCall(id=call_id, name="lookup_icd10", arguments=json.dumps(arguments))],
        finish_reason="tool_calls", prompt_tokens=900, completion_tokens=25, model="scripted",
    )


def content_response(content: str, finish_reason: str = "stop") -> LLMResponse:
    return LLMResponse(content=content, finish_reason=finish_reason, prompt_tokens=1000,
                       completion_tokens=200, model="scripted")
