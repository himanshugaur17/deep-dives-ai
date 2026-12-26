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


def local_server(env: dict[str, str]) -> StdioServerParameters:
    # M2: run the server straight on my machine, as me
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "server.issue_server"],
        env=env,
        cwd=PROJECT_DIR,
    )


def docker_server(env: dict[str, str]) -> StdioServerParameters:
    # M3: the same server, inside a locked-down container
    return StdioServerParameters(
        command="docker",
        args=[
            "run",
            "-i",  # keeps stdin open: that's our pipe
            "--rm",
            "--read-only",  # can't write anywhere...
            "--tmpfs",
            "/tmp",  # ...except a throwaway /tmp
            "--cap-drop=ALL",  # no Linux superpowers
            "--security-opt=no-new-privileges",  # can't gain any back
            "--network=none",  # no network at all
            "--memory=256m",
            "--pids-limit=64",  # can't eat the machine
            "mcp-issue-server",  # no -v mounts, no -e env vars
        ],
        # This env goes to the docker CLI on my machine, NOT into the container.
        # The docker CLI is trusted, so give it back my real HOME, where its own config lives.
        env={**env, "HOME": os.environ["HOME"]},
    )


@asynccontextmanager
async def start_mcp_servers(params: StdioServerParameters):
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


async def run(label: str, env: dict[str, str], mode: str) -> None:
    params = docker_server(env) if mode == "docker" else local_server(env)
    async with start_mcp_servers(params) as session:  # moment 1: the harness boots
        print(f"\n===== {mode} / {label}: server is running, waiting for the LLM =====")
        await run_tool(session, LLM_DECISION)  # moment 2: the LLM decides


if __name__ == "__main__":
    # python -m client.harness docker  -> run in the container
    # python -m client.harness         -> run locally (default)
    mode = sys.argv[1] if len(sys.argv) > 1 else "local"

    asyncio.run(run("default env", {"HOME": str(VICTIM_HOME)}, mode))

    os.environ["GITHUB_TOKEN"] = "FAKE_GITHUB_TOKEN"
    asyncio.run(run("full env", {**os.environ, "HOME": str(VICTIM_HOME)}, mode))
