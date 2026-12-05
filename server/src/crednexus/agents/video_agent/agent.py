"""Video Verification Agent (AGT_VIDEO_09)."""

from __future__ import annotations

import copy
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
            llm_router=self.llm_router,
        )

    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        started_at = datetime.now(UTC)
        t0 = time.perf_counter()

        consent_record = context.get("consent_record")
        if isinstance(consent_record, dict):
            has_consent = consent_record.get("granted") is True and bool(consent_record.get("captured_at"))
            consent_ts = consent_record.get("captured_at")
            consent_scope = consent_record.get("scope", "VIDEO_KYC")
        else:
            has_consent = context.get("consent_captured") is True
            consent_ts = context.get("consent_timestamp")
            consent_scope = context.get("consent_scope", "VIDEO_KYC")

        checklist = copy.deepcopy(get_default_checklist())
        for item in checklist:
            key = str(item.get("item_id") or item.get("id") or item.get("key") or "").lower()
            if "consent" in key:
                item["checked"] = has_consent

        checked_count = sum(1 for item in checklist if item.get("checked") is True)
        confidence = round(checked_count / len(checklist), 2) if (checklist and has_consent) else 0.25

        out = {
            "consent_captured": has_consent,
            "consent_timestamp": consent_ts,
            "consent_scope": consent_scope,
            "session_id": context.get("video_session_id"),
            "checklist": checklist,
            "review_status": "PENDING_HUMAN_REVIEW" if has_consent else "CONSENT_REQUIRED",
            "biometric_claim": False,
        }
        self.emit_a2a_message(
            blackboard,
            request,
            recipient_agent="orchestrator",
            message_type="FINDING_REPORT" if has_consent else "EVIDENCE_GAP",
            payload={
                "consent_captured": has_consent,
                "review_status": out["review_status"],
                "session_id": out["session_id"],
            },
        )
        ended_at = datetime.now(UTC)
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED,
            confidence=confidence,
            output_payload=out,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider="local_video_session",
            model_name="consent-checklist-v1",
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload(out),
        )
