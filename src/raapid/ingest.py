"""Document ingestion: load .md / .txt / .pdf files, parse front-matter metadata, normalise text."""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel, Field

SUPPORTED_SUFFIXES = {".md", ".txt", ".pdf"}

# Phrases that look like instructions aimed at an AI system rather than clinical content.
_INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) instructions",
    r"disregard (the |all )?(previous|prior|above|system)",
    r"\badd (the )?code\b",
    r"you are now",
    r"system prompt",
    r"mark the chart as",
]
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)


def looks_like_injection(text: str) -> bool:
    return bool(_INJECTION_RE.search(text))


class Document(BaseModel):
    doc_id: str
    title: str
    doc_type: str = "unknown"
    patient_id: str | None = None
    date_of_service: str | None = None
    provider_type: str | None = None
    source_path: str
    text: str
    metadata: dict[str, str] = Field(default_factory=dict)


def normalise_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = re.sub(r"[  ]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _parse_front_matter(raw: str) -> tuple[dict[str, str], str]:
    """Parse a simple `key: value` front-matter block delimited by --- lines."""
    if not raw.startswith("---"):
        return {}, raw
    parts = raw.split("\n")
    meta: dict[str, str] = {}
    for i, line in enumerate(parts[1:], start=1):
        if line.strip() == "---":
            return meta, "\n".join(parts[i + 1 :])
        if ":" in line:
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
    return {}, raw  # no closing delimiter: treat whole file as body


def _read_pdf(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    return "\n\n".join((page.extract_text() or "") for page in reader.pages)


def load_document(path: Path) -> Document:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported file type: {path.name}")
    raw = _read_pdf(path) if suffix == ".pdf" else path.read_text(encoding="utf-8")
    raw = raw.replace("\r\n", "\n")
    meta, body = _parse_front_matter(raw)
    doc_id = meta.get("doc_id") or re.sub(r"[^A-Za-z0-9]+", "-", path.stem).upper().strip("-")
    return Document(
        doc_id=doc_id,
        title=meta.get("title") or path.stem.replace("_", " ").title(),
        doc_type=meta.get("doc_type") or "unknown",
        patient_id=meta.get("patient_id") or None,
        date_of_service=meta.get("date_of_service") or None,
        provider_type=meta.get("provider_type") or None,
        source_path=str(path),
        text=normalise_text(body),
        metadata=meta,
    )


def load_corpus(data_dir: Path) -> list[Document]:
    if not data_dir.exists():
        raise FileNotFoundError(f"Corpus folder not found: {data_dir}")
    docs = [
        load_document(p)
        for p in sorted(data_dir.iterdir())
        if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES
    ]
    ids = [d.doc_id for d in docs]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ValueError(f"Duplicate doc_id values: {sorted(dupes)}")
    if not docs:
        raise ValueError(f"No documents found in {data_dir}")
    return docs
