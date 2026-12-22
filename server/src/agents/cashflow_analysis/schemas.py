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


class TransactionCategorySummary(BaseModel):
    """Summary of deterministic 7-category bank transaction classification."""

    business_sales_inr: float = 0.0
    business_sales_count: int = 0
    internal_transfers_inflow_inr: float = 0.0
    internal_transfers_outflow_inr: float = 0.0
    internal_transfers_count: int = 0
    loan_proceeds_inr: float = 0.0
    loan_proceeds_count: int = 0
    owner_funds_inr: float = 0.0
    owner_funds_count: int = 0
    operating_expenses_inr: float = 0.0
    operating_expenses_count: int = 0
    existing_loan_repayments_inr: float = 0.0
    existing_loan_repayments_count: int = 0
    uncategorized_inflows_inr: float = 0.0
    uncategorized_outflows_inr: float = 0.0
    uncategorized_count: int = 0
    total_transactions_analyzed: int = 0
    inflow_evidence_sufficient: bool = False
    operating_expense_evidence_sufficient: bool = False
    uncertain_inflow_share: float | None = None
    uncertain_outflow_share: float | None = None


class MonthlyCashFlowSummary(BaseModel):
    """Monthly bank cash-flow aggregation with per-month evidence sufficiency gating."""

    month: str
    transaction_count: int = 0
    business_inflows_inr: float = 0.0
    non_operating_inflows_inr: float = 0.0
    uncategorized_inflows_inr: float = 0.0
    operating_expenses_inr: float = 0.0
    debt_repayments_inr: float = 0.0
    non_operating_outflows_inr: float = 0.0
    uncategorized_outflows_inr: float = 0.0
    inflow_evidence_sufficient: bool = False
    operating_expense_evidence_sufficient: bool = False
    monthly_evidence_sufficient: bool = False
    net_operating_cash_flow_inr: float | None = None
    net_cash_flow_after_debt_inr: float | None = None
    average_balance_inr: float | None = None
    closing_balance_inr: float | None = None


class RecurringObligationItem(BaseModel):
    """Recurring outflow cluster separated by obligation verification status."""

    pattern_key: str
    obligation_bucket: str
    representative_narration: str = ""
    months_observed: list[str] = Field(default_factory=list)
    occurrence_count: int = 0
    average_amount_inr: float = 0.0
    monthly_equivalent_inr: float = 0.0
    txn_ids: list[str] = Field(default_factory=list)


class CategorizedTransactionEvidence(BaseModel):
    """Transaction-level categorization and source/category provenance record."""

    txn_id: str
    txn_date: str = ""
    year_month: str | None = None
    credit: float = 0.0
    debit: float = 0.0
    balance: float | None = None
    credit_category: str | None = None
    debit_category: str | None = None
    credit_rule: str | None = None
    debit_rule: str | None = None
    uncertain_reason: str | None = None
    txn_source: str = "database"
    category_provenance: str | None = None
    narration_excerpt: str = ""


class CashFlowAnalysisOutput(BaseModel):
    # Page 6 Cash-Flow Agent specification fields (Phase 3A)
    application_id: str = ""
    cash_available_for_debt_service: float | None = None
    existing_monthly_debt_service: float | None = None
    bank_observed_monthly_emi: float | None = None
    declared_monthly_repayments: float | None = None
    effective_monthly_debt_service: float | None = None
    debt_service_basis: str = "UNAVAILABLE"
    audited_ebitda_inr: float | None = None
    proposed_emi: float | None = None
    dscr_existing_only: float | None = None
    dscr_after_proposed_loan: float | None = None
    data_quality: str = "COMPLETE"
    flags: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)

    # Phase 3B deterministic transaction categorization & monthly cash-flow analysis
    transaction_categorization: TransactionCategorySummary = Field(default_factory=TransactionCategorySummary)
    monthly_cashflow: list[MonthlyCashFlowSummary] = Field(default_factory=list)
    recurring_operating_expenses: list[RecurringObligationItem] = Field(default_factory=list)
    recurring_debt_obligations: list[RecurringObligationItem] = Field(default_factory=list)
    unverified_recurring_obligations: list[RecurringObligationItem] = Field(default_factory=list)
    average_monthly_business_inflow_inr: float | None = None
    average_monthly_operating_expense_inr: float | None = None
    average_monthly_debt_repayment_inr: float | None = None
    average_monthly_net_cash_flow_inr: float | None = None
    average_monthly_balance_inr: float | None = None
    categorized_transactions_lineage: list[CategorizedTransactionEvidence] = Field(default_factory=list)

    # Preserved Phase 1 & Phase 2 fields
    metrics: dict[str, Any] = Field(default_factory=dict)
    narrative: str = ""
    document_quality: DocumentQualitySummary = Field(default_factory=DocumentQualitySummary)
    ocr_reconciliation: OcrReconciliationSummary = Field(default_factory=OcrReconciliationSummary)
    data_sources_used: list[str] = Field(default_factory=list)
    evidence_lineage: dict[str, Any] = Field(default_factory=dict)

    # Native Agno workflow reasoning & guardrail metadata (mirrors doc_verify)
    llm_reasoning: CashFlowNarrativeReport | None = None
    prompt_injection_flags: list[str] = Field(default_factory=list)
    deterministic_lock_verified: bool = True


class CashFlowNarrativeReport(BaseModel):
    """Structured advisory-only output schema produced by the Agno CashFlow agent."""

    executive_summary: str = ""
    key_risks: list[str] = Field(default_factory=list)
    data_quality_notes: list[str] = Field(default_factory=list)
    discrepancy_highlights: list[str] = Field(default_factory=list)
    recommended_follow_ups: list[str] = Field(default_factory=list)
    fallback_reason: str | None = None
