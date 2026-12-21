"""A2A-compatible Agent Execution Contract and Shared Case-File Blackboard."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class AgentExecutionStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    RETRIED = "RETRIED"
    FALLBACK_APPLIED = "FALLBACK_APPLIED"
    SKIPPED_UNCHANGED = "SKIPPED_UNCHANGED"


class FindingSeverity(StrEnum):
    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"
    INFO = "Info"


class AgentFindingDTO(BaseModel):
    finding_id: str
    agent_name: str
    category: str
    severity: FindingSeverity
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    title: str
    explanation: str
    related_transaction_ids: list[str] = Field(default_factory=list)
    source_document_refs: list[str] = Field(default_factory=list)
    recommended_action: str | None = None


class A2AMessage(BaseModel):
    """Agent-to-Agent structured message passed via the Orchestrator."""

    message_id: str
    correlation_id: str
    case_id: str
    sender_agent: str
    recipient_agent: str
    message_type: str  # e.g., INVESTIGATION_REQUEST, FINDING_REPORT, EVIDENCE_GAP, RECALC_TRIGGER
    payload: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class AgentExecutionRequest(BaseModel):
    agent_id: str
    agent_name: str
    case_id: str
    borrower_id: str
    execution_id: str
    correlation_id: str
    loop_no: int = 0
    trigger: str = "initial_underwriting"
    input_payload: dict[str, Any] = Field(default_factory=dict)


class AgentExecutionResult(BaseModel):
    agent_id: str
    agent_name: str
    case_id: str
    execution_id: str
    status: AgentExecutionStatus
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    findings: list[AgentFindingDTO] = Field(default_factory=list)
    evidence_references: list[str] = Field(default_factory=list)
    output_payload: dict[str, Any] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
    started_at: datetime
    ended_at: datetime
    duration_ms: int
    model_provider: str
    model_name: str
    fallback_level: str = "primary"
    tokens_in: int = 0
    tokens_out: int = 0
    input_hash: str = ""
    output_hash: str = ""


class SharedCaseBlackboard(BaseModel):
    """Shared case-file blackboard updated exclusively through typed contracts."""

    case_id: str
    borrower_id: str
    correlation_id: str
    loop_no: int = 0
    borrower_profile: dict[str, Any] = Field(default_factory=dict)
    documents: list[dict[str, Any]] = Field(default_factory=list)
    extracted_fields: dict[str, Any] = Field(default_factory=dict)
    financial_metrics: dict[str, Any] = Field(default_factory=dict)
    fraud_findings: list[AgentFindingDTO] = Field(default_factory=list)
    risk_assessment: dict[str, Any] = Field(default_factory=dict)
    policy_evaluations: list[dict[str, Any]] = Field(default_factory=list)
    evidence_gaps: list[dict[str, Any]] = Field(default_factory=list)
    loan_proposal: dict[str, Any] = Field(default_factory=dict)
    cam_summary: dict[str, Any] = Field(default_factory=dict)
    a2a_messages: list[A2AMessage] = Field(default_factory=list)
    execution_history: list[AgentExecutionResult] = Field(default_factory=list)
