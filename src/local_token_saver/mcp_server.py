#!/usr/bin/env python3
"""Zero-dependency stdio MCP server exposing Local-First Token-Saver Kit tools.

Tools:
- search_codebase: 3-way hybrid AST + FTS5 + semantic search
- apply_diff_blocks: indentation-tolerant FILE/SEARCH/REPLACE patcher
- route_ollama: resolve best healthy Ollama node/model for a task lane
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict

from .apply_blocks import apply_blocks
from .retriever import search_repo
from .router import resolve_route
from .telemetry import log_event

TOOLS = [
    {
        "name": "search_codebase",
        "description": "3-way hybrid code search (AST symbols + SQLite FTS5 + optional vectors) returning minimal line windows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "Path to repository root"},
                "query": {"type": "string", "description": "Symbol name or natural-language query"},
                "top_k": {"type": "integer", "default": 6},
                "no_semantic": {"type": "boolean", "default": False},
            },
            "required": ["repo", "query"],
        },
    },
    {
        "name": "apply_diff_blocks",
        "description": "Apply FILE/SEARCH/REPLACE surgical diff blocks with indentation-tolerant fallback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "string", "description": "Repository root directory"},
                "blocks": {"type": "string", "description": "FILE/SEARCH/REPLACE block payload"},
                "dry_run": {"type": "boolean", "default": False},
            },
            "required": ["root", "blocks"],
        },
    },
    {
        "name": "route_ollama",
        "description": "Resolve the best healthy local/LAN Ollama endpoint and model for a task lane.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lane": {"type": "string", "enum": ["fast", "compress", "embed", "heavy"], "default": "fast"}
            },
        },
    },
]


def _handle_call(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "search_codebase":
        ms, hits = search_repo(
            Path(args["repo"]),
            args["query"],
            top_k=int(args.get("top_k", 6)),
            use_semantic=not bool(args.get("no_semantic", False)),
        )
        log_event("search_codebase", {"ms": ms, "hits": len(hits)})
        payload = {
            "query_ms": ms,
            "results": [
                {"path": h.path, "start": h.start, "end": h.end, "score": h.score, "symbols": list(h.symbols), "snippet": h.snippet}
                for h in hits
            ],
        }
        return {"content": [{"type": "text", "text": json.dumps(payload, indent=2)}]}

    if name == "apply_diff_blocks":
        ok = apply_blocks(args["blocks"], base_dir=args["root"], dry_run=bool(args.get("dry_run", False)))
        log_event("apply_diff_blocks", {"ok": ok, "dry_run": bool(args.get("dry_run", False))})
        return {"content": [{"type": "text", "text": "APPLIED" if ok else "FAILED"}]}

    if name == "route_ollama":
        res = resolve_route(str(args.get("lane", "fast")))
        log_event("route_ollama", {"lane": args.get("lane", "fast"), "found": res is not None})
        text = json.dumps({"lane": res.lane, "url": res.url, "model": res.model}) if res else "NO_HEALTHY_NODE"
        return {"content": [{"type": "text", "text": text}]}

    return {"isError": True, "content": [{"type": "text", "text": f"Unknown tool: {name}"}]}


def main() -> None:
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        req = json.loads(line)
        req_id = req.get("id")
        method = req.get("method", "")
        if method == "initialize":
            resp = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "local-token-saver", "version": "0.1.0"},
                },
            }
        elif method == "tools/list":
            resp = {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
        elif method == "tools/call":
            params = req.get("params") or {}
            resp = {"jsonrpc": "2.0", "id": req_id, "result": _handle_call(params.get("name", ""), params.get("arguments") or {})}
        elif req_id is None:
            continue
        else:
            resp = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
