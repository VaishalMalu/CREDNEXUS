"""Fraud Investigation Agent (AGT_FRAUD_03)."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from crednexus.agents.core.base import BaseUnderwritingAgent, _hash_payload
from crednexus.agents.core.guardrails import default_agent_guardrails
from crednexus.agents.core.runtime import build_agno_specialist
from crednexus.agents.features.fraud_investigation.prompts import (
    FRAUD_AGENT_INSTRUCTIONS,
    FRAUD_AGENT_NAME,
    FRAUD_AGENT_ROLE,
)
from crednexus.agents.features.fraud_investigation.schemas import FraudInvestigationOutput
from crednexus.agents.features.fraud_investigation.tools import FraudInvestigationToolkit
from crednexus.modules.fraud_investigation.application.services.fraud_detector import (
    investigate_transactions,
)
from crednexus.shared.contracts.agent_contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)


class FraudInvestigationAgent(BaseUnderwritingAgent):
    agent_id = "AGT_FRAUD_03"
    agent_name = "fraud_agent"
    feature_name = "fraud_investigation"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.toolkit = FraudInvestigationToolkit()
        self.agno_agent = build_agno_specialist(
            name=FRAUD_AGENT_NAME,
            role=FRAUD_AGENT_ROLE,
            instructions=FRAUD_AGENT_INSTRUCTIONS,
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
        fraud_res = investigate_transactions(
            case_id=request.case_id,
            transactions=context.get("transactions", []),
            metrics=blackboard.financial_metrics,
        )
        blackboard.financial_metrics["roundtrip_share_detected"] = fraud_res["roundtrip_share_detected"]
        blackboard.fraud_findings = fraud_res["findings"]
        context["transaction_relationships"] = fraud_res["relationships"]
        self.emit_a2a_message(
            blackboard,
            request,
            recipient_agent="credit_risk_agent",
            message_type="FINDING_REPORT",
            payload={
                "roundtrip_share_detected": fraud_res["roundtrip_share_detected"],
                "findings_count": len(fraud_res["findings"]),
            },
        )

        ended_at = datetime.now(UTC)
        out = FraudInvestigationOutput(
            roundtrip_share_detected=fraud_res["roundtrip_share_detected"],
            relationships_count=len(fraud_res["relationships"]),
        ).model_dump()
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED,
            confidence=0.88 if context.get("transactions") else 0.25,
            findings=fraud_res["findings"],
            output_payload=out,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider="deterministic_graph",
            model_name="txn-graph-detector-v1",
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload({"rt": fraud_res["roundtrip_share_detected"]}),
        )
