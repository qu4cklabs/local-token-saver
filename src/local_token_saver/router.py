#!/usr/bin/env python3
"""Multi-lane Ollama node router with cached health probes and automatic failover.

Configured entirely via environment variables (see .env.example):
- LTS_LOCAL_URL (default: http://127.0.0.1:11434)
- LTS_FAST_URL  (optional dedicated fast/GPU node)
- LTS_HEAVY_URL (optional dedicated heavy/CPU-MoE node)
- LTS_RELAY_URLS (optional comma-separated fallback URLs)
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

LOCAL_URL = os.environ.get("LTS_LOCAL_URL", "http://127.0.0.1:11434").strip().rstrip("/")
FAST_URL = os.environ.get("LTS_FAST_URL", "").strip().rstrip("/")
HEAVY_URL = os.environ.get("LTS_HEAVY_URL", "").strip().rstrip("/")
RELAY_URLS = tuple(
    u.strip().rstrip("/")
    for u in os.environ.get("LTS_RELAY_URLS", "").split(",")
    if u.strip()
)

FAST_MODELS = (
    os.environ.get("LTS_MID_MODEL", "qwen2.5-coder:7b-instruct-q4_K_M"),
    os.environ.get("LTS_FAST_MODEL", "qwen2.5-coder:3b-instruct-q4_K_M"),
)
COMPRESS_MODELS = (
    os.environ.get("LTS_FAST_MODEL", "qwen2.5-coder:3b-instruct-q4_K_M"),
    "llama3.2:latest",
)
EMBED_MODELS = (os.environ.get("LTS_EMBED_MODEL", "nomic-embed-text:latest"),)
HEAVY_MODELS = (
    os.environ.get("LTS_HEAVY_MODEL", "qwen3-coder:30b"),
    "qwen2.5-coder:14b-instruct-q4_k_m",
    os.environ.get("LTS_MID_MODEL", "qwen2.5-coder:7b-instruct-q4_K_M"),
)

_HEALTH_CACHE: Dict[str, Tuple[float, List[str]]] = {}
_CACHE_TTL_SEC = 30.0


@dataclass(frozen=True)
class RouteResult:
    lane: str
    url: str
    model: str
    available_models: Tuple[str, ...]


def probe_node(url: str, timeout: float = 1.5, force: bool = False) -> List[str]:
    """Return installed Ollama model names on url, or [] if unreachable (30s cache)."""
    now = time.monotonic()
    if not force and url in _HEALTH_CACHE:
        ts, models = _HEALTH_CACHE[url]
        if now - ts < _CACHE_TTL_SEC:
            return models
    try:
        req = urllib.request.Request(f"{url}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
    except Exception:
        models = []
    _HEALTH_CACHE[url] = (now, models)
    return models


def _dedupe(urls: List[str]) -> List[str]:
    out: List[str] = []
    for u in urls:
        if u and u not in out:
            out.append(u)
    return out


def candidate_urls(lane: str) -> List[str]:
    """Return ordered failover endpoints for the requested lane."""
    lane_l = (lane or "fast").lower()
    if lane_l == "heavy":
        return _dedupe([HEAVY_URL, *RELAY_URLS, FAST_URL, LOCAL_URL])
    return _dedupe([FAST_URL, LOCAL_URL, HEAVY_URL, *RELAY_URLS])


def preferred_models(lane: str) -> Tuple[str, ...]:
    lane_l = (lane or "fast").lower()
    if lane_l == "heavy":
        return HEAVY_MODELS
    if lane_l == "compress":
        return COMPRESS_MODELS
    if lane_l == "embed":
        return EMBED_MODELS
    return FAST_MODELS


def resolve_route(lane: str = "fast", force: bool = False) -> Optional[RouteResult]:
    """Pick the first healthy Ollama node and matching preferred model for a lane."""
    prefs = preferred_models(lane)
    for url in candidate_urls(lane):
        models = probe_node(url, force=force)
        if not models:
            continue
        for pref in prefs:
            if pref in models:
                return RouteResult(lane=lane, url=url, model=pref, available_models=tuple(models))
        return RouteResult(lane=lane, url=url, model=models[0], available_models=tuple(models))
    return None
