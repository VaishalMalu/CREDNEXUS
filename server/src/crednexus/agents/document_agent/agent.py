"""Document Intelligence Agent (AGT_DOC_01)."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime
from typing import Any

from crednexus.agents.agno_runtime import build_agno_specialist
from crednexus.agents.base import BaseUnderwritingAgent, _hash_payload
from crednexus.shared.contracts.agent_contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    AgentFindingDTO,
    FindingSeverity,
    SharedCaseBlackboard,
)


class DocumentIntelligenceAgent(BaseUnderwritingAgent):
    agent_id = "AGT_DOC_01"
    agent_name = "document_agent"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.agno_agent = build_agno_specialist(
            name="DocumentIntelligenceAgent",
            instructions="Classify borrower documents, inspect OCR confidence, and flag missing or mismatched evidence.",
        )

    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        started_at = datetime.now(UTC)
        t0 = time.perf_counter()
        docs = context.get("documents", [])
        gaps = context.get("evidence_gaps", [])
        flagged_docs = [
            d
            for d in docs
            if str(d.get("status", d.get("processing_status", ""))).lower()
            in ("missing", "partial", "pending", "needs_review")
        ]

        findings: list[AgentFindingDTO] = []
        if flagged_docs:
            findings.append(
                AgentFindingDTO(
                    finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                    agent_name=self.agent_name,
                    category="DOCUMENT_COMPLETENESS",
                    severity=FindingSeverity.MEDIUM,
                    confidence=0.95,
                    title=f"{len(flagged_docs)} document(s) pending, partial, or flagged for review",
                    explanation="Some borrower documents are missing, partial, unreadable, or mismatched and require verification.",
                    source_document_refs=[str(d.get("doc_type", "DOC")) for d in flagged_docs[:5]],
                    recommended_action="Raise evidence request or verify flagged documents before sanction.",
                )
            )

        blackboard.documents = docs
        blackboard.evidence_gaps = gaps
        self.emit_a2a_message(
            blackboard,
            request,
            recipient_agent="cashflow_agent",
            message_type="EVIDENCE_GAP" if flagged_docs else "FINDING_REPORT",
            payload={"total_documents": len(docs), "flagged_or_pending": len(flagged_docs)},
        )
        ended_at = datetime.now(UTC)
        out = {"total_documents": len(docs), "flagged_or_pending": len(flagged_docs)}
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED,
            confidence=0.95,
            findings=findings,
            evidence_references=[str(d.get("evidence_id") or d.get("document_id")) for d in docs[:10]],
            output_payload=out,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider="deterministic_pymupdf",
            model_name="pymupdf-tesseract-v1",
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload(out),
        )
