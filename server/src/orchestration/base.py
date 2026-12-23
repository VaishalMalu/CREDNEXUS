"""Base A2A-compatible Agent abstraction for CredNexus specialist agents."""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from typing import Any

from infrastructure.llm.provider import LLMProviderRouter
from orchestration.contract import (
    A2AMessage,
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)


def hash_payload(payload: Any) -> str:
    """Compute a compact SHA-256 hash of a JSON-serializable payload."""
    raw = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


# Backwards-compatible internal alias
_hash_payload = hash_payload


class BaseUnderwritingAgent(ABC):
    """Base contract for every Agno-backed CredNexus specialist agent."""

    agent_id: str
    agent_name: str
    feature_name: str = "general"

    def __init__(self, llm_router: LLMProviderRouter | None = None) -> None:
        self.llm_router = llm_router or LLMProviderRouter()

    def emit_a2a_message(
        self,
        blackboard: SharedCaseBlackboard,
        request: AgentExecutionRequest,
        *,
        recipient_agent: str,
        message_type: str,
        payload: dict[str, Any] | None = None,
    ) -> A2AMessage:
        """Append a typed A2A message from this specialist onto the shared blackboard."""
        msg = A2AMessage(
            message_id=f"MSG_{uuid.uuid4().hex[:10].upper()}",
            correlation_id=request.correlation_id,
            case_id=request.case_id,
            sender_agent=self.agent_name,
            recipient_agent=recipient_agent,
            message_type=message_type,
            payload=payload or {},
        )
        blackboard.a2a_messages.append(msg)
        return msg

    @abstractmethod
    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        """Execute the agent's scoped responsibility against the shared blackboard."""

    async def run_with_contract(
        self,
        *,
        case_id: str,
        borrower_id: str,
        correlation_id: str,
        loop_no: int,
        trigger: str,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        execution_id = f"RUN_{uuid.uuid4().hex[:12].upper()}"
        req = AgentExecutionRequest(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=case_id,
            borrower_id=borrower_id,
            execution_id=execution_id,
            correlation_id=correlation_id,
            loop_no=loop_no,
            trigger=trigger,
            input_payload={"loop_no": loop_no, "trigger": trigger},
        )
        started_at = datetime.now(UTC)
        start_perf = time.perf_counter()
        try:
            return await self.execute(req, blackboard, context)
        except Exception as exc:  # noqa: BLE001 - isolate specialist failures into FAILED contract
            ended_at = datetime.now(UTC)
            return AgentExecutionResult(
                agent_id=self.agent_id,
                agent_name=self.agent_name,
                case_id=case_id,
                execution_id=execution_id,
                status=AgentExecutionStatus.FAILED,
                errors=[f"{type(exc).__name__}: {exc}"],
                started_at=started_at,
                ended_at=ended_at,
                duration_ms=int((time.perf_counter() - start_perf) * 1000),
                model_provider="none",
                model_name="none",
                input_hash=hash_payload(req.input_payload),
                output_hash="",
            )
