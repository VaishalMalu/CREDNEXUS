"""Backward-compatible shim re-exporting the core Agno runtime adapter."""

from crednexus.agents.core.runtime import (
    AGNO_AVAILABLE,
    CredNexusAgnoModel,
    build_agno_orchestrator_team,
    build_agno_specialist,
    build_agno_workflow,
    run_agno_specialist,
)

__all__ = [
    "AGNO_AVAILABLE",
    "CredNexusAgnoModel",
    "build_agno_orchestrator_team",
    "build_agno_specialist",
    "build_agno_workflow",
    "run_agno_specialist",
]
