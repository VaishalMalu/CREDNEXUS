"""Agno Agent Runtime Adapter for CredNexus.

Wraps agno.agent.Agent with Ollama (gpt-oss:120b) when the primary model
runtime is reachable, and preserves deterministic fallback telemetry when offline.
"""

from __future__ import annotations

from typing import Any

from crednexus.shared.config import get_settings

try:
    from agno.agent import Agent as AgnoAgent  # type: ignore

    AGNO_AVAILABLE = True
except Exception:
    AgnoAgent = None
    AGNO_AVAILABLE = False

try:
    from agno.models.ollama import Ollama as AgnoOllama  # type: ignore
except Exception:
    AgnoOllama = None


def build_agno_specialist(name: str, instructions: str) -> Any | None:
    """Instantiate an Agno Agent configured for Ollama gpt-oss:120b."""
    if not AGNO_AVAILABLE or AgnoAgent is None:
        return None
    settings = get_settings()
    model = AgnoOllama(id=settings.llm_primary_model, host=settings.ollama_base_url) if AgnoOllama else None
    return AgnoAgent(
        name=name,
        model=model,
        instructions=instructions,
        markdown=False,
    )
