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
from crednexus.agents.tool_registry import GLOBAL_TOOL_REGISTRY
from crednexus.shared.contracts.agent_contract import (
    A2AMessage,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)

MAX_ORCHESTRATOR_HOPS = 12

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
        self.tool_registry = GLOBAL_TOOL_REGISTRY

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
        hops = 0

        for agent_name in PIPELINE_ORDER:
            if hops >= MAX_ORCHESTRATOR_HOPS:
                break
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

            hops += 1
            blackboard.a2a_messages.append(
                A2AMessage(
                    message_id=f"MSG_{uuid.uuid4().hex[:10].upper()}",
                    correlation_id=correlation_id,
                    case_id=case_id,
                    sender_agent="orchestrator",
                    recipient_agent=agent_name,
                    message_type="DELTA_RECALC" if changed_modules else "INVESTIGATION_REQUEST",
                    payload={"loop_no": loop_no, "trigger": trigger, "hop": hops},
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

            # Dynamic Adversarial A2A Objection Loop:
            # If Loan Structuring finishes while Fraud/Risk flagged high round-tripping
            # or GST-vs-Bank variance > 25%, Fraud/Risk posts an OBJECTION and forces
            # Loan Structuring to attach a mandatory covenant & haircut before CAM runs.
            if agent_name == "loan_structuring_agent" and hops < MAX_ORCHESTRATOR_HOPS:
                rt_share = float(blackboard.financial_metrics.get("roundtrip_share_detected") or 0.0)
                gst_var = float(blackboard.financial_metrics.get("gst_vs_bank_mismatch_pct") or 0.0)
                if (rt_share >= 0.15 or gst_var > 0.25) and blackboard.loan_proposal:
                    blackboard.a2a_messages.append(
                        A2AMessage(
                            message_id=f"MSG_{uuid.uuid4().hex[:10].upper()}",
                            correlation_id=correlation_id,
                            case_id=case_id,
                            sender_agent="fraud_agent",
                            recipient_agent="loan_structuring_agent",
                            message_type="OBJECTION",
                            payload={
                                "reason": "Adversarial challenge: elevated round-trip share or GST-bank variance.",
                                "roundtrip_share_detected": rt_share,
                                "gst_vs_bank_mismatch_pct": gst_var,
                                "required_action": "Attach mandatory covenant and apply 10% risk haircut.",
                            },
                        )
                    )
                    orig_amt = float(blackboard.loan_proposal.get("recommended_amount_inr") or 0.0)
                    revised_amt = max(100_000.0, round(orig_amt * 0.90, -3))
                    blackboard.loan_proposal["recommended_amount_inr"] = revised_amt
                    mitigations = list(blackboard.loan_proposal.get("risk_mitigations") or [])
                    mitigations.insert(
                        0,
                        "A2A OBJECTION COVENANT: 10% limit haircut & escrow/stock-audit covenant applied due to fraud/GST variance.",
                    )
                    blackboard.loan_proposal["risk_mitigations"] = mitigations

        return blackboard
