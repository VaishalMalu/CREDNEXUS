"""Central multi-agent registry package (`src/agents/<agent_name>/`)."""

from agents.registry import AgentRegistry, get_agent_registry

__all__ = ["AgentRegistry", "get_agent_registry"]
