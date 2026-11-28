"""Section-aware chunking with character offsets.

Strategy
--------
1. Split each document on section headers (markdown `## Heading` or a line like `HPI:`).
   Clinical notes are organised by section (HPI, Assessment, Plan...), and a section is
   usually one coherent unit of evidence, so it is the natural retrieval and citation unit.
2. If a section is longer than `max_tokens` (estimated), pack whole sentences into windows
   of at most `max_tokens`, carrying ~`overlap_tokens` of trailing sentences into the next
   window. Sentences are never split, so a quote can always be found verbatim in one chunk.
3. Every chunk keeps char_start/char_end into the normalised document text, plus doc and
   section metadata, so citations can be traced back to the exact span.
"""

from __future__ import annotations

import re

from pydantic import BaseModel

from raapid.ingest import Document, looks_like_injection

_MD_HEADER = re.compile(r"^#{1,6}\s+(.+?)\s*$")
_COLON_HEADER = re.compile(r"^([A-Z][A-Za-z /&()-]{1,40}):\s*$")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\"'])|\n+")


class Chunk(BaseModel):
    chunk_id: str
    doc_id: str
    doc_title: str
    doc_type: str
    patient_id: str | None = None
    section: str
    char_start: int
    char_end: int
    text: str
    token_estimate: int
    suspicious: bool = False  # contains instruction-like text (possible prompt injection)

    def embedding_text(self) -> str:
        """Text sent to the embedder: title and section give the vector extra context."""
        return f"{self.doc_title} | {self.section}\n{self.text}"


def estimate_tokens(text: str) -> int:
    return max(1, round(len(text.split()) * 1.3))


def _sections(text: str) -> list[tuple[str, int, int]]:
    """Return (section_name, body_start, body_end) spans over `text`."""
    headers: list[tuple[str, int, int]] = []  # name, header_start, body_start
    pos = 0
    for line in text.split("\n"):
        m = _MD_HEADER.match(line) or _COLON_HEADER.match(line)
        if m:
            headers.append((m.group(1).strip(), pos, pos + len(line) + 1))
        pos += len(line) + 1
    spans: list[tuple[str, int, int]] = []
    first_header = headers[0][1] if headers else len(text)
    if text[:first_header].strip():
        spans.append(("Preamble", 0, first_header))
    for i, (name, _hstart, body_start) in enumerate(headers):
        end = headers[i + 1][1] if i + 1 < len(headers) else len(text)
        spans.append((name, min(body_start, len(text)), end))
    return spans


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def _sentence_spans(text: str, start: int, end: int) -> list[tuple[int, int]]:
    spans, cursor = [], start
    for m in _SENTENCE_END.finditer(text, start, end):
        s, e = _trim(text, cursor, m.start())
        if e > s:
            spans.append((s, e))
        cursor = m.end()
    s, e = _trim(text, cursor, end)
    if e > s:
        spans.append((s, e))
    return spans


def _windows(text: str, start: int, end: int, max_tokens: int, overlap_tokens: int) -> list[tuple[int, int]]:
    sentences = _sentence_spans(text, start, end)
    if not sentences:
        return []
    windows: list[tuple[int, int]] = []
    i = 0
    while i < len(sentences):
        j, tokens = i, 0
        while j < len(sentences):
            t = estimate_tokens(text[sentences[j][0] : sentences[j][1]])
            if j > i and tokens + t > max_tokens:
                break
            tokens += t
            j += 1
        windows.append((sentences[i][0], sentences[j - 1][1]))
        if j >= len(sentences):
            break
        # step back over trailing sentences to create the overlap
        k, back = j, 0
        while k - 1 > i and back < overlap_tokens:
            k -= 1
            back += estimate_tokens(text[sentences[k][0] : sentences[k][1]])
        i = k if k > i else j
    return windows


def chunk_document(doc: Document, max_tokens: int = 400, overlap_tokens: int = 60) -> list[Chunk]:
    text = doc.text
    chunks: list[Chunk] = []
    for section, s_start, s_end in _sections(text):
        s_start, s_end = _trim(text, s_start, s_end)
        if s_end <= s_start:
            continue
        body = text[s_start:s_end]
        spans = (
            [(s_start, s_end)]
            if estimate_tokens(body) <= max_tokens
            else _windows(text, s_start, s_end, max_tokens, overlap_tokens)
        )
        for c_start, c_end in spans:
            piece = text[c_start:c_end]
            chunks.append(
                Chunk(
                    chunk_id=f"{doc.doc_id}-{len(chunks) + 1:03d}",
                    doc_id=doc.doc_id,
                    doc_title=doc.title,
                    doc_type=doc.doc_type,
                    patient_id=doc.patient_id,
                    section=section,
                    char_start=c_start,
                    char_end=c_end,
                    text=piece,
                    token_estimate=estimate_tokens(piece),
                    suspicious=looks_like_injection(piece),
                )
            )
    return chunks


def chunk_corpus(docs: list[Document], max_tokens: int = 400, overlap_tokens: int = 60) -> list[Chunk]:
    out: list[Chunk] = []
    for d in docs:
        out.extend(chunk_document(d, max_tokens, overlap_tokens))
    return out
