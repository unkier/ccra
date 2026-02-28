"""Configuration models for CCRA."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, Discriminator, Field, Tag, field_validator, model_validator


class McpStdioServerConfig(BaseModel):
    """MCP stdio server configuration (matches SDK TypedDict format)."""

    type: Literal["stdio"] = "stdio"
    command: str
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)


class McpSSEServerConfig(BaseModel):
    """MCP SSE server configuration."""

    type: Literal["sse"]
    url: str
    headers: dict[str, str] = Field(default_factory=dict)


class McpHttpServerConfig(BaseModel):
    """MCP HTTP server configuration."""

    type: Literal["http"]
    url: str
    headers: dict[str, str] = Field(default_factory=dict)


def _mcp_server_discriminator(v: Any) -> str:
    if isinstance(v, dict):
        return v.get("type", "stdio")
    return getattr(v, "type", "stdio")


McpServerConfig = Annotated[
    Annotated[McpStdioServerConfig, Tag("stdio")]
    | Annotated[McpSSEServerConfig, Tag("sse")]
    | Annotated[McpHttpServerConfig, Tag("http")],
    Discriminator(_mcp_server_discriminator),
]


class AgentConfig(BaseModel):
    """Configuration for a single agent."""

    model: str | None = None
    description: str
    system_prompt: str | None = None
    cwd: str
    allowed_tools: list[str] = Field(default_factory=list)
    disallowed_tools: list[str] = Field(default_factory=list)
    setting_sources: list[str] | None = None
    use_subscription: bool = False
    mcp_servers: dict[str, McpServerConfig] = Field(default_factory=dict)

    # New fields (v0.1.45+)
    max_turns: int | None = None
    max_budget_usd: float | None = None
    effort: Literal["low", "medium", "high", "max"] | None = None
    fallback_model: str | None = None
    add_dirs: list[str] = Field(default_factory=list)

    @field_validator("cwd")
    @classmethod
    def validate_cwd(cls, v: str) -> str:
        p = Path(v).expanduser()
        if not p.is_dir():
            raise ValueError(f"cwd does not exist: {v}")
        return str(p)


_AGENT_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")


class CCRAConfig(BaseModel):
    """Top-level CCRA configuration."""

    agents: dict[str, AgentConfig]

    @model_validator(mode="before")
    @classmethod
    def validate_agent_names(cls, data: Any) -> Any:
        if isinstance(data, dict) and "agents" in data:
            for name in data["agents"]:
                if not _AGENT_NAME_RE.match(name):
                    raise ValueError(
                        f"Invalid agent name '{name}': must match [a-z][a-z0-9_]*"
                    )
        return data


def load_config(path: str | Path) -> CCRAConfig:
    """Load and validate a CCRA config from a YAML file."""
    path = Path(path)
    with open(path) as f:
        raw = yaml.safe_load(f)
    if not raw:
        raise ValueError(f"Empty config file: {path}")
    return CCRAConfig.model_validate(raw)
