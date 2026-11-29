"""Project monthly token cost from MEASURED per-query token usage in an eval run.

Usage: python eval/cost_projection.py [--results eval/results_nvidia.json] [--volume 50000]

Measured: average prompt/completion tokens per query (all LLM calls of a query summed),
taken from the eval results file. Projected: volume x tokens x price. Prices are inputs,
listed with their source and date below; they are not measured.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

# USD per 1M tokens (input, output), source, date checked
PRICES = [
    ("Mistral Large 4 (mistral-large-4-0)", 0.70, 2.10, "docs.mistral.ai/models/mistral-large-4-0", "2026-11-29"),
    ("Nemotron 3.5 Lightning / Llama 3.3 70B on NVIDIA API catalog (prototyping tier)", 0.0, 0.0, "build.nvidia.com free developer access", "2026-11-28"),
    ("Llama 3.3 70B hosted, low end (DeepInfra Turbo)", 0.10, 0.32, "third-party price trackers, not the vendor page; verify", "2026-11-29"),
    ("Llama 3.3 70B hosted, high end (Together Turbo)", 1.04, 1.04, "third-party price trackers, not the vendor page; verify", "2026-11-29"),
    ("Claude Haiku 5.5", 0.10, 0.50, "platform.claude.com/docs/en/about-claude/pricing", "2026-11-28"),
    ("Claude Sonnet 5.5", 2.00, 10.00, "platform.claude.com/docs/en/about-claude/pricing", "2026-11-28"),
]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=None)
    ap.add_argument("--volume", type=int, default=50_000, help="documents per month")
    ap.add_argument("--prompt", default="v2")
    args = ap.parse_args(argv)
    path = Path(args.results) if args.results else next(
        (HERE / f for f in ("results_mistral.json", "results_nvidia.json", "results_gemini.json", "results_mock.json")
         if (HERE / f).exists()), None)
    if path is None:
        print("No eval results found. Run eval/run_eval.py first.")
        return 1
    data = json.loads(path.read_text(encoding="utf-8"))
    agg = data["runs"][args.prompt]["aggregate"]
    p_in, p_out = agg["avg_prompt_tokens_per_llm_query"], agg["avg_completion_tokens_per_llm_query"]
    calls = agg["llm_calls"] / max(1, sum(1 for r in data["runs"][args.prompt]["rows"] if r["llm_calls"]))
    lines = [
        f"## Cost projection from `{path.name}` (provider `{data['provider']}`, prompt {args.prompt})",
        "",
        f"Measured per query that reached the LLM: {p_in} prompt tokens, {p_out} completion tokens, "
        f"{calls:.1f} LLM calls, p50 latency {agg['latency_p50_ms']} ms, p95 {agg['latency_p95_ms']} ms.",
    ]
    if data["provider"] == "mock":
        lines.append("**Mock run: token counts are word-count estimates from the mock client, not real tokenizer counts.**")
    lines += ["", f"Projection for {args.volume:,} documents/month (estimate = volume x measured tokens x price):", "",
              "| Model | $/1M in | $/1M out | Monthly | Per doc | Price source (date) |", "|---|---|---|---|---|---|"]
    for name, pin, pout, src, date in PRICES:
        monthly = args.volume * (p_in * pin + p_out * pout) / 1e6
        lines.append(f"| {name} | {pin:.2f} | {pout:.2f} | ${monthly:,.2f} | ${monthly / args.volume:.5f} | {src} ({date}) |")
    out = "\n".join(lines)
    print(out)
    (HERE / f"cost_projection_{data['provider']}.md").write_text(out + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
