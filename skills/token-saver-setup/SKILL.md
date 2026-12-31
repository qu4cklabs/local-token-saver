---
name: token-saver-setup
description: Install, configure, and verify the Local-First Token-Saver Kit (`local-token-saver`) on any machine, including Ollama model checks, `.env` lane setup, SQLite WAL code indexing, and stdio MCP registration.
---

# `token-saver-setup` (Agent Onboarding & Setup Skill)

Follow this procedure whenever a user asks you to set up, configure, or wire up **`local-token-saver`** for their AI coding workflow.

## 1. Install the Package
Run from the repository root (or install via `pip` / `uv`):
```bash
pip install -e .
```
Verify the CLI entrypoints are available:
```bash
token-saver --help
apply-blocks --help
```

## 2. Configure Environment (`.env`)
Copy `.env.example` to `.env` if it does not already exist:
```bash
cp .env.example .env
```
Ask the user (or inspect their local Ollama setup) to set:
- `LTS_LOCAL_URL`: Local Ollama endpoint (default `http://127.0.0.1:11434`).
- `LTS_FAST_URL`: Optional dedicated fast-lane GPU node for 3B/7B diffs, compression, and embeddings.
- `LTS_HEAVY_URL`: Optional dedicated heavy-lane CPU/MoE node for 30B coding and reviews.
- `LTS_NUM_CTX=8192`: Pin identically across all clients to keep Ollama's KV prefix cache warm.

## 3. Probe Ollama Nodes & Recommended Models
Check which nodes and models are reachable:
```bash
token-saver status
token-saver route --lane fast
token-saver route --lane heavy
```
If the user wants the recommended CPU-first 3-slot zero-eviction setup (`OLLAMA_MAX_LOADED_MODELS=3`), suggest pulling:
```bash
ollama pull qwen3-coder:30b
ollama pull qwen2.5-coder:7b-instruct-q4_K_M
ollama pull qwen2.5-coder:3b-instruct-q4_K_M
ollama pull nomic-embed-text:latest
```

## 4. Build the Hybrid Codebase Index
Index the target repository (add `--embed` if `nomic-embed-text` is installed):
```bash
token-saver index --repo .
token-saver search "router" --repo . --no-semantic
```

## 5. Register the Stdio MCP Server
Add the following block to the user's MCP client configuration (Claude Code, Cursor, Antigravity, etc.):
```json
{
  "mcpServers": {
    "local-token-saver": {
      "command": "token-saver-mcp"
    }
  }
}
```

## 6. Daily Token-Saving Workflow
Once configured, always follow this 3-step loop:
1. **Search first:** Call `search_codebase` (or `token-saver search`) instead of reading full files.
2. **Route locally:** Use `route_ollama` to offload routine diffs, tests, and log compression to local models.
3. **Patch surgically:** Apply edits with `apply_diff_blocks` (`apply-blocks`) instead of rewriting whole files, and audit offload volume with `token-saver stats`.
