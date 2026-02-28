"""Agent lifecycle management using ClaudeSDKClient."""

from __future__ import annotations

import asyncio
import logging

from claude_agent_sdk import (
    AssistantMessage,
    CLIConnectionError,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ClaudeSDKError,
    ResultMessage,
    SystemMessage,
    TextBlock,
    ToolUseBlock,
)

from ccra.config import AgentConfig, CCRAConfig

logger = logging.getLogger(__name__)


class AgentError(Exception):
    """Raised when an agent query fails."""


class AgentManager:
    """Manages ClaudeSDKClient instances for all configured agents."""

    def __init__(self, config: CCRAConfig) -> None:
        self._config = config
        self._clients: dict[str, ClaudeSDKClient] = {}

    def _build_options(self, name: str, agent_cfg: AgentConfig) -> ClaudeAgentOptions:
        """Build ClaudeAgentOptions from agent config."""
        env: dict[str, str] = {
            # Prevent "cannot be launched inside another Claude Code session" error
            "CLAUDECODE": "",
        }
        if agent_cfg.use_subscription:
            env["ANTHROPIC_API_KEY"] = ""

        mcp_servers: dict[str, dict] = {}
        for srv_name, srv_cfg in agent_cfg.mcp_servers.items():
            mcp_servers[srv_name] = srv_cfg.model_dump()

        opts = ClaudeAgentOptions(
            permission_mode="bypassPermissions",
            cwd=agent_cfg.cwd,
            env=env,
        )

        if agent_cfg.model:
            opts.model = agent_cfg.model
        if agent_cfg.system_prompt:
            opts.system_prompt = agent_cfg.system_prompt
        if agent_cfg.allowed_tools:
            opts.allowed_tools = agent_cfg.allowed_tools
        if agent_cfg.disallowed_tools:
            opts.disallowed_tools = agent_cfg.disallowed_tools
        if agent_cfg.setting_sources:
            opts.setting_sources = agent_cfg.setting_sources  # type: ignore[assignment]
        if mcp_servers:
            opts.mcp_servers = mcp_servers  # type: ignore[assignment]
        if agent_cfg.max_turns is not None:
            opts.max_turns = agent_cfg.max_turns
        if agent_cfg.max_budget_usd is not None:
            opts.max_budget_usd = agent_cfg.max_budget_usd
        if agent_cfg.effort is not None:
            opts.effort = agent_cfg.effort  # type: ignore[assignment]
        if agent_cfg.fallback_model is not None:
            opts.fallback_model = agent_cfg.fallback_model
        if agent_cfg.add_dirs:
            opts.add_dirs = agent_cfg.add_dirs  # type: ignore[assignment]

        return opts

    async def spawn_all(self) -> None:
        """Create and connect all agent clients concurrently."""

        async def _spawn_one(name: str, agent_cfg: AgentConfig) -> None:
            logger.info("Spawning agent '%s' (model=%s, cwd=%s)", name, agent_cfg.model or "default", agent_cfg.cwd)
            opts = self._build_options(name, agent_cfg)
            client = ClaudeSDKClient(options=opts)
            try:
                await client.connect()
            except CLIConnectionError as exc:
                raise AgentError(
                    f"Failed to connect agent '{name}': {exc}"
                ) from exc
            self._clients[name] = client
            logger.info("Agent '%s' ready", name)

        await asyncio.gather(
            *(_spawn_one(name, cfg) for name, cfg in self._config.agents.items())
        )

    async def query(self, agent_name: str, prompt: str) -> str:
        """Send a prompt to an agent and return the full text response."""
        client = self._clients.get(agent_name)
        if client is None:
            raise AgentError(f"Agent '{agent_name}' not found")

        await client.query(prompt)

        result_text: str | None = None
        parts: list[str] = []
        async for msg in client.receive_response():
            if isinstance(msg, AssistantMessage):
                has_tool_use = any(isinstance(b, ToolUseBlock) for b in msg.content)
                if has_tool_use:
                    # Message with tool calls — any text is intermediate narration.
                    # Clear accumulated parts since prior messages were also narration.
                    parts.clear()
                else:
                    for block in msg.content:
                        if isinstance(block, TextBlock):
                            parts.append(block.text)
            elif isinstance(msg, SystemMessage):
                logger.debug(
                    "Agent '%s' system message: subtype=%s data=%s",
                    agent_name, msg.subtype, msg.data,
                )
            elif isinstance(msg, ResultMessage):
                if msg.is_error:
                    raise AgentError(
                        f"Agent '{agent_name}' returned error: {msg.result or 'unknown error'}"
                    )
                logger.info(
                    "Agent '%s' finished: stop_reason=%s, cost=$%.4f, turns=%d, duration=%dms",
                    agent_name,
                    msg.stop_reason,
                    msg.total_cost_usd or 0,
                    msg.num_turns,
                    msg.duration_ms,
                )
                if msg.result is not None:
                    result_text = msg.result

        # Prefer filtered text blocks (narration stripped); fall back to the
        # SDK's result field which may still contain intermediate narration.
        if parts:
            return "\n".join(parts)
        if result_text is not None:
            return result_text
        return ""

    async def shutdown(self) -> None:
        """Disconnect all agent clients."""
        for name, client in self._clients.items():
            try:
                await client.disconnect()
                logger.info("Agent '%s' disconnected", name)
            except (RuntimeError, ClaudeSDKError):
                # The SDK's Query uses an anyio task group that is bound to the
                # task that called connect().  When shutdown() runs from a
                # different task (e.g. the server lifespan teardown), the
                # __aexit__ on that task group raises RuntimeError.  ClaudeSDKError
                # covers SDK-specific disconnect failures.  Fall back to
                # terminating the subprocess directly via the transport.
                logger.debug(
                    "Agent '%s': task-scope mismatch on disconnect, "
                    "closing transport directly",
                    name,
                )
                try:
                    if client._transport:
                        await client._transport.close()
                except Exception:
                    logger.exception(
                        "Error closing transport for agent '%s'", name
                    )
                logger.info("Agent '%s' disconnected (via transport)", name)
            except Exception:
                logger.exception("Error disconnecting agent '%s'", name)
        self._clients.clear()
