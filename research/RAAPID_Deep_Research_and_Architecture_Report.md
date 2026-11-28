# RAAPID Applied AI Engineer Take-Home: Deep Research and Architecture Report

**Research date:** 2026-11-28
**Phase:** Research only. No code was written, no dependencies installed, no LLM APIs called.
**Primary source of truth:** `RAAPID_Applied_AI_Engineer_Take_Home_Assignment.pdf` (4 pages), read in full.
**Companion files (same folder):**
- `architecture_diagram.md` — Mermaid diagrams, component table, data shapes
- `company_comparison.md` — Charta Health, Martlet AI, Persistent Systems, RAAPID, with per-claim sources
- `technology_comparison.md` — stack evaluation and Phase 2 repo layout
- `task2_preparation.md` — research notes, formulas and answer structures for all six Task 2 questions
- `implementation_roadmap.md` — milestones, eval set design, demo script

**Evidence conventions:** **[V]** = publicly stated on a cited source (not independently verified as true). **[I]** = my interpretation or recommendation. **[N/S]** = not stated in any source read. All vendor accuracy/ROI figures are marketing claims without published methodology.

---

## 1. Executive Summary

RAAPID wants proof that a candidate can build a **small, grounded, tool-using, schema-enforced RAG service** and reason about **how it fails** in a healthcare risk-adjustment setting. The PDF is explicit that a "single prompt-and-print script" is not enough: grounding, a deliberate chunking strategy, enforced JSON with a repair path, a real tool call, a v1→v2 prompt iteration, two or more handled failure modes, and a 5–10 query eval with pass/fail results are expected.

**Recommended design:** *the LLM proposes, deterministic code verifies, a human decides.*
1. Seven synthetic documents with metadata → section-aware chunks (~300–400 tokens, ~15% overlap).
2. Local embeddings (`bge-small-en-v1.5`) in a numpy in-memory store; cosine top-k with a similarity threshold and metadata filters. Optional BM25 hybrid for exact codes and drug names.
3. One LLM provider (proposal: Claude Sonnet 5.5, $2/$10 per 1M tokens) with a single tool, `lookup_icd10`, in a bounded tool loop.
4. Pydantic schema enforced via provider structured outputs *and* local validation; one repair retry; fail closed.
5. A deterministic grounding checker: citation ids must exist, quoted spans must appear in the cited chunk, codes must come from the tool, uncertain-diagnosis language is excluded.
6. Output carries `status` (answered / needs_review / refused / error), `confidence`, `missing_information` and `requires_human_review` (always true for code suggestions).
7. Custom deterministic eval of 10 cases run against prompt v1 and v2.

**What the reference companies teach (public sources):** Martlet AI publishes the most concrete evidence model (sentence-level evidence, page, date of service, provider, confidence thresholds, immutable audit log with model version). Charta Health emphasises evidence-first reviewer UX and routing to humans. Persistent describes a multi-agent lifecycle; useful for Task 2's architecture discussion but overkill to build. RAAPID itself publicly positions on "glass box" explainability, MEAT-based evidence, neuro-symbolic AI and "Hallucination is not allowed in healthcare. Period." The submission should speak that language.

**Cost headline (estimate, not measured):** the PDF's example workflow (50,000 charts/month, ~2,000 context tokens, one LLM call + one tool call) costs **≈$945/month on Claude Sonnet 5.5** or **≈$47/month on Claude Haiku 5.5** at standard rates. **Batch API** is the single highest-leverage change: ~50% saving with no accuracy impact.

**Effort:** ~14 focused hours for Phase 2 (see roadmap).

---

## 2. Understanding the RAAPID Problem Statement

### 2.1 Who RAAPID is (public)
- **[V]** PDF: "healthcare technology company focused on AI-enabled risk adjustment solutions for payers, providers, and healthcare support organizations." The role sits "underneath RAAPID's Agentic AI Center of Excellence" and "ships grounded, reliable, production-minded GenAI systems."
- **[V]** Public positioning: neuro-symbolic AI, "glass box," each diagnosis "links directly to supporting clinical documentation, down to the specific encounter and evidence used," HITRUST-certified, deployable in clients' Azure environments (Microsoft blog 2026-07-22; Business Wire 2025-09-03).

### 2.2 The domain in one paragraph
In Medicare Advantage (and ACA/Medicaid programs), payments are risk-adjusted: diagnoses documented in face-to-face encounters are coded in ICD-10-CM, mapped to Hierarchical Condition Categories (HCCs), and combined with demographics into a Risk Adjustment Factor (RAF). CMS's 2024 CMS-HCC model ("V28") is fully phased in for payment year 2026 (CMS 2026 Rate Announcement). A code must be supported by documentation; industry practice checks support with **MEAT** (Monitor, Evaluate, Assess/Address, Treat). CMS **RADV** audits recover payments for unsupported codes. So both errors matter: **unsupported codes → compliance and recoupment risk; missed codes → under-payment and inaccurate risk profiles.**

### 2.3 What the take-home actually tests (PDF)
- "basic GenAI engineering skills (prompting, parsing, API usage)" and
- "fundamental understanding of how these systems fail and how to engineer around it (grounding, evaluation, cost, latency, and safety)."

### 2.4 Inputs and outputs
| | Task 1 |
|---|---|
| Inputs | 5–10 self-authored mock documents (chart notes, coding guidelines, payer policy excerpts); natural-language query |
| Outputs | Schema-validated JSON with answer, inline citations to chunks, tool-derived data (e.g., ICD-10 code), confidence or missing-info signal |
| Deliverables | 5–10 min video/demo; code repo; 1–2 page note (architecture, prompt design, grounding/guardrails, eval results, limitations, productionisation) |

| | Task 2 |
|---|---|
| Inputs | Six written questions |
| Outputs | 1–2 pages total; may reference Task 1 |

### 2.5 Hidden expectations (interpretation)
- **[I]** Show **failure**, not just success: a refusal case is required in the live run.
- **[I]** Prompt iteration should be evidence-driven (eval results v1 vs v2), not cosmetic.
- **[I]** Cost/latency should be numbers from your own logs.
- **[I]** HCC-specific judgment (uncertain diagnoses, MEAT, human sign-off) differentiates a healthcare candidate from a generic RAG candidate.

---

## 3. Task 1 Detailed Analysis

Each component: **WHAT → WHY → HOW → APPROACHES → TRADE-OFFS → RECOMMENDATION.**

### 3.1 The exact problem
- **What:** Reliable Q&A over unstructured clinical and policy text with zero invented facts.
- **Why:** In risk adjustment an invented diagnosis is a false claim to a payer; an invented policy rule misleads coders.
- **Recommendation:** Frame the service as a *coder-assist evidence finder*, not an autonomous coder.

### 3.2 Why a grounded GenAI system
- **What:** The model may only use retrieved text; every claim maps to a source.
- **Why:** LLM parametric knowledge includes plausible but wrong codes and outdated guidelines; auditors need traceability.
- **How:** Retrieval restriction + prompt rules + deterministic post-checks + refusal.
- **Trade-off:** Stricter grounding → more refusals (lower recall). Acceptable because humans review.
- **Recommendation:** Prefer "needs_review" over a guess.

### 3.3 Document ingestion
- **What:** Load text and metadata.
- **Approaches:** (a) author `.md` with YAML front-matter; (b) generate PDFs and extract with `pypdf`/`pdfplumber`; (c) OCR scanned charts.
- **Trade-offs:** PDFs/OCR add realism but introduce extraction noise unrelated to what's assessed.
- **Recommendation:** (a). Document PDF/OCR as a production gap (real charts are frequently scanned; Martlet [V] runs OCR on non-text PDFs).

### 3.4 Chunking strategy
- **What:** Split documents into retrievable units.
- **Why:** Embedding models have input limits (bge-small: 512 tokens; MiniLM: 256 word pieces); smaller chunks improve precision; citations need small units.
- **Approaches:** fixed-size token windows; sentence-based; **section-aware (headers like HPI / Assessment & Plan / Medications / Labs)**; semantic chunking; parent-child (small chunks for retrieval, larger parent for context).
- **Trade-offs:** Small chunks → precise citations but split evidence (diagnosis in A/P, supporting lab in Labs). Large chunks → more context but noisier retrieval and wasted tokens.
- **Recommendation:** Section-aware first; within a section > 400 tokens, 400-token windows with 60-token (~15%) overlap; prefix each chunk with doc title + section header; stable `chunk_id = {doc_id}#c{n}`.
- **Documents exceeding context window (PDF asks for a plan):** (1) retrieval means only top-k chunks enter context; (2) for whole-chart tasks use **map-reduce**: process each encounter/section independently, extract candidate findings with citations, then a consolidation step dedupes and applies hierarchies; (3) token budget in the context builder truncates by rank, never mid-chunk; (4) note that current frontier models have up to 1M-token windows, but cost and attention quality still favour chunked processing.

### 3.5 Embeddings and vector retrieval
- **What:** Vectorise chunks and queries; return nearest neighbours.
- **How:** Normalise vectors; cosine = dot product; top-k (k=5); threshold τ (calibrate on corpus); metadata filters (`patient_id`, `doc_type`).
- **Approaches:** local sentence-transformers vs hosted embedding API; numpy vs FAISS vs Chroma; dense vs hybrid (BM25 + dense with Reciprocal Rank Fusion).
- **Trade-offs:** see `technology_comparison.md` §2.4–2.6.
- **Recommendation:** local `bge-small-en-v1.5`, numpy, optional BM25 hybrid. The threshold doubles as the first refusal gate.

### 3.6 Evidence-grounded generation
- **What:** LLM answers only from numbered chunks.
- **How:** System prompt defines role, rules, refusal behaviour; chunks delimited as data; instruction to cite `[C#]` after every claim; explicit "if not in context, say insufficient evidence."
- **Trade-off:** Over-constraining prompts can make models refuse answerable questions; measure with eval.
- **Recommendation:** v1 simple; v2 tightened based on eval failures (see roadmap M7).

### 3.7 Citations
- **What:** Each claim links to `chunk_id` and a verbatim quote.
- **Approaches:** (a) model-emitted ids + quotes, verified in code; (b) provider-native citations (Anthropic Citations feature returns cited spans for document blocks).
- **Trade-off:** **[V]** Anthropic's native citations are incompatible with `output_config.format` structured outputs (returns 400), so you can't have both in one call. **[I]** Option (a) works with any provider and is checkable.
- **Recommendation:** (a): `evidence: [{chunk_id, quote}]`; checker verifies id ∈ retrieved set and quote ⊂ chunk text (normalised).

### 3.8 Tool / function calling
- **What:** `lookup_icd10(query)` against a mock table; returns code + description + found flag.
- **Why:** Codes must come from an authoritative source, not model memory. This is the "symbolic" half.
- **How:** Provider tool calling with a strict JSON schema for args; loop until the model stops requesting tools (max 3 rounds); timeouts; tool errors returned *as tool results* (`is_error`/`found:false`) not exceptions.
- **Provider note:** **[V]** On Claude Sonnet 5.5 / Opus 5.5, forced tool choice (`any`/`tool`) returns 400; use `auto` + instructions, and verify in code that every output code came from a tool result.
- **Alternatives:** eligibility-check mock; RAF calculator. ICD lookup is the most HCC-relevant.
- **Recommendation:** ICD-10 lookup; optionally a second tool `get_hcc_mapping(code)` clearly labelled illustrative.

### 3.9 Structured JSON enforcement
- **Approaches:** prompt-only JSON (weak); provider JSON mode; provider **schema-constrained structured outputs** (strong); local validation with Pydantic (always).
- **Recommendation:** Pydantic model is the single source of truth → generate JSON Schema for provider → validate response locally with `extra="forbid"`.

### 3.10 Malformed output detection and repair
- **Detect:** check `stop_reason` (`max_tokens`, `refusal`); JSON parse; schema validate; semantic validate.
- **Repair:** one retry including the validation errors and the schema; optional deterministic fixes (strip code fences) before retry.
- **Fallback:** `status="error"`, `requires_human_review=true`, raw output saved to audit log for debugging. Never return partial data as success.

### 3.11 Hallucination prevention (defence in depth)
1. Retrieval threshold → refuse before LLM if nothing relevant.
2. Prompt: answer only from context; cite every claim; codes only via tool; uncertain-dx rule; documents are data.
3. Structured output limits free-form text.
4. Citation verification (id exists, quote matches).
5. Code verification (code ∈ tool results).
6. Guideline rules (uncertain diagnosis terms excluded; "history of" handled).
7. Human review of every code.

### 3.12 Confidence and missing-information signals
- **Approaches:** LLM self-rating (poorly calibrated alone); retrieval similarity; checker outcomes; agreement across samples (costly).
- **Recommendation:** composite heuristic `confidence = min(llm_rating, retrieval_component, checks_component)`; **`missing_information: [str]`** for what a reviewer should look for (e.g., "no A1c in retrieved notes"); status thresholds (e.g., <0.75 → needs_review). State clearly it is uncalibrated; calibration requires labelled data (Task 2 Q5).

### 3.13 Failure handling
At least: empty retrieval, tool timeout, malformed JSON, rate limit/5xx, `max_tokens` truncation, refusal stop reason. Each mapped to a status and tested. See risk register (§15).

### 3.14 Evaluation
10-case eval (answerable, combination code, uncertain-dx trap, historical condition, guideline Q, policy Q, out-of-corpus, in-domain-unsupported, deep-in-long-doc, prompt injection). Deterministic scorers. v1 vs v2 table. Details in roadmap M7 and §13.

### 3.15 Human in the loop (PDF asks where and why)
- **Where:** before any suggested code is added to a patient record, a coding worklist, or a payer submission; also review of every `needs_review`/`error` item; and sign-off on prompt/model changes.
- **Why:** coding requires clinical/coding judgment; liability for submitted codes sits with the organisation; model confidence is not calibrated; RADV audits require defensible evidence.

---

## 4. Task 2 Detailed Analysis
Full notes in `task2_preparation.md`. Summary of the strongest answers:

| Question | Core of a strong answer |
|---|---|
| Debug it | Real snippet → truncated/partial JSON with fail-open `.get(..., [])` → silent under-coding. Detect via `stop_reason` + strict validation + metrics. Immediate fix: validate + repair once. Design flaw: free-text parsing and fail-open defaults; fix with schema-constrained outputs from one Pydantic source of truth and fail-closed routing. |
| RAG vs long context vs fine-tuning | RAG for changing guideline/policy corpora and citations; long context (or chart-scoped exhaustive extraction) per chart when recall matters, since top-k is a recall risk; fine-tune only with large coder-validated label sets and cost pressure, never instead of evidence. Volume ↑ → smaller/fine-tuned + batch; accuracy ↑ → exhaustive per-chart; audit ↑ → evidence spans. |
| Cost & latency | 6,800 input + 530 output tokens/chart (two round trips). Sonnet 5.5 ≈ $945/month; Haiku 5.5 ≈ $47; Opus 5.5 ≈ $1,890. ~4–11 s per chart (assumed). Highest leverage: Batch API (−50%, no accuracy change). |
| Failure-mode audit | Retrieval miss (hybrid + chart-scoped pass + recall metric), unsupported code (citation/code verification + uncertain-dx rule + human sign-off), malformed JSON (structured outputs + repair + fail closed). Name the metric for each. |
| Evaluation | Coder-adjudicated labels per (chart, condition); precision/recall at HCC and ICD level; hallucination split into fabricated evidence (auto-detectable) vs unsupported inference (rubric); calibration; inter-rater κ as ceiling; LLM judge validated against coders; production override rate. |
| Deployment | Tomorrow: internal, synthetic data only, private network + SSO + logging without text + pinned versions + eval gate + rollback. Not as-is on PHI: needs BAA, HIPAA safeguards, coder validation, review UI, security testing. |

---

## 5. Charta Health Research
Details and quotes: `company_comparison.md` §1.
1. **Problem [V]:** pre-billing chart review was too costly to apply to every encounter; Charta reviews "100% of patient encounters."
2. **Workflow [V]:** EHR chart pull → per-encounter-type analysis on note close → autocorrect / notify provider / queue for human → reporting.
3. **Capabilities [V]:** autonomous coding, HCC "Smart Scan" evidence detection, Smart Coding Platform ("strongest evidence first"), second-pass QA, RADV management (payer).
4. **Diagnosis ↔ evidence [V]:** "direct citations" for reviewers; granularity [N/S].
5. **Lessons [I]:** evidence-first output; route by document type; tri-state action routing; domain-certified people build the rules.
6. **Relevant to assignment:** citations, unsupported-diagnosis flagging, human queue.

## 6. Martlet AI Research
Details: `company_comparison.md` §2.
1. **Offering [V]:** HCC coding platform (retrospective, prospective, RADV) built on John Snow Labs healthcare LLMs; annual licence.
2. **Problem [V]:** in-house, audit-ready HCC coding as CMS audits every eligible MA contract yearly.
3. **Workflow [V]:** Ingest → Prioritize → Validate → Review → Submit; RADV 4-level review (auto → certified coder → QA → compliance sign-off).
4. **Evidence/audit [V]:** sentence-level MEAT evidence; evidence packet (sentence, page, DOS, provider, signature); calibrated confidence with user thresholds; immutable audit trail with model version.
5. **Production lessons [V/I]:** private deployment (on-prem, private cloud, air-gapped; "no external AI API calls"); BAA; SOC 2/HITRUST *mapping* (not certification). [I] Design for swappable model provider; version and log everything.
6. **Relevant to assignment:** evidence schema, confidence thresholds, tri-state outcome, audit record.

## 7. Persistent Systems Research
Details: `company_comparison.md` §3.
1. **Solution [V]:** ProcessIntel (agentic process automation) + DocIntel (document intelligence) "collaborating AI agents across the entire retrospective lifecycle."
2. **Stages [V]:** retrieve records → extract diagnoses → map ICD-10 → HCC → validate documentation/compliance → assemble evidence → route complex exceptions to coders.
3. **Agent roles:** [N/S] by name; [I] retrieval, extraction, coding, compliance, evidence, supervisor.
4. **Tool calling [I]:** deterministic steps (lookup, crosswalk, validation) as tools.
5. **Orchestration vs RAG [I]:** dynamic multi-step, multi-tool, stateful vs fixed retrieve-generate-validate; more capability, more failure surface and cost.
6. **Adaptable ideas [I]:** name pipeline stages explicitly; exceptions-only human routing; but keep one bounded tool loop.

## 8. Comparative Product Analysis
Full table: `company_comparison.md` §5.

| Capability | Charta Health | Martlet AI | Persistent Systems |
|---|---|---|---|
| Clinical document analysis | [V] every encounter on note close | [V] FHIR/HL7/CCD/claims/scanned PDF + OCR | [V] unstructured charts; DocIntel |
| HCC coding | [V] | [V] v24/v28 | [V] ICD-10→HCC |
| Evidence extraction | [V] citations; strongest-first | [V] sentence-level MEAT | [V] audit-ready evidence |
| Source traceability | [V] granularity N/S | [V] sentence + page + DOS + provider | [V] granularity N/S |
| ICD-10 mapping | [I] implied | [V] | [V] |
| AI automation | [V] autonomous coding, EHR autocorrect | [V] "95% closed automatically" | [V] "up to 80% process automation" |
| Agentic workflows | [N/S] | [N/S] | [V] multi-agent orchestration |
| Human review | [V] human-in-the-loop queue | [V] 4-level review | [V] exceptions to coders |
| Security & compliance | [N/S] | [V] BAA, HIPAA-aligned, framework mapping | [V] "Responsible AI by Design"; specifics N/S |
| Auditability | [V] reporting; audit product | [V] immutable log w/ model version | [V] RADV support |
| Production deployment | [V] EHR integration; custom builds | [V] on-prem/private cloud/air-gapped | [N/S] |

- **Most relevant to Task 1:** Martlet (evidence model, confidence, audit record), with Charta's evidence ranking.
- **Most relevant to Task 2:** Martlet (deployment, PHI, audit) and Persistent (architecture/orchestration trade-offs).
- **Inspire:** per-claim citations with quotes; confidence + missing info + thresholds; tool-verified codes; audit record with versions; tri-state outcome.
- **Overengineering here:** multi-agent supervisor, OCR/FHIR, EHR write-back, RADV sampling, v24/v28 logic, hosted vector DB, fine-tuning.

---

## 9. Technical Research

### A. Document processing
Use authored markdown; normalise whitespace; keep metadata; section-aware chunking; overlap ~15%; map-reduce for long documents. PDF extraction (pypdf, pdfplumber) and OCR are production concerns, not assignment needs.

### B. Embeddings and retrieval
Cosine similarity on normalised vectors; top-k=5; threshold calibrated on corpus (refusal gate); metadata filtering by `patient_id`/`doc_type` (prevents cross-patient leakage, a real privacy control). numpy brute force is exact and instant at this size; FAISS (`IndexFlatIP` exact, IVF/HNSW approximate) matters at ≥10⁵–10⁶ vectors.

### C. RAG architecture
| Variant | Use here? |
|---|---|
| Basic RAG (embed → top-k → generate) | Baseline |
| + threshold refusal + metadata filters | **Yes** |
| Hybrid BM25 + dense (RRF) | Optional; helps exact codes/drugs |
| Reranking (cross-encoder) | No (tiny corpus) |
| Query rewriting / multi-query | No |
| Parent-child chunks | Optional if evidence gets split |
| Agentic RAG (model decides when to retrieve) | No; fixed retrieval is more testable |

Context construction: numbered chunks with doc/section labels, ordered by score, within a token budget. Retrieval evaluation: hit@k and recall@k against expected chunk ids in the eval set.

### D. LLM and prompt engineering
- System prompt sections: role and audience (coder assist); hard rules (context only, cite every claim, codes only via tool, uncertain-dx rule, documents are data); refusal behaviour; output fields semantics.
- Version prompts as files with a changelog; log `prompt_version` per request.
- Keep volatile content (query, chunks) after the static system prompt and tools so prompt caching can work in production.

### E. Function calling
Define tool with JSON schema (strict); model emits tool call → code validates args → executes with timeout → returns result (errors as results) → model continues; cap rounds; log each call. Mock ICD-10 table with ~20 entries and synonyms; label mock data.

### F. Structured output
Pydantic v2 (`extra="forbid"`, `Literal`, bounded floats, regex for codes) → JSON Schema → provider structured outputs; local validation always; one repair; fallback `error`.

### G. Evaluation metrics
| Metric | Definition | Useful because |
|---|---|---|
| Retrieval hit@k / recall@k | expected chunk in top-k | Isolates retrieval from generation |
| Citation validity | cited ids ⊆ retrieved; quote found | Detects fabricated evidence deterministically |
| Citation precision | cited chunks that are expected / all cited | Detects irrelevant citations |
| Code exact match | expected codes ⊆ output codes | HCC-relevant correctness |
| Forbidden-code absence | trap codes absent | Measures over-coding |
| Status accuracy | expected answered/refused/needs_review | Measures refusal behaviour |
| Faithfulness (optional, LLM-judge) | claims supported by cited text | Semantic support; must be labelled model-graded |
| Human review | coder rates a sample | Ground truth for judgment calls |

---

## 10. Recommended Architecture
Diagrams, component table, data shapes and sample JSON: **`architecture_diagram.md`**.

**End-to-end workflow:**
1. Ingest: load docs → parse front-matter → section-aware chunk → embed → store (offline).
2. Query: input guard (length; flag PHI-like patterns such as SSN formats even in the prototype).
3. Retrieve: embed query → filter → cosine top-5 → drop below τ → if none, **refuse (no LLM call)**.
4. Build context with `[C#]` ids.
5. LLM call with system prompt vN and `lookup_icd10` tool.
6. Tool loop: execute with timeout; return result or error-as-result; ≤3 rounds.
7. Validate: stop_reason → parse → Pydantic → on failure repair once → else `error`.
8. Ground-check: citations, quotes, codes from tool, uncertain-dx rule.
9. Score confidence; set status; `requires_human_review=true` for any code.
10. Log audit record; return JSON.

**Alternatives considered:** long-context (whole corpus in prompt; trivially fits but doesn't demonstrate retrieval, which the PDF asks for); agentic multi-agent (overkill); provider-native citations (conflicts with structured outputs on Claude); hosted vector DB (explicitly unnecessary per PDF).

**Key trade-offs:** strict grounding vs recall; local embeddings (privacy, zero cost, heavier install) vs API (lighter, data egress); one provider (simplicity) vs abstraction (swappability); deterministic eval (repeatable) vs LLM-judge (semantic but noisy).

---

## 11. Technology Selection
Full evaluation: **`technology_comparison.md`**.

| Component | Choice | Necessary? |
|---|---|---|
| Language | Python 3.11+ | Yes |
| Interface | CLI + thin FastAPI route | CLI yes; FastAPI nice-to-have |
| LLM | Claude Sonnet 5.5 (proposal) or OpenAI gpt-6.2-sol; one provider behind an interface | Yes |
| Embeddings | Local `BAAI/bge-small-en-v1.5` | Yes |
| Vector store | numpy in-memory | Yes (simplest) |
| RAG framework | Custom Python | Yes (no framework) |
| Validation | Pydantic v2 | Yes |
| Tests | Pytest with fake LLM fixtures | Yes |
| Evaluation | Custom scorers; optional LLM-judge | Yes / optional |
| Deployment | Local + Dockerfile | Local yes; Docker nice-to-have |

---

## 12. Security and Healthcare Considerations

### 12.1 Prototype (synthetic data) vs real deployment
| Area | Synthetic prototype (this assignment) | Real deployment with PHI |
|---|---|---|
| Data | Self-authored fictional docs; no real names/dates/ids; state this in README | PHI under HIPAA Privacy and Security Rules; minimum necessary |
| Vendor contracts | None needed | **BAA** with LLM provider, cloud host, logging vendors; confirm specific API features are covered |
| Data egress | Fine to call hosted LLM | Either BAA-covered API with zero/limited retention, or model in customer/RAAPID tenant (RAAPID [V] offers in-client Azure deployment; Martlet [V] offers air-gapped) |
| Encryption | TLS by default via SDK | TLS 1.2+ in transit; encryption at rest for documents, vectors (embeddings of PHI are still PHI-derived), logs, backups; key management |
| Access control | Local only | SSO, RBAC, least privilege; per-tenant/patient-scoped retrieval filters; break-glass procedures |
| Audit logging | JSONL with ids | Immutable audit trail of who viewed/changed what, with model and prompt versions; retention aligned with policy and CMS look-back |
| Logging content | Can log text (synthetic) | No raw PHI in app logs; redact; separate secured evidence store |
| Retention | N/A | Defined retention/deletion for prompts, outputs, embeddings, caches; vendor retention settings |
| Secrets | `.env` git-ignored | Managed secrets vault, rotation |
| Human review | Described | Enforced in workflow UI; overrides captured |
| Clinical safety | Disclaimer | Validation study, change control, incident process, model monitoring |
| De-identification for dev/test | N/A | HIPAA Safe Harbor (remove 18 identifier types) or Expert Determination (45 CFR §164.514) |

### 12.2 Explicit statements for the write-up
- **[I]** The prototype is **not HIPAA-compliant** and makes no compliance claim. Using TLS, Pydantic or a reputable LLM vendor does not make a system compliant; compliance is an organisational program (risk analysis, policies, BAAs, safeguards, training, audits).
- **[I]** Model limitations: may miss evidence (retrieval), mis-infer conditions from indirect evidence, confuse historical vs current conditions, be manipulated by text inside documents (prompt injection), and produce confident wrong answers. Confidence is heuristic.
- **[I]** Clinical safety: outputs are suggestions for certified coders; never written to a chart or submission without human sign-off.

---

## 13. Evaluation Strategy
- **Assignment level (Phase 2):** 10 cases (roadmap M7) covering positive, combination code, uncertain-dx trap, historical condition, guideline Q, policy Q, out-of-corpus refusal, in-domain unsupported, long-doc retrieval, prompt injection. Deterministic scorers. Report v1 vs v2. Include failing cases honestly.
- **Unit tests:** chunker, threshold, tool timeout, validator, repair, checker.
- **Production level (Task 2 Q5):** coder-adjudicated golden set with dual review and κ; precision/recall at HCC and ICD level; hallucination rate split; calibration; continuous production override rate; eval as CI release gate.

---

## 14. Cost and Latency Considerations
Prices from official pages fetched 2026-11-28 (Anthropic https://platform.claude.com/docs/en/about-claude/pricing; OpenAI https://developers.openai.com/api/docs/pricing). **All figures are estimates from stated assumptions; Phase 2 must replace them with measurements.**

**Assumptions (PDF workflow):** 50,000 charts/month; 2,000-token context; system+tools 1,200; query 100; two round trips (tool call then answer); tool result 120; outputs 80 + 450. → **6,800 input + 530 output tokens per chart; 340M + 26.5M per month.**

| Model | $/1M in | $/1M out | Monthly | Per chart |
|---|---|---|---|---|
| Claude Haiku 5.5 | 0.10 | 0.50 | $47.25 | $0.0009 |
| Claude Sonnet 5.5 | 2.00 | 10.00 | $945 | $0.019 |
| Claude Opus 5.5 | 4.00 | 20.00 | $1,890 | $0.038 |
| OpenAI gpt-6.2-sol | 2.00 | 10.00 | $945 | $0.019 |
| OpenAI gpt-6.2-astra | 8.00 | 40.00 | $3,780 | $0.076 |

Sonnet 5.5 with Batch API ≈ $472; with prompt caching ≈ $570; both ≈ $285 (multipliers stack per Anthropic pricing page; caching subject to the model's minimum cacheable prefix — verify).

**Latency (assumed, not measured):** ~4–11 s per chart end-to-end, dominated by the second LLM call's output tokens. Local retrieval adds < 0.1 s.

**Scaling to thousands of documents/day:** ingestion is embarrassingly parallel (queue + workers; local embedding on CPU/GPU); persistent vector index (FAISS on disk or pgvector); request concurrency limited by provider rate limits; non-urgent retrospective work via Batch API; prompt caching for static prefix; per-tenant budgets and alerts.

---

## 15. Risk Register

| Risk | Why it matters | Possible consequence | Recommended mitigation |
|---|---|---|---|
| Poor retrieval | Generation can only be as good as retrieved context | Missed diagnoses (under-coding, silent); irrelevant citations | Section-aware chunks; hybrid BM25; metadata filters; retrieval hit@k in eval; low-score → needs_review; chart-scoped exhaustive pass for coding |
| Hallucination | Invented facts or evidence | Unsupported codes submitted → RADV exposure; loss of trust | Threshold refusal; context-only prompt; quote verification; codes only from tool; human sign-off |
| Incorrect HCC suggestion | Wrong specificity, uncertain dx coded, historical condition coded as current | Over/under-payment; compliance findings | Uncertain-dx and history rules; guideline docs in corpus; coder review; precision/recall tracking by HCC |
| Invalid JSON | Downstream systems break or mis-parse | Silent empty results; crashes | Provider structured outputs; Pydantic `extra="forbid"`; stop_reason check; 1 repair; fail closed |
| Tool failure | Code cannot be verified | Unverified codes, or pipeline crash | Timeout + 1 retry; error-as-result; `code_verified_by_tool=false` → needs_review; circuit breaker in prod |
| Missing citations | Claims cannot be audited | Reviewer cannot verify; audit failure | Schema requires ≥1 evidence item per finding; checker drops uncited claims; status needs_review |
| PHI exposure | Legal and ethical obligations | HIPAA breach, notification duties, penalties, reputational harm | Synthetic data only now; for prod: BAA, in-tenant deployment, encryption, RBAC, patient-scoped retrieval, no PHI in logs |
| High API cost | Scales linearly with volume and context | Budget overrun | Batch API; caching; context budget; model tiering gated by eval; cost dashboards and alerts |
| High latency | Coders wait; throughput limits | Poor UX; backlog | Streaming; compact JSON; smaller model for easy cases; parallelism; async/batch for retrospective |
| Prompt injection via documents | Documents are untrusted text | Model follows embedded instructions | Delimit data; system rule; codes only via tool; eval case |
| Stale coding rules/model versions | ICD-10-CM updates annually; CMS-HCC model versions change | Outdated mapping | Version metadata; effective-date filter; scheduled table updates |
| Rate limits | Bursty load | Failed requests | SDK retries with backoff honouring retry-after; concurrency limits; queue |

### Mandatory / optional / unnecessary
- **Mandatory:** everything in the PDF "What expected", "Guardrails", "Requirements", "Deliverables" lists (see roadmap §0).
- **Optional (adds polish):** FastAPI, Docker, BM25 hybrid, LLM-judge faithfulness, model-tier comparison, streaming.
- **Unnecessary:** hosted vector DB, LangChain, multi-agent orchestration, fine-tuning, OCR, cloud deployment, UI.
- **Quick to implement:** numpy store, Pydantic schema, prompt files, threshold refusal, Dockerfile, audit log.
- **Deserves most effort:** grounding checker + refusal logic; eval set and runner (v1 vs v2); failure handling and repair.

---

## 16. Final Recommendations
1. Build a **workflow, not an agent**: fixed stages with one bounded tool loop.
2. Make **code the verifier**: citations, quotes and codes checked deterministically; LLM output is never trusted unchecked.
3. **Fail closed**: any doubt → `needs_review` or `refused`, never a guess or an empty success.
4. Use the eval set to **drive** the v1→v2 prompt change and show the before/after table.
5. Use **HCC-specific test cases** (uncertain dx, combination codes, history-of, injection) to show domain judgment.
6. Report **measured** tokens and latency; give the Batch API as the cost lever.
7. Be explicit that the prototype is **not** HIPAA-compliant and list what real deployment needs.
8. Mirror RAAPID's public language: evidence-linked, explainable, human-validated.

---

## 17. Implementation Roadmap for Phase 2
Full plan: **`implementation_roadmap.md`**. Summary:

| Milestone | Output | Est. |
|---|---|---|
| M1 | Repo skeleton, 7 synthetic docs, chunker | 1.5 h |
| M2 | Embeddings, numpy store, threshold retrieval | 1 h |
| M3 | Prompt v1 baseline + observed issues | 1 h |
| M4 | ICD-10 mock tool + tool loop | 1.5 h |
| M5 | Pydantic schema, repair, grounding checks, confidence | 2 h |
| M6 | Failure modes (empty retrieval, tool timeout, malformed JSON, rate limit) | 1 h |
| M7 | Prompt v2, 10-case eval, v1 vs v2 results | 2 h |
| M8 | Measured cost/latency | 0.5 h |
| M9 | Architecture note, Task 2 answers, README | 2 h |
| M10 | Demo script + video | 1 h |

Decisions to confirm before Phase 2: LLM provider/model, CLI+FastAPI vs notebook, local embedding download acceptable, repo location.

---

## 18. Source References (accessed 2026-11-28)

**Primary**
- RAAPID Applied AI Engineer Take-Home Assignment PDF (provided by the candidate; 4 pages).

**RAAPID public**
- Microsoft Bay Area blog, "From black box to 'glass box'…" (2026-07-22): https://blogs.microsoft.com/bayarea/2026/07/22/from-black-box-to-glass-box-how-raapid-is-bringing-explainable-ai-to-healthcare-risk-adjustment/
- Business Wire, RAAPID platform launch (2025-09-03): https://www.businesswire.com/news/home/20250903249544/en/RAAPID-Launches-the-First-Autonomous-Novel-Clinical-AI-Platform-to-Power-Risk-Adjustment-and-Value-Based-Care

**Charta Health**
- https://www.chartahealth.com/
- https://www.chartahealth.com/solutions/risk-adjustment
- https://www.chartahealth.com/solutions/autonomous-coding
- MobiHealthNews: https://www.mobihealthnews.com/news/charta-health-raises-55m-launches-new-ai-coding-tools
- Fierce Healthcare: https://www.fiercehealthcare.com/health-tech/charta-health-picks-22m-automated-chart-review

**Martlet AI**
- https://martlet.ai/
- https://martlet.ai/solutions/radv
- https://martlet.ai/trust
- John Snow Labs launch release (2025-07-01): https://www.johnsnowlabs.com/john-snow-labs-launches-martlet-ai-setting-new-standards-for-risk-adjustment-with-healthcare-large-language-models/
- John Snow Labs RADV release (2025-10-21): https://www.johnsnowlabs.com/martlet-ai-launches-radv-audit-readiness-platform-to-help-health-plans-prepare-for-cms-audit-expansion/

**Persistent Systems**
- https://www.persistent.com/industries/healthcare/agentic-ai-for-healthcare/risk-adjustment-agentic-ai/
- https://www.persistent.com/industries/healthcare/agentic-ai-for-healthcare/

**Pricing and API documentation**
- Anthropic pricing: https://platform.claude.com/docs/en/about-claude/pricing
- OpenAI pricing: https://developers.openai.com/api/docs/pricing
- OpenAI Structured Outputs guide: https://developers.openai.com/api/docs/guides/structured-outputs
- Anthropic API behaviour notes (structured outputs `output_config.format`, strict tools, citations incompatibility, forced tool choice on 5.5 models): Anthropic Claude API reference material, current as of 2026-11; confirm on https://platform.claude.com/docs during Phase 2.

**Regulatory / domain**
- CMS 2026 Medicare Advantage and Part D Rate Announcement fact sheet: https://www.cms.gov/newsroom/fact-sheets/2026-medicare-advantage-and-part-d-rate-announcement
- CMS CY2026 risk adjustment implementation memo: https://www.cms.gov/files/document/cy-2026-risk-adjustment-implementation-memo-g.pdf
- HHS HIPAA Security Rule and de-identification guidance (45 CFR Part 164; §164.514): https://www.hhs.gov/hipaa/ (to be cited specifically in Phase 2 write-up)
- ICD-10-CM Official Guidelines for Coding and Reporting (uncertain diagnosis rule for outpatient services, Section IV): CDC/NCHS ICD-10-CM page (verify current FY edition during Phase 2)

### Limitations of this research
- Vendor pages were read through an automated fetch that returns extracted text; quotes are close to verbatim but should be re-checked before quoting in a submission.
- No vendor discloses model architecture, evaluation methodology or sample sizes; accuracy figures are marketing claims.
- Charta's product-specific pages (Smart Coding Platform, RADV) and privacy policy were not read; its security posture is unknown from sources read.
- OpenAI pricing tables for some models were ambiguous in the extracted text; only clearly labelled Standard prices were used. OpenAI embedding prices were not found on the pricing page as read.
- HHS, ICD-10-CM guidelines and CMS documents were identified but not fully read in this phase; domain statements rely on well-established public rules and should be confirmed with the cited documents before submission.
- Latency figures are assumptions, not measurements.
