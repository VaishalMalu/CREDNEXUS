"""Normalized SQLAlchemy ORM models matching migrations/001_crednexus_supabase_schema.sql."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from crednexus.infrastructure.database.session import Base


class RoleORM(Base):
    __tablename__ = "roles"
    role_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    role_name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class UserORM(Base):
    __tablename__ = "users"
    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role_id: Mapped[str] = mapped_column(ForeignKey("roles.role_id"), nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class LoanProductORM(Base):
    __tablename__ = "loan_products"
    product_code: Mapped[str] = mapped_column(String(64), primary_key=True)
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    min_amount_inr: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    max_amount_inr: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    min_tenure_months: Mapped[int] = mapped_column(Integer, nullable=False)
    max_tenure_months: Mapped[int] = mapped_column(Integer, nullable=False)
    base_interest_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    collateral_free_limit_inr: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal("1000000.00"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class BorrowerORM(Base):
    __tablename__ = "borrowers"
    borrower_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.user_id"), nullable=True)
    business_name: Mapped[str] = mapped_column(Text, nullable=False)
    constitution: Mapped[str | None] = mapped_column(Text)
    owner_name: Mapped[str | None] = mapped_column(Text)
    owner_age: Mapped[int | None] = mapped_column(Integer)
    sector: Mapped[str | None] = mapped_column(Text)
    nic_division: Mapped[int | None] = mapped_column(Integer)
    activity_type: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str | None] = mapped_column(Text)
    district: Mapped[str | None] = mapped_column(Text)
    pin_code: Mapped[str | None] = mapped_column(String(10))
    business_address: Mapped[str | None] = mapped_column(Text)
    contact_email: Mapped[str | None] = mapped_column(Text)
    contact_phone: Mapped[str | None] = mapped_column(Text)
    vintage_years: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    employees: Mapped[int | None] = mapped_column(Integer)
    msme_category: Mapped[str | None] = mapped_column(Text)
    annual_turnover_ttm_inr: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    application_date: Mapped[date | None] = mapped_column(Date)
    loan_product: Mapped[str | None] = mapped_column(Text)
    loan_purpose: Mapped[str | None] = mapped_column(Text)
    requested_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    requested_tenure_months: Mapped[int | None] = mapped_column(Integer)
    proposed_rate_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    collateral_type: Mapped[str | None] = mapped_column(Text)
    collateral_value_inr: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    data_origin: Mapped[str] = mapped_column(String(64), default="synthetic_poc")


class LoanApplicationORM(Base):
    __tablename__ = "loan_applications"
    case_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    assigned_officer_id: Mapped[str | None] = mapped_column(ForeignKey("users.user_id"))
    product_code: Mapped[str | None] = mapped_column(ForeignKey("loan_products.product_code"))
    application_date: Mapped[date] = mapped_column(Date, default=date.today)
    requested_amount_inr: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    requested_tenure_months: Mapped[int] = mapped_column(Integer, nullable=False)
    loan_purpose: Mapped[str | None] = mapped_column(Text)
    application_details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)
    current_stage: Mapped[str] = mapped_column(String(32), default="INTAKE", nullable=False)
    rework_loop_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_synthetic_demo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class DocumentORM(Base):
    __tablename__ = "documents"
    document_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(64), nullable=False)
    file_name: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(128))
    file_size_bytes: Mapped[int | None] = mapped_column(Integer)
    storage_uri: Mapped[str | None] = mapped_column(Text)
    upload_channel: Mapped[str | None] = mapped_column(String(32), default="portal")
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    processing_status: Mapped[str] = mapped_column(String(32), default="PENDING")
    ocr_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    sha256: Mapped[str | None] = mapped_column(String(128))
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False)
    linked_gap_id: Mapped[str | None] = mapped_column(String(64))
    rework_loop: Mapped[int] = mapped_column(Integer, default=0)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class BankTransactionORM(Base):
    __tablename__ = "bank_transactions"
    txn_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    account_no_masked: Mapped[str | None] = mapped_column(Text)
    bank_name: Mapped[str | None] = mapped_column(Text)
    txn_date: Mapped[date | None] = mapped_column(Date)
    narration: Mapped[str | None] = mapped_column(Text)
    mode: Mapped[str | None] = mapped_column(String(32))
    debit: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), default=0)
    credit: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), default=0)
    balance: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    txn_category: Mapped[str | None] = mapped_column(Text)
    counterparty: Mapped[str | None] = mapped_column(Text)
    is_cheque_return: Mapped[int | None] = mapped_column(Integer, default=0)


class GstReturnORM(Base):
    __tablename__ = "gst_returns"
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), primary_key=True)
    tax_period: Mapped[str] = mapped_column(String(32), primary_key=True)
    gstin_masked: Mapped[str | None] = mapped_column(Text)
    gstr1_outward_taxable_value: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    gstr3b_outward_taxable_value: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    output_tax_liability: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    itc_available_gstr2b: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    itc_claimed_gstr3b: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    tax_paid_cash: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    tax_paid_itc: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    due_date: Mapped[date | None] = mapped_column(Date)
    filing_date: Mapped[date | None] = mapped_column(Date)
    delay_days: Mapped[int | None] = mapped_column(Integer)
    filing_status: Mapped[str | None] = mapped_column(Text)
    late_fee_inr: Mapped[int | None] = mapped_column(Integer)


class ItrRecordORM(Base):
    __tablename__ = "itr_records"
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), primary_key=True)
    financial_year: Mapped[str] = mapped_column(String(16), primary_key=True)
    assessment_year: Mapped[str | None] = mapped_column(String(16))
    itr_form: Mapped[str | None] = mapped_column(String(32))
    presumptive_44ad: Mapped[int | None] = mapped_column(Integer)
    tax_audit_applicable: Mapped[int | None] = mapped_column(Integer)
    gross_receipts: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    net_profit_declared: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    total_income: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    tax_paid: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    filing_date: Mapped[date | None] = mapped_column(Date)
    acknowledgement_no: Mapped[str | None] = mapped_column(Text)
    filed_by_due_date: Mapped[int | None] = mapped_column(Integer)


class FinancialStatementORM(Base):
    __tablename__ = "financial_statements"
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), primary_key=True)
    financial_year: Mapped[str] = mapped_column(String(16), primary_key=True)
    statement_type: Mapped[str | None] = mapped_column(Text)
    revenue: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    cogs: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    gross_profit: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    employee_cost: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    other_opex: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    ebitda: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    depreciation: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    interest_expense: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    pbt: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    tax_expense: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    pat: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    total_assets: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    working_capital_loans: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    term_loans: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    current_maturities_term_loans: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    net_worth: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    trade_payables: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    other_current_liabilities: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    inventory: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    trade_receivables: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    cash_and_bank: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    other_current_assets: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))


class KycRecordORM(Base):
    __tablename__ = "kyc_records"
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), primary_key=True)
    pan_masked: Mapped[str | None] = mapped_column(Text)
    aadhaar_masked: Mapped[str | None] = mapped_column(Text)
    kyc_mode: Mapped[str | None] = mapped_column(Text)
    pan_name_match_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    address_match_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    address_proof_status: Mapped[str | None] = mapped_column(Text)
    video_kyc_status: Mapped[str | None] = mapped_column(Text)
    voice_consent_captured: Mapped[int | None] = mapped_column(Integer)
    sanctions_screen_result: Mapped[str | None] = mapped_column(Text)
    kyc_overall_status: Mapped[str | None] = mapped_column(Text)
    kyc_date: Mapped[date | None] = mapped_column(Date)


class BureauRecordORM(Base):
    __tablename__ = "bureau_records"
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), primary_key=True)
    bureau_report_date: Mapped[date | None] = mapped_column(Date)
    promoter_bureau_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    commercial_cmr_rank: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    active_credit_facilities: Mapped[int | None] = mapped_column(Integer)
    total_outstanding_inr: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    total_sanctioned_inr: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    overdue_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    max_dpd_12m: Mapped[int | None] = mapped_column(Integer)
    enquiries_6m: Mapped[int | None] = mapped_column(Integer)
    written_off_flag: Mapped[int | None] = mapped_column(Integer)
    settled_flag: Mapped[int | None] = mapped_column(Integer)
    suit_filed_flag: Mapped[int | None] = mapped_column(Integer)


class UdyamRecordORM(Base):
    __tablename__ = "udyam_records"
    udyam_number: Mapped[str] = mapped_column(String(64), primary_key=True)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    enterprise_name: Mapped[str | None] = mapped_column(Text)
    category_declared: Mapped[str | None] = mapped_column(Text)
    turnover_declared_inr: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    registration_status: Mapped[str | None] = mapped_column(Text)


class LendingPolicyORM(Base):
    __tablename__ = "lending_policies"
    policy_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    applies_to: Mapped[str] = mapped_column(Text, nullable=False)
    parameter: Mapped[str] = mapped_column(Text, nullable=False)
    operator: Mapped[str] = mapped_column(String(16), nullable=False)
    threshold: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str | None] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(Text, nullable=False)
    action_on_breach: Mapped[str] = mapped_column(Text, nullable=False)
    rule_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str] = mapped_column(Text, nullable=False)
    effective_date: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class PolicyEvaluationORM(Base):
    __tablename__ = "policy_evaluations"
    evaluation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    policy_id: Mapped[str] = mapped_column(ForeignKey("lending_policies.policy_id"), nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, default=1)
    parameter: Mapped[str] = mapped_column(Text, nullable=False)
    observed_value: Mapped[str | None] = mapped_column(Text)
    operator: Mapped[str] = mapped_column(String(16), nullable=False)
    threshold: Mapped[str] = mapped_column(Text, nullable=False)
    result: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(Text, nullable=False)
    action_on_breach: Mapped[str | None] = mapped_column(Text)
    evidence_refs: Mapped[list] = mapped_column(JSON, default=list)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class EvidenceGapORM(Base):
    __tablename__ = "evidence_gaps"
    gap_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    gap_type: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    evidence_involved: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    required_evidence: Mapped[str] = mapped_column(Text, nullable=False)
    affected_module: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="OPEN", nullable=False)
    rework_loop: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentExecutionLogORM(Base):
    __tablename__ = "agent_execution_logs"
    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    correlation_id: Mapped[str | None] = mapped_column(String(64))
    loop_no: Mapped[int] = mapped_column(Integer, default=0)
    trigger: Mapped[str | None] = mapped_column(Text)
    agent: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    fallback_level: Mapped[str | None] = mapped_column(Text)
    error_type: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(Text)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    tool_calls: Mapped[int] = mapped_column(Integer, default=0)
    input_hash: Mapped[str | None] = mapped_column(Text)
    output_hash: Mapped[str | None] = mapped_column(Text)


class AgentFindingORM(Base):
    __tablename__ = "agent_findings"
    finding_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    run_id: Mapped[str | None] = mapped_column(String(64))
    agent_name: Mapped[str] = mapped_column(Text, nullable=False)
    finding_category: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    related_transaction_ids: Mapped[list] = mapped_column(JSON, default=list)
    source_document_refs: Mapped[list] = mapped_column(JSON, default=list)
    recommended_action: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="OPEN")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class LoanProposalORM(Base):
    __tablename__ = "loan_proposals"
    proposal_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    recommended_amount_inr: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    recommended_tenure_months: Mapped[int] = mapped_column(Integer, nullable=False)
    illustrative_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    estimated_emi_inr: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    repayment_frequency: Mapped[str] = mapped_column(String(32), default="MONTHLY")
    collateral_required: Mapped[bool] = mapped_column(Boolean, default=False)
    collateral_notes: Mapped[str | None] = mapped_column(Text)
    risk_mitigations: Mapped[list] = mapped_column(JSON, default=list)
    assumptions: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class CreditAppraisalMemoORM(Base):
    __tablename__ = "credit_appraisal_memos"
    cam_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    executive_summary: Mapped[str] = mapped_column(Text, nullable=False)
    cam_payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    pdf_storage_uri: Mapped[str | None] = mapped_column(Text)
    generated_by: Mapped[str] = mapped_column(Text, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class MockLedgerORM(Base):
    __tablename__ = "mock_ledger"
    ledger_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    entry_date: Mapped[date | None] = mapped_column(Date)
    entry_type: Mapped[str] = mapped_column(Text, nullable=False)
    amount_inr: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date)
    paid_date: Mapped[date | None] = mapped_column(Date)
    dpd: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    outstanding_principal_inr: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    approval_id: Mapped[str | None] = mapped_column(String(64))
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True)


class ApprovalRecordORM(Base):
    __tablename__ = "approval_records"
    approval_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    officer_id: Mapped[str] = mapped_column(ForeignKey("users.user_id"), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    approved_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    approved_tenure_months: Mapped[int | None] = mapped_column(Integer)
    approved_rate_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    decision_reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_refs: Mapped[list] = mapped_column(JSON, default=list)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class VerificationSessionORM(Base):
    __tablename__ = "verification_sessions"
    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    language: Mapped[str] = mapped_column(String(8), default="en")
    consent_captured: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), default="SCHEDULED")
    officer_reviewer_id: Mapped[str | None] = mapped_column(ForeignKey("users.user_id"))
    officer_review_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VoiceInteractionORM(Base):
    __tablename__ = "voice_interactions"
    interaction_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("verification_sessions.session_id"), nullable=False)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    language: Mapped[str] = mapped_column(String(8), default="en")
    speaker: Mapped[str] = mapped_column(String(16), nullable=False)
    transcript_text: Mapped[str] = mapped_column(Text, nullable=False)
    stt_provider: Mapped[str | None] = mapped_column(Text)
    tts_provider: Mapped[str | None] = mapped_column(Text)
    escalated_to_human: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class VideoSessionORM(Base):
    __tablename__ = "video_sessions"
    video_session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("verification_sessions.session_id"), nullable=False)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    recording_uri: Mapped[str | None] = mapped_column(Text)
    checklist: Mapped[list] = mapped_column(JSON, default=list)
    linked_document_ids: Mapped[list] = mapped_column(JSON, default=list)
    review_status: Mapped[str] = mapped_column(String(32), default="PENDING_HUMAN_REVIEW")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class AuditTrailORM(Base):
    __tablename__ = "audit_trail"
    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    borrower_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    actor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    entity_ref: Mapped[str | None] = mapped_column(Text)
    payload_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    prev_event_hash: Mapped[str | None] = mapped_column(String(128))
    event_hash: Mapped[str] = mapped_column(String(128), nullable=False)


class NotificationORM(Base):
    __tablename__ = "notifications"
    notification_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id"), nullable=False)
    case_id: Mapped[str | None] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    channel: Mapped[str] = mapped_column(String(32), default="IN_APP")
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class SectorBenchmarkORM(Base):
    __tablename__ = "sector_benchmarks"
    sector: Mapped[str] = mapped_column(Text, primary_key=True)
    sample_count: Mapped[int | None] = mapped_column(Integer)
    median_ebitda_margin: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    median_current_ratio: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    median_tol_tnw: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    median_dscr: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    median_receivable_days: Mapped[Decimal | None] = mapped_column(Numeric(8, 3))
    median_inventory_days: Mapped[Decimal | None] = mapped_column(Numeric(8, 3))
    approval_rate: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    default_rate_on_sanctioned: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))


class HistoricalCaseORM(Base):
    __tablename__ = "historical_cases"
    case_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.borrower_id"), nullable=False)
    application_date: Mapped[date | None] = mapped_column(Date)
    decision_date: Mapped[date | None] = mapped_column(Date)
    loan_product: Mapped[str | None] = mapped_column(Text)
    requested_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    sanctioned_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    sanctioned_rate_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    tenure_months: Mapped[int | None] = mapped_column(Integer)
    decision: Mapped[str | None] = mapped_column(Text)
    primary_reason_code: Mapped[str | None] = mapped_column(Text)
    risk_score: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    risk_grade: Mapped[str | None] = mapped_column(String(8))
    post_sanction_status_12m: Mapped[str | None] = mapped_column(Text)
    default_flag: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    rework_loops: Mapped[int | None] = mapped_column(Integer, default=0)
