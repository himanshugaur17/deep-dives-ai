# Tool Registry (Mini-Composio)

A from-scratch prototype of the core ideas behind tool registries like Composio. An LLM agent that can see ~245 tool schemas pays for all of them on every request. A registry shows the model only **two meta-tools** (`search_tools` and `invoke_tool`), keeps the full catalog on the server, and decides on the server who the user is and which OAuth token to use.

This is a learning project. It covers the catalog, search and credential vault, which is enough to understand how a registry works inside. The MCP server, LLM harness and benchmark were planned but not built (see [What's not built](#whats-not-built)).

## What's built

| Module | What it shows |
|---|---|
| `registry/catalog.py` | ~245 realistic tool schemas (5 hand-written, 240 generated) and their token cost. The whole catalog is **37,394 tokens** (`o200k_base`), ~153 per schema. A `ToolIndex` turns each tool into a searchable document. |
| `registry/bm25.py` | BM25 written from scratch (tokenize, IDF, term-frequency saturation, length normalization), with worked-example comments on a 3-document toy corpus. On the real catalog its top-5 matches the `rank_bm25` library for every test query. |
| `registry/vault.py` | The server's trust boundary. A session token in the `Authorization` header maps to a `user_id`, and `(user_id, toolkit)` maps to that user's OAuth token. Expired tokens are refreshed, missing connections return a connect link, and the result sent back never contains a token. |

## What it demonstrates

1. **Thin context:** the model sees 2 tools instead of ~245, and finds the one it needs by searching.
2. **Identity out-of-band:** `user_id` comes from the HTTP header the client sends, never from arguments the LLM writes.
3. **Credential isolation:** OAuth tokens live only on the server, keyed per user and per app. Logs see a masked token, and the LLM never sees one.
4. **Lexical search has limits:** `"notify the team that the build is broken"` returns `GITHUB_STAR_REPO` first. "notify" and "build" appear in no tool, and "the" is accidentally rare in the catalog. That's the case for stop words and embeddings or hybrid search.

## Layout

```
tool-registry/
├── pyproject.toml
└── registry/        # everything that would run inside the MCP server process
    ├── catalog.py
    ├── bm25.py
    └── vault.py
```

## Running

Run modules from this folder by their dotted name:

```bash
uv run python -m registry.catalog   # catalog token stats + BM25 search vs rank_bm25
uv run python -m registry.bm25      # BM25 worked example on a toy corpus
uv run python -m registry.vault     # identity, token refresh, connect links, no token leaks
```

## What's not built

- **MCP server** (`registry/server.py`): a FastMCP server exposing only `search_tools` and `invoke_tool`, reading the `Authorization` header and calling the vault.
- **Clients:** an attack script (forged tokens, `user_id` injected into arguments) and an LLM agent loop.
- **Benchmark:** naive mode (all schemas in the prompt) vs registry mode, measuring tokens, turns and tool-selection accuracy.
- **The stateless trap:** with several worker processes, each one holds its own in-memory copy of the vault, so an expired token gets refreshed once per worker.
