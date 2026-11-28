# Technology Comparison and Stack Recommendation

**Research date:** 2026-11-28
**Scope:** Choose the *simplest* stack that satisfies every item on page 2 of the RAAPID PDF (grounding, chunking, structured output with repair, real tool call, prompt v1→v2, ≥2 failure modes, 5–10 query eval, refusal path, confidence signal). Popularity is not a criterion.

**Pricing sources (fetched 2026-11-28):**
- Anthropic: https://platform.claude.com/docs/en/about-claude/pricing
- OpenAI: https://developers.openai.com/api/docs/pricing

---

## 1. Recommended stack at a glance

| Component | Recommendation | Necessary for the assignment? |
|---|---|---|
| Language | Python 3.11+ | Yes |
| Interface | CLI first (Typer or argparse), FastAPI endpoint as a thin wrapper | CLI: yes. FastAPI: optional but cheap and shows "micro-service" |
| LLM | One provider via official SDK. Default proposal: **Claude Sonnet 5.5** (`claude-sonnet-5-5`); OpenAI `gpt-6.2-sol` is a price-equivalent alternative | Yes (one provider only) |
| Embeddings | **Local `sentence-transformers`** (`all-MiniLM-L6-v2` or `BAAI/bge-small-en-v1.5`) | Yes (some embedding) |
| Vector store | **numpy in-memory matrix** (cosine via dot product of normalised vectors) | Yes (simplest form) |
| Keyword search | `rank_bm25` for hybrid (optional) | Optional; strong for codes and drug names |
| RAG framework | **Custom Python** (~200 lines), no LangChain | Custom is enough |
| Validation | **Pydantic v2** | Yes |
| Tests | **Pytest** | Yes (unit tests for validators/tool) |
| Evaluation | **Custom deterministic scorers**; optional LLM-judge for faithfulness | Custom: yes. RAGAS: no |
| Deployment | Local + **Dockerfile** | Local: yes. Docker: nice to have. Cloud: no |
| Logging | Python `logging` + JSONL audit file | Yes |

---

## 2. Component-by-component evaluation

### 2.1 Programming language — Python
- **What/why:** All LLM SDKs, embedding libraries and Pydantic are first-class in Python. RAAPID's role is Python-centric GenAI.
- **Pros:** Ecosystem; fast iteration; notebooks possible.
- **Cons:** None material here.
- **Complexity:** Low. **Necessary:** Yes.

### 2.2 Backend — FastAPI vs CLI vs notebook
| Option | Pros | Cons | Verdict |
|---|---|---|---|
| CLI | Simplest; easy to demo in a video; easy for eval runner to call the same function | Not a "service" | Build first |
| FastAPI | Pydantic-native request/response models; auto OpenAPI docs at `/docs` (good demo); shows production thinking | Extra process, async details | Add as thin wrapper over the same `answer_query()` function |
| Notebook | Good for showing intermediate steps | Hard to test, messy for "production-minded" signal | Skip, or use only for the eval report |

**Recommendation:** Core library function + CLI + one `POST /query` FastAPI route. Both call the same function, so tests cover both.

### 2.3 LLM provider — Anthropic vs OpenAI

Official prices (USD per 1M tokens, standard tier, fetched 2026-11-28):

| Model | Input | Output | Cache read | Batch (in/out) |
|---|---|---|---|---|
| Claude Haiku 5.5 (≤100K prompt) | $0.10 | $0.50 | $0.01 | $0.05 / $0.25 |
| Claude Sonnet 5.5 | $2.00 | $10.00 | $0.10 | $1.00 / $5.00 |
| Claude Opus 5.5 | $4.00 | $20.00 | $0.20 | $2.00 / $10.00 |
| Claude Fable 5.2 | $8.00 | $40.00 | $0.20 | $4.00 / $20.00 |
| OpenAI gpt-6.2-sol | $2.00 | $10.00 | $0.10 (cached input) | see note |
| OpenAI gpt-6.2-astra | $8.00 | $40.00 | $0.40 (cached input) | see note |

Notes:
- Anthropic Batch API: "50 percent discount on both input and output tokens." Cache read is 0.1× base on most models (0.05× on Sonnet 5.5 / Opus 5.5); 5-minute cache write is 1.25× base. Caching and batch multipliers stack.
- OpenAI page states background/batch requests are "30% below Standard for the 2-hour completion window and 40% below Standard for the 8-hour completion window" for the GPT-6.x models. Other OpenAI tables on that page (including `gpt-6.1-terra`, `gpt-6-luna`) were not clearly labelled in the extracted text, so they are **not** used in estimates. Re-check the page before quoting.
- OpenAI embedding prices (`text-embedding-3-small/large`) were **not** listed on the pricing page as read; not used.

| Criterion | Anthropic (Claude) | OpenAI |
|---|---|---|
| Tool calling | Yes; `strict: true` on tool definitions guarantees schema-valid tool inputs | Yes; strict function calling |
| Structured output | `output_config.format` JSON schema; SDK `messages.parse()` validates | Structured Outputs with `strict` JSON schema |
| Native citations | Citations feature on document blocks, **but incompatible with `output_config.format`** (400 error) → we must build our own chunk-id citations anyway | No document-citation feature for custom docs in chat |
| Forced tool use | **Not supported** on Sonnet 5.5 / Opus 5.5 (`tool_choice` any/tool returns 400) → use `auto` + prompt instruction + verify in code that the tool was called | Supported |
| Healthcare posture | BAA available for eligible API use (verify contract terms; not all features are eligible) | BAA available for eligible API use (verify) |

**Recommendation:** Pick **one** provider and build a thin `LLMClient` interface so the other (or a self-hosted model) can be swapped later. Default proposal: **Claude Sonnet 5.5** — mid-tier price, structured outputs and strict tools available. Use **Claude Haiku 5.5** to show a cost-tier comparison in Task 2. Opus 5.5 is the higher-accuracy option if evals show Sonnet errors. Final choice is the candidate's: if they already hold an OpenAI key, `gpt-6.2-sol` costs the same per token.

**Design consequence of "no forced tool use":** the reasoning loop must *check* that the tool was called for every code in the output. If the model emits a code without a tool call, the grounding checker either calls the tool itself or marks `code_verified_by_tool=false` → `needs_review`. That is a stronger design anyway.

### 2.4 Embeddings — OpenAI API vs local sentence-transformers

| Criterion | Local sentence-transformers | Hosted embedding API |
|---|---|---|
| PHI exposure | None: runs on host | Text leaves host (needs BAA in real use) |
| Cost | $0 per token; CPU time | Per-token fee (OpenAI embedding price not confirmed on pricing page as read) |
| Quality on clinical text | General models are adequate for a 5–10 doc synthetic corpus | Generally stronger general-purpose quality |
| Dependency weight | Pulls PyTorch (~hundreds of MB) | Light (HTTP SDK) |
| Determinism / offline demo | Deterministic, works offline | Network-dependent |

Model options (local):
- `all-MiniLM-L6-v2`: 384-dim, fast, input truncated at 256 word pieces → keep chunks ≤ ~250 tokens if used.
- `BAAI/bge-small-en-v1.5`: 384-dim, 512-token input; usually better retrieval quality than MiniLM at similar speed.
- Domain models (e.g., biomedical retrievers) exist but are unnecessary for synthetic text.

**Recommendation:** `BAAI/bge-small-en-v1.5` locally. It keeps the "no PHI leaves the host" story clean and costs nothing. Chunk size must respect its 512-token limit.

### 2.5 Vector store — FAISS vs Chroma vs numpy

| Option | What it is | Pros | Cons | Fit for ~30–100 chunks |
|---|---|---|---|---|
| numpy matrix | `vectors @ query` on L2-normalised vectors | Zero dependencies, transparent, exact | No persistence/indexing (not needed) | **Best** |
| FAISS | Meta's similarity search library; `IndexFlatIP` = exact inner product | Scales to millions; ANN indexes | Extra install; overkill; ANN not needed | Overkill |
| Chroma | Embedded vector DB with persistence and metadata filters | Built-in filtering, persistence | Another abstraction to explain; hides retrieval logic | Unnecessary |

**Recommendation:** numpy. Explain in the write-up that the `VectorStore` interface (`add`, `search(query_vec, k, filters)`) lets you swap in FAISS/pgvector at scale.

### 2.6 Hybrid search (BM25) — optional but valuable
- **Why it matters here:** ICD-10 codes ("E11.22"), drug names ("metformin") and lab names ("eGFR") are exact tokens that dense embeddings often blur. BM25 catches them.
- **How:** Reciprocal Rank Fusion: `score(d) = Σ 1/(60 + rank_i(d))` across dense and BM25 rankings.
- **Cost:** One small library, ~20 lines.
- **Verdict:** Optional. Add if the eval shows a code-lookup query failing retrieval. Good "v2 retrieval" story.

### 2.7 Reranking
- Cross-encoder reranker (e.g., `ms-marco-MiniLM` family) improves precision on large candidate sets.
- With 5–10 docs and top-k ≤ 5, gain is negligible. **Not necessary.** Mention as scale-up step.

### 2.8 RAG framework — LangChain/LlamaIndex vs custom
| | Custom Python | LangChain / LlamaIndex |
|---|---|---|
| Lines of code | ~200 | Fewer, but more config |
| Transparency for reviewers | High: every step visible | Lower: behaviour inside abstractions |
| Control of failure handling | Full | Need to learn framework hooks |
| Version churn risk | None | Frequent API changes |
| Signal to RAAPID | "I understand the mechanics" | "I can use a framework" |

**Recommendation:** Custom. The assignment rewards showing grounding, repair and error handling explicitly.

### 2.9 Validation — Pydantic v2
- Defines the response schema once; generates JSON Schema for the LLM (`model_json_schema()`), validates output (`model_validate_json`), and gives precise error messages to feed back into the repair prompt.
- Use `extra="forbid"` to catch unexpected fields; `Literal` for `status`; constrained floats for `confidence` (0–1); regex pattern for ICD-10-CM codes (`^[A-TV-Z][0-9][0-9AB](\.[0-9A-TV-Z]{1,4})?$` — check during Phase 2).
- **Necessary:** Yes.

### 2.10 Testing — Pytest
- Unit tests: chunker boundaries, retriever threshold, tool timeout behaviour, validator rejects malformed JSON, repair path called once, citation checker catches fake chunk ids.
- Use recorded/fake LLM responses for deterministic tests; keep live calls only in the eval run.
- **Necessary:** Yes.

### 2.11 Evaluation — custom vs RAGAS
| | Custom scorers | RAGAS |
|---|---|---|
| Metrics | Retrieval hit@k, citation precision, code exact match, status match, refusal correctness | Faithfulness, answer relevancy, context precision/recall |
| Determinism | Deterministic | LLM-judge based; varies run to run |
| Cost | Free | Extra LLM calls |
| Explainability | Transparent pass/fail per case | Scores need interpretation |

**Recommendation:** Custom deterministic scorers as the primary result. Optionally one LLM-as-judge "faithfulness" check per answer, reported separately and labelled as model-graded.

### 2.12 Deployment — local vs Docker vs cloud
- **Local:** required for demo.
- **Docker:** a 10-line Dockerfile is cheap and supports the Task 2 deployment answer. Pre-download the embedding model at build time so the container runs offline.
- **Cloud:** not needed. Task 2 asks *how* you would deploy, not to deploy. Describe it instead.

---

## 3. What is explicitly NOT recommended (and why)

| Technology | Reason to skip |
|---|---|
| Hosted vector DB (Pinecone, Weaviate) | PDF says not needed; adds network + PHI surface |
| LangChain/LlamaIndex | Hides the mechanics being assessed |
| Multi-agent frameworks | One tool loop meets the brief; more failure surface |
| Fine-tuning | No labelled data; synthetic corpus; RAG suffices |
| RAGAS as primary eval | Non-deterministic, costs tokens, harder to show pass/fail |
| OCR / PDF parsing stack | We author the documents as text; mention as production gap |
| Kubernetes / cloud deploy | Out of scope for a take-home |

---

## 4. Proposed Phase 2 repository layout (recommendation only)

```
raapid-grounded-rag/
  README.md                 # how to run, demo commands
  ARCHITECTURE_NOTE.md      # the 1-2 page deliverable
  TASK2_ANSWERS.md
  pyproject.toml
  Dockerfile
  .env.example              # ANTHROPIC_API_KEY=  (never commit real keys)
  data/
    corpus/                 # 6-8 synthetic .md docs with front-matter
    icd10_mock.json         # mock lookup table (~20 codes)
  prompts/
    system_v1.md
    system_v2.md
    CHANGELOG.md            # what changed v1->v2 and why
  src/raapid_rag/
    config.py               # thresholds, k, model ids, timeouts
    ingest.py               # load + chunk
    embed.py                # embedding wrapper
    store.py                # numpy vector store (+ optional BM25)
    retrieve.py
    tools.py                # lookup_icd10 + tool schema
    llm.py                  # provider client, retries, tool loop
    schema.py               # Pydantic models
    validate.py             # parse, repair, grounding checks
    pipeline.py             # answer_query()
    audit.py                # JSONL logger
    cli.py
    api.py                  # FastAPI wrapper
  eval/
    eval_set.yaml           # 8-10 cases
    run_eval.py
    results/                # timestamped outputs
  tests/
    test_chunker.py, test_retrieve.py, test_tools.py, test_validate.py, test_pipeline_fake_llm.py
```
