"""Agent plugin contract enabling unlimited independent agents under src/agents/."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AgentPluginSpec:
    """Descriptor exported as `AGENT_SPEC` by every agent package in `src/agents/<name>/`.

    Allows `agents.registry`, `workflows`, and `main.py` to discover and compose
    any number of independent agents without hardcoding or restructuring.
    """

    name: str
    version: str
    description: str
    route_prefix: str
    tags: tuple[str, ...] = field(default_factory=tuple)
    depends_on: tuple[str, ...] = field(default_factory=tuple)
    build_router: Callable[[], Any] | None = None
    run: Callable[..., Awaitable[Any]] | None = None
    health: Callable[[], dict[str, Any]] | None = None
