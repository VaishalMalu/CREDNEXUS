"""Voice Verification Agent (AGT_VOICE_08)."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from crednexus.agents.core.base import BaseUnderwritingAgent, _hash_payload
from crednexus.agents.core.guardrails import default_agent_guardrails
from crednexus.agents.core.runtime import build_agno_specialist
from crednexus.agents.features.borrower_verification.prompts import (
    VOICE_AGENT_INSTRUCTIONS,
    VOICE_AGENT_NAME,
    VOICE_AGENT_ROLE,
)
from crednexus.agents.features.borrower_verification.tools import BorrowerVerificationToolkit
from crednexus.modules.voice_verification.application.services.voice_service import (
    generate_voice_assistant_reply,
)
from crednexus.shared.contracts.agent_contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)


class VoiceVerificationAgent(BaseUnderwritingAgent):
    agent_id = "AGT_VOICE_08"
    agent_name = "voice_agent"
    feature_name = "borrower_verification"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.toolkit = BorrowerVerificationToolkit()
        self.agno_agent = build_agno_specialist(
            name=VOICE_AGENT_NAME,
            role=VOICE_AGENT_ROLE,
            instructions=VOICE_AGENT_INSTRUCTIONS,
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
        lang = str(context.get("language", "en"))
        msg = str(context.get("borrower_message", "Please share my application status"))
        pending_gaps = [
            str(g.get("required_evidence", ""))
            for g in context.get("evidence_gaps", [])
            if str(g.get("status", "OPEN")) in ("OPEN", "REQUESTED")
        ]
        reply = generate_voice_assistant_reply(
            language=lang,
            borrower_message=msg,
            pending_gaps=pending_gaps,
            application_status=str(context.get("application_status", "UNDER_INVESTIGATION")),
        )
        self.emit_a2a_message(
            blackboard,
            request,
            recipient_agent="orchestrator",
            message_type="FINDING_REPORT",
            payload={"language": lang, "intent": reply.get("intent")},
        )
        ended_at = datetime.now(UTC)
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED,
            confidence=0.90,
            output_payload=reply,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider=reply["adapter_mode"],
            model_name=reply["tts_provider"],
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload(reply),
        )
