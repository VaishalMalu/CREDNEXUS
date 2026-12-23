"""Shared orchestration layer: contracts, base agent, models, tools, protocols, orchestrator."""

from typing import Any

from orchestration.base import BaseUnderwritingAgent, hash_payload
from orchestration.contract import (
    A2AMessage,
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    AgentFindingDTO,
    FindingSeverity,
    SharedCaseBlackboard,
)
from orchestration.lifecycle import (
    ReasoningRunResult,
    build_four_stage_workflow,
    coerce_structured_report,
    run_conditional_reasoning,
    scan_text_fields_for_injection,
)
from orchestration.memory import build_historical_memory_context
from orchestration.models import (
    AGNO_AVAILABLE,
    CredNexusAgnoModel,
    DeterministicFallbackModel,
    build_agno_model,
    build_agno_orchestrator_team,
    build_agno_specialist,
    build_agno_workflow,
    resolve_platform_settings,
)
from orchestration.tool_registry import (
    GLOBAL_TOOL_REGISTRY,
    AgnoToolkit,
    DeterministicToolRegistry,
    RegisteredTool,
)

_ORCHESTRATOR_EXPORTS = frozenset(
    {
        "ALL_AGENT_NAMES",
        "DELTA_AFFECTED_AGENTS",
        "MAX_ORCHESTRATOR_HOPS",
        "PIPELINE_ORDER",
        "MasterUnderwritingOrchestrator",
        "UnderwritingRunConfig",
        "build_underwriting_team",
        "build_underwriting_workflow",
        "get_orchestrator",
    }
)


def __getattr__(name: str) -> Any:
    """Lazily expose orchestrator symbols to avoid circular imports with specialist agents."""
    if name in _ORCHESTRATOR_EXPORTS:
        from orchestration import orchestrator

        return getattr(orchestrator, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "AGNO_AVAILABLE",
    "ALL_AGENT_NAMES",
    "DELTA_AFFECTED_AGENTS",
    "GLOBAL_TOOL_REGISTRY",
    "MAX_ORCHESTRATOR_HOPS",
    "PIPELINE_ORDER",
    "A2AMessage",
    "AgentExecutionRequest",
    "AgentExecutionResult",
    "AgentExecutionStatus",
    "AgentFindingDTO",
    "AgnoToolkit",
    "BaseUnderwritingAgent",
    "CredNexusAgnoModel",
    "DeterministicFallbackModel",
    "DeterministicToolRegistry",
    "FindingSeverity",
    "MasterUnderwritingOrchestrator",
    "ReasoningRunResult",
    "RegisteredTool",
    "SharedCaseBlackboard",
    "UnderwritingRunConfig",
    "build_agno_model",
    "build_agno_orchestrator_team",
    "build_agno_specialist",
    "build_agno_workflow",
    "build_four_stage_workflow",
    "build_historical_memory_context",
    "build_underwriting_team",
    "build_underwriting_workflow",
    "coerce_structured_report",
    "get_orchestrator",
    "hash_payload",
    "resolve_platform_settings",
    "run_conditional_reasoning",
    "scan_text_fields_for_injection",
]
