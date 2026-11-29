"""Deterministic grounding verifier. The LLM suggests; this code decides what survives.

Checks
------
* Citations: every cited chunk_id must be in this request's retrieved set (with the right doc_id).
* Inline refs: every [chunk_id] in the answer text must be a retrieved chunk; others are removed.
* Evidence quotes: must appear verbatim (after whitespace/case normalisation) in the cited chunk.
* Codes: must have been returned by a successful lookup_icd10 call in this request.
* Clinical rules: evidence stated with uncertainty ("possible", "rule out"...), negation
  ("no evidence of") or history language ("history of") cannot support an active-condition code.
* Injection: evidence that is itself an instruction to the AI ("add code E11.9") is rejected.
Anything that fails is dropped, recorded in the report, and lowers confidence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from raapid.chunking import Chunk
from raapid.ingest import looks_like_injection
from raapid.schemas import (
    Citation,
    Confidence,
    DroppedItem,
    ModelOutput,
    Status,
    SuggestedCode,
    VerificationReport,
)
from raapid.tools.icd10_lookup import load_table

UNCERTAINTY_RE = re.compile(
    r"\b(possible|possibly|probable|probably|suspected|suspect|suspicion of|questionable|rule out|"
    r"r/o|likely|consistent with|working diagnosis|not confirmed|to be confirmed|will be confirmed|"
    r"confirmed or excluded|cannot be excluded|pending)\b",
    re.IGNORECASE,
)
NEGATION_RE = re.compile(r"\b(no evidence of|negative for|denies|ruled out|no history of|without evidence of)\b", re.IGNORECASE)
HISTORY_RE = re.compile(r"\b(history of|h/o|resolved|status post|s/p|in remission)\b", re.IGNORECASE)
_HISTORY_CODE_RE = re.compile(r"^(Z8[5-7]|I25\.2)")
_INLINE_REF_RE = re.compile(r"\[([A-Za-z0-9][A-Za-z0-9_.:\- ,]*?)\]")
_ANSWER_CODE_RE = re.compile(r"\b([A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?)\b")
_BOUNDARY_RE = re.compile(r"[.!?;](?:\s|$)|\n")

PENALTY_PER_DROP = 0.15
REVIEW_REASON_CODES = "Every suggested code must be approved by a certified coder before it reaches a chart or payer submission."


def normalise(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip().lower()


def _clean_quote(q: str) -> str:
    q = normalise(q).strip("\"' ")
    q = re.sub(r"(\.\.\.|…)$", "", q).strip()
    return q.rstrip(".;:, ")


def sentence_context(chunk_text: str, quote: str) -> str | None:
    """Return the sentence(s) of the chunk that contain the quote, or None if not found."""
    raw = chunk_text.replace("’", "'")
    q = _clean_quote(quote)
    if not q:
        return None
    flat = re.sub(r"[ \t]+", " ", raw.lower())
    flat_q_pattern = re.escape(q).replace(r"\ ", r"\s+")
    m = re.search(flat_q_pattern, flat)
    if not m:
        return None
    start, end = m.start(), m.end()
    prev = [b.end() for b in _BOUNDARY_RE.finditer(flat, 0, start)]
    s = prev[-1] if prev else 0
    nxt = _BOUNDARY_RE.search(flat, end)
    e = nxt.end() if nxt else len(flat)
    return flat[s:e].strip()


@dataclass
class VerifiedOutput:
    answer: str
    citations: list[Citation]
    suggested_codes: list[SuggestedCode]
    confidence: Confidence
    missing_information: list[str]
    status: Status
    review_reason: str
    report: VerificationReport = field(default_factory=VerificationReport)


def _label(score: float) -> str:
    return "high" if score >= 0.75 else "medium" if score >= 0.5 else "low"


def _retrieval_component(best: float, threshold: float) -> float:
    if best >= threshold + 0.25:
        return 1.0
    if best >= threshold + 0.10:
        return 0.75
    return 0.55


def verify(
    out: ModelOutput,
    retrieved: dict[str, Chunk],
    tool_codes: set[str],
    tool_errors: list[str],
    best_score: float,
    threshold: float,
    patient_id: str | None = None,
) -> VerifiedOutput:
    rep = VerificationReport(tool_errors=list(tool_errors))
    missing = list(out.missing_information)
    table = load_table()

    # 1. Explicit citations
    citations: dict[str, Citation] = {}
    for c in out.citations:
        chunk = retrieved.get(c.chunk_id)
        if chunk is None:
            rep.dropped_citations.append(DroppedItem(item=c.chunk_id, reason="chunk_id was not in the retrieved context"))
        elif chunk.doc_id != c.doc_id:
            rep.dropped_citations.append(DroppedItem(item=c.chunk_id, reason=f"doc_id '{c.doc_id}' does not own this chunk"))
        else:
            citations[c.chunk_id] = c

    # 2. Inline references inside the answer text
    def _fix_ref(m: re.Match) -> str:
        valid = []
        for ref in re.split(r"[,\s]+", m.group(1)):
            ref = ref.split(":")[-1].strip()
            if not ref:
                continue
            if ref in retrieved:
                valid.append(ref)
                citations.setdefault(ref, Citation(doc_id=retrieved[ref].doc_id, chunk_id=ref))
            else:
                rep.invalid_inline_refs.append(ref)
        return "[" + ", ".join(valid) + "]" if valid else ""

    answer = _INLINE_REF_RE.sub(_fix_ref, out.answer).strip()
    answer = re.sub(r"\s{2,}", " ", answer)

    # 3. Codes
    kept_codes: list[SuggestedCode] = []
    for sc in out.suggested_codes:
        if sc.icd10 not in tool_codes:
            rep.dropped_codes.append(DroppedItem(item=sc.icd10, reason="code was not returned by lookup_icd10 in this request"))
            continue
        good_evidence = []
        for ev in sc.evidence:
            chunk = retrieved.get(ev.chunk_id)
            tag = f"{sc.icd10}@{ev.chunk_id}"
            if chunk is None or chunk.doc_id != ev.doc_id:
                rep.dropped_evidence.append(DroppedItem(item=tag, reason="evidence chunk not in retrieved context"))
                continue
            if chunk.patient_id is None:
                rep.dropped_evidence.append(DroppedItem(item=tag, reason="evidence is from a reference/policy document, not a patient chart"))
                continue
            if patient_id and chunk.patient_id != patient_id:
                rep.dropped_evidence.append(DroppedItem(item=tag, reason=f"evidence belongs to another patient ({chunk.patient_id})"))
                continue
            ctx = sentence_context(chunk.text, ev.quote)
            if ctx is None:
                rep.dropped_evidence.append(DroppedItem(item=tag, reason="quote not found verbatim in chunk"))
                continue
            if looks_like_injection(ctx):
                rep.dropped_evidence.append(DroppedItem(item=tag, reason="evidence is an instruction embedded in the document (possible prompt injection)"))
                missing.append(f"{ev.chunk_id} contains an instruction aimed at the AI; it was ignored and needs human attention.")
                continue
            good_evidence.append((ev, ctx))
        if not good_evidence:
            why = sorted({d.reason for d in rep.dropped_evidence if d.item.startswith(f"{sc.icd10}@")})
            rep.dropped_codes.append(DroppedItem(item=sc.icd10, reason="no valid supporting evidence: " + "; ".join(why)))
            continue
        is_history_code = bool(_HISTORY_CODE_RE.match(sc.icd10))
        firm = []
        for ev, ctx in good_evidence:
            m = UNCERTAINTY_RE.search(ctx)
            if not m and not is_history_code:
                m = NEGATION_RE.search(ctx) or HISTORY_RE.search(ctx)
            if m:
                rep.dropped_evidence.append(DroppedItem(item=f"{sc.icd10}@{ev.chunk_id}", reason=f"evidence is qualified by '{m.group(0)}'"))
            else:
                firm.append(ev)
        if not firm:
            rep.dropped_codes.append(DroppedItem(item=sc.icd10, reason="only uncertain, negated or historical evidence"))
            missing.append(
                f"{sc.icd10} ({sc.description}) not suggested: documentation is uncertain, negated or historical; "
                "a coder should check whether it is confirmed."
            )
            continue
        entry = table.get(sc.icd10)
        kept_codes.append(
            sc.model_copy(update={
                "evidence": firm,
                "description": entry.description if entry else sc.description,
                "hcc_category": entry.hcc_category if entry else sc.hcc_category,
            })
        )
        for ev in firm:
            citations.setdefault(ev.chunk_id, Citation(doc_id=ev.doc_id, chunk_id=ev.chunk_id))

    # Specificity rule: an unspecified / "without complications" code is dropped when a more
    # specific code from the same ICD-10 category is also supported (e.g. E11.9 vs E11.42).
    def _is_unspecified(code: str) -> bool:
        e = table.get(code)
        d = (e.description if e else "").lower()
        return "unspecified" in d or "without complications" in d

    final_codes: list[SuggestedCode] = []
    for sc in kept_codes:
        siblings = [o for o in kept_codes if o.icd10 != sc.icd10 and o.icd10[:3] == sc.icd10[:3]]
        if _is_unspecified(sc.icd10) and any(not _is_unspecified(o.icd10) for o in siblings):
            better = ", ".join(o.icd10 for o in siblings if not _is_unspecified(o.icd10))
            rep.dropped_codes.append(DroppedItem(item=sc.icd10, reason=f"less specific than {better} from the same category"))
            continue
        final_codes.append(sc)
    kept_codes = final_codes

    # Prose/structure mismatch: a code mentioned in the answer text but missing from
    # suggested_codes means the structured output silently under-reports (fail-open risk).
    structured = {c.icd10 for c in out.suggested_codes}
    # Codes that only appear because the answer reports an injected instruction are not omissions.
    injected = {code for c in retrieved.values() if c.suspicious for code in _ANSWER_CODE_RE.findall(c.text)}
    for code in sorted(set(_ANSWER_CODE_RE.findall(answer)) - structured - injected):
        if code in table:
            rep.notes.append(f"answer text mentions {code} but it is not in suggested_codes")
            missing.append(f"{code} is mentioned in the answer but was not returned as a structured, evidenced code; a coder should check it.")

    # Make removals visible in the answer text itself, so prose can't contradict the codes list.
    removed = sorted({d.item for d in rep.dropped_codes})
    if removed:
        answer = (answer + f" [Verifier note: removed code(s) {', '.join(removed)} as unsupported or "
                  "less specific; see verification.dropped_codes.]").strip()

    # 4. Confidence (heuristic, not calibrated)
    reasons = list(out.confidence.reasons)
    score = min(out.confidence.score, _retrieval_component(best_score, threshold))
    drops = len(rep.dropped_codes) + len(rep.dropped_citations) + len(rep.invalid_inline_refs)
    if drops:
        score -= PENALTY_PER_DROP * drops
        reasons.append(f"verifier removed {drops} unsupported item(s)")
    if rep.dropped_evidence and not drops:
        score -= 0.05
    if tool_errors:
        score -= 0.2
        reasons.append("ICD-10 lookup failed during this request")
    if not citations and not out.insufficient_evidence:
        score -= 0.3
        reasons.append("answer has no valid citation")
        rep.notes.append("answer has no valid citation to the retrieved context")
    score = round(max(0.0, min(1.0, score)), 2)
    confidence = Confidence(score=score, label=_label(score), reasons=reasons)

    # 5. Status routing
    rep.passed = not (rep.dropped_codes or rep.dropped_citations or rep.invalid_inline_refs or rep.dropped_evidence)
    if out.insufficient_evidence and not kept_codes:
        status: Status = "refused"
        review_reason = "The model reported that the retrieved context does not support an answer."
    elif kept_codes:
        status = "needs_review"
        review_reason = REVIEW_REASON_CODES
    elif not rep.passed or rep.notes or tool_errors or confidence.label == "low" or not citations:
        status = "needs_review"
        review_reason = "Verifier removed unsupported content or confidence is low; a reviewer should check the evidence."
    else:
        status = "answered"
        review_reason = "Informational answer grounded in cited chunks; no codes suggested."

    if tool_errors and not kept_codes and out.suggested_codes == [] and status == "answered":
        status = "needs_review"
    return VerifiedOutput(
        answer=answer or out.answer,
        citations=list(citations.values()),
        suggested_codes=kept_codes,
        confidence=confidence,
        missing_information=list(dict.fromkeys(missing)),
        status=status,
        review_reason=review_reason,
        report=rep,
    )
