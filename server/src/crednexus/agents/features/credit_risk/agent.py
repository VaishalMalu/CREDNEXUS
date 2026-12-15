"""Credit Risk Assessment Agent (AGT_RISK_04)."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from crednexus.agents.core.base import BaseUnderwritingAgent, _hash_payload
from crednexus.agents.core.guardrails import default_agent_guardrails
from crednexus.agents.core.runtime import build_agno_specialist
from crednexus.agents.features.credit_risk.prompts import (
    CREDIT_RISK_AGENT_INSTRUCTIONS,
    CREDIT_RISK_AGENT_NAME,
    CREDIT_RISK_AGENT_ROLE,
)
from crednexus.agents.features.credit_risk.tools import CreditRiskToolkit
from crednexus.modules.credit_risk.application.services.classical_scorers import score_thin_file_pd
from crednexus.modules.credit_risk.application.services.risk_engine import assess_credit_risk
from crednexus.shared.contracts.agent_contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)


class CreditRiskAgent(BaseUnderwritingAgent):
    agent_id = "AGT_RISK_04"
    agent_name = "credit_risk_agent"
    feature_name = "credit_risk"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.toolkit = CreditRiskToolkit()
        self.agno_agent = build_agno_specialist(
            name=CREDIT_RISK_AGENT_NAME,
            role=CREDIT_RISK_AGENT_ROLE,
            instructions=CREDIT_RISK_AGENT_INSTRUCTIONS,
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
        risk = assess_credit_risk(
            borrower=context["borrower"],
            bureau=context.get("bureau"),
            metrics=blackboard.financial_metrics,
            fraud_summary={"roundtrip_share_detected": blackboard.financial_metrics.get("roundtrip_share_detected", 0.0)},
            sector_benchmark=context.get("sector_benchmark"),
        )
        pd_model = score_thin_file_pd(
            metrics=blackboard.financial_metrics,
            borrower=context["borrower"],
            bureau=context.get("bureau"),
        )
        risk.update(pd_model)
        blackboard.risk_assessment = risk
        self.emit_a2a_message(
            blackboard,
            request,
            recipient_agent="policy_agent",
            message_type="FINDING_REPORT",
            payload={"risk_grade": risk.get("risk_grade"), "risk_score": risk.get("risk_score")},
        )
        ended_at = datetime.now(UTC)
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED,
            confidence=0.90,
            output_payload=risk,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider="deterministic_scoring",
            model_name="risk-scorecard-v1",
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload(risk),
        )
