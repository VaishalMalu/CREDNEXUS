"""Input Pydantic schemas representing CredNexus Supabase records and API requests."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from agents.doc_verify.schemas.rules import RuleOverridePatch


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
