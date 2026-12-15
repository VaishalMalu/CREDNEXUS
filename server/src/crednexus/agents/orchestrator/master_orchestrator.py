"""Backward-compatible shim re-exporting the underwriting pipeline orchestrator."""

from crednexus.agents.features.underwriting_pipeline import (
    DELTA_AFFECTED_AGENTS,
    MAX_ORCHESTRATOR_HOPS,
    PIPELINE_ORDER,
    MasterUnderwritingOrchestrator,
)

__all__ = [
    "DELTA_AFFECTED_AGENTS",
    "MAX_ORCHESTRATOR_HOPS",
    "PIPELINE_ORDER",
    "MasterUnderwritingOrchestrator",
]
