# Local-First Token-Saver Kit

> A free, open-source toolkit that helps AI coding assistants waste fewer cloud tokens by doing simple search, summary, and small-edit work on your own computer (even on modest laptops or older 4 GB GPUs).

> **Important Note on Estimates:** All token savings percentages, monthly totals, and speed figures mentioned in this README or in the interactive estimator Space are **illustrative estimates** based on typical coding-agent workflows, not guaranteed benchmarks. Actual savings will vary depending on your codebase size, prompt style, hardware, and local model choice.
> - Illustrative estimator baseline: ~264K tokens/day (~5.80M/month, ~48% end-to-end reduction when including cloud system-prompt and chat-history overhead).
> - Observed personal telemetry (Dec 1-24, 2026, single setup): 933 local Ollama calls offloading 2,268,985 tokens.

---

## Part 1: In Plain English (For Everyone)

Think of a cloud AI coding assistant like hiring a specialist by the word. Right now, most AI coding tools rack up unnecessary usage on three everyday habits:

1. **Reading the whole book just to check one paragraph:** Opening entire 1,000-line files when it only needs to look at one 30-line function.
2. **Reprinting the whole page to fix one sentence:** Rewriting an entire file just to change a few lines of code.
3. **Paying top rates for small chores:** Sending routine summaries, log cleanup, and simple code edits to expensive cloud models instead of handling them locally.

**Local-First Token-Saver Kit** gives you a lightweight set of local helpers powered by **Ollama** (free local AI software) and plain **Python** (zero extra packages needed). It helps your main AI assistant find the exact lines it needs, send small jobs to a local model on your own hardware, and apply small targeted edits safely.

- **Works on weak or older computers:** You do not need a $2,000 graphics card. Even an 8-16 GB CPU-only laptop gets instant local code search and small-model helpers.
- **No cloud lock-in or fees:** MIT licensed and runs completely on your own machine or home network.
- **Built-in self-check:** Includes a small tracking log so you can see how often your workflow actually uses local compute instead of guessing.

---

## Part 2: Technical Details & AI Agent Setup (For Developers & Coding Agents)

### Core Modules (`src/local_token_saver/`)
- **3-Way Hybrid Code Retriever (`indexer.py` + `retriever.py`):** SQLite WAL-mode index combining AST symbol matching (`1.6x`), SQLite FTS5 BM25 (`1.15x`), and optional Ollama `nomic-embed-text` semantic vectors (`1.0x`) via Reciprocal Rank Fusion (`k=30`). Includes automatic incremental catchup on edited files and an instant `--no-semantic` offline mode.
- **Multi-Lane Ollama Router (`router.py`):** Splits requests into `fast`, `compress`, `embed`, and `heavy` lanes with 30-second cached non-blocking health probes and automatic failover across local and LAN endpoints configured via `.env`.
- **Indentation-Tolerant Surgical Patcher (`apply_blocks.py`):** Applies compact `FILE / SEARCH / REPLACE` blocks with exact single-match safety, preserves `CRLF`/`LF`, and falls back to stripped-line matching with automatic re-indentation so smaller 3B-30B local models land clean edits reliably.
- **Zero-Dependency Stdio MCP Server (`mcp_server.py`):** Exposes `search_codebase`, `apply_diff_blocks`, and `route_ollama` over standard JSON-RPC stdio (`token-saver-mcp`) for Claude Code, Cursor, Antigravity, or Smithery.
- **Offload Telemetry (`telemetry.py`):** Appends local-compute events to `~/.local_token_saver_telemetry.jsonl` (`token-saver stats`) so you can audit actual local offload counts in your own workflow.

### Hardware Scaling Tiers (Typical Configurations & Estimates)

| Hardware Tier | Recommended Models | Typical Local Capabilities |
| :--- | :--- | :--- |
| **Weak / Laptop (8-16 GB RAM, CPU-only)** | `qwen2.5-coder:1.5b` or `3b` + `--no-semantic` AST/FTS5 search | Instant offline hybrid code search, log/traceback compression, docstrings, boilerplate, surgical block patching. |
| **Mid / Old GPU Box (16-32 GB RAM + 4 GB GPU)** | `qwen2.5-coder:7b` (CPU) + `3b` + `nomic-embed-text` (GPU) | Full 3-way semantic + AST + FTS5 search, fast diffs, QA scans, and log compression without VRAM OOMs. |
| **Headless CPU-First Server (32 GB RAM + 12-core CPU + 4 GB GPU)** | `qwen3-coder:30b` (MoE, 3.3B active, CPU Slot 1) + `7b` (CPU Slot 2) + `3b`/`nomic-embed-text` (GPU Slot) | Zero-eviction 3-slot concurrent local coding backend (`OLLAMA_MAX_LOADED_MODELS=3`, pinned `num_ctx=8192`). Typical speeds vary by CPU/RAM bandwidth. |
| **Multi-Node LAN Split** | Dedicated Fast-Lane GPU (`LTS_FAST_URL`) + Heavy-Lane CPU/MoE (`LTS_HEAVY_URL`) | Automatic lane routing with 30s cached health probes and failover to `localhost` if a peer goes offline. |

### Why CPU-First + 4 GB GPU Can Work Well
1. **Mixture-of-Experts (MoE) on CPU RAM:** Models like `qwen3-coder:30b` have 30.5B total parameters but only **3.3B active parameters per token**, which lets a modern 12-core CPU with 32 GB dual-channel RAM run them at usable speeds without needing 24 GB of VRAM.
2. **Zero-Eviction 3-Slot Pinning (`OLLAMA_MAX_LOADED_MODELS=3`):** Pin heavy models to CPU RAM (`num_gpu: 0`) and keep tiny 1.5B-3B models plus `nomic-embed-text` (`~0.3 GB`) on a 4 GB GPU (`num_gpu: 99`) so models stay resident instead of constantly swapping.
3. **Static Prefix Cache (`num_ctx=8192`):** Pinning `num_ctx=8192` identically across clients and keeping system prompts static avoids runner restarts and keeps Ollama's KV prefix cache warm.
4. **Small-Model Patch Reliability:** `indexer.py` + `retriever.py` shrink input context to targeted 30-line windows, and `apply_blocks.py` automatically corrects indentation drift.

### Quickstart

```bash
git clone https://github.com/qu4cklabs/local-token-saver.git
cd local-token-saver
pip install -e .
cp .env.example .env
```

#### 1. Index & Search a Repo (Surgical Context)
```bash
# Fast AST + FTS5 index (zero GPU/network required)
token-saver index --repo .

# Optional: include Ollama nomic-embed-text semantic vectors
token-saver index --repo . --embed

# Search by symbol or natural language
token-saver search "route_ollama" --repo . --no-semantic
```

#### 2. Check Local/LAN Node Health & Routing
```bash
token-saver status
token-saver route --lane fast
token-saver route --lane heavy
token-saver stats
```

#### 3. Apply Surgical Diff Blocks (Dry-Run or Live)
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

#### 4. Plug Into Any MCP Client (Claude Code / Cursor / Antigravity)
```json
{
  "mcpServers": {
    "local-token-saver": {
      "command": "token-saver-mcp"
    }
  }
}
```

#### 5. Agent Auto-Setup Skill
Point your AI coding agent at [`skills/token-saver-setup/SKILL.md`](skills/token-saver-setup/SKILL.md) to automatically install the package, configure `.env`, verify Ollama models, index your repo, and register `token-saver-mcp`, and follow the 3-step loop (`search_codebase` -> `route_ollama` -> `apply_diff_blocks`).

#### Running Tests
```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

---

## License & Links

MIT License. Built by **[QuackLabs](https://github.com/qu4cklabs)**.

- Website: [quacklabs.dev](https://quacklabs.dev)
- Dev Blog: [quacklabs.dev/blog](https://quacklabs.dev/blog)
- Interactive Space (Estimator & Overview): [huggingface.co/spaces/qu4cklabs/local-token-saver](https://huggingface.co/spaces/qu4cklabs/local-token-saver)
- Hugging Face: [huggingface.co/qu4cklabs](https://huggingface.co/qu4cklabs)
- LinkedIn: [linkedin.com/in/darcy-maloney](https://www.linkedin.com/in/darcy-maloney/)
- Contact: `contact@quacklabs.dev`
- Ollama 3-Slot Modelfiles: [huggingface.co/qu4cklabs/ollama-3slot-modelfiles](https://huggingface.co/qu4cklabs/ollama-3slot-modelfiles)
- Profiles & Telemetry Dataset: [huggingface.co/datasets/qu4cklabs/local-token-saver-profiles](https://huggingface.co/datasets/qu4cklabs/local-token-saver-profiles)
- QuackLabs HF Org: [huggingface.co/qu4cklabs-org](https://huggingface.co/qu4cklabs-org)
- Sibling QuackLabs Repos: [godot-smash](https://github.com/qu4cklabs/godot-smash) | [duck-hli](https://github.com/qu4cklabs/duck-hli)
