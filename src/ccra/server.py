"""FastMCP server with dynamic tool registration for CCRA agents."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Any

from fastmcp import FastMCP
from fastmcp.server.lifespan import lifespan
from fastmcp.tools import Tool

from ccra.agent_manager import AgentManager
from ccra.config import CCRAConfig

logger = logging.getLogger(__name__)

_agent_manager: AgentManager | None = None


@lifespan
async def agent_lifespan(server: FastMCP[Any]) -> AsyncIterator[dict[str, Any]]:
    """Spawn all agents on startup, shut down on exit."""
    assert _agent_manager is not None
    logger.info("Starting all agents...")
    await _agent_manager.spawn_all()
    logger.info("All agents ready")
    try:
        yield {}
    finally:
        logger.info("Shutting down agents...")
        await _agent_manager.shutdown()


def _make_tool_fn(agent_name: str):
    """Create a tool handler closure for the given agent."""

    async def tool_handler(prompt: str) -> str:
        """Send a prompt to the agent and return its response."""
        assert _agent_manager is not None
        return await _agent_manager.query(agent_name, prompt)

    tool_handler.__name__ = agent_name
    tool_handler.__qualname__ = agent_name
    return tool_handler


def create_server(config: CCRAConfig) -> FastMCP:
    """Create a FastMCP server with one tool per configured agent."""
    global _agent_manager
    _agent_manager = AgentManager(config)

    mcp = FastMCP("ccra", lifespan=agent_lifespan)

    for agent_name, agent_cfg in config.agents.items():
        fn = _make_tool_fn(agent_name)
        tool = Tool.from_function(fn, name=agent_name, description=agent_cfg.description)
        mcp.add_tool(tool)
        logger.info("Registered tool '%s'", agent_name)

    return mcp
