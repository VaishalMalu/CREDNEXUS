"""Unified Agno Orchestrator coordinating CredNexus specialist agents."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

from agents.cashflow_analysis import CashFlowAnalysisAgent
from agents.doc_verify import DocVerifyAgent, verify_application
from agents.doc_verify.schemas import (
    ApplicationContext,
    VerificationResult,
    VerifyApplicationRequest,
)
from config import PlatformSettings
from orchestration.contract import (
    A2AMessage,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)
from orchestration.models import (
    AGNO_AVAILABLE,
    build_agno_orchestrator_team,
    build_agno_workflow,
)
from orchestration.tool_registry import GLOBAL_TOOL_REGISTRY

try:
    from agno.workflow import Step as AgnoStep  # type: ignore
except ImportError:
    AgnoStep = None  # type: ignore[assignment]

MAX_ORCHESTRATOR_HOPS = 12

PIPELINE_ORDER: list[str] = [
    "doc_verify_agent",
    "cashflow_agent",
]

ALL_AGENT_NAMES: list[str] = list(PIPELINE_ORDER)

DELTA_AFFECTED_AGENTS: dict[str, set[str]] = {
    "all": set(PIPELINE_ORDER),
    "documents": {"doc_verify_agent", "cashflow_agent"},
    "gst_reconciliation": {"cashflow_agent"},
    "bank_statement_analysis": {"cashflow_agent"},
    "financial_spreading": {"cashflow_agent"},
}


class UnderwritingRunConfig(BaseModel):
    case_id: str
    borrower_id: str
    changed_modules: list[str] = Field(default_factory=list)
    loop_no: int = 0
    trigger: str = "initial_underwriting"


def build_underwriting_team(agents: dict[str, Any]) -> Any | None:
    """Assemble a single Agno ``Team`` across all registered CredNexus specialist agents."""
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
            "Coordinate all registered CredNexus specialist agents over deterministic tools "
            "and shared case state without altering computed numbers."
        ),
    )


def build_underwriting_workflow(agents: dict[str, Any]) -> Any | None:
    """Build an Agno ``Workflow`` across the active pipeline agents."""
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
        description="MSME loan underwriting workflow with deterministic calculators and Agno agents.",
        steps=steps,
    )


class MasterUnderwritingOrchestrator:
    """Single Agno orchestrator coordinating all active CredNexus specialist agents."""

    def __init__(self) -> None:
        self.doc_verify_agent = DocVerifyAgent()
        self.cashflow_agent = CashFlowAnalysisAgent()
        self.agents: dict[str, Any] = {
            "doc_verify_agent": self.doc_verify_agent,
            "cashflow_agent": self.cashflow_agent,
        }
        self.all_agents: dict[str, Any] = dict(self.agents)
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
        """Delegate document verification through the centralized orchestrator."""
        return await verify_application(request, store=store, settings=settings)

    async def run_agno_team(self, prompt: str) -> Any:
        """Dispatch a coordinated request directly to the unified Agno Team."""
        if self.agno_team is None:
            raise RuntimeError("Agno Team is unavailable; ensure agno is installed.")
        return await self.agno_team.arun(prompt)

    def _record_skipped(
        self,
        blackboard: SharedCaseBlackboard,
        *,
        agent_name: str,
        case_id: str,
        reason: str,
        extra_payload: dict[str, Any] | None = None,
    ) -> None:
        now = datetime.now(UTC)
        payload: dict[str, Any] = {"reason": reason}
        if extra_payload:
            payload.update(extra_payload)
        blackboard.execution_history.append(
            AgentExecutionResult(
                agent_id=self.agents[agent_name].agent_id,
                agent_name=agent_name,
                case_id=case_id,
                execution_id=f"SKIP_{uuid.uuid4().hex[:10].upper()}",
                status=AgentExecutionStatus.SKIPPED_UNCHANGED,
                output_payload=payload,
                started_at=now,
                ended_at=now,
                duration_ms=0,
                model_provider="delta_engine",
                model_name="skipped_unchanged",
            )
        )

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
        enforce_doc_verify_gate: bool = True,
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

        # Seed any pre-computed doc_verify result into the blackboard for readiness gating.
        pre_result = context.get("doc_verify_result")
        if isinstance(pre_result, VerificationResult):
            blackboard.extracted_fields["doc_verify_result"] = pre_result.model_dump(mode="json")
            blackboard.extracted_fields["doc_verify_handoff"] = (
                pre_result.handoff_payload.model_dump(mode="json")
            )
            blackboard.extracted_fields["financial_analysis_ready"] = (
                pre_result.financial_analysis_ready
            )
        elif isinstance(pre_result, dict) and "financial_analysis_ready" in pre_result:
            blackboard.extracted_fields["doc_verify_result"] = pre_result
            blackboard.extracted_fields["financial_analysis_ready"] = bool(
                pre_result["financial_analysis_ready"]
            )

        affected = self.resolve_affected_agents(changed_modules)
        hops = 0
        logger.info(
            "[orchestrator] start case_id=%s corr_id=%s trigger=%s loop=%d affected=%s gate=%s",
            case_id,
            correlation_id,
            trigger,
            loop_no,
            sorted(affected),
            enforce_doc_verify_gate,
        )

        for agent_name in PIPELINE_ORDER:
            if hops >= MAX_ORCHESTRATOR_HOPS:
                logger.warning("[orchestrator] max_hops=%d reached case_id=%s", MAX_ORCHESTRATOR_HOPS, case_id)
                break

            if agent_name not in affected:
                reason = f"Unchanged during delta recalculation ({changed_modules})"
                logger.info("[orchestrator] skip agent=%s case_id=%s reason=%s", agent_name, case_id, reason)
                self._record_skipped(
                    blackboard,
                    agent_name=agent_name,
                    case_id=case_id,
                    reason=reason,
                )
                continue

            if agent_name == "doc_verify_agent":
                has_doc_verify_input = isinstance(
                    context.get("doc_verify_context"), ApplicationContext
                ) or context.get("doc_verify_store") is not None
                if not has_doc_verify_input:
                    logger.info(
                        "[orchestrator] skip agent=%s case_id=%s reason=no_doc_verify_snapshot",
                        agent_name,
                        case_id,
                    )
                    self._record_skipped(
                        blackboard,
                        agent_name=agent_name,
                        case_id=case_id,
                        reason="No document verification snapshot supplied",
                    )
                    continue

            if (
                agent_name == "cashflow_agent"
                and enforce_doc_verify_gate
                and blackboard.extracted_fields.get("financial_analysis_ready") is False
            ):
                doc_res = blackboard.extracted_fields.get("doc_verify_result") or {}
                gate_reason = str(
                    doc_res.get("readiness_reason")
                    or "Document verification gate blocked financial analysis."
                )
                logger.info(
                    "[orchestrator] gate_blocked agent=%s blocked_by=doc_verify_agent case_id=%s reason=%s",
                    agent_name,
                    case_id,
                    gate_reason,
                )
                blackboard.a2a_messages.append(
                    A2AMessage(
                        message_id=f"MSG_{uuid.uuid4().hex[:10].upper()}",
                        correlation_id=correlation_id,
                        case_id=case_id,
                        sender_agent="orchestrator",
                        recipient_agent=agent_name,
                        message_type="READINESS_GATE_BLOCKED",
                        payload={
                            "blocked_by": "doc_verify_agent",
                            "readiness_reason": gate_reason,
                        },
                    )
                )
                self._record_skipped(
                    blackboard,
                    agent_name=agent_name,
                    case_id=case_id,
                    reason=gate_reason,
                    extra_payload={"blocked_by": "doc_verify_agent"},
                )
                continue

            hops += 1
            msg_type = "DELTA_RECALC" if changed_modules else "INVESTIGATION_REQUEST"
            logger.info(
                "[orchestrator] dispatch hop=%d agent=%s case_id=%s msg_type=%s",
                hops,
                agent_name,
                case_id,
                msg_type,
            )
            blackboard.a2a_messages.append(
                A2AMessage(
                    message_id=f"MSG_{uuid.uuid4().hex[:10].upper()}",
                    correlation_id=correlation_id,
                    case_id=case_id,
                    sender_agent="orchestrator",
                    recipient_agent=agent_name,
                    message_type=msg_type,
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
            logger.info(
                "[orchestrator] finished agent=%s case_id=%s status=%s duration_ms=%d findings=%d model=%s/%s",
                agent_name,
                case_id,
                res.status.value,
                res.duration_ms,
                len(res.findings),
                res.model_provider,
                res.model_name,
            )

        logger.info(
            "[orchestrator] complete case_id=%s corr_id=%s steps=%d a2a_messages=%d",
            case_id,
            correlation_id,
            len(blackboard.execution_history),
            len(blackboard.a2a_messages),
        )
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
