"""Command-line interface: python -m raapid {ingest, ask, serve, eval, check}."""

from __future__ import annotations

import argparse
import json
import os
import sys

from raapid.config import ConfigError, get_settings

PROVIDERS = ["mistral", "nvidia", "gemini", "mock"]


def cmd_check(args: argparse.Namespace) -> int:
    """Verify each configured provider: key present, model id listed, tool calling works."""
    from raapid.llm import _build_one
    from raapid.tools import ICD10_TOOL_SPEC

    s = get_settings()
    names = list(dict.fromkeys([s.llm_provider, s.llm_fallback_provider]))
    failures = 0
    for name in [n for n in names if n not in ("none", "mock")]:
        print(f"\n[{name}]")
        try:
            client = _build_one(name, s)
        except ConfigError as exc:
            print(f"  not configured: {exc}")
            failures += 1
            continue
        print(f"  model: {client.model}")
        try:
            ids = {m.id for m in client._client.models.list().data}
            print(f"  listed by the API: {'yes' if client.model in ids else 'NO - check the model id'}")
            if client.model not in ids:
                stem = client.model.split("/")[-1].split("-")[0].lower()
                close = sorted(i for i in ids if stem in i.lower())[:15]
                print(f"  similar ids: {close}")
        except Exception as exc:  # noqa: BLE001
            print(f"  could not list models: {type(exc).__name__}: {exc}")
        try:
            resp = client.chat(
                [{"role": "system", "content": "Use the tool to answer."},
                 {"role": "user", "content": "Look up the ICD-10 code for essential hypertension."}],
                tools=[ICD10_TOOL_SPEC],
            )
            ok = bool(resp.tool_calls)
            print(f"  tool calling: {'works' if ok else 'NO tool call returned'}"
                  f"{' -> ' + resp.tool_calls[0].arguments if ok else ''}")
            leak = "<think>" in (resp.content or "").lower()
            print(f"  reasoning text in content: {'yes (problem)' if leak else 'no'}")
            failures += 0 if ok else 1
        except Exception as exc:  # noqa: BLE001
            print(f"  call failed: {type(exc).__name__}: {exc}")
            failures += 1
    return 1 if failures else 0


def _apply_overrides(args: argparse.Namespace) -> None:
    if getattr(args, "provider", None):
        os.environ["LLM_PROVIDER"] = args.provider
    if getattr(args, "tool_fault", None):
        os.environ["TOOL_FAULT"] = args.tool_fault
    get_settings.cache_clear()


def cmd_ingest(args: argparse.Namespace) -> int:
    from raapid.embeddings import SentenceTransformerEmbedder
    from raapid.retrieval import build_index

    s = get_settings()
    emb = SentenceTransformerEmbedder(s.embedding_model)
    store = build_index(s.resolve(s.data_dir), s.resolve(s.index_dir), emb, s.chunk_max_tokens, s.chunk_overlap_tokens)
    print(f"Indexed {len(store)} chunks from {len({c.doc_id for c in store.chunks})} documents "
          f"with {emb.name} -> {s.resolve(s.index_dir)}")
    print(f"{'chunk_id':<22} {'section':<32} {'tokens':>6}  flags")
    for c in store.chunks:
        print(f"{c.chunk_id:<22} {c.section[:32]:<32} {c.token_estimate:>6}  {'SUSPICIOUS' if c.suspicious else ''}")
    return 0


def _print_human(res) -> None:
    print(f"\nstatus: {res.status}   confidence: {res.confidence.score} ({res.confidence.label})   "
          f"prompt: {res.prompt_version}   model: {res.model}")
    print(f"\nanswer: {res.answer}\n")
    for c in res.suggested_codes:
        print(f"  code {c.icd10}  {c.description}  [{c.hcc_category or 'no payment HCC'}]")
        for e in c.evidence:
            print(f'     evidence {e.chunk_id}: "{e.quote}"')
    if res.citations:
        print("citations: " + ", ".join(c.chunk_id for c in res.citations))
    if res.missing_information:
        print("missing information:")
        for m in res.missing_information:
            print(f"  - {m}")
    v = res.verification
    dropped = v.dropped_codes + v.dropped_citations
    if dropped or v.invalid_inline_refs or v.tool_errors:
        print("verifier:")
        for d in dropped:
            print(f"  - dropped {d.item}: {d.reason}")
        for r in v.invalid_inline_refs:
            print(f"  - removed invalid inline reference [{r}]")
        for e in v.tool_errors:
            print(f"  - tool error: {e}")
    print(f"\nhuman review: {res.requires_human_review} - {res.review_reason}")
    m = res.meta
    print(f"retrieved: {[(r.chunk_id, r.score) for r in m.retrieved]}  best={m.best_retrieval_score}")
    print(f"tool calls: {len(m.tool_calls)}  repairs: {m.repair_attempts}  tokens: "
          f"{m.usage.prompt_tokens} in / {m.usage.completion_tokens} out  latency: {m.latency_ms}")


def cmd_ask(args: argparse.Namespace) -> int:
    from raapid.pipeline import Pipeline

    pipeline = Pipeline.from_settings()
    res = pipeline.answer(args.question, prompt_version=args.prompt, doc_type=args.doc_type)
    if args.json:
        print(res.model_dump_json(indent=2))
    else:
        _print_human(res)
    return 0 if res.status != "error" else 1


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("raapid.api:app", host=args.host, port=args.port, reload=False)
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    from eval.run_eval import main as eval_main

    forwarded = ["--prompts", *args.prompts, "--sleep", str(args.sleep)]
    return eval_main(forwarded)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m raapid", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("ingest", help="chunk + embed data/raw and write data/index")
    sub.add_parser("check", help="verify API keys, model ids and tool calling for the configured providers")

    a = sub.add_parser("ask", help="ask one question")
    a.add_argument("question")
    a.add_argument("--prompt", choices=["v1", "v2"], default="v2")
    a.add_argument("--doc-type", default=None)
    a.add_argument("--json", action="store_true", help="print the full JSON response")
    a.add_argument("--provider", choices=PROVIDERS)
    a.add_argument("--tool-fault", choices=["none", "timeout", "error"], help="simulate a tool failure")

    s = sub.add_parser("serve", help="run the FastAPI service")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--provider", choices=PROVIDERS)

    e = sub.add_parser("eval", help="run the evaluation set")
    e.add_argument("--prompts", nargs="+", default=["v1", "v2"])
    e.add_argument("--sleep", type=float, default=0.0, help="seconds between queries (rate limits)")
    e.add_argument("--provider", choices=PROVIDERS)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _apply_overrides(args)
    handlers = {"ingest": cmd_ingest, "ask": cmd_ask, "serve": cmd_serve, "eval": cmd_eval, "check": cmd_check}
    try:
        return handlers[args.command](args)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
