# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

CCRA (Claude Code Remote Agents) exposes Claude Code agents as MCP tools via a FastMCP stdio server. A YAML config defines agents (model, working directory, system prompt, tool restrictions), and the server spawns persistent `ClaudeSDKClient` instances at boot, bridging MCP tool calls to agent queries.

## Commands

```bash
uv sync                                          # Install dependencies
uv run ccra examples/openwrt-experts.yml          # Run with example config
uv run ccra examples/openwrt-experts.yml -v       # Run with verbose logging
python -m ccra examples/openwrt-experts.yml       # Alternative invocation
```

No tests or linter are configured yet.

## Architecture

```
CLI (cli.py)
 → load_config(path) → CCRAConfig          [config.py]
 → create_server(config) → FastMCP          [server.py]
    → AgentManager(config)                  [agent_manager.py]
    → registers one MCP tool per agent via Tool.from_function()
    → lifespan: spawn_all() on enter, shutdown() on exit
 → server.run(transport="stdio")
```

**config.py** — Pydantic v2 models (`CCRAConfig` → `AgentConfig` → `McpStdioServerConfig` / `McpSSEServerConfig` / `McpHttpServerConfig`). Agent names must match `^[a-z][a-z0-9_]*$`. The `cwd` field is validated to exist on disk. `AgentConfig` supports optional `max_turns`, `max_budget_usd`, `effort`, `fallback_model`, and `add_dirs` fields.

**agent_manager.py** — `AgentManager` holds a dict of `ClaudeSDKClient` instances. `spawn_all()` connects all agents concurrently via `asyncio.gather()`. `query()` sends a prompt, collects `TextBlock` content from the response stream, and raises `AgentError` on `ResultMessage.is_error`. Key env vars: `CLAUDECODE=""` (prevents nested-session error), `ANTHROPIC_API_KEY=""` (when `use_subscription=True`).

**server.py** — `create_server()` builds a `FastMCP` instance with a `@lifespan`-decorated async generator managing agent lifecycle. Each agent becomes one tool via `_make_tool_fn()` closures. Uses a module-level `_agent_manager` reference.

**cli.py** — argparse entry point. Logging goes to stderr (stdout is the MCP stdio transport).

## MCP Integration

Add to `.claude/settings.json`:
```json
{
  "mcpServers": {
    "ccra": {
      "command": "uv",
      "args": ["run", "--project", "/home/user/devel/ccra", "ccra", "/path/to/config.yml"]
    }
  }
}
```

## Key Dependencies

- `claude-agent-sdk` (>=0.1.45) — `ClaudeSDKClient` / `ClaudeAgentOptions` for spawning agents
- `fastmcp` (>=3.0) — MCP server, `@lifespan` decorator, `Tool.from_function()`
- `pydantic` v2 — config validation
- `pyyaml` — YAML parsing

Reference implementations live in `reference/` (agentpool, claude-agent-sdk, fastmcp source) — these are external repos, not part of this project.

## Skills

Reusable slash-command skills live in `skills/` at the project root. To make them available in Claude Code, symlink each skill directory into `.claude/skills/`:

```bash
ln -s ../../skills/ccra-expert .claude/skills/ccra-expert
```

Available skills:
- **`/ccra-expert [output-path]`** — interactively generate a CCRA YAML config for a read-only expert agent pointing at the current project
