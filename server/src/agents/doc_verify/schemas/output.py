"""Structured Pydantic output schemas for the Document Verification Agent."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum

from pydantic import BaseModel, Field

from agents.doc_verify.schemas.rules import IssueSeverity
from shared.audit import AuditEvent  # noqa: F401 - re-exported single source of truth


class VerificationDecision(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    MANUAL_REVIEW = "MANUAL_REVIEW"


class CheckStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARNING = "WARNING"
    AMBIGUOUS = "AMBIGUOUS"
    NOT_VERIFIED_EXTERNALLY = "NOT_VERIFIED_EXTERNALLY"


class VerificationIssue(BaseModel):
    """Atomic deterministic or advisory finding produced during verification."""

    issue_id: str
    rule_id: str
    category: str
    severity: IssueSeverity
    document_id: str | None = None
    related_document_ids: list[str] = Field(default_factory=list)
    field_name: str | None = None
    expected_value: str | None = None
    observed_value: str | None = None
    message: str
    is_deterministic: bool = True
    requires_human_review: bool = False
    llm_analysis: str | None = None
    recommended_action: str = ""
    status: str = "OPEN"


class CrossDocumentCheck(BaseModel):
    """Cross-document reconciliation outcome for an identifier or financial metric."""

    check_id: str
    check_name: str
    category: str  # IDENTIFIER | FINANCIAL | TEMPORAL
    status: CheckStatus
    severity: IssueSeverity | None = None
    similarity_score: float | None = Field(default=None, ge=0.0, le=100.0)
    variance_pct: float | None = None
    values_by_document: dict[str, str] = Field(default_factory=dict)
    explanation: str
    is_ambiguous: bool = False
    is_deterministic: bool = True


class AmbiguousDiscrepancy(BaseModel):
    """Item specifically routed to the Agno LLM Reasoning Agent for contextual analysis."""

    discrepancy_id: str
    category: str
    document_ids: list[str] = Field(default_factory=list)
    field_name: str
    left_value: str
    right_value: str
    similarity_score: float | None = None
    variance_pct: float | None = None
    reason_ambiguous: str
    deterministic_hint: str = ""


class LLMDiscrepancyAssessment(BaseModel):
    """Structured per-discrepancy reasoning output from the Agno LLM agent."""

    discrepancy_id: str
    likely_explanation: str = Field(
        description="Objective explanation of plausible benign vs concerning causes."
    )
    risk_assessment: IssueSeverity = Field(
        description="Advisory severity suggestion; cannot downgrade deterministic failures."
    )
    recommend_human_review: bool = True
    suggested_verification_step: str = ""
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class LLMReasoningReport(BaseModel):
    """Strict Pydantic ``output_schema`` enforced on the Agno Reasoning Agent."""

    executive_summary: str = Field(
        description="Concise factual summary. Must NOT claim official document authenticity."
    )
    discrepancy_assessments: list[LLMDiscrepancyAssessment] = Field(default_factory=list)
    uncertain_classification_notes: list[str] = Field(default_factory=list)
    additional_risk_observations: list[str] = Field(default_factory=list)
    recommended_next_steps: list[str] = Field(default_factory=list)
    disclaimers: list[str] = Field(
        default_factory=lambda: [
            "No authorized external government API verification (NSDL/GST/UIDAI/Udyam) was performed."
        ]
    )


class HumanReviewItem(BaseModel):
    """Field or discrepancy flagged for Human-in-the-Loop (HITL) officer review."""

    review_id: str
    application_id: str
    document_id: str | None = None
    field_name: str
    extracted_value: str | None = None
    ocr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    reason: str
    severity: IssueSeverity
    suggested_action: str
    review_status: str = "PENDING_REVIEW"
    reviewer_id: str | None = None
    reviewer_notes: str | None = None
    resolved_value: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    reviewed_at: datetime | None = None


class DocumentVerificationSummary(BaseModel):
    """Per-document verification summary."""

    document_id: str
    declared_doc_type: str
    detected_doc_type: str | None = None
    classification_status: str  # MATCH | MISMATCH | AMBIGUOUS | UNSUPPORTED | UNVERIFIED
    classification_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    ocr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    page_count: int | None = None
    missing_pages: list[int] = Field(default_factory=list)
    is_duplicate: bool = False
    duplicate_of_document_id: str | None = None
    missing_mandatory_fields: list[str] = Field(default_factory=list)
    issue_count: int = 0
    highest_severity: IssueSeverity | None = None
    status: CheckStatus = CheckStatus.PASS
    external_authenticity_status: str = "NOT_VERIFIED_EXTERNALLY"


class CompletenessSummary(BaseModel):
    constitution: str
    turnover_bracket: str
    total_required_categories: int
    present_categories: list[str] = Field(default_factory=list)
    missing_categories: list[str] = Field(default_factory=list)
    blocking_missing_categories: list[str] = Field(default_factory=list)
    completeness_pct: float = Field(default=0.0, ge=0.0, le=100.0)


class FinancialAnalysisHandoff(BaseModel):
    """Structured readiness contract passed downstream to the Financial Analysis Agent."""

    ready: bool
    readiness_reason: str
    application_id: str
    borrower_id: str
    verification_id: str
    verification_decision: VerificationDecision
    available_financial_categories: list[str] = Field(default_factory=list)
    missing_financial_categories: list[str] = Field(default_factory=list)
    blocking_issue_ids: list[str] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)
    verified_document_ids: list[str] = Field(default_factory=list)


class VerificationResult(BaseModel):
    """Top-level structured output returned by the Document Verification Agent & API."""

    verification_id: str
    application_id: str
    borrower_id: str
    idempotency_key: str
    idempotent_replay: bool = False
    ruleset_version: str
    decision: VerificationDecision
    financial_analysis_ready: bool
    readiness_reason: str
    overall_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    total_documents: int = 0
    valid_documents: int = 0
    issue_counts: dict[str, int] = Field(
        default_factory=lambda: {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    )
    document_summaries: list[DocumentVerificationSummary] = Field(default_factory=list)
    completeness_summary: CompletenessSummary
    issues: list[VerificationIssue] = Field(default_factory=list)
    cross_document_checks: list[CrossDocumentCheck] = Field(default_factory=list)
    ambiguous_discrepancies: list[AmbiguousDiscrepancy] = Field(default_factory=list)
    human_review_items: list[HumanReviewItem] = Field(default_factory=list)
    llm_reasoning: LLMReasoningReport | None = None
    handoff_payload: FinancialAnalysisHandoff
    external_verification_notice: str
    prompt_injection_flags: list[str] = Field(default_factory=list)
    source_snapshot_hash: str
    deterministic_lock_verified: bool = True
    llm_provider: str | None = None
    llm_model: str | None = None
    llm_fallback_used: bool = False
    llm_fallback_reason: str | None = None
    duration_ms: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
