#!/usr/bin/env python3
"""3-way hybrid Reciprocal Rank Fusion (RRF) retriever: AST Symbols + SQLite FTS5 + Optional Vectors."""

from __future__ import annotations

import math
import re
import sqlite3
import struct
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

from .indexer import default_db_path, embed_text, init_db, sync_index
from .router import resolve_route

STOP_WORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "when", "where",
    "what", "how", "why", "does", "file", "code", "line", "lines", "show", "find",
}


@dataclass(frozen=True)
class SearchHit:
    path: str
    start: int
    end: int
    score: float
    symbols: Tuple[str, ...]
    snippet: str


def tokenize_query(query: str) -> Tuple[List[str], List[str]]:
    raw_ids = re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", query)
    expanded: List[str] = []
    seen = set()

    def add_tok(tok: str) -> None:
        tl = tok.lower()
        if len(tl) >= 3 and tl not in STOP_WORDS and tl not in seen:
            seen.add(tl)
            expanded.append(tl)

    for ident in raw_ids:
        add_tok(ident)
        for part in re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", ident).split("_"):
            add_tok(part)
    return raw_ids, expanded


def _cosine(a: List[float], b: Tuple[float, ...]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def search_repo(
    repo_root: Path,
    query: str,
    top_k: int = 6,
    use_semantic: bool = True,
) -> Tuple[float, List[SearchHit]]:
    """Run 3-way hybrid RRF search with automatic incremental catchup."""
    t0 = time.perf_counter()
    root = repo_root.resolve()
    conn = init_db(default_db_path(root))
    sync_index(root, embed=False, conn=conn)

    raw_ids, keywords = tokenize_query(query)
    raw_lower = [r.lower() for r in raw_ids]
    scores: Dict[Tuple[str, int, int], float] = {}
    sym_map: Dict[Tuple[str, int, int], List[str]] = {}
    k_rrf = 30.0

    # 1. AST Symbols (weight 1.6)
    ast_rank: List[Tuple[float, Tuple[str, int, int]]] = []
    for fpath, name, kind, start, end, doc in conn.execute("SELECT file, name, kind, start, end, doc FROM symbols").fetchall():
        nl = name.lower()
        dl = doc.lower()
        pl = fpath.lower()
        pts = 0.0
        if nl in raw_lower:
            pts += 18.0
        elif any(k in nl for k in keywords):
            pts += 6.0
        pts += sum(1.0 for k in keywords if k in pl)
        pts += sum(0.8 for k in keywords if k in dl)
        if pts > 0:
            key = (fpath, start, end)
            ast_rank.append((pts, key))
            sym_map.setdefault(key, []).append(f"{kind} {name}")
    ast_rank.sort(key=lambda x: x[0], reverse=True)
    for rank, (_, key) in enumerate(ast_rank[: top_k * 3], start=1):
        scores[key] = scores.get(key, 0.0) + 1.6 / (k_rrf + rank)

    # 2. SQLite FTS5 BM25 (weight 1.15)
    if keywords:
        fts_q = " OR ".join(f'"{k}"' for k in keywords[:8])
        try:
            rows = conn.execute(
                "SELECT path, start, end FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY bm25(chunks_fts) LIMIT ?",
                (fts_q, top_k * 3),
            ).fetchall()
            for rank, (fpath, start, end) in enumerate(rows, start=1):
                key = (fpath, int(start), int(end))
                scores[key] = scores.get(key, 0.0) + 1.15 / (k_rrf + rank)
        except sqlite3.OperationalError:
            pass

    # 3. Optional Semantic Vectors (weight 1.0)
    if use_semantic:
        vec_rows = conn.execute("SELECT path, start, end, dim, vec FROM vectors").fetchall()
        if vec_rows:
            route = resolve_route("embed")
            if route:
                q_vec = embed_text(query, route.url, route.model)
                if q_vec:
                    sem_rank = []
                    for fpath, start, end, dim, blob in vec_rows:
                        if dim == len(q_vec):
                            v = struct.unpack(f"{dim}f", blob)
                            sem_rank.append((_cosine(q_vec, v), (fpath, int(start), int(end))))
                    sem_rank.sort(key=lambda x: x[0], reverse=True)
                    for rank, (_, key) in enumerate(sem_rank[: top_k * 3], start=1):
                        scores[key] = scores.get(key, 0.0) + 1.0 / (k_rrf + rank)

    conn.close()

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:top_k]
    hits: List[SearchHit] = []
    for (fpath, start, end), sc in ranked:
        try:
            all_lines = (root / fpath).read_text(encoding="utf-8", errors="ignore").splitlines()
            snippet = "\n".join(all_lines[max(0, start - 1) : min(len(all_lines), end)])
        except OSError:
            snippet = ""
        hits.append(SearchHit(path=fpath, start=start, end=end, score=round(sc, 4), symbols=tuple(sym_map.get((fpath, start, end), ())), snippet=snippet))

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    return elapsed_ms, hits
