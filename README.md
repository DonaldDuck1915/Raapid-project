# RAAPID: grounded GenAI micro-service (take-home)

A small, tested service that answers questions over synthetic clinical and policy documents **strictly from retrieved evidence**. It suggests ICD-10 codes only through a real tool call, returns Pydantic-validated JSON, and routes every code to a human coder.

> **Synthetic-data prototype. Not HIPAA-compliant. Do not use with real patient data.** See [docs/SECURITY.md](docs/SECURITY.md).

**Principle: the LLM suggests, deterministic code verifies, a human approves.**

| Doc | What's in it |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | The 1–2 page note: architecture, chunking, prompts, guardrails, eval, limitations, production plan |
| [docs/TASK2_ANSWERS.md](docs/TASK2_ANSWERS.md) | Task 2 written answers |
| [docs/COMPLIANCE.md](docs/COMPLIANCE.md) | Every PDF requirement mapped to file and evidence, with gaps stated |
| [docs/PROMPT_CHANGELOG.md](docs/PROMPT_CHANGELOG.md) | Prompt v1 → v2 and why |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Engineering decisions and deviations |
| [docs/DEMO.md](docs/DEMO.md) | Walkthrough script |
| [eval/results.md](eval/results.md) | Latest eval run |

## Stack
Python 3.12 · **Mistral Large 4** (`mistral-large-4-0`) as the primary LLM with automatic fallback to **Nemotron 3.5 Lightning 30B A3B** on NVIDIA's API catalog, both through the `openai` SDK (Llama 3.3 70B, Gemini and an offline mock are switchable) · local `all-MiniLM-L6-v2` embeddings · NumPy in-memory vector store · Pydantic v2 · FastAPI · pytest. No LangChain and no vector DB service.

## Quick start (Windows PowerShell)
```powershell
py -3.12 -m venv venv
```
```powershell
venv\Scripts\python.exe -m pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
```
```powershell
venv\Scripts\python.exe -m pip install -r requirements.txt
```
```powershell
venv\Scripts\python.exe -m pip install -e .
```
```powershell
Copy-Item .env.example .env
```
Open `.env` and set `MISTRAL_API_KEY=...` (https://console.mistral.ai) and, for the backup, `NVIDIA_API_KEY=nvapi-...` (https://build.nvidia.com). Then confirm both models and their tool calling with `venv\Scripts\python.exe -m raapid check`. Without keys, use `--provider mock`.
```powershell
venv\Scripts\python.exe -m raapid ingest
```
```powershell
venv\Scripts\python.exe -m raapid ask "What ICD-10 code is supported for patient P-001's diabetes, and what is the evidence?"
```
macOS/Linux: use `python3.12 -m venv venv` and `venv/bin/python`.

## Commands
| Task | Command |
|---|---|
| Build the index | `python -m raapid ingest` |
| Check keys, model ids, tool calling | `python -m raapid check` |
| Ask (human-readable) | `python -m raapid ask "<question>" [--prompt v1\|v2] [--provider mistral\|nvidia\|gemini\|mock]` |
| Ask (full JSON) | `python -m raapid ask "<question>" --json` |
| Simulate a tool failure | `python -m raapid ask "<question>" --tool-fault timeout` |
| Run the API | `python -m raapid serve --port 8000`, then `POST /query {"question": "...", "prompt_version": "v2"}` and `GET /health` |
| Tests (offline) | `pytest` |
| Live smoke test | `pytest -m live -s` (needs the key) |
| Eval (live, v1 and v2) | `python eval/run_eval.py --sleep 2` (Mistral with Nemotron backup) |
| Eval the backup alone | `python eval/run_eval.py --provider nvidia --no-fallback --sleep 2` |
| Eval (offline) | `python eval/run_eval.py --provider mock` |
| Cost projection | `python eval/cost_projection.py` |
| Threshold calibration | `python eval/calibrate_threshold.py` |

## Sample output (real offline run with the mock model, some fields trimmed)
Question: *"What ICD-10 code is supported for patient P-001's diabetes, and what is the evidence?"* The mock model naively proposed E11.9 as well, and the verifier removed it as less specific than E11.42.
```json
{
  "status": "needs_review",
  "answer": "Documented conditions with candidate codes: Type 2 diabetes mellitus without complications (E11.9) [NOTE-P001-004]; Type 2 diabetes mellitus with diabetic polyneuropathy (E11.42) [NOTE-P001-008]; Hyperlipidemia, unspecified (E78.5) [NOTE-P001-008]. [Verifier note: removed code(s) E11.9 as unsupported or less specific; see verification.dropped_codes.]",
  "suggested_codes": [
    {"icd10": "E11.42", "description": "Type 2 diabetes mellitus with diabetic polyneuropathy", "hcc_category": "HCC 37",
     "evidence": [{"doc_id": "NOTE-P001", "chunk_id": "NOTE-P001-008",
                   "quote": "Type 2 diabetes mellitus with diabetic polyneuropathy."}]},
    {"icd10": "E78.5", "description": "Hyperlipidemia, unspecified", "hcc_category": null,
     "evidence": [{"doc_id": "NOTE-P001", "chunk_id": "NOTE-P001-008",
                   "quote": "Hyperlipidemia, controlled on atorvastatin."}]}
  ],
  "confidence": {"score": 0.6, "label": "medium", "reasons": ["mock model, fixed self-rating", "verifier removed 1 unsupported item(s)"]},
  "requires_human_review": true,
  "review_reason": "Every suggested code must be approved by a certified coder before it reaches a chart or payer submission.",
  "prompt_version": "v2",
  "verification": {"passed": false, "dropped_codes": [{"item": "E11.9", "reason": "less specific than E11.42 from the same category"}]},
  "meta": {"tool_calls": [{"arguments": "{\"query\": \"type 2 diabetes\"}", "codes": ["E11.9", "E11.40", "E11.42"]},
                          {"arguments": "{\"query\": \"diabetic polyneuropathy\"}", "codes": ["E11.42", "E11.40", "E11.22"]},
                          {"arguments": "{\"query\": \"hyperlipidemia\"}", "codes": ["E78.5"]}],
           "repair_attempts": 0}
}
```
The refusal path: `ask "What is the capital of France?"` gives `status: refused` with best similarity 0.09 below the 0.30 threshold, and **no LLM call**.

## Project layout
```
src/raapid/   config, ingest, chunking, embeddings, vector_store, retrieval,
              prompts/ (v1, v2, repair), llm/ (mistral, nvidia, gemini, mock, fallback), tools/ (ICD-10 mock),
              schemas, verifier, pipeline, api, cli
data/raw/     7 synthetic documents        data/index/  built index (git-ignored)
eval/         queries.json, run_eval.py, results*.md, cost_projection.py
tests/        93 offline tests + live tests (skipped without a key)
docs/         architecture note, Task 2, compliance, decisions, security, demo
research/     Phase 1 research
```

## Status
- Offline: `pytest` gives 93 passed. The mock eval passes 9/10 for each prompt version.
- **Live (2026-11-29, Mistral Large 4 via NVIDIA):** the eval passed 10/10 for prompts v1 and v2 ([eval/results_mistral.md](eval/results_mistral.md)), and `pytest -m live` gave 3 passed. Measured p50 latency is 30 s on the free tier. See [docs/COMPLIANCE.md](docs/COMPLIANCE.md) for the full evidence and the open gaps.
