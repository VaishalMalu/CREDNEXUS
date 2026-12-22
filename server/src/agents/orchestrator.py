"""Unified Agno Orchestrator coordinating all CredNexus agents via Team & Workflow."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from pydantic import BaseModel, Field

from agents.borrower_verification.video_agent import VideoVerificationAgent
from agents.borrower_verification.voice_agent import VoiceVerificationAgent
from agents.cam_generation.agent import CamGenerationAgent
from agents.cashflow_analysis.agent import CashFlowAnalysisAgent
from agents.core.contract import (
    A2AMessage,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)
from agents.core.runtime import (
    AGNO_AVAILABLE,
    build_agno_orchestrator_team,
    build_agno_workflow,
)
from agents.core.tool_registry import GLOBAL_TOOL_REGISTRY
from agents.credit_risk.agent import CreditRiskAgent
from agents.doc_verify import build_doc_verify_agent, verify_application
from agents.doc_verify.schemas import VerificationResult, VerifyApplicationRequest
from agents.document_intelligence.agent import DocumentIntelligenceAgent
from agents.fraud_investigation.agent import FraudInvestigationAgent
from agents.loan_structuring.agent import LoanStructuringAgent
from agents.policy_compliance.agent import PolicyComplianceAgent
from config import PlatformSettings

try:
    from agno.workflow import Step as AgnoStep  # type: ignore
except ImportError:
    AgnoStep = None  # type: ignore[assignment]

MAX_ORCHESTRATOR_HOPS = 12

PIPELINE_ORDER: list[str] = [
    "document_agent",
    "cashflow_agent",
    "fraud_agent",
    "credit_risk_agent",
    "policy_agent",
    "loan_structuring_agent",
    "cam_agent",
]

ALL_AGENT_NAMES: list[str] = [
    "doc_verify_agent",
    *PIPELINE_ORDER,
    "voice_agent",
    "video_agent",
]

# Dependency map for selective Delta Recalculation:
# Changing a specific evidence domain only re-runs affected downstream agents.
DELTA_AFFECTED_AGENTS: dict[str, set[str]] = {
    "all": set(PIPELINE_ORDER),
    "gst_reconciliation": {
        "cashflow_agent",
        "credit_risk_agent",
        "policy_agent",
        "loan_structuring_agent",
        "cam_agent",
    },
    "bank_statement_analysis": {
        "cashflow_agent",
        "fraud_agent",
        "credit_risk_agent",
        "policy_agent",
        "loan_structuring_agent",
        "cam_agent",
    },
    "financial_spreading": {
        "cashflow_agent",
        "credit_risk_agent",
        "policy_agent",
        "loan_structuring_agent",
        "cam_agent",
    },
    "credit_bureau_analysis": {
        "fraud_agent",
        "credit_risk_agent",
        "policy_agent",
        "loan_structuring_agent",
        "cam_agent",
    },
    "kyc_verification": {"policy_agent", "cam_agent"},
}


class UnderwritingRunConfig(BaseModel):
    case_id: str
    borrower_id: str
    changed_modules: list[str] = Field(default_factory=list)
    loop_no: int = 0
    trigger: str = "initial_underwriting"


def build_underwriting_team(agents: dict[str, Any]) -> Any | None:
    """Assemble a single Agno ``Team`` across all registered CredNexus agents."""
    members: list[Any] = []
    for name in ALL_AGENT_NAMES:
        member = agents.get(name)
        if member is None:
            continue
        agno_member = getattr(member, "agno_agent", member)
        if agno_member is not None:
            members.append(agno_member)
    return build_agno_orchestrator_team(
        members=members,
        name="CredNexusAgnoTeam",
        instructions=(
            "Coordinate all CredNexus specialist agents (document verification, underwriting, "
            "fraud, credit risk, policy compliance, loan structuring, CAM, voice, and video) "
            "over deterministic tools and shared case state without altering computed numbers."
        ),
    )


def build_underwriting_workflow(agents: dict[str, Any]) -> Any | None:
    """Build an Agno ``Workflow`` representing the 7 deterministic underwriting stages."""
    if not AGNO_AVAILABLE or AgnoStep is None:
        return None

    steps: list[Any] = []
    for agent_name in PIPELINE_ORDER:
        specialist = agents.get(agent_name)
        agno_agent = getattr(specialist, "agno_agent", None)
        if agno_agent is None:
            continue
        steps.append(
            AgnoStep(
                name=agent_name,
                agent=agno_agent,
                description=f"Execute {agent_name} stage in CredNexus underwriting pipeline.",
            )
        )
    if not steps:
        return None
    return build_agno_workflow(
        name="CredNexusUnderwritingWorkflow",
        description=(
            "7-stage MSME loan underwriting workflow with deterministic calculators and A2A contracts."
        ),
        steps=steps,
    )


class MasterUnderwritingOrchestrator:
    """Single Agno orchestrator coordinating all 10 CredNexus agents."""

    def __init__(self) -> None:
        # 7 ordered underwriting DAG agents
        self.agents: dict[str, Any] = {
            "document_agent": DocumentIntelligenceAgent(),
            "cashflow_agent": CashFlowAnalysisAgent(),
            "fraud_agent": FraudInvestigationAgent(),
            "credit_risk_agent": CreditRiskAgent(),
            "policy_agent": PolicyComplianceAgent(),
            "loan_structuring_agent": LoanStructuringAgent(),
            "cam_agent": CamGenerationAgent(),
        }
        # Borrower verification agents (Voice & Video PD)
        self.verification_agents: dict[str, Any] = {
            "voice_agent": VoiceVerificationAgent(),
            "video_agent": VideoVerificationAgent(),
        }
        # Document verification Agno agent
        self.doc_verify_agent = build_doc_verify_agent()

        # Unified registry of all 10 agents orchestrated via Agno Team
        self.all_agents: dict[str, Any] = {
            "doc_verify_agent": self.doc_verify_agent,
            **self.agents,
            **self.verification_agents,
        }
        self.agno_team = build_underwriting_team(self.all_agents)
        self.agno_workflow = build_underwriting_workflow(self.agents)
        self.tool_registry = GLOBAL_TOOL_REGISTRY

    def resolve_affected_agents(self, changed_modules: list[str] | None) -> set[str]:
        if not changed_modules:
            return set(PIPELINE_ORDER)
        affected: set[str] = set()
        for mod in changed_modules:
            affected |= DELTA_AFFECTED_AGENTS.get(mod, set(PIPELINE_ORDER))
        return affected

    async def run_doc_verify(
        self,
        request: VerifyApplicationRequest,
        *,
        store: Any,
        settings: PlatformSettings | None = None,
    ) -> VerificationResult:
        """Delegate document verification through the centralized Agno orchestrator."""
        return await verify_application(request, store=store, settings=settings)

    async def run_verification_agent(
        self,
        agent_name: str,
        *,
        case_id: str,
        borrower_id: str,
        context: dict[str, Any],
        blackboard: SharedCaseBlackboard | None = None,
        loop_no: int = 0,
        trigger: str = "verification",
    ) -> AgentExecutionResult:
        """Run a borrower verification agent (voice_agent or video_agent) under contract."""
        if agent_name not in self.verification_agents:
            raise KeyError(f"Unknown verification agent '{agent_name}'.")
        correlation_id = f"CORR_{uuid.uuid4().hex[:10].upper()}"
        bb = blackboard or SharedCaseBlackboard(
            case_id=case_id,
            borrower_id=borrower_id,
            correlation_id=correlation_id,
            loop_no=loop_no,
            borrower_profile=context.get("borrower", {}),
        )
        return await self.verification_agents[agent_name].run_with_contract(
            case_id=case_id,
            borrower_id=borrower_id,
            correlation_id=correlation_id,
            loop_no=loop_no,
            trigger=trigger,
            blackboard=bb,
            context=context,
        )

    async def run_agno_team(self, prompt: str) -> Any:
        """Dispatch a coordinated request directly to the unified Agno Team."""
        if self.agno_team is None:
            raise RuntimeError("Agno Team is unavailable; ensure agno is installed.")
        return await self.agno_team.arun(prompt)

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
                        output_payload={
                            "reason": f"Unchanged during delta recalculation ({changed_modules})"
                        },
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
            if agent_name == "loan_structuring_agent" and hops < MAX_ORCHESTRATOR_HOPS:
                rt_share = float(
                    blackboard.financial_metrics.get("roundtrip_share_detected") or 0.0
                )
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
                                "reason": (
                                    "Adversarial challenge: elevated round-trip share or "
                                    "GST-bank variance."
                                ),
                                "roundtrip_share_detected": rt_share,
                                "gst_vs_bank_mismatch_pct": gst_var,
                                "required_action": (
                                    "Attach mandatory covenant and apply 10% risk haircut."
                                ),
                            },
                        )
                    )
                    orig_amt = float(blackboard.loan_proposal.get("recommended_amount_inr") or 0.0)
                    revised_amt = max(100_000.0, round(orig_amt * 0.90, -3))
                    blackboard.loan_proposal["recommended_amount_inr"] = revised_amt
                    mitigations = list(blackboard.loan_proposal.get("risk_mitigations") or [])
                    mitigations.insert(
                        0,
                        "A2A OBJECTION COVENANT: 10% limit haircut & escrow/stock-audit "
                        "covenant applied due to fraud/GST variance.",
                    )
                    blackboard.loan_proposal["risk_mitigations"] = mitigations

        return blackboard


@lru_cache(maxsize=1)
def get_orchestrator() -> MasterUnderwritingOrchestrator:
    """Return cached singleton MasterUnderwritingOrchestrator."""
    return MasterUnderwritingOrchestrator()


__all__ = [
    "ALL_AGENT_NAMES",
    "DELTA_AFFECTED_AGENTS",
    "MAX_ORCHESTRATOR_HOPS",
    "PIPELINE_ORDER",
    "MasterUnderwritingOrchestrator",
    "UnderwritingRunConfig",
    "build_underwriting_team",
    "build_underwriting_workflow",
    "get_orchestrator",
]
