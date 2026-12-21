"""Pydantic v2 Schemas & Source Lineage Pointers for MSME Document Intelligence.

Every extracted field can carry a ``SourceLineagePointer`` (``source_doc_id``,
``page_number``, ``confidence_score``) so the CAM and Credit Officer Desk
trace every number back to exact document proof.
"""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class SourceLineagePointer(BaseModel):
    source_doc_id: str
    page_number: int = Field(default=1, ge=1)
    confidence_score: float = Field(default=0.9, ge=0.0, le=1.0)


class LineageValue(BaseModel, Generic[T]):
    value: T
    lineage: SourceLineagePointer


class EntityKybFields(BaseModel):
    legal_name: str | None = None
    trade_name: str | None = None
    constitution_type: str | None = None
    pan_number_masked: str | None = None
    udyam_number: str | None = None
    udyam_enterprise_type: str | None = None
    gstin: str | None = None
    vintage_months: int | None = None
    nic_code: str | None = None
    business_sector: str | None = None


class BankTransactionLineItem(BaseModel):
    txn_id: str
    txn_date: str
    raw_narration: str = ""
    cleaned_counterparty_name: str = ""
    payment_channel: str = "NEFT"
    debit_amount: float = 0.0
    credit_amount: float = 0.0
    running_balance: float | None = None
    inflow_purity_tag: str = "OPERATING_REVENUE"
    obligation_or_exception_tag: str | None = None
    lineage: SourceLineagePointer | None = None


class BankStatementFields(BaseModel):
    account_number_masked: str | None = None
    bank_name: str | None = None
    ifsc_code: str | None = None
    account_type: str = "Current"
    opening_balance: float | None = None
    closing_balance: float | None = None
    transactions: list[BankTransactionLineItem] = Field(default_factory=list)


class GstReturnFields(BaseModel):
    gstin: str | None = None
    return_month: str | None = None
    filing_delay_days: int | None = None
    taxable_outward_supplies: float | None = None
    b2b_sales_value: float | None = None
    eligible_itc_amount: float | None = None
    total_tax_paid_cash: float | None = None


class ItrFinancialFields(BaseModel):
    assessment_year: str | None = None
    itr_form_type: str | None = None
    gross_revenue_from_operations: float | None = None
    ebitda: float | None = None
    net_profit_pat: float | None = None
    tangible_net_worth: float | None = None
    total_debt: float | None = None


class CreditBureauFields(BaseModel):
    commercial_bureau_rank: str | None = None
    promoter_consumer_score: int | None = None
    is_thin_file: bool = False
    active_loan_count: int = 0
    current_outstanding_balance: float = 0.0
    dpd_30_plus_count_12m: int = 0
    suit_filed_or_wilful_default_flag: bool = False


class LoanCollateralFields(BaseModel):
    requested_loan_amount: float
    requested_tenure_months: int = 36
    facility_type: str = "Working Capital"
    loan_purpose: str = "Working Capital"
    collateral_type: str | None = None
    market_value: float | None = None
    computed_ltv_pct: float | None = None


class ExtractedCaseDocumentPackage(BaseModel):
    case_id: str
    entity_kyb: EntityKybFields = Field(default_factory=EntityKybFields)
    bank_statement: BankStatementFields = Field(default_factory=BankStatementFields)
    gst_returns: list[GstReturnFields] = Field(default_factory=list)
    itr_financials: list[ItrFinancialFields] = Field(default_factory=list)
    credit_bureau: CreditBureauFields = Field(default_factory=CreditBureauFields)
    loan_collateral: LoanCollateralFields | None = None
    field_lineage: dict[str, SourceLineagePointer] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)
