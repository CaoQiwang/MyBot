"""Minimal configuration for mybot."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class MCPServerConfig:
    """Configuration for a single MCP server."""

    type: str = ""
    command: str = ""
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    url: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    enabled_tools: list[str] = field(default_factory=lambda: ["*"])
    tool_timeout: int = 30


@dataclass
class Config:
    """Root configuration for mybot."""

    api_key: str = ""
    api_base: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    max_tokens: int = 4096
    temperature: float = 0.7
    max_iterations: int = 20
    workspace: str = "~/.mybot/workspace"
    mcp_servers: dict[str, MCPServerConfig] = field(default_factory=dict)

    @property
    def workspace_path(self) -> Path:
        """Get expanded workspace path."""
        return Path(self.workspace).expanduser()


def get_config_path() -> Path:
    """Get the configuration file path."""
    return Path(__file__).resolve().parent / "config.json"


def load_config(config_path: Path | None = None) -> Config:
    """Load configuration from JSON file or return defaults."""
    path = config_path or get_config_path()
    if path.exists():
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            raw = {k: v for k, v in data.items() if k in Config.__dataclass_fields__}
            if "mcp_servers" in raw and isinstance(raw["mcp_servers"], dict):
                raw["mcp_servers"] = {
                    name: MCPServerConfig(**{k: v for k, v in srv.items() if k in MCPServerConfig.__dataclass_fields__})
                    for name, srv in raw["mcp_servers"].items()
                    if isinstance(srv, dict)
                }
            return Config(**raw)
        except (json.JSONDecodeError, TypeError) as e:
            print(f"Warning: Failed to load config from {path}: {e}")
    return Config()


def save_config(config: Config, config_path: Path | None = None) -> None:
    """Save configuration to JSON file."""
    path = config_path or get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    from dataclasses import asdict
    with open(path, "w", encoding="utf-8") as f:
        json.dump(asdict(config), f, indent=2, ensure_ascii=False)
