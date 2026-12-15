"""Policy & Compliance Agent (AGT_POL_05)."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from crednexus.agents.core.base import BaseUnderwritingAgent, _hash_payload
from crednexus.agents.core.guardrails import default_agent_guardrails
from crednexus.agents.core.runtime import build_agno_specialist
from crednexus.agents.features.policy_compliance.prompts import (
    POLICY_AGENT_INSTRUCTIONS,
    POLICY_AGENT_NAME,
    POLICY_AGENT_ROLE,
)
from crednexus.agents.features.policy_compliance.schemas import PolicyComplianceOutput
from crednexus.agents.features.policy_compliance.tools import PolicyComplianceToolkit
from crednexus.modules.policy_compliance.application.services.policy_engine import evaluate_policies
from crednexus.shared.contracts.agent_contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)


class PolicyComplianceAgent(BaseUnderwritingAgent):
    agent_id = "AGT_POL_05"
    agent_name = "policy_agent"
    feature_name = "policy_compliance"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.toolkit = PolicyComplianceToolkit()
        self.agno_agent = build_agno_specialist(
            name=POLICY_AGENT_NAME,
            role=POLICY_AGENT_ROLE,
            instructions=POLICY_AGENT_INSTRUCTIONS,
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
        borrower = context["borrower"]
        kyc = context.get("kyc") or {}
        bureau = context.get("bureau") or {}
        udyam = context.get("udyam") or {}

        params: dict[str, Any] = {
            **blackboard.financial_metrics,
            "kyc_overall_status": kyc.get("kyc_overall_status"),
            "sanctions_screen_result": kyc.get("sanctions_screen_result"),
            "promoter_bureau_score": bureau.get("promoter_bureau_score"),
            "max_dpd_12m": bureau.get("max_dpd_12m"),
            "written_off_flag": bureau.get("written_off_flag"),
            "vintage_years": borrower.get("vintage_years"),
            "udyam_status": udyam.get("registration_status"),
            "requested_amount_inr": borrower.get("requested_amount_inr"),
            "risk_grade": blackboard.risk_assessment.get("risk_grade"),
        }
        evals = evaluate_policies(
            case_id=request.case_id,
            borrower_id=request.borrower_id,
            policies=context.get("policies", []),
            parameter_values=params,
        )
        blackboard.policy_evaluations = evals
        hard_stops = sum(1 for e in evals if e["result"] == "FAIL" and "Hard stop" in e["severity"])
        self.emit_a2a_message(
            blackboard,
            request,
            recipient_agent="loan_structuring_agent",
            message_type="POLICY_BREACH_ALERT" if hard_stops else "FINDING_REPORT",
            payload={"total": len(evals), "hard_stops": hard_stops},
        )
        ended_at = datetime.now(UTC)
        out = PolicyComplianceOutput(total=len(evals), hard_stops=hard_stops).model_dump()
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED,
            confidence=1.0 if evals else 0.30,
            output_payload=out,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider="deterministic_rules",
            model_name="policy-engine-v1",
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload({"count": len(evals)}),
        )
