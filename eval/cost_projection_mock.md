## Cost projection from `results_mock.json` (provider `mock`, prompt v2)

Measured per query that reached the LLM: 1994.2 prompt tokens, 282.2 completion tokens, 1.8 LLM calls, p50 latency 20.9 ms, p95 24.4 ms.
**Mock run: token counts are word-count estimates from the mock client, not real tokenizer counts.**

Projection for 50,000 documents/month (estimate = volume x measured tokens x price):

| Model | $/1M in | $/1M out | Monthly | Per doc | Price source (date) |
|---|---|---|---|---|---|
| Llama 3.3 70B on NVIDIA API catalog (prototyping tier) | 0.00 | 0.00 | $0.00 | $0.00000 | build.nvidia.com free developer access (2026-11-28) |
| Llama 3.3 70B hosted, low end (DeepInfra Turbo) | 0.10 | 0.32 | $14.49 | $0.00029 | third-party price trackers, not the vendor page; verify (2026-11-29) |
| Llama 3.3 70B hosted, high end (Together Turbo) | 1.04 | 1.04 | $118.37 | $0.00237 | third-party price trackers, not the vendor page; verify (2026-11-29) |
| Claude Haiku 5.5 | 0.10 | 0.50 | $17.03 | $0.00034 | platform.claude.com/docs/en/about-claude/pricing (2026-11-28) |
| Claude Sonnet 5.5 | 2.00 | 10.00 | $340.52 | $0.00681 | platform.claude.com/docs/en/about-claude/pricing (2026-11-28) |
