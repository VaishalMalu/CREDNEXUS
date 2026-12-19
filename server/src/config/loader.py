"""Centralized YAML/JSON configuration loader shared across all agents."""

from __future__ import annotations

from pathlib import Path
from typing import TypeVar

import yaml
from pydantic import BaseModel

from shared.exceptions import ConfigurationError

T = TypeVar("T", bound=BaseModel)


def load_yaml_config(path: str | Path, schema: type[T]) -> T:
    """Load a YAML mapping from `path` and validate it against a Pydantic model."""
    target = Path(path)
    if not target.exists():
        raise ConfigurationError(f"Configuration file not found: {target}")
    try:
        raw = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            raise ConfigurationError(f"Configuration YAML root must be a mapping: {target}")
        return schema.model_validate(raw)
    except ConfigurationError:
        raise
    except Exception as exc:
        raise ConfigurationError(
            f"Failed to parse configuration from {target}: {exc}"
        ) from exc
