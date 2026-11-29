# Requirement compliance

Maps every PDF requirement ([REQUIREMENTS.md](REQUIREMENTS.md)) to where it is implemented and the evidence that it works.
Status: ✅ done and verified by a run · 🟡 partly done · ⬜ not done (yours to do).

Evidence key: **T** = pytest (93 passed offline; `pytest -m live` 3 passed) · **E** = offline eval `eval/results_mock.md` (9/10 per prompt) · **L** = live eval with Mistral Large 4, `eval/results_mistral.md` (10/10 for v1 and v2; run 1 in `results_mistral_run1.md`) · **R** = manual run recorded during the build.

| # | Requirement | Implementation | Evidence | Status |
|---|---|---|---|---|
| 1 | Micro-service / CLI | `src/raapid/cli.py` (`ingest`, `ask`, `serve`, `eval`), `src/raapid/api.py` (`POST /query`, `GET /health`) | T `test_api_logging.py`; R: uvicorn started, `/query` returned `needs_review` with I50.22 and N18.31 | ✅ |
| 2 | 5–10 mock documents | `data/raw/` (7 synthetic docs: 4 progress notes, 1 discharge summary, policy, HCC guide) | T `test_corpus_loads_seven_synthetic_documents` | ✅ |
| 3 | Retrieve only relevant chunks, in-memory store | `embeddings.py`, `vector_store.py`, `retrieval.py` (threshold 0.30, chart-scoped) | T `test_retrieval.py`; E retrieval hit@k 8/8 | ✅ |
| 4 | Answer strictly from context with inline citations to chunks | `prompts/v2_system.md`; `verifier.py` (inline refs, citations, quotes) | T `test_hallucinated_chunk_id_dropped`, `test_uncited_answer_is_flagged`; E and L citation validity 10/10 | ✅ |
| 5 | At least one tool / function call | `tools/icd10_lookup.py` + tool loop in `pipeline.py` (OpenAI `tools` format) | T `test_happy_path_with_real_tool_call`, `test_tool.py`; L tool calls on every coding question; `raapid check` confirms tool calling on both models | ✅ |
| 6 | Schema-enforced JSON output | `schemas.py` (`ModelOutput`, `GroundedAnswer`) | T `test_parsing.py` | ✅ |
| 7 | Grounding restricted to corpus | Relevance gate, context-only prompt, verifier (codes only from tool, quotes verbatim) | T `test_relevance_gate_refuses_without_calling_llm`, `test_code_not_from_tool_is_dropped`; E off-topic refused with 0 LLM calls | ✅ |
| 8 | Chunking strategy with size/overlap reasoning | `chunking.py` docstring; [ARCHITECTURE.md §2](ARCHITECTURE.md); D5 | T `test_long_section_is_windowed_with_overlap_and_whole_sentences`, `test_chunk_ids_unique_and_offsets_exact` | ✅ |
| 9 | Plan for docs larger than the context window | [ARCHITECTURE.md §2](ARCHITECTURE.md) (map-reduce per encounter) | Written plan (not built, as the PDF asks for a plan) | ✅ |
| 10 | Validated JSON schema | Pydantic v2, `extra="forbid"` | T `test_extra_field_fails`, `test_wrong_type_fails` | ✅ |
| 11 | Retry/repair path | `pipeline.py` one repair call, then structured `error` | T `test_malformed_json_repaired`, `test_truncated_response_triggers_repair`, `test_repair_failure_returns_structured_error` | ✅ |
| 12 | Real function call in the loop | Tool results go back to the model as `role=tool` messages; codes must come from them | T asserts the tool message is in the second call; L | ✅ |
| 13 | Prompt v1 → v2 with explanation | `prompts/v1_system.md`, `v2_system.md`, [PROMPT_CHANGELOG.md](PROMPT_CHANGELOG.md) | L: both 10/10 in run 2; in run 1 v2 had 2 JSON-shape failures. The honest reading is in PROMPT_CHANGELOG. | ✅ |
| 14 | ≥2 failure modes handled | Empty retrieval, tool timeout, tool exception, malformed JSON, truncation, LLM outage with backoff, missing key | T `test_pipeline.py` (one test each) | ✅ |
| 15 | 5–10 query eval with pass/fail | `eval/queries.json` (10), `eval/run_eval.py` | E 9/10 per prompt; L 10/10 per prompt | ✅ |
| 16 | Refuse or flag unsupported answers | Gate → `refused`; `insufficient_evidence` → `refused`; verifier → `needs_review` | T `test_insufficient_evidence_is_refused`; E q07 | ✅ |
| 17 | Confidence / missing-info signal | `confidence{score,label,reasons}`, `missing_information`, `status`, `requires_human_review` | T `test_tool_error_downgrades`, `test_possible_copd_is_not_coded` | ✅ |
| 18 | Human-in-the-loop note | [SECURITY.md](SECURITY.md), [ARCHITECTURE.md §4](ARCHITECTURE.md) | Docs | ✅ |
| 19 | PHI/PII handling note | [SECURITY.md](SECURITY.md); redaction in `logging_utils.py` | T `test_redaction`, `test_audit_log_written_without_document_text` | ✅ |
| 20 | Synthetic data only | Every doc is marked SYNTHETIC with fictional names | Manual review | ✅ |
| 21 | Prompt versions + agent logic explanation | Prompt files, [PROMPT_CHANGELOG.md](PROMPT_CHANGELOG.md), [ARCHITECTURE.md §3](ARCHITECTURE.md) | Docs | ✅ |
| 22 | **Live** end-to-end run incl. refusal | `tests/test_live.py`, the demo script in [DEMO.md](DEMO.md) | `pytest -m live` 3 passed (Mistral, Nemotron backup, refusal); the CLI and API demo was run live on 2026-11-29 | ✅ |
| 23 | Token cost, latency, scale note | `eval/cost_projection.py`, [TASK2_ANSWERS.md §3](TASK2_ANSWERS.md), [ARCHITECTURE.md §6](ARCHITECTURE.md) | L measured: 4,197 in / 1,543 out tokens per query; p50 30 s, p95 177 s on the free tier | ✅ |
| 24 | 5–10 min walkthrough video | Script in [DEMO.md](DEMO.md) | — | ⬜ you record it |
| 25 | Code repository | This repo, pushed to GitHub | — | ✅ |
| 26 | 1–2 page note | [ARCHITECTURE.md](ARCHITECTURE.md) | — | ✅ |
| 27–32 | Task 2: six answers | [TASK2_ANSWERS.md](TASK2_ANSWERS.md) | Grounded in this build's files, tests and live numbers | ✅ |
| 33 | 1–2 pages for Task 2 | TASK2_ANSWERS.md is about 2.5 pages | — | 🟡 slightly long; trim if strict |
| 34 | Submission bundle | Repo + docs + eval results | Video link outstanding | ⬜ |

## Incomplete, stated plainly
1. **The live evidence is small:** two runs of 10 cases on one model. It shows the pipeline works end to end, but it can't establish error rates or show that v2 beats v1.
2. **The Nemotron backup** passed its live smoke test but failed once on an earlier try, and it has not been through the full eval. Run `python eval/run_eval.py --provider nvidia --no-fallback` to measure it. Live latency on the free tier (p95 about 3 minutes) is not production-grade.
3. **The walkthrough video** has to be recorded by you; [DEMO.md](DEMO.md) has the script.
4. Third-party Llama prices in Task 2 §3 are unverified against the vendor pages.
