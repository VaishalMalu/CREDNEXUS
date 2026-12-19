"""Dynamic Agent Registry supporting unlimited independent agents under `src/agents/`."""

from __future__ import annotations

import importlib
import logging
import pkgutil
from pathlib import Path
from typing import Iterable

from shared.contracts.plugin import AgentPluginSpec

logger = logging.getLogger(__name__)


class AgentRegistry:
    """Discovers, validates, and resolves `AgentPluginSpec` entries in topological order."""

    def __init__(self) -> None:
        self._specs: dict[str, AgentPluginSpec] = {}

    def register(self, spec: AgentPluginSpec) -> None:
        self._specs[spec.name] = spec

    def get(self, name: str) -> AgentPluginSpec | None:
        return self._specs.get(name)

    def list_specs(self) -> list[AgentPluginSpec]:
        return list(self._specs.values())

    def names(self) -> list[str]:
        return list(self._specs.keys())

    def execution_order(self, subset: Iterable[str] | None = None) -> list[AgentPluginSpec]:
        """Return agents ordered so every `depends_on` prerequisite executes first."""
        selected = set(subset) if subset is not None else set(self._specs.keys())
        ordered: list[AgentPluginSpec] = []
        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(name: str) -> None:
            if name in visited or name not in selected:
                return
            if name in visiting:
                raise ValueError(f"Circular agent dependency detected involving '{name}'.")
            spec = self._specs.get(name)
            if spec is None:
                return
            visiting.add(name)
            for dep in spec.depends_on:
                visit(dep)
            visiting.remove(name)
            visited.add(name)
            ordered.append(spec)

        for name in sorted(selected):
            visit(name)
        return ordered

    def discover(self, *, enabled_only: Iterable[str] | None = None) -> list[AgentPluginSpec]:
        """Auto-discover every `agents.<name>` package exporting `AGENT_SPEC`."""
        agents_root = Path(__file__).resolve().parent
        allow = set(enabled_only) if enabled_only else None

        for mod_info in sorted(pkgutil.iter_modules([str(agents_root)]), key=lambda m: m.name):
            if not mod_info.ispkg or mod_info.name.startswith("_"):
                continue
            if allow is not None and mod_info.name not in allow:
                continue
            if not mod_info.name.isidentifier():
                logger.warning("Skipping non-package directory under agents/: %s", mod_info.name)
                continue
            module = importlib.import_module(f"agents.{mod_info.name}")
            spec = getattr(module, "AGENT_SPEC", None)
            if isinstance(spec, AgentPluginSpec):
                self.register(spec)
                logger.info("Registered agent plugin: %s (v%s)", spec.name, spec.version)
        return self.list_specs()


_default_registry = AgentRegistry()


def get_agent_registry(*, auto_discover: bool = True, enabled_only: Iterable[str] | None = None) -> AgentRegistry:
    """Return the shared AgentRegistry, discovering plugins on first access."""
    if auto_discover and not _default_registry.names():
        _default_registry.discover(enabled_only=enabled_only)
    return _default_registry
