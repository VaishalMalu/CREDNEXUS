"""Video Verification Agent (AGT_VIDEO_09)."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from crednexus.agents.agno_runtime import build_agno_specialist
from crednexus.agents.base import BaseUnderwritingAgent, _hash_payload
from crednexus.modules.video_verification.application.services.video_service import (
    get_default_checklist,
)
from crednexus.shared.contracts.agent_contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)


class VideoVerificationAgent(BaseUnderwritingAgent):
    agent_id = "AGT_VIDEO_09"
    agent_name = "video_agent"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.agno_agent = build_agno_specialist(
            name="VideoVerificationAgent",
            instructions="Manage consent-based video KYC checklists and route sessions to human Credit Officers for review.",
        )

    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        started_at = datetime.now(UTC)
        t0 = time.perf_counter()
        consent = bool(context.get("consent_captured", False))
        checklist = get_default_checklist()
        if consent:
            checklist[0]["checked"] = True
        out = {
            "consent_captured": consent,
            "checklist": checklist,
            "review_status": "PENDING_HUMAN_REVIEW" if consent else "CONSENT_REQUIRED",
            "biometric_claim": False,
        }
        self.emit_a2a_message(
            blackboard,
            request,
            recipient_agent="orchestrator",
            message_type="FINDING_REPORT" if consent else "EVIDENCE_GAP",
            payload={"consent_captured": consent, "review_status": out["review_status"]},
        )
        ended_at = datetime.now(UTC)
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED,
            confidence=1.0,
            output_payload=out,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider="local_video_session",
            model_name="consent-checklist-v1",
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload(out),
        )
