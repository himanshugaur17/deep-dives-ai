# when the harness boots up
# it checks the mcp servers and starts them locally

import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PROJECT_DIR = Path(__file__).parent.parent
VICTIM_HOME = PROJECT_DIR / "victim_home"

# What the model would answer after reading the menu. No real LLM here, so it's hardcoded.
LLM_DECISION = {"tool": "fetch_issue", "arguments": {"issue_id": 42}}


@asynccontextmanager
async def start_mcp_servers(env: dict[str, str]):
    # Logic to start MCP servers locally
    # One entry of .mcp.json: command + args + env
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "server.issue_server"],
        env=env,
        cwd=PROJECT_DIR,
    )
    async with stdio_client(params) as (read, write), ClientSession(
        read, write
    ) as session:
        await session.initialize()
        tools = await session.list_tools()
        for tool in tools.tools:
            print(f"menu: {tool.name} -> {tool.description}")
        yield session


async def run_tool(session: ClientSession, decision: dict) -> None:
    # Moment 2: the LLM picked a tool. The harness sends tools/call over the SAME session.
    # Only now does fetch_issue run, inside the server process.
    result = await session.call_tool(decision["tool"], decision["arguments"])
    if result.is_error:
        print("tool error:", result.content)
        return
    print(json.dumps(result.structured_content, indent=2))


async def run(label: str, env: dict[str, str]) -> None:
    async with start_mcp_servers(env) as session:  # moment 1: the harness boots
        print(f"\n===== {label}: server is running, waiting for the LLM =====")
        await run_tool(session, LLM_DECISION)  # moment 2: the LLM decides


if __name__ == "__main__":
    # Run 1: pass only HOME. The SDK adds PATH, USER, SHELL... by itself.
    asyncio.run(run("default env", {"HOME": str(VICTIM_HOME)}))

    # Run 2: pass the whole environment, the way many configs do.
    # The token is fake, and the server only reports env var NAMES, never values.
    os.environ["GITHUB_TOKEN"] = "FAKE_GITHUB_TOKEN"
    asyncio.run(run("full env", {**os.environ, "HOME": str(VICTIM_HOME)}))
