# Deep Dives AI

Real AI engineering prototypes for real understanding.

## Projects

### [tool-registry](tool-registry/)
Python prototype of a Composio-style tool registry: a stateless MCP server exposing only `search_tools` + `invoke_tool` over a ~245-tool catalog, with header-based identity, a per-user OAuth vault, and a naive-vs-registry token/accuracy benchmark.

### [mcp-tool-security](mcp-tool-security/)
What a local stdio MCP server can reach on your machine when you install and run it, and how running the same server in a locked-down Docker container takes that access away.

## Getting Started

Each project is self-contained with its own dependencies and configuration. See individual project READMEs for setup instructions.
