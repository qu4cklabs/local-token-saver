#!/usr/bin/env python3
"""SQLite WAL-mode multi-layer codebase indexer (AST Symbols + FTS5 + Optional Vectors)."""

from __future__ import annotations

import ast
import json
import os
import sqlite3
import struct
import urllib.request
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from .router import resolve_route

INDEX_EXTS = {".py", ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".sql", ".js", ".ts", ".gd", ".sh", ".ps1"}
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", "dist", "build", ".pytest_cache", ".mypy_cache"}
CHUNK_LINES = 30
MAX_FILE_BYTES = 1024 * 1024


def default_db_path(repo_root: Path) -> Path:
    return repo_root.resolve() / ".token_saver_index.db"


def open_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def init_db(db_path: Path) -> sqlite3.Connection:
    conn = open_db(db_path)
    conn.execute("CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, mtime REAL NOT NULL, line_count INT DEFAULT 0)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS symbols ("
        "file TEXT NOT NULL, name TEXT NOT NULL, kind TEXT NOT NULL, "
        "start INT NOT NULL, end INT NOT NULL, doc TEXT DEFAULT '')"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS ix_symbols_file ON symbols(file)")
    conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(path, start UNINDEXED, end UNINDEXED, content)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS vectors ("
        "path TEXT NOT NULL, start INT NOT NULL, end INT NOT NULL, "
        "dim INT NOT NULL, vec BLOB NOT NULL)"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS ix_vectors_path ON vectors(path)")
    conn.commit()
    return conn


def iter_repo_files(repo_root: Path) -> List[Tuple[str, Path, float]]:
    root = repo_root.resolve()
    out: List[Tuple[str, Path, float]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for fname in filenames:
            p = Path(dirpath) / fname
            if p.suffix.lower() not in INDEX_EXTS:
                continue
            try:
                st = p.stat()
                if st.st_size > MAX_FILE_BYTES:
                    continue
                rel = p.relative_to(root).as_posix()
                out.append((rel, p, st.st_mtime))
            except OSError:
                continue
    return out


def _extract_python_symbols(rel: str, text: str) -> List[Tuple[str, str, str, int, int, str]]:
    rows: List[Tuple[str, str, str, int, int, str]] = []
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return rows
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            kind = "class" if isinstance(node, ast.ClassDef) else "func"
            start = getattr(node, "lineno", 1)
            end = getattr(node, "end_lineno", start)
            doc = (ast.get_docstring(node) or "").splitlines()[0][:160] if ast.get_docstring(node) else ""
            rows.append((rel, node.name, kind, start, end, doc))
    return rows


def embed_text(text: str, url: str, model: str, timeout: float = 10.0) -> Optional[List[float]]:
    payload = json.dumps({"model": model, "prompt": text[:2000]}).encode("utf-8")
    req = urllib.request.Request(
        f"{url}/api/embeddings",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            vec = data.get("embedding")
            return vec if isinstance(vec, list) and vec else None
    except Exception:
        return None


def sync_index(repo_root: Path, embed: bool = False, conn: Optional[sqlite3.Connection] = None) -> int:
    """Incrementally index modified/new files in repo_root. Returns count of updated files."""
    close_after = conn is None
    if conn is None:
        conn = init_db(default_db_path(repo_root))

    db_map = {p: mt for p, mt in conn.execute("SELECT path, mtime FROM files").fetchall()}
    live = iter_repo_files(repo_root)
    live_paths = {rel for rel, _, _ in live}

    for stale in set(db_map) - live_paths:
        conn.execute("DELETE FROM files WHERE path = ?", (stale,))
        conn.execute("DELETE FROM symbols WHERE file = ?", (stale,))
        conn.execute("DELETE FROM chunks_fts WHERE path = ?", (stale,))
        conn.execute("DELETE FROM vectors WHERE path = ?", (stale,))

    embed_route = resolve_route("embed") if embed else None
    updated = 0

    for rel, full_path, mtime in live:
        if db_map.get(rel) == mtime:
            continue
        try:
            text = full_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        lines = text.splitlines()
        conn.execute("DELETE FROM symbols WHERE file = ?", (rel,))
        conn.execute("DELETE FROM chunks_fts WHERE path = ?", (rel,))
        conn.execute("DELETE FROM vectors WHERE path = ?", (rel,))

        if full_path.suffix.lower() == ".py":
            syms = _extract_python_symbols(rel, text)
            if syms:
                conn.executemany("INSERT INTO symbols VALUES (?, ?, ?, ?, ?, ?)", syms)

        for i in range(0, max(1, len(lines)), CHUNK_LINES):
            chunk = "\n".join(lines[i : i + CHUNK_LINES])
            start, end = i + 1, min(len(lines), i + CHUNK_LINES) or 1
            conn.execute("INSERT INTO chunks_fts (path, start, end, content) VALUES (?, ?, ?, ?)", (rel, start, end, chunk))
            if embed_route and chunk.strip():
                vec = embed_text(chunk, embed_route.url, embed_route.model)
                if vec:
                    blob = struct.pack(f"{len(vec)}f", *vec)
                    conn.execute("INSERT INTO vectors VALUES (?, ?, ?, ?, ?)", (rel, start, end, len(vec), blob))

        conn.execute("INSERT OR REPLACE INTO files (path, mtime, line_count) VALUES (?, ?, ?)", (rel, mtime, len(lines)))
        updated += 1

    conn.commit()
    if close_after:
        conn.close()
    return updated
