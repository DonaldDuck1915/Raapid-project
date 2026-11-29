# Architecture note: grounded GenAI micro-service

> Synthetic-data prototype. Not HIPAA-compliant. Every suggested code requires certified-coder approval.

**Design principle: the LLM suggests, deterministic code verifies, a human approves.** The model is never the last line of defence. Retrieval limits what it can see, the tool is the only source of codes, Pydantic validates the shape, and a rule-based verifier decides which claims survive.

## 1. Architecture

```mermaid
flowchart LR
    subgraph Offline["Ingestion: python -m raapid ingest"]
        D[7 synthetic .md docs<br/>front-matter metadata] --> N[normalise text]
        N --> C[section-aware chunker<br/>≤400 tok, 60 overlap, whole sentences<br/>63 chunks with char offsets]
        C --> E[MiniLM-L6-v2 on CPU]
        E --> VS[(NumPy store<br/>vectors.npy + chunks.json)]
    end
    subgraph Online["Query: CLI ask / POST /query"]
        Q[question] --> R[retriever<br/>cosine, threshold 0.30<br/>chart-scoped if P-### named]
        VS --> R
        R -->|nothing above threshold| REF[status=refused<br/>LLM NOT called]
        R --> CTX["context: &lt;chunk id=...&gt; blocks<br/>marked as untrusted data"]
        CTX --> L[Mistral Large 4<br/>fallback: Nemotron 3.5 Lightning<br/>prompt v1 or v2]
        L -->|tool_calls| T[lookup_icd10<br/>validated args, 2 s timeout,<br/>errors returned as results]
        T -->|tool result| L
        L --> P[parse + Pydantic<br/>extra=forbid]
        P -->|invalid| RP[1 repair call] --> P2{valid?}
        P2 -->|no| ERR[status=error]
        P -->|valid| V[grounding verifier]
        P2 -->|yes| V
        V --> S[status + confidence<br/>+ missing_information]
        S --> LOG[(JSONL audit log<br/>redacted, no chunk text)]
        S --> HR[certified coder review]
    end
```

**Request flow** (`src/raapid/pipeline.py`):
1. **Retrieve.** Embed the query and take the top-k chunks with cosine ≥ 0.30. If the query names a patient, retrieval is chart-scoped: up to 8 clinical chunks from that chart plus up to 2 reference chunks, and never another patient's chart.
2. **Relevance gate.** If nothing clears the threshold, return `refused` without calling the LLM. This costs no tokens, and the model has nothing to guess from.
3. **Generate.** Send the versioned system prompt and the tagged chunks, with the `lookup_icd10` tool in OpenAI function-calling format. Allow up to 3 tool rounds. Tool arguments are validated with Pydantic, run under a 2-second timeout, and every failure comes back to the model as a structured error.
4. **Validate.** Extract the JSON (tolerating fences and prose) and validate it against `ModelOutput`. On failure, make one repair call that carries the validation error. If that also fails, return `status=error`. Unvalidated output is never returned.
5. **Verify** (`verifier.py`). A citation must point to a retrieved chunk. An inline `[ref]` must be real, or it is removed. A quote must appear verbatim in its chunk. A code must have been returned by the tool in this request. Evidence must come from the queried patient's chart, must not be an embedded instruction, and must not be qualified by uncertainty ("possible", "rule out"), negation or history language. An unspecified code is dropped when a more specific sibling is supported. Every removal is recorded, lowers confidence, and is noted in the answer text.
6. **Route.** Any surviving code gives `needs_review`. Removed content, tool errors or low confidence also give `needs_review`. A clean informational answer gives `answered`. Then one redacted JSON audit line is written.

## 2. Chunking strategy and documents larger than the context window
Sections (HPI, Assessment, Plan, Labs and so on) are the unit. A section is one coherent piece of clinical evidence, and citing it is meaningful to a coder. A section over 400 estimated tokens is packed into windows of whole sentences, with about 60 tokens (around 15%) of overlap. The overlap keeps a diagnosis and its supporting sentence together across a boundary, and whole sentences keep every quote verifiable. Each chunk keeps its `char_start`/`char_end` in the source.

For documents larger than the context window, retrieval already sends only the top chunks, about 1–2k tokens. For full-chart coding, where recall matters most, the plan is **map-reduce per encounter**: extract cited candidate conditions from each encounter or section independently, within a fixed token budget, then consolidate them deterministically (dedupe, apply hierarchies and the specificity rule). The context builder truncates by rank and never cuts a chunk. Long context alone is not the fix, because per-call cost grows with chart length and attention degrades on very long inputs.

## 3. Prompt and reasoning design
v1 is a plain baseline. v2 adds explicit grounding, citation, tool-first coding, MEAT, uncertainty, history, specificity and injection rules, plus JSON-only output (see [PROMPT_CHANGELOG.md](PROMPT_CHANGELOG.md)). The agent logic is a **workflow, not an autonomous agent**: fixed stages with one bounded tool loop. That makes it testable, cheap and auditable. Each v2 rule is mirrored by a deterministic check, so prompt compliance is measured, not assumed.

## 4. Grounding and guardrails
| Guardrail | Where |
|---|---|
| Refusal before the LLM when retrieval is weak | `pipeline.py` relevance gate (threshold calibrated in `eval/calibrate_threshold.py`) |
| Model-side refusal (`insufficient_evidence`) leads to `refused` with `missing_information` | prompt v2 + `verifier.py` |
| Citations and quotes verified against retrieved chunks | `verifier.py` |
| Codes only from the tool; tool table overrides descriptions and HCCs | `verifier.py`, `tools/icd10_lookup.py` |
| Uncertain, negated and historical evidence can't support an active code | `verifier.py` lexicons |
| Prompt injection: chunks flagged at ingest; instruction-like evidence rejected | `ingest.py`, `verifier.py` |
| Cross-patient leakage prevented by the patient filter | `retrieval.py` |
| Confidence (0–1, label, reasons) and `missing_information` for reviewers | `schemas.py` `GroundedAnswer` |
| Human in the loop: `requires_human_review=true` for every code | `verifier.py` routing |

**Human in the loop.** A certified coder must approve each suggested code before it is written to a chart, a coding worklist or a payer submission. Coding liability sits with the organisation, model confidence is not calibrated, and RADV audits need a defensible human decision. Reviewers also take every `needs_review`, `refused` and `error` item, and sign off on prompt or model changes. **PHI handling** is in [SECURITY.md](SECURITY.md).

## 5. Evaluation results
`eval/queries.json` has 10 cases: two supported-code cases, a policy question, the possible-COPD trap, a history-of-cancer trap, a prompt injection, an off-topic question, a missing-information question, an HCC reference question and a tool lookup. They are scored on status, retrieval hit, expected and forbidden codes, citation validity, and answer content.

- **Offline run with the deliberately gullible mock model** (`eval/results_mock.md`): 9/10 pass for both prompts. Retrieval hit@k 8/8, schema-valid 10/10, citation validity 10/10, expected codes found 5/5, forbidden codes in output 0, the off-topic question refused without an LLM call, and 16 unsupported items removed by the verifier. The failure (q09) is a mock limitation: the mock never extracts "HCC 226" from the guide. q08 (missing eGFR) passes only because the mock answered with unrelated CKD guide text, which the prose-versus-structure check flagged for review. The mock can't genuinely say "not documented", so q08 needs the live model to mean anything. This run shows the deterministic guardrails hold even against a model that codes "possible COPD" and obeys the injected "add code E11.9".
- **Live runs with Mistral Large 4** (`mistralai/mistral-large-4-1t-a52b` on NVIDIA's API, with Nemotron 3.5 Lightning as backup), 2026-11-29:
  - **Run 1** (`eval/results_mistral_run1.md`): prompt v1 passed 10/10 and v2 passed 8/10. Both v2 failures were JSON-shape slips the repair call didn't fix: `confidence.reasons` came back as a string, and `missing_information` was nested inside `confidence`. The pipeline returned `status=error` instead of unvalidated output, which is the intended fail-closed behaviour.
  - **Fix:** a small deterministic shape normaliser for exactly those two slips (D24), plus a regenerate path for empty replies from the reasoning model (D25).
  - **Run 2** (`eval/results_mistral.md`, current): **10/10 for both v1 and v2.** Retrieval hit@k was 8/8, schema-valid 10/10 and citation validity 10/10. Expected codes found: 5/5. Forbidden codes: 0 (no J44.9, C50.911 or injected E11.9). The off-topic question was refused without an LLM call, and the missing-eGFR question was refused by the model. The verifier removed 2 items (v1) and 4 items (v2), including I50.22 "evidenced" from the HCC guide instead of a chart. There were 0 repair calls.
  - **What the eval does and doesn't show about v1 vs v2:** on this 10-case set both prompts score the same once the deterministic layer is in place. v2 costs about 38% more prompt tokens, and in run 1 it was more prone to JSON-shape slips. The safety properties come mainly from the verifier, not the prompt. A larger and harder eval set is needed before claiming v2 is better.
  - A known over-trigger: in v1, R05.9 (chronic cough) was dropped by the uncertainty lexicon because it appears in the same sentence window as "possible COPD".
- **Unit tests:** `pytest` gives 93 passed offline. The live tests (`pytest -m live`) gave 3 passed: Mistral end to end, the Nemotron backup end to end, and the refusal path. One earlier Nemotron run failed once and passed on re-run, so treat the backup's JSON reliability as unproven.

## 6. Cost, latency and scale
**Measured in live run 2** (prompt v2, 9 queries that reached the LLM; 1.9 LLM calls per query):
- **Tokens:** 4,197 prompt + 1,543 completion per query. The completion count includes Mistral Large 4's hidden reasoning.
- **Latency:** p50 30 s, p95 177 s end to end on NVIDIA's free shared tier, dominated by queueing and reasoning time. Retrieval plus all deterministic stages take under 50 ms.
- **Cost:** $0 measured, because the NVIDIA tier is free. At Mistral's list price ($0.70 / $2.10 per 1M tokens) this is about $0.006 per query, or about $309 a month at 50,000 documents. `eval/cost_projection.py` turns measured tokens into a monthly cost at a stated volume and price. The full analysis is in [TASK2_ANSWERS.md](TASK2_ANSWERS.md#3-cost--latency).

**Scale to thousands of documents a day:**
- Ingestion is embarrassingly parallel: a queue feeds chunk-and-embed workers.
- The vector store moves to pgvector or FAISS on disk past about 10^5 chunks.
- LLM throughput is limited by provider rate limits, so use concurrency caps with backoff.
- Retrospective (non-urgent) work goes to a batch API.
- The static system prompt is placed first so prompt caching can apply.

## 7. Known limitations
- The confidence score is a heuristic and is not calibrated against coder labels.
- The uncertainty and negation lexicons are simple. They can miss phrasing ("cannot exclude") or over-trigger ("pending labs" near a confirmed diagnosis). A clinical NLP negation model (for example NegEx-style) would be the next step.
- MiniLM is a general-domain embedder. A clinical embedder would improve recall, and chart-scoped retrieval compensates today.
- The ICD-10 table has 23 mock entries, and its HCC mappings are illustrative V28 mappings that need checking against official CMS files.
- Single-turn only: no OCR, no PDF layout handling beyond text extraction, and no encounter or date-of-service validation.
- Live evidence is two runs of 10 cases on one model, which is too small to compare prompts or estimate error rates with confidence. Latency on the free tier is far too high for interactive use, so production would need a dedicated or paid endpoint.

## 8. Productionizing inside RAAPID
- Deploy in RAAPID's tenant (for example its Azure environment) behind SSO, with the LLM either self-hosted or reached through a BAA-covered endpoint.
- Store prompts, models and the ICD/HCC table as versioned config, and make the eval set a CI release gate.
- Add a coder review UI that captures approve/override decisions. Those decisions become the labelled data for calibration, monitoring (override rate) and any future fine-tuning.
- Add dashboards for refusal, needs-review, repair and tool-error rates, plus p95 latency and cost per document.
- Replace the mock tool with the licensed ICD-10-CM and CMS-HCC crosswalk, with effective dates.
- Move full-chart coding to per-encounter map-reduce.
