# Task 2: GenAI engineering and production reasoning

References are to this repo's Task 1 build. "Measured" means it came from a run of this code. "Estimate" means it is arithmetic on stated assumptions.

## 1. Debug it

**The code** (`src/raapid/pipeline.py`, `extract_json`): strip markdown fences, try `json.loads`, else slice from the first `{` to the last `}` and parse again. Then validate against `ModelOutput` (`extra="forbid"`).

**A realistic production failure.** The model returns *valid* JSON that passes the schema, but writes "Type 2 diabetes with polyneuropathy, code E11.42 [NOTE-P001-008]" in `answer` and leaves `suggested_codes: []`. Every layer says OK. `suggested_codes` defaults to an empty list, so downstream sees "no codes found". That is a **silent false negative**: a missed HCC and under-coding, with no error raised anywhere. The truncated variant is related. With `max_tokens` hit mid-array, the first-`{`/last-`}` slice can land on an inner brace. That one fails loudly in our code, because the `finish_reason == "length"` check routes it to repair.

**Detection.** Schema validation can't see it; the data is well-formed. What catches it:
1. The verifier cross-check added for exactly this case: any ICD code in the answer text that is missing from `suggested_codes` produces a `needs_review` status and a `missing_information` entry (`verifier.py`, tested in `tests/test_verifier.py::test_code_only_in_prose_is_flagged`).
2. Code recall in the eval (`eval/run_eval.py`), which falls when this happens.
3. In production, a dashboard on the "answer mentions code but none structured" rate and on the coder override rate.

**Immediate fix.** Flag and route to review (done). Raise `max_tokens` headroom and keep the `finish_reason` check.

**Underlying design flaw.** The structured result is generated as free text and parsed afterwards, and the schema is *fail-open*: an empty list is a valid, plausible answer. The structural fix:
- Make the structured field the only channel. Either use schema-constrained decoding where the provider supports it alongside tools (this build uses JSON mode plus validation, because tools and strict schemas are not combined on every provider it supports), or have the model emit each finding through a `report_finding` tool call, so the prose can't carry codes.
- Make "no findings" explicit (`findings_status: none_found | found`), so empty is a decision and not a default.
- Keep one Pydantic model as the source for both the prompt schema and the validator (already done: `model_output_schema_text()`).

## 2. RAG vs long-context vs fine-tuning (HCC coding)

- **RAG** fits guideline and policy Q&A over a large, changing corpus (ICD-10-CM updates every October, CMS-HCC V24 → V28). It gives citations by construction, is cheap per call, and updates without retraining. Its weakness for *chart coding* is recall: top-k can drop the one line on page 37 that documents a condition. That's why this build switches to **chart-scoped retrieval** when a patient is named (decision D6): plain top-5 missed the Assessment section in our first eval run.
- **Long context** (the whole chart in one call) fits single-chart extraction where recall is paramount and the chart fits the window. It avoids retrieval misses and allows cross-section reasoning (diagnosis in the A/P, MEAT in the labs). Its costs: token spend grows with every page on every call, quality degrades in the middle of very long inputs, and you still need explicit span-level citations.
- **Fine-tuning** fits only later, once the coder review queue has produced a large set of coder-validated (span → code) labels and volume makes a smaller specialised model worth it. It does not provide grounding or citations by itself, and it has to be redone when code sets change, so it sits *under* retrieval and verification, never instead of them.
- **What shifts the call.** As volume grows, cost dominates: retrieval to shrink context, batching, caching, then a fine-tuned smaller model. As the accuracy requirement grows, move to exhaustive per-encounter map-reduce or long context per chart instead of top-k. As audit requirements grow (RADV), keep evidence spans plus a deterministic verifier whatever the model. With fast guideline churn, use RAG over versioned, effective-dated documents.

## 3. Cost & latency

**Workflow (the PDF's):** 50,000 charts/month, about 2,000 context tokens each, one LLM call plus one tool call. Native tool calling makes that **two round trips**: call 1 returns `tool_calls`; call 2 re-sends everything plus the tool result.

**Per-chart tokens (estimate, using this build's actual prompt sizes):**
- Call 1 input: v2 system prompt about 1,160 (measured at about 4,630 characters) + tool schema about 160 + format overhead about 100 + context 2,000 + question 50 = about 3,470.
- Call 1 output: about 60 (the tool call).
- Call 2 input: 3,470 + 60 + tool result 250 = about 3,780.
- Call 2 output: about 450 (the JSON answer).
- **Total: about 7,250 input + 510 output per chart, or 362.5M input + 25.5M output tokens a month.**

| Model tier | $/1M in / out | Monthly (estimate) |
|---|---|---|
| **Mistral Large 4 (this build's primary)** | 0.70 / 2.10 | **≈ $307** |
| Llama 3.3 70B, hosted, premium provider | 1.04 / 1.04 | ≈ $404 |
| Claude Haiku 5.5 | 0.10 / 0.50 | ≈ $49 |
| **Claude Sonnet 5.5 (stated tier)** | 2.00 / 10.00 | **≈ $980** |

Price sources: Mistral Large 4 from docs.mistral.ai (checked 2026-11-29); Claude prices from Anthropic's official pricing page (checked 2026-11-28). The Llama prices are from third-party price trackers (checked 2026-11-29) because the vendor pages weren't reachable; verify them before budgeting. The NVIDIA API catalog (the Nemotron backup) is free for prototyping. `eval/cost_projection.py` recomputes this table from the *measured* tokens of any eval run.

**Measured on this build (live eval run 2, Mistral Large 4, prompt v2, 9 LLM queries):**
- **Tokens:** 4,197 prompt + 1,543 completion per query, about 1.9 LLM calls each. The completion side is roughly 3× my estimate above, because Mistral Large 4 reasons before answering and those hidden tokens are billed as output.
- **Projected cost:** at Mistral's list price, about **$0.006 per document, or about $309 a month** for 50,000 documents. The measured cost was $0, because the run used NVIDIA's free tier.

**Latency:**
- Retrieval plus all deterministic stages: under 50 ms (measured).
- Mock tool: under 5 ms (measured). A real terminology API would be 100–500 ms.
- **End to end (measured): p50 30 s, p95 177 s** on NVIDIA's free shared tier. Most of that is queueing and reasoning tokens.
- **On a dedicated or paid endpoint (estimate):** about 6–15 s per chart, driven by output length.
- **Throughput:** 50k charts a month is about 70 an hour, which 2–5 concurrent workers handle on such an endpoint. Provider rate limits bind before compute does.
- **Reasoning as a lever:** turning off or budgeting the reasoning would cut both latency and output cost, but it must be eval-gated, because reasoning is part of why the traps pass.

**Single highest-leverage change: run the retrospective workload through a batch API.** Anthropic's batch pricing is 50% off input and output, which takes the Sonnet figure from about $980 to about $490 a month. Nothing about the model, prompt or output changes, so accuracy is unaffected, and retrospective chart review tolerates hours of turnaround. Prompt caching of the static prefix (system prompt plus tools, and call 1's prompt reused in call 2) stacks on top. Dropping to a smaller model saves more but *does* risk accuracy, so it must be gated on the eval set, not assumed.

## 4. Failure-mode audit

**Architecture (Task 1):** retrieve (threshold, chart-scoped) → relevance gate → LLM with `lookup_icd10` (at most 3 tool rounds, 2 s timeout) → Pydantic validation with 1 repair → deterministic verifier → status routing → coder review → audit log.

| Failure mode | How it shows up | Engineering control (built) | How we know it works |
|---|---|---|---|
| **Retrieval miss leads to silent under-coding** | A documented diagnosis never reaches the model. No error anywhere. | Chart-scoped retrieval for patient queries; admin sections down-weighted; threshold calibrated on the eval (D6–D8) | Retrieval hit@k in the eval (8/8 offline); production: coder-found-but-not-suggested rate |
| **Unsupported code (hallucination or over-coding)** | A code from model memory, "possible COPD" coded, a resolved cancer coded as active, an injected "add code E11.9" | Codes only from the tool; verbatim quote check; evidence must come from this patient's chart; uncertainty, negation and history lexicons; injection rule; human sign-off on every code | Forbidden-code violations = 0 and 16 items removed in the offline eval against a deliberately gullible model; unit tests per rule; production: coder override rate |
| **Malformed or partial JSON** | Fences, prose, truncation at `max_tokens`, extra fields | `finish_reason` check, tolerant extraction, `extra="forbid"`, 1 repair call carrying the error, then a structured `status=error` (never unvalidated output) | Tests for fences, truncation, extra fields and repair failure; the repair rate is logged per request |

Also built and tested: LLM outage or rate limit (exponential backoff, 2 retries, then `error`); tool timeout or exception (a structured tool error that downgrades the result to `needs_review`); off-topic queries (gate refusal with zero LLM calls).

## 5. Evaluating suggested HCC codes when "correct" needs judgment

- **Define correct operationally.** Certified coders label (chart, condition) pairs against a written rubric (ICD-10-CM guidelines plus MEAT) as supported, unsupported, supported but wrong specificity, or missed. Use dual independent review with adjudication, and report inter-rater agreement (Cohen's κ) as the ceiling the model can't be expected to beat.
- **Metrics, at both HCC level (what pays) and ICD level (specificity):**
  - Precision = supported suggestions ÷ all suggestions, which measures RADV exposure.
  - Recall = model-found supported HCCs ÷ coder-found supported HCCs, which measures lost revenue.
  - A partial-credit rule for hierarchy and specificity errors.
- **Split hallucination in two.**
  - *Fabricated evidence* (the quote isn't in the chart, or the code wasn't from the tool) is checked automatically, and this build's verifier already measures it.
  - *Unsupported inference* (the quote exists but doesn't meet MEAT or guidelines) needs coders, or an LLM judge on the rubric that has been **validated against coder labels** before it is trusted.
- **Calibration:** check whether confidence 0.9 really means about 90% supported (a reliability plot, ECE). Only then can it drive routing thresholds. This build's confidence is explicitly uncalibrated.
- **Sampling:** stratify by HCC, payer, document type and provider; oversample rare, high-RAF HCCs; keep a frozen regression set as a CI gate.
- **Continuously in production:** the coder override rate per HCC is the ongoing label stream and the drift signal.

## 6. Deployment call

**Tomorrow, internal, synthetic data only.**
- **Hosting:** containerise the FastAPI service and run it in RAAPID's cloud tenant (for example Azure Container Apps) on a private network, with no public endpoint.
- **Access:** SSO in front, an allow-list of the internal team, per-service API keys, and the key in a managed vault.
- **Monitoring:** the existing JSONL audit lines (request id, prompt version, model, retrieval scores, tool calls, repairs, tokens, latency, status, verifier results; no document text) shipped to the log stack. Dashboards and alerts on error, refusal, needs-review and repair rates, p95 latency and daily cost.
- **Rollback:** immutable image tags; prompt version, model id and threshold pinned in config; a feature flag to switch v2 back to v1; and the eval suite as a release gate that blocks a deploy whose pass rate falls.

**As-is on real users or real PHI: no.**
- Required first: a BAA-covered model endpoint, or a model hosted in RAAPID's own environment. The free NVIDIA tier must never see PHI.
- Encryption at rest, including the embeddings, which are derived from PHI.
- Server-side patient and tenant access control, and an immutable audit trail of who approved which code.
- Validation on a coder-labelled set, with precision and recall thresholds signed off by coding compliance.
- A coder review UI that captures overrides, prompt-injection red-teaming, a penetration test, and load testing against rate limits.
- Calibrated confidence before any routing decision relies on it. Full list in [SECURITY.md](SECURITY.md).
