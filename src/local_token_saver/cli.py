#!/usr/bin/env python3
"""CLI entrypoint for Local-First Token-Saver Kit."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .indexer import sync_index
from .retriever import search_repo
from .router import candidate_urls, probe_node, resolve_route
from .telemetry import log_event, summarize_telemetry


def main() -> None:
    parser = argparse.ArgumentParser(prog="token-saver", description="Local-First Token-Saver Kit CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="Probe configured Ollama nodes and list available models")

    p_route = sub.add_parser("route", help="Resolve the best healthy endpoint and model for a lane")
    p_route.add_argument("--lane", default="fast", choices=("fast", "compress", "embed", "heavy"))
    p_route.add_argument("--json", action="store_true", help="Output JSON")

    p_idx = sub.add_parser("index", help="Build or incrementally update the SQLite WAL code index")
    p_idx.add_argument("--repo", default=".", help="Repository root directory")
    p_idx.add_argument("--embed", action="store_true", help="Also generate Ollama semantic vectors")

    p_search = sub.add_parser("search", help="Run 3-way hybrid code search (AST + FTS5 + optional vectors)")
    p_search.add_argument("query", help="Symbol name or natural-language query")
    p_search.add_argument("--repo", default=".", help="Repository root directory")
    p_search.add_argument("--top-k", type=int, default=6)
    p_search.add_argument("--no-semantic", action="store_true", help="Instant offline AST + FTS5 only")
    p_search.add_argument("--json", action="store_true", help="Output JSON")

    sub.add_parser("stats", help="Show local-compute offload telemetry summary")

    args = parser.parse_args()

    if args.cmd == "status":
        urls = list(dict.fromkeys(candidate_urls("fast") + candidate_urls("heavy")))
        for url in urls:
            models = probe_node(url, force=True)
            state = f"ONLINE ({len(models)} models)" if models else "OFFLINE"
            print(f"{url:32s} {state}")
        return

    if args.cmd == "route":
        res = resolve_route(args.lane, force=True)
        log_event("route", {"lane": args.lane, "found": res is not None})
        if not res:
            print(f"No healthy Ollama node found for lane '{args.lane}'.", file=sys.stderr)
            sys.exit(1)
        if args.json:
            print(json.dumps({"lane": res.lane, "url": res.url, "model": res.model}, indent=2))
        else:
            print(f"[{res.lane}] {res.url} -> {res.model}")
        return

    if args.cmd == "index":
        n = sync_index(Path(args.repo), embed=args.embed)
        log_event("index", {"updated_files": n, "embed": args.embed})
        print(f"Indexed {n} updated file(s) in {Path(args.repo).resolve()}")
        return

    if args.cmd == "search":
        ms, hits = search_repo(Path(args.repo), args.query, top_k=args.top_k, use_semantic=not args.no_semantic)
        log_event("search", {"ms": ms, "hits": len(hits)})
        if args.json:
            print(json.dumps({
                "query_ms": ms,
                "results": [
                    {"path": h.path, "start": h.start, "end": h.end, "score": h.score, "symbols": list(h.symbols), "snippet": h.snippet}
                    for h in hits
                ],
            }, indent=2))
        else:
            print(f"Found {len(hits)} hit(s) in {ms} ms:")
            for h in hits:
                syms = f" ({', '.join(h.symbols)})" if h.symbols else ""
                print(f"\n--- {h.path}:{h.start}-{h.end} [score={h.score}]{syms} ---")
                print(h.snippet)
        return

    if args.cmd == "stats":
        counts = summarize_telemetry()
        if not counts:
            print("No telemetry recorded yet.")
        else:
            for k, v in sorted(counts.items()):
                print(f"{k:20s} {v}")


if __name__ == "__main__":
    main()
