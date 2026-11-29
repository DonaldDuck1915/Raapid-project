## Cost projection from `results_mistral.json` (provider `mistral`, prompt v2)

Measured per query that reached the LLM: 4197.2 prompt tokens, 1542.8 completion tokens, 1.9 LLM calls, p50 latency 30400.2 ms, p95 176960.2 ms.

Projection for 50,000 documents/month (estimate = volume x measured tokens x price):

| Model | $/1M in | $/1M out | Monthly | Per doc | Price source (date) |
|---|---|---|---|---|---|
| Mistral Large 4 (mistral-large-4-0) | 0.70 | 2.10 | $308.90 | $0.00618 | docs.mistral.ai/models/mistral-large-4-0 (2026-11-29) |
| Nemotron 3.5 Lightning / Llama 3.3 70B on NVIDIA API catalog (prototyping tier) | 0.00 | 0.00 | $0.00 | $0.00000 | build.nvidia.com free developer access (2026-11-28) |
| Llama 3.3 70B hosted, low end (DeepInfra Turbo) | 0.10 | 0.32 | $45.67 | $0.00091 | third-party price trackers, not the vendor page; verify (2026-11-29) |
| Llama 3.3 70B hosted, high end (Together Turbo) | 1.04 | 1.04 | $298.48 | $0.00597 | third-party price trackers, not the vendor page; verify (2026-11-29) |
| Claude Haiku 5.5 | 0.10 | 0.50 | $59.56 | $0.00119 | platform.claude.com/docs/en/about-claude/pricing (2026-11-28) |
| Claude Sonnet 5.5 | 2.00 | 10.00 | $1,191.12 | $0.02382 | platform.claude.com/docs/en/about-claude/pricing (2026-11-28) |
