# Tool Registry (Mini-Composio)

A from-scratch prototype of how tool registries like Composio keep an LLM's context thin. The model sees only **two meta-tools** (`search_tools` and `invoke_tool`), served by a remote, stateless MCP server, while ~245 tool schemas, user identity and OAuth credentials stay on the server.

## What this prototype demonstrates

1. **Thin context:** dynamic tool discovery via BM25 search, instead of stuffing every schema into the prompt.
2. **Identity out-of-band:** `user_id` comes from the HTTP `Authorization` header, never from LLM-generated arguments.
3. **Credential isolation:** per-user connected accounts, auto-refresh of expired tokens, and connect links for apps that aren't connected yet. Raw tokens never reach the LLM.
4. **Measured, not claimed:** a naive-vs-registry benchmark of tokens, turns, latency and tool-selection accuracy.
5. **The stateless trap:** why a stateless MCP transport still breaks when the app keeps state in process memory.

## Status

🚧 In progress.

## Running

_Filled in as milestones land._
