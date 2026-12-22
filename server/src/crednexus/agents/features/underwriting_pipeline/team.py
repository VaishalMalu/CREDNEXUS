"""Agno Team assembly for CredNexus MSME Underwriting."""

from __future__ import annotations

from typing import Any

from crednexus.agents.core.runtime import build_agno_orchestrator_team
from crednexus.agents.features.underwriting_pipeline.schemas import PIPELINE_ORDER


def build_underwriting_team(agents: dict[str, Any]) -> Any | None:
    """Assemble the Agno ``Team`` across all 7 ordered underwriting specialists."""
    members = [getattr(agents[name], "agno_agent", None) for name in PIPELINE_ORDER if name in agents]
    return build_agno_orchestrator_team(
        members=members,
        name="CredNexusUnderwritingTeam",
        instructions=(
            "Coordinate specialist MSME underwriting agents over the shared blackboard "
            "and synthesize deterministic evidence without altering computed numbers."
        ),
    )
