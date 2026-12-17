"""Typed Document-Specific Schemas, Evidence Provenance, and Processing States."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class DocumentProcessingState(str, Enum):
    UPLOADED = "UPLOADED"
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    EXTRACTED = "EXTRACTED"
    VALIDATING = "VALIDATING"
    COMPLETED = "COMPLETED"
    PARTIAL = "PARTIAL"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    FAILED = "FAILED"
    UNSUPPORTED_DOCUMENT = "UNSUPPORTED_DOCUMENT"


class ValidationStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARNING = "WARNING"
    NOT_VERIFIED = "NOT_VERIFIED"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class FieldEvidence(BaseModel):
    """Provenance record for a single extracted field."""

    field_name: str
    original_text: str | None = None
    normalized_value: Any = None
    document_id: str
    file_checksum: str
    page_number: int = Field(default=1, ge=1)
    bbox: list[float] | None = None
    polygon: list[list[float]] | None = None
    ocr_engine: str
    model_version: str
    field_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    validation_status: ValidationStatus = ValidationStatus.NOT_VERIFIED
    extraction_timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    missing_reason: str | None = None


class ValidationResultItem(BaseModel):
    """Deterministic validation rule result."""

    rule_id: str
    status: ValidationStatus
    explanation: str
    field_name: str | None = None


class ClassificationResult(BaseModel):
    """Dynamic document classification result."""

    detected_doc_type: str
    user_selected_doc_type: str | None = None
    type_mismatch: bool = False
    classification_status: str  # CLASSIFIED | AMBIGUOUS | UNSUPPORTED
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    evidence: list[str] = Field(default_factory=list)


class PanCardExtraction(BaseModel):
    pan_number: str | None = None
    pan_masked: str | None = None
    name: str | None = None
    father_name: str | None = None
    date_of_birth_or_incorporation: str | None = None
    document_type: str = "PAN"
    source_page: int = 1


class AadhaarCardExtraction(BaseModel):
    aadhaar_masked: str | None = None
    name: str | None = None
    father_name: str | None = None
    address: str | None = None
    district: str | None = None
    state: str | None = None
    pincode: str | None = None
    mobile: str | None = None
    date_or_year_of_birth: str | None = None
    gender: str | None = None
    source_page: int = 1


class GstRegistrationExtraction(BaseModel):
    gstin: str | None = None
    legal_name: str | None = None
    trade_name: str | None = None
    registration_date: str | None = None
    business_constitution: str | None = None
    state: str | None = None
    principal_place_of_business: str | None = None
    additional_places_of_business: list[str] = Field(default_factory=list)


class UdyamRegistrationExtraction(BaseModel):
    udyam_number: str | None = None
    enterprise_name: str | None = None
    enterprise_category: str | None = None
    organization_type: str | None = None
    major_activity: str | None = None
    registration_date: str | None = None
    address: str | None = None
    nic_codes: list[str] = Field(default_factory=list)


class BankTransactionRow(BaseModel):
    txn_date: str | None = None
    value_date: str | None = None
    narration: str = ""
    debit: float = 0.0
    credit: float = 0.0
    balance: float | None = None
    page_number: int = 1


class BankStatementExtraction(BaseModel):
    bank_name: str | None = None
    account_holder_name: str | None = None
    account_number_masked: str | None = None
    ifsc_code: str | None = None
    statement_period: str | None = None
    opening_balance: float | None = None
    closing_balance: float | None = None
    transactions: list[BankTransactionRow] = Field(default_factory=list)


class GstReturnExtraction(BaseModel):
    gstin: str | None = None
    return_type: str | None = None
    tax_period: str | None = None
    filing_status: str | None = None
    taxable_value: float | None = None
    cgst: float | None = None
    sgst: float | None = None
    igst: float | None = None
    cess: float | None = None
    table_rows: list[dict[str, Any]] = Field(default_factory=list)


class ItrDocumentExtraction(BaseModel):
    pan_masked: str | None = None
    assessment_year: str | None = None
    filing_info: str | None = None
    gross_total_income: float | None = None
    total_income: float | None = None
    tax_payable_or_refund: float | None = None
    schedules: list[str] = Field(default_factory=list)
    source_pages: list[int] = Field(default_factory=list)


class FinancialStatementExtraction(BaseModel):
    reporting_period: str | None = None
    revenue: float | None = None
    expenses: float | None = None
    net_profit: float | None = None
    assets: float | None = None
    liabilities: float | None = None
    equity: float | None = None
    balance_sheet_rows: list[dict[str, Any]] = Field(default_factory=list)
    profit_and_loss_rows: list[dict[str, Any]] = Field(default_factory=list)
    cash_flow_rows: list[dict[str, Any]] = Field(default_factory=list)
