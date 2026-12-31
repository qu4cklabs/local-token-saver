# Local-First Token-Saver Kit

> Cut cloud coding-agent token costs by offloading codebase search, log compression, and surgical diffs to local Ollama nodes, even on modest CPU-only machines or budget 4 GB GPUs.

---

## Why This Exists

Cloud coding agents burn most of their token budget on three repetitive tasks:
1. **Reading entire 1,000-line files** just to locate one function or symbol.
2. **Rewriting whole files in output tokens** to make a 10-line change.
3. **Sending routine diffs, unit tests, and log summaries** to expensive frontier models.

**Local-First Token-Saver Kit** is a zero-dependency Python toolkit + stdio MCP server that fixes all three while keeping frontier cloud models reserved for architecture and complex reasoning:

- **3-Way Hybrid Code Retriever (`indexer.py` + `retriever.py`)**: SQLite WAL-mode index combining AST symbol matching (`1.6x`), SQLite FTS5 BM25 (`1.15x`), and optional Ollama `nomic-embed-text` semantic vectors (`1.0x`) via Reciprocal Rank Fusion (`k=30`). Includes automatic `<15ms` incremental catchup on edited files and an instant `--no-semantic` offline mode.
- **Multi-Lane Ollama Router (`router.py`)**: Splits tasks into `fast`, `compress`, `embed`, and `heavy` lanes with 30-second cached non-blocking health probes and automatic failover across local and LAN nodes.
- **Indentation-Tolerant Surgical Patcher (`apply_blocks.py`)**: Applies compact `FILE / SEARCH / REPLACE` blocks with exact single-match safety, preserves `CRLF`/`LF`, and includes a stripped-line re-indentation fallback that solves the #1 reason 3B-30B local models fail to land clean code edits.
- **Zero-Dependency Stdio MCP Server (`mcp_server.py`)**: Exposes `search_codebase`, `apply_diff_blocks`, and `route_ollama` over standard JSON-RPC stdio for Claude Code, Cursor, Antigravity, or Smithery.
- **Offload Telemetry (`telemetry.py`)**: Logs local-compute calls to `~/.local_token_saver_telemetry.jsonl` so you can audit local vs. cloud usage (`token-saver stats`).

---

## Works on Weak Servers, Old GPUs, and CPU-Only Machines

You do **not** need an expensive 24 GB or 48 GB GPU to save 70-90% of your coding-agent tokens. This kit is designed from the ground up to squeeze maximum throughput out of modest hardware:

### Hardware Scaling Tiers

| Hardware Tier | Recommended Models | What Runs Locally |
| :--- | :--- | :--- |
| **Weak / Laptop (8-16 GB RAM, CPU-only)** | `qwen2.5-coder:1.5b` or `3b` + `--no-semantic` AST/FTS5 search | Instant offline hybrid code search (`<20ms`), log/traceback compression, docstrings, boilerplate, surgical block patching. |
| **Mid / Old GPU Box (16-32 GB RAM + 4 GB GPU)** | `qwen2.5-coder:7b` (CPU) + `3b` + `nomic-embed-text` (GPU) | Full 3-way semantic + AST + FTS5 search, fast diffs, QA scans, and log compression with zero VRAM OOMs. |
| **Headless CPU-First Server (32 GB RAM + 12-core CPU + 4 GB GPU)** | `qwen3-coder:30b` (MoE, CPU Slot 1) + `7b` (CPU Slot 2) + `3b`/`nomic-embed-text` (GPU Slot) | Zero-eviction 3-slot concurrent local coding backend (~21 tok/s on CPU MoE, 60+ tok/s on GPU fast lane). |
| **Multi-Node LAN Split** | Dedicated Fast-Lane GPU (`LTS_FAST_URL`) + Heavy-Lane CPU/MoE (`LTS_HEAVY_URL`) | Automatic lane routing with 30s cached health probes and instant failover if either node goes offline. |

### Why CPU-First + 4 GB GPU Actually Works Fast
1. **Mixture-of-Experts (MoE) on CPU RAM:** Models like `qwen3-coder:30b` have 30.5B total parameters but only **3.3B active parameters per token**, letting a modern 12-core CPU with 32 GB dual-channel RAM generate ~20+ tok/s without needing 24 GB of VRAM.
2. **Zero-Eviction 3-Slot Pinning (`OLLAMA_MAX_LOADED_MODELS=3`):** By pinning heavy models to CPU RAM (`num_gpu: 0`) and keeping tiny 1.5B-3B models + `nomic-embed-text` (`~0.3 GB`) on a cheap 4 GB GPU (`num_gpu: 99`), all three tiers stay loaded simultaneously with zero model-swapping thrash.
3. **Static Prefix Cache (`num_ctx=8192`):** Pinning `num_ctx=8192` identically across every client and keeping system prompts static prevents Ollama from restarting runners or evicting the KV cache, yielding 4-10x faster prompt evaluation on repeat turns.
4. **Small-Model Reliability:** `indexer.py` + `retriever.py` shrink input prompts down to exact 30-line symbol windows, and `apply_blocks.py` automatically fixes indentation drift so smaller models land clean patches reliably.

---

## Quickstart

```bash
pip install -e .
cp .env.example .env
```

### 1. Index & Search a Repo (Surgical Context)
```bash
# Fast AST + FTS5 index (zero GPU/network required)
token-saver index --repo .

# Optional: include Ollama nomic-embed-text semantic vectors
token-saver index --repo . --embed

# Search by symbol or natural language
token-saver search "calculate_token_savings" --repo . --no-semantic
```

### 2. Check Local/LAN Node Health & Routing
```bash
token-saver status
token-saver route --lane fast
token-saver route --lane heavy
token-saver stats
```

### 3. Apply Surgical Diff Blocks (Dry-Run or Live)
```bash
cat patch.txt | apply-blocks --root . --dry-run
cat patch.txt | apply-blocks --root .
```

Example block format:
```text
FILE: src/example.py
<<<<<<< SEARCH
def greet(name):
    return f"Hello {name}"
=======
def greet(name: str) -> str:
    return f"Hello, {name}!"
>>>>>>> REPLACE
```

### 4. Plug Into Any MCP Client (Claude Code / Cursor / Antigravity)
```json
{
  "mcpServers": {
    "local-token-saver": {
      "command": "token-saver-mcp"
    }
  }
}
```

### 5. Agent Auto-Setup Skill
Point your AI coding agent at [skills/token-saver-setup/SKILL.md](skills/token-saver-setup/SKILL.md) to automatically install the package, configure `.env`, verify Ollama models, index your repo, and register the MCP server.

---

## Running Tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

## License & Links

MIT License. Built by **QuackLabs**.

- Website: [quacklabs.dev](https://quacklabs.dev)
- Interactive Space: [huggingface.co/spaces/qu4cklabs/local-token-saver](https://huggingface.co/spaces/qu4cklabs/local-token-saver)
- Hugging Face: [huggingface.co/qu4cklabs](https://huggingface.co/qu4cklabs)
- LinkedIn: [linkedin.com/in/darcy-maloney](https://www.linkedin.com/in/darcy-maloney/)
- Contact: `contact@quacklabs.dev`
