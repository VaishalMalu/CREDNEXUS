"""Pydantic schemas for configurable validation rules loaded from YAML/JSON."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_validator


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
