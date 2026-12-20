"""Pydantic schemas for Cash-Flow Analysis feature."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class DocumentQualitySummary(BaseModel):
    """Document verification and financial record availability summary consumed by Agent 2."""

    agent1_status: str = "NOT_RUN"
    checklist_verified: bool = False
    total_documents: int = 0
    available_financial_doc_types: list[str] = Field(default_factory=list)
    missing_financial_docs: list[str] = Field(default_factory=list)
    insufficient_financial_records: list[str] = Field(default_factory=list)
    transaction_data_availability: dict[str, Any] = Field(default_factory=dict)
    low_ocr_docs: list[dict[str, Any]] = Field(default_factory=list)
    needs_review_docs: list[str] = Field(default_factory=list)
    duplicate_docs: list[str] = Field(default_factory=list)
    open_evidence_gaps: int = 0
    agent1_a2a_message_types: list[str] = Field(default_factory=list)
    is_financial_evidence_complete: bool = False


class OcrDiscrepancyItem(BaseModel):
    """Single discrepancy detected between OCR-extracted and database financial records."""

    field: str
    doc_type: str
    source_doc_id: str
    page_number: int = 1
    confidence_score: float | None = None
    ocr_value: float | str | None = None
    db_value: float | str | None = None
    variance_pct: float | None = None


class OcrReconciliationSummary(BaseModel):
    """Summary of OCR extraction reliability gating, supplementation, and DB reconciliation."""

    ocr_confidence_threshold: float = 0.70
    extracted_docs_inspected: int = 0
    valid_extractions_used: list[str] = Field(default_factory=list)
    untrusted_or_skipped_extractions: list[dict[str, Any]] = Field(default_factory=list)
    supplemented_domains: list[str] = Field(default_factory=list)
    incomplete_or_unavailable_ratios: list[str] = Field(default_factory=list)
    discrepancies: list[OcrDiscrepancyItem] = Field(default_factory=list)


class CashFlowAnalysisOutput(BaseModel):
    metrics: dict[str, Any] = Field(default_factory=dict)
    narrative: str = ""
    document_quality: DocumentQualitySummary = Field(default_factory=DocumentQualitySummary)
    ocr_reconciliation: OcrReconciliationSummary = Field(default_factory=OcrReconciliationSummary)
    data_sources_used: list[str] = Field(default_factory=list)
    evidence_lineage: dict[str, Any] = Field(default_factory=dict)
