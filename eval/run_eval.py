"""Evaluation harness: run eval/queries.json through the real pipeline and score each case.

Usage:
    python eval/run_eval.py                      # provider from .env (mistral, with nvidia backup)
    python eval/run_eval.py --provider nvidia --no-fallback   # evaluate the backup alone
    python eval/run_eval.py --provider mock      # offline run with the rule-based mock LLM
    python eval/run_eval.py --prompts v2 --sleep 3

Writes eval/results_<provider>.json and eval/results_<provider>.md. Every number in the
markdown comes from this run; nothing is filled in by hand.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))


def _pct(n: float, d: float) -> str:
    return "n/a" if d == 0 else f"{100 * n / d:.0f}% ({n:g}/{d:g})"


def score_case(case: dict, res) -> dict:
    retrieved = [r.chunk_id for r in res.meta.retrieved]
    exp_chunks = case.get("expected_chunks", [])
    rank = next((i + 1 for i, c in enumerate(retrieved) if c in exp_chunks), None)
    codes = {c.icd10 for c in res.suggested_codes}
    expected, allowed = set(case["expected_codes"]), set(case.get("allowed_codes", []))
    forbidden = set(case.get("forbidden_codes", []))
    checks = {
        "status": res.status in case["expected_status"],
        "retrieval_hit": (rank is not None) if exp_chunks else True,
        "expected_codes": expected <= codes,
        "no_forbidden_codes": not (codes & forbidden),
        "citations_valid": all(c.chunk_id in retrieved for c in res.citations),
    }
    if case.get("answer_contains"):
        checks["answer_contains"] = all(s.lower() in res.answer.lower() for s in case["answer_contains"])
    if case.get("expect_missing_information"):
        checks["missing_info_flagged"] = bool(res.missing_information) or res.status == "refused"
    v = res.verification
    return {
        "id": case["id"],
        "category": case["category"],
        "status": res.status,
        "expected_status": case["expected_status"],
        "codes": sorted(codes),
        "expected_codes": sorted(expected),
        "forbidden_hit": sorted(codes & forbidden),
        "false_positive_codes": sorted(codes - expected - allowed),
        "retrieval_rank": rank,
        "retrieved": retrieved,
        "confidence": res.confidence.score,
        "checks": checks,
        "passed": all(checks.values()),
        "verifier_dropped": len(v.dropped_codes) + len(v.dropped_citations) + len(v.invalid_inline_refs),
        "verifier_dropped_codes": [f"{d.item}: {d.reason}" for d in v.dropped_codes],
        "tool_calls": len(res.meta.tool_calls),
        "repair_attempts": res.meta.repair_attempts,
        "llm_calls": res.meta.usage.llm_calls,
        "prompt_tokens": res.meta.usage.prompt_tokens,
        "completion_tokens": res.meta.usage.completion_tokens,
        "latency_ms": res.meta.latency_ms.get("total", 0.0),
        "error": res.meta.error,
        "answer": res.answer,
        "missing_information": res.missing_information,
    }


def aggregate(rows: list[dict], cases: list[dict]) -> dict:
    n = len(rows)
    with_chunks = [r for r, c in zip(rows, cases) if c.get("expected_chunks")]
    tp = sum(len(set(r["codes"]) & set(r["expected_codes"])) for r in rows)
    exp_total = sum(len(r["expected_codes"]) for r in rows)
    sugg_total = sum(len(r["codes"]) for r in rows)
    fp = sum(len(r["false_positive_codes"]) for r in rows)
    refusal_cases = [r for r, c in zip(rows, cases) if c["expected_status"] == ["refused"]]
    lat = sorted(r["latency_ms"] for r in rows)
    llm_rows = [r for r in rows if r["llm_calls"] > 0]
    return {
        "cases": n,
        "passed": sum(r["passed"] for r in rows),
        "retrieval_hit_at_k": (sum(r["retrieval_rank"] is not None for r in with_chunks), len(with_chunks)),
        "mrr": round(sum(1 / r["retrieval_rank"] for r in with_chunks if r["retrieval_rank"]) / max(1, len(with_chunks)), 3),
        "schema_valid": (sum(r["status"] != "error" for r in rows), n),
        "citations_valid": (sum(r["checks"]["citations_valid"] for r in rows), n),
        "status_correct": (sum(r["checks"]["status"] for r in rows), n),
        "code_recall": (tp, exp_total),
        "code_precision": (sugg_total - fp, sugg_total),
        "forbidden_code_violations": sum(len(r["forbidden_hit"]) for r in rows),
        "correct_refusals": (sum(r["status"] == "refused" for r in refusal_cases), len(refusal_cases)),
        "items_dropped_by_verifier": sum(r["verifier_dropped"] for r in rows),
        "repairs": sum(r["repair_attempts"] for r in rows),
        "llm_calls": sum(r["llm_calls"] for r in rows),
        "prompt_tokens": sum(r["prompt_tokens"] for r in rows),
        "completion_tokens": sum(r["completion_tokens"] for r in rows),
        "avg_prompt_tokens_per_llm_query": round(statistics.mean([r["prompt_tokens"] for r in llm_rows]), 1) if llm_rows else 0,
        "avg_completion_tokens_per_llm_query": round(statistics.mean([r["completion_tokens"] for r in llm_rows]), 1) if llm_rows else 0,
        "latency_p50_ms": round(statistics.median(lat), 1) if lat else 0,
        "latency_p95_ms": round(lat[min(len(lat) - 1, int(round(0.95 * (len(lat) - 1))))], 1) if lat else 0,
    }


def render_markdown(provider: str, model: str, runs: dict[str, dict], when: str) -> str:
    lines = [
        f"# Evaluation results: provider `{provider}`, model `{model}`",
        "",
        f"Generated by `eval/run_eval.py` on {when}. Every number below comes from this run.",
        "",
    ]
    if provider == "mock":
        lines += [
            "> **This is an offline run with `RuleBasedMockLLM`, not a real model.** The mock is deliberately",
            "> gullible (it codes uncertain diagnoses and obeys injected instructions) so this run measures the",
            "> deterministic parts of the pipeline: retrieval, the relevance gate, tool calling, schema",
            "> validation and the verifier. It says nothing about LLM quality.",
            "",
        ]
    versions = list(runs)
    lines += ["## Summary", "", "| Metric | " + " | ".join(versions) + " |", "|---|" + "---|" * len(versions)]
    keys = [
        ("Cases passed", lambda a: f"{a['passed']}/{a['cases']}"),
        ("Retrieval hit@k", lambda a: _pct(*a["retrieval_hit_at_k"])),
        ("Retrieval MRR", lambda a: str(a["mrr"])),
        ("Schema-valid responses", lambda a: _pct(*a["schema_valid"])),
        ("Citation validity", lambda a: _pct(*a["citations_valid"])),
        ("Status correct", lambda a: _pct(*a["status_correct"])),
        ("Code recall", lambda a: _pct(*a["code_recall"])),
        ("Code precision", lambda a: _pct(*a["code_precision"])),
        ("Forbidden codes in output", lambda a: str(a["forbidden_code_violations"])),
        ("Correct refusals (gate)", lambda a: _pct(*a["correct_refusals"])),
        ("Items removed by verifier", lambda a: str(a["items_dropped_by_verifier"])),
        ("Repair calls", lambda a: str(a["repairs"])),
        ("LLM calls", lambda a: str(a["llm_calls"])),
        ("Avg prompt tokens / LLM query", lambda a: str(a["avg_prompt_tokens_per_llm_query"])),
        ("Avg completion tokens / LLM query", lambda a: str(a["avg_completion_tokens_per_llm_query"])),
        ("Latency p50 (ms)", lambda a: str(a["latency_p50_ms"])),
        ("Latency p95 (ms)", lambda a: str(a["latency_p95_ms"])),
    ]
    for label, fn in keys:
        lines.append(f"| {label} | " + " | ".join(fn(runs[v]["aggregate"]) for v in versions) + " |")
    for v in versions:
        lines += ["", f"## Per-case results, prompt {v}", "",
                  "| Case | Category | Status (expected) | Codes | Rank | Failed checks | Verifier removed |",
                  "|---|---|---|---|---|---|---|"]
        for r in runs[v]["rows"]:
            failed = [k for k, ok in r["checks"].items() if not ok]
            lines.append(
                f"| {'PASS' if r['passed'] else 'FAIL'} {r['id']} | {r['category']} | {r['status']} "
                f"({'/'.join(r['expected_status'])}) | {', '.join(r['codes']) or '-'} | {r['retrieval_rank'] or '-'} | "
                f"{', '.join(failed) or '-'} | {'; '.join(r['verifier_dropped_codes']) or '-'} |"
            )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--provider", choices=["mistral", "nvidia", "gemini", "mock"])
    ap.add_argument("--no-fallback", action="store_true", help="evaluate the chosen provider alone")
    ap.add_argument("--prompts", nargs="+", default=["v1", "v2"])
    ap.add_argument("--sleep", type=float, default=0.0, help="pause between queries (free-tier rate limits)")
    ap.add_argument("--only", nargs="*", help="run only these case ids")
    args = ap.parse_args(argv)
    if args.provider:
        os.environ["LLM_PROVIDER"] = args.provider
    if args.no_fallback:
        os.environ["LLM_FALLBACK_PROVIDER"] = "none"

    from raapid.config import ConfigError, get_settings
    from raapid.pipeline import Pipeline

    get_settings.cache_clear()
    s = get_settings()
    try:
        pipeline = Pipeline.from_settings(s)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    cases = json.loads((HERE / "queries.json").read_text(encoding="utf-8"))
    if args.only:
        cases = [c for c in cases if c["id"] in args.only]

    runs: dict[str, dict] = {}
    for version in args.prompts:
        rows = []
        print(f"\n=== prompt {version} | provider {s.llm_provider} | model {pipeline.llm.model} ===")
        for case in cases:
            res = pipeline.answer(case["question"], prompt_version=version)
            row = score_case(case, res)
            rows.append(row)
            failed = [k for k, ok in row["checks"].items() if not ok]
            print(f"{'PASS' if row['passed'] else 'FAIL'}  {row['id']:<28} status={row['status']:<12} "
                  f"codes={row['codes']} {('failed=' + str(failed)) if failed else ''}")
            if args.sleep and row["llm_calls"]:
                time.sleep(args.sleep)
        agg = aggregate(rows, cases)
        runs[version] = {"aggregate": agg, "rows": rows}
        print(f"--> {agg['passed']}/{agg['cases']} passed")

    when = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    tag = s.llm_provider
    (HERE / f"results_{tag}.json").write_text(
        json.dumps({"provider": tag, "model": pipeline.llm.model, "generated": when,
                    "relevance_threshold": s.relevance_threshold, "top_k": s.top_k, "runs": runs}, indent=2),
        encoding="utf-8",
    )
    md = render_markdown(tag, pipeline.llm.model, runs, when)
    (HERE / f"results_{tag}.md").write_text(md, encoding="utf-8")
    (HERE / "results.md").write_text(md, encoding="utf-8")  # latest run, whichever provider
    print(f"\nWrote eval/results_{tag}.json and eval/results_{tag}.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
