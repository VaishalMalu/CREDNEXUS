"""Cash-Flow Analysis Agent (`AGT_CASH_02`): initialization and public entry points."""

from __future__ import annotations

from typing import Any

from agno.agent import Agent

from agents.cashflow_analysis.prompts import (
    CASHFLOW_AGENT_INSTRUCTIONS,
    CASHFLOW_AGENT_NAME,
    CASHFLOW_AGENT_ROLE,
)
from agents.cashflow_analysis.rules import (
    DEFAULT_OCR_CONFIDENCE_THRESHOLD,
    get_default_rules,
    load_rules,
)
from agents.cashflow_analysis.schemas import CashFlowNarrativeReport
from agents.cashflow_analysis.steps.deterministic import compute_verified_case_financials
from agents.cashflow_analysis.tools import CashFlowToolkit
from agents.cashflow_analysis.workflow import run_cashflow_workflow
from config import PlatformSettings
from infrastructure.security import default_agent_guardrails
from orchestration.base import BaseUnderwritingAgent
from orchestration.contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    SharedCaseBlackboard,
)
from orchestration.models import build_agno_model, resolve_platform_settings


def build_cashflow_agent(
    settings: PlatformSettings | None = None,
    *,
    model: Any | None = None,
) -> Agent:
    """Build the native Agno ``Agent`` for Cash-Flow Analysis."""
    cfg = resolve_platform_settings(settings)
    if model is None:
        model, _, _ = build_agno_model(cfg)
    return Agent(
        name=CASHFLOW_AGENT_NAME,
        role=CASHFLOW_AGENT_ROLE,
        model=model,
        tools=[CashFlowToolkit()],
        instructions=CASHFLOW_AGENT_INSTRUCTIONS,
        pre_hooks=default_agent_guardrails(raise_on_injection=False),
        output_schema=CashFlowNarrativeReport,
        markdown=False,
        telemetry=False,
    )


class CashFlowAnalysisAgent(BaseUnderwritingAgent):
    """Standardized BaseUnderwritingAgent adapter for the Cash-Flow Analysis workflow."""

    agent_id = "AGT_CASH_02"
    agent_name = "cashflow_agent"
    feature_name = "cashflow_analysis"

    def __init__(
        self,
        *args: Any,
        ocr_confidence_threshold: float = DEFAULT_OCR_CONFIDENCE_THRESHOLD,
        settings: PlatformSettings | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.ocr_confidence_threshold = float(ocr_confidence_threshold)
        self.settings = settings
        self.toolkit = CashFlowToolkit()
        self.agno_agent = build_cashflow_agent(self.settings)

    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        return await run_cashflow_workflow(
            request=request,
            blackboard=blackboard,
            context=context,
            agent=self,
            settings=self.settings,
            ocr_confidence_threshold=self.ocr_confidence_threshold,
        )


__all__ = [
    "CashFlowAnalysisAgent",
    "build_cashflow_agent",
    "compute_verified_case_financials",
    "get_default_rules",
    "load_rules",
    "run_cashflow_workflow",
]
