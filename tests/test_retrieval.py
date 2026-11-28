"""Retrieval tests. The semantic tests use the real local MiniLM model (cached after first use)."""

import pytest

from raapid.config import get_settings
from raapid.retrieval import Retriever, extract_patient_id
from raapid.vector_store import VectorStore


@pytest.fixture(scope="module")
def real_retriever(chunks):
    from raapid.embeddings import SentenceTransformerEmbedder

    emb = SentenceTransformerEmbedder(get_settings().embedding_model)
    store = VectorStore(chunks, emb.encode([c.embedding_text() for c in chunks]), emb.name)
    return Retriever(store, emb, top_k=5, threshold=0.30)


def test_extract_patient_id():
    assert extract_patient_id("codes for patient P-002?") == "P-002"
    assert extract_patient_id("codes for p003") == "P-003"
    assert extract_patient_id("what is MEAT?") is None


def test_policy_question_hits_meat_section(real_retriever):
    res = real_retriever.retrieve("According to the coding policy, what are the MEAT criteria?")
    assert res.hits[0].chunk.chunk_id == "POLICY-RA-001-003"


def test_patient_query_is_chart_scoped(real_retriever):
    res = real_retriever.retrieve("What ICD-10 code is supported for patient P-001's diabetes?")
    ids = [h.chunk.chunk_id for h in res.hits]
    assert "NOTE-P001-008" in ids  # the Assessment section
    assert all(h.chunk.patient_id in (None, "P-001") for h in res.hits)  # no other patient's chart
    assert res.filters == {"patient_id": "P-001"}


@pytest.mark.parametrize("q", ["What is the capital of France?", "How do I bake sourdough bread?",
                               "Who won the 2022 football world cup?"])
def test_off_topic_returns_nothing(real_retriever, q):
    res = real_retriever.retrieve(q)
    assert res.is_empty and res.best_score < 0.30


def test_doc_type_filter(real_retriever):
    res = real_retriever.retrieve("heart failure", doc_type="hcc_reference")
    assert res.hits and all(h.chunk.doc_type == "hcc_reference" for h in res.hits)


def test_empty_query(real_retriever):
    assert real_retriever.retrieve("   ").is_empty


def test_store_roundtrip(tmp_path, hash_store):
    store, emb = hash_store
    store.save(tmp_path)
    loaded = VectorStore.load(tmp_path)
    assert len(loaded) == len(store) and loaded.embedder_name == emb.name


def test_store_load_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        VectorStore.load(tmp_path / "missing")
