"""Retrieval: embed the query, apply metadata filters, return top-k chunks above a threshold."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
from pydantic import BaseModel

from raapid.chunking import Chunk, chunk_corpus
from raapid.embeddings import Embedder
from raapid.ingest import load_corpus
from raapid.vector_store import VectorStore

_PATIENT_RE = re.compile(r"\bP-?(\d{3})\b", re.IGNORECASE)
_PATIENT_PHRASE_RE = re.compile(r"\b(?:for |of )?(?:the )?(?:patient\s+)?P-?\d{3}(?:'s)?\b", re.IGNORECASE)
ADMIN_SECTIONS = {"preamble", "patient", "signature"}
ADMIN_SECTION_WEIGHT = 0.8


class RetrievedChunk(BaseModel):
    chunk: Chunk
    score: float


class RetrievalResult(BaseModel):
    query: str
    hits: list[RetrievedChunk]  # top-k chunks at or above the threshold
    best_score: float  # best score before thresholding (useful for diagnosing refusals)
    threshold: float
    filters: dict[str, str]

    @property
    def is_empty(self) -> bool:
        return not self.hits


def extract_patient_id(query: str) -> str | None:
    m = _PATIENT_RE.search(query)
    return f"P-{m.group(1)}" if m else None


class Retriever:
    def __init__(self, store: VectorStore, embedder: Embedder, top_k: int = 5, threshold: float = 0.3,
                 reference_k: int = 2, chart_k: int = 8):
        self.chart_k = chart_k
        self.store = store
        self.embedder = embedder
        self.top_k = top_k
        self.threshold = threshold
        self.reference_k = reference_k

    def _mask(self, patient_id: str | None, doc_type: str | None) -> np.ndarray | None:
        if not patient_id and not doc_type:
            return None
        keep = []
        for c in self.store.chunks:
            ok = True
            if patient_id:
                # Patient-scoped query: that patient's chunks plus non-patient reference docs.
                # Never another patient's chart (prevents cross-patient leakage).
                ok = c.patient_id in (None, patient_id)
            if doc_type:
                ok = ok and c.doc_type == doc_type
            keep.append(ok)
        return np.array(keep, dtype=bool)

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        threshold: float | None = None,
        doc_type: str | None = None,
        patient_id: str | None = None,
    ) -> RetrievalResult:
        """Top-k cosine retrieval with a threshold.

        For a patient-scoped query (e.g. "...for patient P-002..."), retrieval is chart-scoped:
        up to k chunks from that patient's own documents, plus up to `reference_k` chunks from
        reference documents (policy, HCC guide). Without this split, reference text that
        mentions codes generically outranks the patient's own Assessment section.
        """
        k = top_k or self.top_k
        tau = self.threshold if threshold is None else threshold
        patient_id = patient_id or extract_patient_id(query)
        filters = {k_: v for k_, v in {"patient_id": patient_id, "doc_type": doc_type}.items() if v}
        if not query.strip():
            return RetrievalResult(query=query, hits=[], best_score=0.0, threshold=tau, filters=filters)
        # The patient id is handled by the metadata filter; as text it only adds noise that
        # pulls administrative chunks (header, signature) above the clinical sections.
        semantic_query = _PATIENT_PHRASE_RE.sub(" ", query).strip() or query
        qvec = self.embedder.encode([semantic_query])[0]
        ranked = [
            (c, s * ADMIN_SECTION_WEIGHT if c.section.lower() in ADMIN_SECTIONS else s)
            for c, s in self.store.search(qvec, self._mask(patient_id, doc_type))
        ]
        ranked.sort(key=lambda x: -x[1])
        best = ranked[0][1] if ranked else 0.0
        above = [(c, s) for c, s in ranked if s >= tau]
        if patient_id:
            # Chart-scoped retrieval: a single patient's chart is small, so take its clinical
            # sections by rank without a similarity floor (up to chart_k). Top-k with a floor
            # drops weakly-worded Assessment sections, which is a silent omission in coding.
            chart = [
                x for x in ranked
                if x[0].patient_id == patient_id and x[0].section.lower() not in ADMIN_SECTIONS
            ][: self.chart_k]
            if not above:
                chart = []  # nothing in the corpus clears the threshold: let the relevance gate refuse
            reference = [x for x in above if x[0].patient_id is None][: self.reference_k]
            selected = sorted(chart + reference, key=lambda x: -x[1])
        else:
            selected = above[:k]
        hits = [RetrievedChunk(chunk=c, score=round(s, 4)) for c, s in selected]
        return RetrievalResult(query=query, hits=hits, best_score=round(best, 4), threshold=tau, filters=filters)


def build_index(data_dir: Path, index_dir: Path, embedder: Embedder, max_tokens: int, overlap: int) -> VectorStore:
    docs = load_corpus(data_dir)
    chunks = chunk_corpus(docs, max_tokens, overlap)
    vectors = embedder.encode([c.embedding_text() for c in chunks])
    store = VectorStore(chunks, vectors, embedder.name)
    store.save(index_dir)
    return store
