# Proposed Architecture: Grounded GenAI Micro-Service for RAAPID

**Research date:** 2026-11-28
**Status:** Design only. Nothing here is implemented. Component names are proposals for Phase 2.

Design principle: **the LLM proposes, deterministic code verifies, a human decides.** The model is never the last line of defence. Retrieval restricts what it can see, a tool verifies codes, a schema validator and a citation checker verify its output, and anything uncertain is routed to a reviewer.

---

## 1. High-level architecture

```mermaid
flowchart LR
    subgraph Offline["Ingestion (offline, once per corpus)"]
        D[Mock documents<br/>.md / .txt, 5-10 files<br/>with YAML front-matter] --> P[Parser + normaliser]
        P --> C[Section-aware chunker<br/>~300-500 tokens, ~15% overlap]
        C --> E1[Embedding model<br/>local sentence-transformers]
        C --> B1[BM25 index<br/>optional]
        E1 --> VS[(In-memory vector store<br/>numpy matrix + chunk metadata)]
        B1 --> VS
    end

    subgraph Online["Query path (per request)"]
        Q[Client: CLI or POST /query] --> G0[Input guard<br/>length, PHI pattern check]
        G0 --> R[Retriever<br/>cosine top-k + threshold<br/>+ metadata filter]
        VS --> R
        R -->|no chunk above threshold| RF[Refusal builder<br/>status=refused]
        R -->|chunks| CB[Context builder<br/>numbered chunks with ids]
        CB --> L[LLM call<br/>system prompt vN + tools]
        L -->|tool_use| T[Tool executor<br/>mock ICD-10 lookup<br/>timeout + schema check]
        T -->|tool_result| L
        L --> V[Output validator<br/>Pydantic schema]
        V -->|invalid| RP[Repair path<br/>1 retry with error message]
        RP --> L
        V -->|valid| CC[Citation + grounding checker<br/>ids exist, quotes match chunk]
        CC --> CF[Confidence + routing<br/>answered / needs_review / refused]
        RF --> OUT
        CF --> OUT[JSON response]
        OUT --> AL[(Audit log<br/>JSONL, append-only)]
    end

    subgraph Eval["Evaluation (offline)"]
        ES[Eval set 8-10 queries<br/>expected citations, codes, status] --> RUN[Eval runner]
        RUN --> Q
        OUT --> SC[Scorers<br/>retrieval hit, citation, code, status]
        SC --> REP[Pass/fail report]
    end

    CF -->|needs_review| HR[Human reviewer<br/>certified coder]
```

---

## 2. End-to-end sequence (happy path with tool call)

```mermaid
sequenceDiagram
    autonumber
    participant U as User / CLI
    participant API as Service
    participant RET as Retriever
    participant LLM as LLM (Claude or OpenAI)
    participant TOOL as ICD-10 lookup (mock)
    participant VAL as Validators
    participant LOG as Audit log

    U->>API: query = "Which diagnoses for patient P-002 are supported, with ICD-10 codes?"
    API->>RET: embed(query), top_k=5, filter patient_id=P-002
    RET-->>API: 4 chunks (scores 0.71, 0.66, 0.52, 0.41), drop below 0.35
    API->>LLM: system v2 + numbered chunks [C1..C4] + tool schema
    LLM-->>API: tool_use: lookup_icd10(term="type 2 diabetes with CKD stage 3")
    API->>TOOL: lookup_icd10(...) with 2s timeout
    TOOL-->>API: {code: "E11.22", description: "...", found: true}
    API->>LLM: tool_result
    LLM-->>API: JSON answer with citations [C1, C3], codes, confidence
    API->>VAL: Pydantic validate, citation ids exist, quotes in chunks, codes came from tool
    VAL-->>API: pass
    API->>LOG: request id, prompt version, model, chunk ids, tool calls, outcome
    API-->>U: {status: "answered", ...}
```

---

## 3. Refusal / low-confidence path

```mermaid
flowchart TD
    A[Query] --> B{Any chunk score >= threshold?}
    B -- No --> R1[status=refused<br/>reason=no_relevant_context<br/>no LLM call made]
    B -- Yes --> C[LLM generation]
    C --> D{LLM says insufficient evidence?}
    D -- Yes --> R2[status=refused or needs_review<br/>missing_information list filled]
    D -- No --> E{Valid JSON after <=1 repair?}
    E -- No --> R3[status=error<br/>reason=schema_validation_failed<br/>route to human]
    E -- Yes --> F{Every claim cites an existing chunk<br/>and quote is found in it?}
    F -- No --> R4[Drop uncited claims<br/>status=needs_review]
    F -- Yes --> G{Codes verified by tool?<br/>Uncertain-dx language absent?<br/>confidence >= 0.75?}
    G -- No --> R5[status=needs_review]
    G -- Yes --> OK[status=answered<br/>still marked 'suggestion - requires coder sign-off']
```

---

## 4. Component responsibilities

| # | Component | Responsibility | Why it is necessary |
|---|---|---|---|
| 1 | Document loader | Read 5–10 synthetic `.md` files; parse front-matter (`doc_id`, `doc_type`, `patient_id`, `date_of_service`, `provider_type`) | Metadata enables filtering and traceable citations |
| 2 | Chunker | Split by section headers (Assessment/Plan, HPI, etc.), then by token window with overlap; assign stable `chunk_id` = `{doc_id}#c{n}` | Clinical notes have meaningful sections; stable ids make citations checkable |
| 3 | Embedder | Turn chunks and queries into vectors | Semantic match ("sugar diabetes" ↔ "T2DM") |
| 4 | Vector store | Hold a numpy matrix of normalised vectors + metadata list | Tiny corpus; a library adds nothing |
| 5 | Retriever | Cosine top-k, similarity threshold, metadata filter, optional BM25 fusion | Restricts the model to relevant context; threshold drives refusal |
| 6 | Context builder | Render chunks as `[C1] (doc_id, section) text` blocks, within a token budget | Gives the model citable handles |
| 7 | Prompt registry | Versioned system prompts (`v1`, `v2`) as files | Required "prompt design artifacts" |
| 8 | LLM client | Single provider wrapper; timeouts; retries on 429/5xx with backoff | Isolates vendor; handles rate limits |
| 9 | Tool executor | `lookup_icd10(term or code)` against a mock table; validates args; timeout; returns `found:false` instead of raising | "Real function call wired into the loop" |
| 10 | Output validator | Pydantic model; parse; on failure one repair attempt with error text | Schema-enforced JSON + retry path |
| 11 | Grounding checker | Every citation id exists in retrieved set; quoted span appears in that chunk; every code in answer was returned by the tool | Deterministic hallucination guard |
| 12 | Confidence + router | Combine retrieval score, LLM self-rating, checker results → `status` | Missing-info signal for humans |
| 13 | Audit logger | Append JSONL per request with ids, versions, timings, token usage | Traceability; cost/latency numbers for the write-up |
| 14 | Eval runner | Run eval set, score, print table | Required evaluation |

---

## 5. Data flow and data shapes

### 5.1 Document (synthetic) — example
```
---
doc_id: NOTE-P002-2026-03-14
doc_type: progress_note
patient_id: P-002            # synthetic
date_of_service: 2026-03-14
provider_type: MD
---
## Assessment and Plan
1. Type 2 diabetes mellitus with diabetic chronic kidney disease, CKD stage 3a.
   A1c 8.1% today. Continue metformin 500 mg BID; eGFR 52 stable. Recheck BMP in 3 months.
2. Possible early COPD. Spirometry ordered.   <- uncertain dx: must NOT be coded (outpatient)
```

### 5.2 Chunk record
```
{ "chunk_id": "NOTE-P002-2026-03-14#c2",
  "doc_id": "NOTE-P002-2026-03-14",
  "section": "Assessment and Plan",
  "text": "...", "token_count": 142,
  "metadata": {"doc_type": "progress_note", "patient_id": "P-002", "date_of_service": "2026-03-14"} }
```

### 5.3 Tool call / result
```
lookup_icd10 input : {"query": "type 2 diabetes with diabetic chronic kidney disease"}
lookup_icd10 output: {"found": true, "matches": [{"code": "E11.22",
                       "description": "Type 2 diabetes mellitus with diabetic chronic kidney disease",
                       "hcc_mock": "illustrative only"}], "source": "mock_icd10_v1"}
```

### 5.4 Final JSON response (proposed schema, illustrative)
```
{
  "request_id": "uuid",
  "status": "answered | needs_review | refused | error",
  "answer": "Type 2 diabetes with diabetic CKD is documented and supported [C1].",
  "findings": [
    { "condition": "Type 2 diabetes mellitus with diabetic CKD",
      "icd10_code": "E11.22",
      "code_verified_by_tool": true,
      "evidence": [ { "chunk_id": "NOTE-P002-2026-03-14#c2",
                      "quote": "Type 2 diabetes mellitus with diabetic chronic kidney disease, CKD stage 3a" } ],
      "meat_signals": ["monitor: A1c 8.1%", "treat: metformin"],
      "support": "supported" }
  ],
  "excluded_mentions": [
    { "text": "Possible early COPD", "reason": "uncertain diagnosis language; not codable in outpatient setting",
      "chunk_id": "NOTE-P002-2026-03-14#c2" } ],
  "confidence": 0.86,
  "missing_information": ["CKD stage code (N18.31) not looked up"],
  "requires_human_review": true,
  "review_reason": "All code suggestions require certified coder sign-off before submission",
  "meta": { "prompt_version": "v2", "model": "<model-id>", "retrieval_top_k": 5,
            "retrieved_chunk_ids": ["..."], "tool_calls": 1, "repair_attempts": 0,
            "latency_ms": 0, "input_tokens": 0, "output_tokens": 0 }
}
```
`requires_human_review` is always `true` for code suggestions in this design. `status` tells the reviewer *how much* scrutiny is needed, not *whether* review happens.

---

## 6. Scaling view (thousands of documents per day) — design note, not built

```mermaid
flowchart LR
    S3[(Object store<br/>encrypted)] --> Q1[Queue]
    Q1 --> W1[Ingest workers<br/>parse/chunk/embed]
    W1 --> VDB[(Persistent vector index<br/>pgvector / FAISS on disk)]
    Q2[Request queue] --> W2[Inference workers<br/>rate-limited, cached prompts]
    VDB --> W2
    W2 --> BATCH[Batch API for<br/>non-urgent retrospective jobs]
    W2 --> RQ[Human review queue]
    W2 --> OBS[Metrics, traces, audit store]
```
