#!/usr/bin/env python3
"""Lightweight JSONL telemetry for auditing local-compute offload and token savings."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict

DEFAULT_LOG = Path.home() / ".local_token_saver_telemetry.jsonl"


def log_event(kind: str, details: Dict[str, Any], log_path: Path = DEFAULT_LOG) -> None:
    record = {"ts": round(time.time(), 2), "kind": kind, **details}
    try:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except OSError:
        pass


def summarize_telemetry(log_path: Path = DEFAULT_LOG) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    if not log_path.exists():
        return counts
    try:
        for line in log_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            k = str(rec.get("kind", "unknown"))
            counts[k] = counts.get(k, 0) + 1
    except Exception:
        pass
    return counts
