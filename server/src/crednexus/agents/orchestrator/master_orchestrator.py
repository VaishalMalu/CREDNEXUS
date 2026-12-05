"""Master Underwriting Orchestrator with A2A Messaging & Delta Recalculation Engine."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from crednexus.agents.agno_runtime import build_agno_orchestrator_team
from crednexus.agents.specialists import (
    CamGenerationAgent,
    CashFlowAnalysisAgent,
    CreditRiskAgent,
    DocumentIntelligenceAgent,
    FraudInvestigationAgent,
    LoanStructuringAgent,
    PolicyComplianceAgent,
)
from crednexus.shared.contracts.agent_contract import (
    A2AMessage,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)

# Ordered pipeline stages
PIPELINE_ORDER = [
    "document_agent",
    "cashflow_agent",
    "fraud_agent",
    "credit_risk_agent",
    "policy_agent",
    "loan_structuring_agent",
    "cam_agent",
]

# Dependency map for selective Delta Recalculation:
# Changing a specific evidence domain only re-runs affected downstream agents.
DELTA_AFFECTED_AGENTS: dict[str, set[str]] = {
    "all": set(PIPELINE_ORDER),
    "gst_reconciliation": {"cashflow_agent", "credit_risk_agent", "policy_agent", "loan_structuring_agent", "cam_agent"},
    "bank_statement_analysis": {"cashflow_agent", "fraud_agent", "credit_risk_agent", "policy_agent", "loan_structuring_agent", "cam_agent"},
    "financial_spreading": {"cashflow_agent", "credit_risk_agent", "policy_agent", "loan_structuring_agent", "cam_agent"},
    "credit_bureau_analysis": {"fraud_agent", "credit_risk_agent", "policy_agent", "loan_structuring_agent", "cam_agent"},
    "kyc_verification": {"policy_agent", "cam_agent"},
}


class MasterUnderwritingOrchestrator:
    """Controlled DAG orchestrator coordinating specialized agents over SharedCaseBlackboard."""

    def __init__(self) -> None:
        self.agents = {
            "document_agent": DocumentIntelligenceAgent(),
            "cashflow_agent": CashFlowAnalysisAgent(),
            "fraud_agent": FraudInvestigationAgent(),
            "credit_risk_agent": CreditRiskAgent(),
            "policy_agent": PolicyComplianceAgent(),
            "loan_structuring_agent": LoanStructuringAgent(),
            "cam_agent": CamGenerationAgent(),
        }
        self.agno_team = build_agno_orchestrator_team(
            [getattr(agent, "agno_agent", None) for agent in self.agents.values()]
        )

    def resolve_affected_agents(self, changed_modules: list[str] | None) -> set[str]:
        if not changed_modules:
            return set(PIPELINE_ORDER)
        affected: set[str] = set()
        for mod in changed_modules:
            affected |= DELTA_AFFECTED_AGENTS.get(mod, set(PIPELINE_ORDER))
        return affected

    async def run_case(
        self,
        *,
        case_id: str,
        borrower_id: str,
        context: dict[str, Any],
        existing_blackboard: SharedCaseBlackboard | None = None,
        changed_modules: list[str] | None = None,
        loop_no: int = 0,
        trigger: str = "initial_underwriting",
    ) -> SharedCaseBlackboard:
        correlation_id = f"CORR_{uuid.uuid4().hex[:10].upper()}"
        blackboard = existing_blackboard or SharedCaseBlackboard(
            case_id=case_id,
            borrower_id=borrower_id,
            correlation_id=correlation_id,
            loop_no=loop_no,
            borrower_profile=context["borrower"],
        )
        blackboard.loop_no = loop_no
        blackboard.correlation_id = correlation_id

        affected = self.resolve_affected_agents(changed_modules)

        for agent_name in PIPELINE_ORDER:
            if agent_name not in affected:
                now = datetime.now(UTC)
                blackboard.execution_history.append(
                    AgentExecutionResult(
                        agent_id=self.agents[agent_name].agent_id,
                        agent_name=agent_name,
                        case_id=case_id,
                        execution_id=f"SKIP_{uuid.uuid4().hex[:10].upper()}",
                        status=AgentExecutionStatus.SKIPPED_UNCHANGED,
                        output_payload={"reason": f"Unchanged during delta recalculation ({changed_modules})"},
                        started_at=now,
                        ended_at=now,
                        duration_ms=0,
                        model_provider="delta_engine",
                        model_name="skipped_unchanged",
                    )
                )
                continue

            blackboard.a2a_messages.append(
                A2AMessage(
                    message_id=f"MSG_{uuid.uuid4().hex[:10].upper()}",
                    correlation_id=correlation_id,
                    case_id=case_id,
                    sender_agent="orchestrator",
                    recipient_agent=agent_name,
                    message_type="DELTA_RECALC" if changed_modules else "INVESTIGATION_REQUEST",
                    payload={"loop_no": loop_no, "trigger": trigger},
                )
            )
            res = await self.agents[agent_name].run_with_contract(
                case_id=case_id,
                borrower_id=borrower_id,
                correlation_id=correlation_id,
                loop_no=loop_no,
                trigger=trigger,
                blackboard=blackboard,
                context=context,
            )
            blackboard.execution_history.append(res)

        return blackboard
