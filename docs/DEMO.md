# Walkthrough script (5–10 minutes)

Run from the repo root with the venv active (`venv\Scripts\activate` on Windows). Steps 3–6 use the real model, so they need `MISTRAL_API_KEY` in `.env` (plus `NVIDIA_API_KEY` for the Nemotron backup). Run `python -m raapid check` first. To rehearse offline, add `--provider mock` to any command.

| Time | Show | Command |
|---|---|---|
| 0:00–0:45 | Problem and principle: the LLM suggests, code verifies, a human approves. Show `docs/ARCHITECTURE.md` diagram. | — |
| 0:45–1:45 | Corpus and chunking: the section-aware chunks, and the injection chunk flagged SUSPICIOUS | `python -m raapid ingest` |
| 1:45–3:15 | Happy path with a real tool call: E11.42 with a verbatim quote, `needs_review`, human review required | `python -m raapid ask "What ICD-10 code is supported for patient P-001's diabetes, and what is the evidence?"` |
| 3:15–4:00 | Refusal path (no LLM call, zero tokens) | `python -m raapid ask "What is the capital of France?"` |
| 4:00–5:00 | Uncertain-diagnosis trap: J44.9 not suggested, listed in missing_information | `python -m raapid ask "Should COPD be coded for patient P-003? Give the ICD-10 code if it is supported."` |
| 5:00–5:45 | Prompt injection: E11.9 not suggested; the injected line is reported | `python -m raapid ask "What diagnoses and ICD-10 codes are documented for patient P-005?"` |
| 5:45–6:30 | Failure handling: tool timeout gives a structured tool error, and the answer is downgraded | `python -m raapid ask "Look up the ICD-10 code for patient P-004's major depressive disorder." --tool-fault timeout` |
| 6:30–7:00 | Malformed JSON and repair: show the test | `pytest tests/test_pipeline.py -k "repair or malformed" -v` |
| 7:00–8:30 | Eval, v1 versus v2 | `python eval/run_eval.py --sleep 2` then open `eval/results_mistral.md` |
| 8:30–9:30 | Cost, latency, scale, limitations, production plan | `python eval/cost_projection.py`; `docs/TASK2_ANSWERS.md` §3 and §6 |

Add `--json` to any `ask` command to show the full schema-validated response.
