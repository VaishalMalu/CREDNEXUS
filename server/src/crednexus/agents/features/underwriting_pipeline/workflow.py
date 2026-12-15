"""Agno Workflow definition for the 7-stage CredNexus Underwriting Pipeline."""

from __future__ import annotations

from typing import Any

from crednexus.agents.core.runtime import AGNO_AVAILABLE, build_agno_workflow
from crednexus.agents.features.underwriting_pipeline.schemas import PIPELINE_ORDER

try:
    from agno.workflow import Step as AgnoStep  # type: ignore
except ImportError:
    AgnoStep = None  # type: ignore[assignment]


def build_underwriting_workflow(agents: dict[str, Any]) -> Any | None:
    """Build an Agno ``Workflow`` representing the 7 deterministic underwriting stages."""
    if not AGNO_AVAILABLE or AgnoStep is None:
        return None

    steps: list[Any] = []
    for agent_name in PIPELINE_ORDER:
        specialist = agents.get(agent_name)
        agno_agent = getattr(specialist, "agno_agent", None)
        if agno_agent is None:
            continue
        steps.append(
            AgnoStep(
                name=agent_name,
                agent=agno_agent,
                description=f"Execute {agent_name} stage in CredNexus underwriting pipeline.",
            )
        )
    if not steps:
        return None
    return build_agno_workflow(
        name="CredNexusUnderwritingWorkflow",
        description="7-stage MSME loan underwriting workflow with deterministic calculators and A2A contracts.",
        steps=steps,
    )
