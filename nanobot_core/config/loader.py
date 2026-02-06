"""Configuration loader."""

import json
from pathlib import Path

from nanobot_core.config.schema import Config


def get_config_path() -> Path:
    """Get the default config file path."""
    return Path.home() / ".nanobot" / "config.json"


def get_data_dir() -> Path:
    """Get the data directory."""
    data_dir = Path.home() / ".nanobot"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_log_dir() -> Path:
    """Get the log directory."""
    log_dir = get_data_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir


def load_config() -> Config:
    """Load configuration from file."""
    config_path = get_config_path()
    
    if config_path.exists():
        try:
            data = json.loads(config_path.read_text())
            return Config(**data)
        except Exception:
            return Config()
    
    return Config()


def save_config(config: Config) -> None:
    """Save configuration to file."""
    config_path = get_config_path()
    config_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Convert to dict, handling nested models
    data = config.model_dump()
    
    config_path.write_text(json.dumps(data, indent=2))
