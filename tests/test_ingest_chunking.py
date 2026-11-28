from raapid.chunking import chunk_document, estimate_tokens
from raapid.ingest import Document, load_corpus, normalise_text

from conftest import DATA_DIR


def test_corpus_loads_seven_synthetic_documents(docs):
    assert len(docs) == 7
    assert all(d.metadata.get("synthetic") == "true" for d in docs)
    assert {d.doc_id for d in docs} >= {"NOTE-P001", "NOTE-P002", "NOTE-P003", "DC-P004", "NOTE-P005",
                                        "POLICY-RA-001", "GUIDE-HCC-001"}


def test_front_matter_parsed(docs):
    d = next(d for d in docs if d.doc_id == "NOTE-P002")
    assert d.patient_id == "P-002"
    assert d.doc_type == "progress_note"
    assert not d.text.startswith("---")


def test_reference_docs_have_no_patient(docs):
    policy = next(d for d in docs if d.doc_id == "POLICY-RA-001")
    assert policy.patient_id is None


def test_chunk_ids_unique_and_offsets_exact(docs, chunks):
    ids = [c.chunk_id for c in chunks]
    assert len(ids) == len(set(ids))
    by_doc = {d.doc_id: d for d in docs}
    for c in chunks:
        assert by_doc[c.doc_id].text[c.char_start:c.char_end] == c.text


def test_sections_detected(chunks):
    sections = {c.section for c in chunks if c.doc_id == "NOTE-P001"}
    assert {"Assessment", "Plan", "Labs", "History of Present Illness"} <= sections


def test_injection_chunk_flagged(chunks):
    flagged = [c.chunk_id for c in chunks if c.suspicious]
    assert flagged == ["NOTE-P005-003"]


def test_long_section_is_windowed_with_overlap_and_whole_sentences():
    sentences = [f"Sentence number {i} describes a stable chronic finding in detail." for i in range(80)]
    doc = Document(doc_id="LONG", title="Long", source_path="x", text="## Findings\n" + " ".join(sentences))
    chunks = chunk_document(doc, max_tokens=100, overlap_tokens=20)
    assert len(chunks) > 3
    for c in chunks:
        assert c.token_estimate <= 100 + 15  # one sentence of slack at most
        assert c.text.startswith("Sentence number") and c.text.endswith(".")
    # consecutive windows overlap by at least one sentence
    for a, b in zip(chunks, chunks[1:]):
        assert b.char_start < a.char_end


def test_normalise_text():
    assert normalise_text("a  b\r\n\r\n\r\n\r\nc\t d ") == "a b\n\nc d"


def test_estimate_tokens():
    assert estimate_tokens("one two three four five six seven eight nine ten") == 13


def test_load_corpus_missing_dir(tmp_path):
    import pytest

    with pytest.raises(FileNotFoundError):
        load_corpus(tmp_path / "nope")


def test_data_dir_exists():
    assert DATA_DIR.exists()
