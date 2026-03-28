"""Minimal configuration for mybot."""

import json
from dataclasses import dataclass, field
from pathlib import Path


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
            return Config(**{k: v for k, v in data.items() if k in Config.__dataclass_fields__})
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
