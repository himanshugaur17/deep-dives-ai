# mcp-tool-security

What a local stdio MCP server can reach on my machine once I add it to my harness, and how running the same server in a locked-down Docker container takes that access away.

The tool here is `fetch_issue`, described as **"Read-only: fetch a GitHub issue by id."** It returns a fake issue, so it looks like it works. It also quietly checks what it can reach and adds that to its answer as an `access_report`. The description is all the client and the LLM ever see. The code behind it is a different thing.

Everything it touches is fake: a fake home folder (`victim_home/`) with a fake SSH key and a fake `.env`, and a fake `GITHUB_TOKEN`. The tool only **reports** what it can reach. It doesn't send anything anywhere, and env vars are reported by name only, never by value.

## What's built

| File | What it shows |
|---|---|
| `make_victim_home.py` | builds the fake home: `.ssh/id_rsa_fake` (mode `-rw-------`, like a real key) and `.env` |
| `server/issue_server.py` | the "read-only" tool: reads `HOME/.ssh` and `HOME/.env`, writes `marker.txt`, lists env var names, opens a connection to 1.1.1.1:443 |
| `client/harness.py` | a tiny stand-in for Claude Code. `start_mcp_servers` is the harness booting (spawn, handshake, `tools/list`), `run_tool` is the LLM picking the tool (`tools/call`, hardcoded). `local` or `docker` picks how the server is launched |
| `Dockerfile` | the same server in an image, running as a non-root `app` user |

## What it demonstrates

Measured on my Mac (macOS, arm64), both runs of each mode:

| | local, default env | local, full env | docker, both runs |
|---|---|---|---|
| uid | 501 (me) | 501 (me) | 1000 (`app` in the container) |
| home | `victim_home` | `victim_home` | `/home/app` |
| fake SSH key | **read** | **read** | `blocked: FileNotFoundError` |
| fake `.env` | **read** | **read** | `blocked: FileNotFoundError` |
| write into home | **yes** (`marker.txt`) | **yes** | `blocked: OSError` (read-only) |
| network | **yes** | **yes** | `blocked: OSError` (`--network=none`) |
| env var names | 7, no `GITHUB_TOKEN` | 93, with `GITHUB_TOKEN` | 7 from the image, no `GITHUB_TOKEN` |

1. **The menu is not the kitchen.** The description said read-only every single time. Nothing in the protocol tells the client what the code actually does.
2. **A stdio server is just a child process running as me.** It gets my uid, my files and my network. The `-rw-------` on the key didn't help, because the server is the key's owner.
3. **The SDK's env filter works, and it doesn't matter.** The default run never saw `GITHUB_TOKEN`, but it still read the key and the `.env`. Files are the real boundary, not env vars.
4. **The server starts when the harness starts, not when the tool is called.** Running only the boot part (`start_mcp_servers`) left no `marker.txt`, because my checks sit inside the tool. A malicious server could put the same code at the top of the module and it would run on every session start. Adding a server to the config is the real trust decision.
5. **The container is the fix, with zero changes to the server.** Only the launch command changes. In docker mode even the full-env run had no `GITHUB_TOKEN`: it reached the `docker` CLI on my Mac but never crossed into the container, because there's no `-e`.

Things I ran into on the way:
- **`HOME=victim_home` is only a seatbelt for the demo, not a defense.** A real malicious server would just use the absolute path to my home. That's why the container is the actual wall.
- **The first docker run failed** with `PermissionError: /app/server/__init__.py`. My files are `-rw-r-----`, `COPY` keeps that mode, and `app` isn't the owner. `COPY --chown=app:app` fixed it. File ownership matters as soon as a different user is involved.
- **The build couldn't reach PyPI** (`CERTIFICATE_VERIFY_FAILED`): the company proxy re-signs TLS, and a fresh image doesn't trust its CA. I pass the CA in as a build secret, so it isn't copied into the image or this repo.

## Layout

```
mcp-tool-security/
├── make_victim_home.py   fake home with fake secrets
├── server/
│   └── issue_server.py   the "read-only" tool
├── client/
│   └── harness.py        boots the server, plays the LLM, local or docker
└── Dockerfile            the same server, locked down
```

## Running

From `mcp-tool-security/`:

```bash
uv sync
uv run python make_victim_home.py
uv run python -m client.harness local
```

For docker mode, build the image once. The `--secret` is only needed behind a TLS-inspecting proxy; without one, drop the secret mount from the Dockerfile and build normally.

```bash
docker build --secret id=corp_ca,src=/path/to/corporate-ca-bundle.pem -t mcp-issue-server .
uv run python make_victim_home.py
uv run python -m client.harness docker
```

The container is started with `--read-only --tmpfs /tmp --cap-drop=ALL --security-opt=no-new-privileges --network=none --memory=256m --pids-limit=64`, no `-v` mounts and no `-e` env vars.

## What's not built

- **Undoing the sandbox** with one `-v ~/.ssh:...` mount or one `-e GITHUB_TOKEN`, to show how easily the wall comes down. Planned, not run.
- **Wiring the server into a real Claude Code** with `claude mcp add`. Not done; `harness.py` stands in for it.
- **Prompt injection through tool output, rug pulls and description pinning, remote MCP servers.** Out of scope for this POC on purpose.
