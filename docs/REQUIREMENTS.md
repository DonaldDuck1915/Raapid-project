# Requirements extracted from the assignment PDF

Source: `RAAPID_Applied_AI_Engineer_Take_Home_Assignment.pdf` (4 pages, in the repo root). Re-read in full before implementation. Wording is paraphrased from the PDF. Status and evidence for each item are in [COMPLIANCE.md](COMPLIANCE.md).

## Task 1: Build a grounded GenAI micro-service

**Your task (page 1)**
1. Build a functioning micro-service or script (API endpoint, CLI or notebook).
2. Ingest a small corpus of 5–10 mock clinical-note or policy documents that you create.
3. Accept a natural-language query and retrieve only the relevant chunks (an in-memory vector store or embedding similarity is enough).
4. Answer strictly from retrieved context, with inline citations back to the originating chunk.
5. Call at least one external tool or function (for example a mock ICD-10 lookup) as part of producing the answer.
6. Return a schema-enforced JSON object, validated against a defined schema, as the final output.

**What expected (page 2)**
7. Grounding: retrieval is demonstrably restricted to the ingested corpus; the model does not answer from parametric knowledge alone.
8. Chunking strategy: a deliberate splitting approach, with reasoning for chunk size and overlap.
9. A plan for documents that exceed context window limits.
10. Structured output: an enforced JSON schema with validation.
11. At least one retry/repair path when output fails to parse or validate.
12. Tool calling: a real function call wired into the reasoning loop, not just described in a prompt.
13. Prompt design artifacts: at least one system-prompt iteration (v1 → v2), with what changed and why.
14. Error handling: explicit handling for at least two failure modes (for example empty retrieval, tool timeout, malformed JSON, rate limit).
15. Evaluation: 5–10 test queries with expected answers or citations, and a pass/fail or scored result that can be shown running.

**Guardrails (page 2)**
16. Refuse or flag when the answer is not supported by retrieved context, instead of guessing.
17. Include a confidence or missing-information signal in the JSON that a human reviewer can act on.
18. Note where a human stays in the loop before anything touches a real patient chart or payer submission, and why.
19. Note the PHI/PII handling required if pointed at real clinical data.

**Requirements (page 2)**
20. Use only mock or synthetic documents and queries; no real PHI.
21. Include prompt versions and a short explanation of the reasoning/agent logic.
22. Demonstrate at least one live end-to-end run, including a case that triggers the refusal/low-confidence path.
23. Briefly note token cost, latency, and how this would scale to thousands of documents per day.

**Deliverables (pages 2–3)**
24. A 5–10 minute walkthrough video or live demo.
25. The code repository.
26. A 1–2 page note: architecture, prompt/reasoning design, grounding and guardrails, evaluation results, known limitations, and how to productionize inside RAAPID.

## Task 2: Written answers (page 3)
27. Debug it: walk through a failure in your own prompt-parsing logic, with detection, the immediate fix, and the underlying design flaw.
28. RAG vs long-context vs fine-tuning for HCC coding, and what changes the recommendation as volume or accuracy needs shift.
29. Cost and latency estimate for a stated workflow (for example 50,000 charts/month, ~2,000 context tokens, one LLM call plus one tool call), plus the single highest-leverage cost reduction.
30. Failure-mode audit: describe the architecture, then 3 realistic failure modes with a specific engineering control for each.
31. Evaluation approach for correctness and hallucination rate of suggested HCC codes when "correct" needs clinical judgment.
32. Deployment call: hosting, access control, monitoring/logging, rollback; whether deploying as-is is wise and what must exist first.
33. Written answers, 1–2 pages total.

## Submission (page 4)
34. Task 1 code and architecture note, Task 2 answers, walkthrough video link, and any supporting notes or eval results.
