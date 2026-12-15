"""Loan Structuring Agent (AGT_STR_06)."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from crednexus.agents.core.base import BaseUnderwritingAgent, _hash_payload
from crednexus.agents.core.guardrails import default_agent_guardrails
from crednexus.agents.core.runtime import build_agno_specialist
from crednexus.agents.features.loan_structuring.prompts import (
    LOAN_STRUCTURING_AGENT_INSTRUCTIONS,
    LOAN_STRUCTURING_AGENT_NAME,
    LOAN_STRUCTURING_AGENT_ROLE,
)
from crednexus.agents.features.loan_structuring.tools import LoanStructuringToolkit
from crednexus.modules.loan_structuring.application.services.structuring_engine import (
    propose_loan_structure,
)
from crednexus.shared.contracts.agent_contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)


class LoanStructuringAgent(BaseUnderwritingAgent):
    agent_id = "AGT_STR_06"
    agent_name = "loan_structuring_agent"
    feature_name = "loan_structuring"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.toolkit = LoanStructuringToolkit()
        self.agno_agent = build_agno_specialist(
            name=LOAN_STRUCTURING_AGENT_NAME,
            role=LOAN_STRUCTURING_AGENT_ROLE,
            instructions=LOAN_STRUCTURING_AGENT_INSTRUCTIONS,
            llm_router=self.llm_router,
            tools=[self.toolkit],
            pre_hooks=default_agent_guardrails(),
        )

    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        started_at = datetime.now(UTC)
        t0 = time.perf_counter()
        proposal = propose_loan_structure(
            case_id=request.case_id,
            borrower=context["borrower"],
            metrics=blackboard.financial_metrics,
            risk_assessment=blackboard.risk_assessment,
            policy_evaluations=blackboard.policy_evaluations,
        )
        blackboard.loan_proposal = proposal
        self.emit_a2a_message(
            blackboard,
            request,
            recipient_agent="cam_agent",
            message_type="PROPOSAL_READY",
            payload={
                "proposal_id": proposal.get("proposal_id"),
                "recommended_amount_inr": proposal.get("recommended_amount_inr"),
            },
        )
        ended_at = datetime.now(UTC)
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED,
            confidence=0.93,
            output_payload=proposal,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider="deterministic_pricing",
            model_name="loan-structurer-v1",
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload(proposal),
        )
