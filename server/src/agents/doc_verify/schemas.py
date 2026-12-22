"""Pydantic schemas for the Document Verification Agent (rules, inputs, outputs)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from infrastructure.audit import AuditEvent  # noqa: F401 - single source of truth


class IssueSeverity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


SEVERITY_RANK: dict[IssueSeverity, int] = {
    IssueSeverity.LOW: 1,
    IssueSeverity.MEDIUM: 2,
    IssueSeverity.HIGH: 3,
    IssueSeverity.CRITICAL: 4,
}


class OcrConfidenceRules(BaseModel):
    document_min_pass: float = Field(default=0.80, ge=0.0, le=1.0)
    document_critical_min: float = Field(default=0.55, ge=0.0, le=1.0)
    field_min_pass: float = Field(default=0.78, ge=0.0, le=1.0)
    field_manual_review_min: float = Field(default=0.60, ge=0.0, le=1.0)
    critical_fields: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_order(self) -> OcrConfidenceRules:
        if self.document_critical_min > self.document_min_pass:
            raise ValueError("document_critical_min must be <= document_min_pass")
        if self.field_manual_review_min > self.field_min_pass:
            raise ValueError("field_manual_review_min must be <= field_min_pass")
        return self


class FuzzyMatchingRules(BaseModel):
    exact_match_threshold: float = Field(default=95.0, ge=0.0, le=100.0)
    auto_pass_threshold: float = Field(default=88.0, ge=0.0, le=100.0)
    manual_review_low_threshold: float = Field(default=65.0, ge=0.0, le=100.0)
    address_pass_threshold: float = Field(default=82.0, ge=0.0, le=100.0)
    address_review_low_threshold: float = Field(default=55.0, ge=0.0, le=100.0)

    @model_validator(mode="after")
    def _validate_thresholds(self) -> FuzzyMatchingRules:
        if not (
            self.manual_review_low_threshold
            <= self.auto_pass_threshold
            <= self.exact_match_threshold
        ):
            raise ValueError("Fuzzy thresholds must satisfy low <= auto_pass <= exact")
        return self


class FinancialToleranceRules(BaseModel):
    gst_vs_bank_mismatch_warn_pct: float = Field(default=15.0, ge=0.0)
    gst_vs_bank_mismatch_fail_pct: float = Field(default=30.0, ge=0.0)
    gst_vs_itr_mismatch_warn_pct: float = Field(default=10.0, ge=0.0)
    gst_vs_itr_mismatch_fail_pct: float = Field(default=25.0, ge=0.0)
    gstr1_vs_3b_mismatch_warn_pct: float = Field(default=5.0, ge=0.0)
    gstr1_vs_3b_mismatch_fail_pct: float = Field(default=15.0, ge=0.0)
    fs_vs_itr_revenue_warn_pct: float = Field(default=10.0, ge=0.0)
    fs_vs_itr_revenue_fail_pct: float = Field(default=25.0, ge=0.0)
    balance_continuity_tolerance_inr: float = Field(default=1.0, ge=0.0)
    balance_sheet_diff_tolerance_inr: float = Field(default=100.0, ge=0.0)
    max_loan_to_turnover_ratio_warn: float = Field(default=1.5, gt=0.0)
    max_document_age_days: int = Field(default=730, ge=30)
    high_turnover_threshold_inr: float = Field(default=75_000_000.0, ge=0.0)


class PageIntegrityRules(BaseModel):
    check_page_sequence: bool = True
    require_page_count_for_multi_page_types: list[str] = Field(default_factory=list)
    min_pages_by_type: dict[str, int] = Field(default_factory=dict)


class DuplicateDetectionRules(BaseModel):
    enable_sha256_check: bool = True
    enable_field_fingerprint_check: bool = True
    same_type_period_collision_severity: IssueSeverity = IssueSeverity.HIGH


class ClassificationRules(BaseModel):
    min_classification_confidence: float = Field(default=0.50, ge=0.0, le=1.0)
    mismatch_severity: IssueSeverity = IssueSeverity.HIGH
    ambiguous_severity: IssueSeverity = IssueSeverity.MEDIUM
    unsupported_severity: IssueSeverity = IssueSeverity.HIGH


class RequiredDocumentSpec(BaseModel):
    category: str
    aliases: list[str] = Field(default_factory=list)
    description: str = ""
    severity_if_missing: IssueSeverity = IssueSeverity.HIGH
    blocks_financial_analysis: bool = False


class RequiredDocumentsMatrix(BaseModel):
    universal: list[RequiredDocumentSpec] = Field(default_factory=list)
    by_constitution: dict[str, list[RequiredDocumentSpec]] = Field(default_factory=dict)
    high_turnover: list[RequiredDocumentSpec] = Field(default_factory=list)


class FinancialAnalysisRequirements(BaseModel):
    required_categories: list[str] = Field(
        default_factory=lambda: ["BANK_STATEMENT", "ITR", "FINANCIAL_STATEMENTS"]
    )
    min_required_present: int = Field(default=2, ge=1)
    block_on_critical_issues: bool = True
    block_on_fail_decision: bool = True
    allow_manual_review_if_non_blocking: bool = False


class DecisionPolicyRules(BaseModel):
    fail_on_any_critical: bool = True
    fail_on_high_count_at_least: int = Field(default=3, ge=1)
    manual_review_on_any_high: bool = True
    manual_review_on_medium_count_at_least: int = Field(default=1, ge=1)
    manual_review_on_uncertain_fields: bool = True
    manual_review_on_ambiguous_discrepancies: bool = True


class ExternalVerificationFlags(BaseModel):
    enable_pan_nsdl_api: bool = False
    enable_gst_portal_api: bool = False
    enable_udyam_portal_api: bool = False
    enable_uidai_api: bool = False
    enable_ifsc_rbi_api: bool = False

    def any_enabled(self) -> bool:
        return any(
            [
                self.enable_pan_nsdl_api,
                self.enable_gst_portal_api,
                self.enable_udyam_portal_api,
                self.enable_uidai_api,
                self.enable_ifsc_rbi_api,
            ]
        )


class ValidationRuleSet(BaseModel):
    """Complete externally configurable rule set for MSME document verification."""

    ruleset_version: str = "1.0.0"
    ocr_confidence: OcrConfidenceRules = Field(default_factory=OcrConfidenceRules)
    fuzzy_matching: FuzzyMatchingRules = Field(default_factory=FuzzyMatchingRules)
    financial_tolerances: FinancialToleranceRules = Field(default_factory=FinancialToleranceRules)
    page_integrity: PageIntegrityRules = Field(default_factory=PageIntegrityRules)
    duplicate_detection: DuplicateDetectionRules = Field(default_factory=DuplicateDetectionRules)
    classification: ClassificationRules = Field(default_factory=ClassificationRules)
    required_documents: RequiredDocumentsMatrix = Field(default_factory=RequiredDocumentsMatrix)
    mandatory_fields: dict[str, list[str]] = Field(default_factory=dict)
    financial_analysis_requirements: FinancialAnalysisRequirements = Field(
        default_factory=FinancialAnalysisRequirements
    )
    decision_policy: DecisionPolicyRules = Field(default_factory=DecisionPolicyRules)
    external_verification: ExternalVerificationFlags = Field(
        default_factory=ExternalVerificationFlags
    )


class RuleOverridePatch(BaseModel):
    """Optional subset of rules supplied at runtime for a single verification call."""

    ocr_confidence_min_pass: float | None = Field(default=None, ge=0.0, le=1.0)
    fuzzy_auto_pass_threshold: float | None = Field(default=None, ge=0.0, le=100.0)
    gst_vs_bank_mismatch_fail_pct: float | None = Field(default=None, ge=0.0)
    mode: Literal["strict", "standard"] = "standard"


class ExtractedFieldRecord(BaseModel):
    """Normalized extracted field record (from `extracted_data` / `document_field_evidence`)."""

    model_config = ConfigDict(extra="allow")

    field_name: str
    field_value: str | None = None
    numeric_value: float | None = None
    normalized_value: Any = None
    reporting_period: str | None = None
    source_page: int | None = Field(default=None, ge=1)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    needs_manual_review: bool = False
    bbox: list[float] | None = None
    missing_reason: str | None = None


class DocumentRecord(BaseModel):
    """Extracted document record retrieved from Supabase `documents` + versions + fields."""

    model_config = ConfigDict(extra="allow")

    document_id: str
    application_id: str
    borrower_id: str
    doc_type: str
    detected_doc_type: str | None = None
    file_name: str = ""
    mime_type: str | None = None
    file_size_bytes: int | None = None
    storage_uri: str | None = None
    current_version: int = 1
    page_count: int | None = None
    observed_pages: list[int] = Field(default_factory=list)
    processing_status: str = "EXTRACTED"
    ocr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    ocr_engine: str | None = None
    model_version: str | None = None
    sha256: str | None = None
    is_duplicate: bool = False
    extracted_payload: dict[str, Any] = Field(default_factory=dict)
    extracted_fields: list[ExtractedFieldRecord] = Field(default_factory=list)
    raw_text_preview: str | None = None
    uploaded_at: datetime | None = None

    def get_field_map(self) -> dict[str, Any]:
        """Flatten extracted_payload and extracted_fields into a lookup map without mutating source."""
        merged: dict[str, Any] = {}
        for k, v in (self.extracted_payload or {}).items():
            if v is not None:
                merged[k.lower()] = v
        for item in self.extracted_fields:
            key = item.field_name.lower()
            if key not in merged or merged[key] in (None, ""):
                if item.numeric_value is not None and item.field_value in (None, ""):
                    merged[key] = item.numeric_value
                elif item.normalized_value not in (None, ""):
                    merged[key] = item.normalized_value
                elif item.field_value not in (None, ""):
                    merged[key] = item.field_value
        return merged

    def get_field_confidence(self, field_name: str) -> float | None:
        target = field_name.lower()
        for item in self.extracted_fields:
            if item.field_name.lower() == target and item.confidence is not None:
                return item.confidence
        return self.ocr_confidence


class BorrowerProfile(BaseModel):
    """Unified borrower + business + KYC + Udyam profile retrieved from Supabase."""

    model_config = ConfigDict(extra="allow")

    borrower_id: str
    business_name: str
    legal_name: str | None = None
    constitution: str = "Proprietorship"
    owner_name: str | None = None
    pan_number: str | None = None
    pan_masked: str | None = None
    gstin: str | None = None
    gstin_masked: str | None = None
    udyam_number: str | None = None
    aadhaar_masked: str | None = None
    bank_account_number: str | None = None
    ifsc_code: str | None = None
    sector: str | None = None
    state: str | None = None
    district: str | None = None
    pin_code: str | None = None
    business_address: str | None = None
    registered_address: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    incorporation_date: date | str | None = None
    annual_turnover_ttm_inr: float | None = None
    requested_amount_inr: float | None = None
    requested_tenure_months: int | None = None
    application_date: date | str | None = None
    loan_product: str | None = None
    kyc_overall_status: str | None = None


class ApplicationContext(BaseModel):
    """Immutable read-only snapshot of an application fetched from Supabase."""

    application_id: str
    borrower: BorrowerProfile
    documents: list[DocumentRecord] = Field(default_factory=list)
    existing_gst_returns: list[dict[str, Any]] = Field(default_factory=list)
    existing_itr_records: list[dict[str, Any]] = Field(default_factory=list)
    existing_financial_statements: list[dict[str, Any]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class VerifyApplicationRequest(BaseModel):
    """FastAPI request payload for triggering document verification."""

    application_id: str = Field(min_length=1, max_length=128)
    force_reverify: bool = False
    idempotency_key: str | None = Field(default=None, max_length=128)
    enable_llm_reasoning: bool | None = None
    rule_overrides: RuleOverridePatch | None = None
    requested_by: str = Field(default="system", max_length=128)


class ReviewResolutionRequest(BaseModel):
    """Payload for resolving a human-in-the-loop review queue item."""

    review_status: str = Field(
        pattern="^(APPROVED|CORRECTED|REJECTED|ESCALATED)$"
    )
    reviewer_id: str = Field(min_length=1, max_length=128)
    reviewer_notes: str = Field(min_length=3, max_length=2000)
    resolved_value: str | None = Field(default=None, max_length=500)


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
