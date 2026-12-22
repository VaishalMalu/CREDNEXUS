"""CAM Generation Agent (AGT_CAM_07)."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from crednexus.agents.core.base import BaseUnderwritingAgent, _hash_payload
from crednexus.agents.core.guardrails import default_agent_guardrails
from crednexus.agents.core.runtime import build_agno_specialist, run_agno_specialist
from crednexus.agents.features.cam_generation.prompts import (
    CAM_AGENT_INSTRUCTIONS,
    CAM_AGENT_NAME,
    CAM_AGENT_ROLE,
    CAM_SYSTEM_PROMPT,
)
from crednexus.agents.features.cam_generation.schemas import CamGenerationOutput
from crednexus.agents.features.cam_generation.tools import CamGenerationToolkit
from crednexus.modules.cam_generation.application.services.cam_builder import build_cam_payload
from crednexus.shared.contracts.agent_contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)


class CamGenerationAgent(BaseUnderwritingAgent):
    agent_id = "AGT_CAM_07"
    agent_name = "cam_agent"
    feature_name = "cam_generation"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.toolkit = CamGenerationToolkit()
        self.agno_agent = build_agno_specialist(
            name=CAM_AGENT_NAME,
            role=CAM_AGENT_ROLE,
            instructions=CAM_AGENT_INSTRUCTIONS,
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
        dscr_val = blackboard.financial_metrics.get("dscr_bank_verified")
        dscr_text = f"{dscr_val}x" if dscr_val is not None else "N/A"
        det_narrative = (
            f"Underwriting appraisal for {borrower.get('business_name')} ({borrower.get('sector')}). "
            f"Risk Grade: {blackboard.risk_assessment.get('risk_grade')} "
            f"(Score: {blackboard.risk_assessment.get('risk_score')}/100). "
            f"Bank-verified DSCR: {dscr_text}. "
            f"Proposed structure: INR {float(blackboard.loan_proposal.get('recommended_amount_inr') or 0):,.2f} "
            f"for {blackboard.loan_proposal.get('recommended_tenure_months')} months."
        )
        llm_resp = await run_agno_specialist(
            self.agno_agent,
            system_prompt=CAM_SYSTEM_PROMPT,
            user_prompt=det_narrative,
            deterministic_summary=det_narrative,
            llm_router=self.llm_router,
        )
        cam = build_cam_payload(
            case_id=request.case_id,
            borrower=borrower,
            kyc=context.get("kyc"),
            bureau=context.get("bureau"),
            metrics=blackboard.financial_metrics,
            findings=[f.model_dump() for f in blackboard.fraud_findings],
            policy_evaluations=blackboard.policy_evaluations,
            risk_assessment=blackboard.risk_assessment,
            proposal=blackboard.loan_proposal,
            evidence_gaps=blackboard.evidence_gaps,
            narrative_summary=llm_resp.content,
        )
        blackboard.cam_summary = cam
        self.emit_a2a_message(
            blackboard,
            request,
            recipient_agent="orchestrator",
            message_type="CAM_READY",
            payload={"cam_id": cam["cam_id"], "ai_recommendation": cam["ai_recommendation"]},
        )
        ended_at = datetime.now(UTC)
        out = CamGenerationOutput(
            cam_id=cam["cam_id"],
            ai_recommendation=cam["ai_recommendation"],
        ).model_dump()
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED if llm_resp.fallback_level == "primary" else AgentExecutionStatus.FALLBACK_APPLIED,
            confidence=0.94,
            output_payload=out,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider=llm_resp.provider,
            model_name=llm_resp.model,
            fallback_level=llm_resp.fallback_level,
            tokens_in=llm_resp.tokens_in,
            tokens_out=llm_resp.tokens_out,
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload({"cam_id": cam["cam_id"]}),
        )
