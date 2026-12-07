-- ============================================================================
-- CredNexus - Enterprise Agentic MSME Loan Underwriting Platform
-- Migration 001: Complete Normalized PostgreSQL Schema (Supabase-Ready)
-- Run this script directly in the Supabase SQL Editor.
-- All borrower/transaction data in the POC dataset is synthetic.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ----------------------------------------------------------------------------
-- 1. AUTHENTICATION & RBAC
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS roles (
    role_id TEXT PRIMARY KEY,
    role_name TEXT UNIQUE NOT NULL,
    description TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS permissions (
    permission_id TEXT PRIMARY KEY,
    permission_code TEXT UNIQUE NOT NULL,
    module_name TEXT NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS role_permissions (
    role_id TEXT NOT NULL REFERENCES roles(role_id) ON DELETE CASCADE,
    permission_id TEXT NOT NULL REFERENCES permissions(permission_id) ON DELETE CASCADE,
    PRIMARY KEY (role_id, permission_id)
);

CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role_id TEXT NOT NULL REFERENCES roles(role_id),
    preferred_language TEXT NOT NULL DEFAULT 'en' CHECK (preferred_language IN ('en', 'ta', 'hi')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_verified BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ----------------------------------------------------------------------------
-- 2. BORROWER, BUSINESS & LOAN PRODUCTS
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS loan_products (
    product_code TEXT PRIMARY KEY,
    product_name TEXT NOT NULL,
    description TEXT NOT NULL,
    min_amount_inr NUMERIC(16, 2) NOT NULL,
    max_amount_inr NUMERIC(16, 2) NOT NULL,
    min_tenure_months INTEGER NOT NULL,
    max_tenure_months INTEGER NOT NULL,
    base_interest_rate_pct NUMERIC(5, 2) NOT NULL,
    collateral_free_limit_inr NUMERIC(16, 2) NOT NULL DEFAULT 1000000.00,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS borrowers (
    borrower_id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES users(user_id),
    business_name TEXT NOT NULL,
    constitution TEXT,
    owner_name TEXT,
    owner_age INTEGER,
    sector TEXT,
    nic_division INTEGER,
    activity_type TEXT,
    state TEXT,
    district TEXT,
    pin_code TEXT,
    business_address TEXT,
    contact_email TEXT,
    contact_phone TEXT,
    vintage_years NUMERIC(6, 2),
    employees INTEGER,
    msme_category TEXT,
    annual_turnover_ttm_inr NUMERIC(16, 2),
    application_date DATE,
    loan_product TEXT,
    loan_purpose TEXT,
    requested_amount_inr NUMERIC(16, 2),
    requested_tenure_months INTEGER NOT NULL,
    proposed_rate_pct NUMERIC(6, 2),
    collateral_type TEXT,
    collateral_value_inr NUMERIC(16, 2),
    data_origin TEXT NOT NULL DEFAULT 'synthetic_poc',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS businesses (
    business_id TEXT PRIMARY KEY,
    borrower_id TEXT NOT NULL UNIQUE REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    legal_name TEXT NOT NULL,
    udyam_number TEXT,
    gstin_masked TEXT,
    pan_masked TEXT,
    incorporation_date DATE,
    registered_address TEXT,
    industry_category TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ----------------------------------------------------------------------------
-- 3. UNDERWRITING CASES & LOAN APPLICATIONS
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS loan_applications (
    case_id TEXT PRIMARY KEY,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    assigned_officer_id TEXT REFERENCES users(user_id),
    product_code TEXT REFERENCES loan_products(product_code),
    application_date DATE NOT NULL DEFAULT CURRENT_DATE,
    requested_amount_inr NUMERIC(16, 2) NOT NULL,
    requested_tenure_months INTEGER,
    loan_purpose TEXT,
    application_details JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN (
        'DRAFT', 'SUBMITTED', 'DOCUMENT_INTAKE', 'UNDER_INVESTIGATION',
        'EVIDENCE_REQUESTED', 'REWORK_IN_PROGRESS', 'READY_FOR_REVIEW',
        'APPROVED', 'REJECTED', 'RETURNED'
    )),
    current_stage TEXT NOT NULL DEFAULT 'INTAKE',
    rework_loop_count INTEGER NOT NULL DEFAULT 0,
    is_synthetic_demo BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS historical_cases (
    case_id TEXT PRIMARY KEY,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    application_date DATE,
    decision_date DATE,
    loan_product TEXT,
    requested_amount_inr NUMERIC(16, 2),
    sanctioned_amount_inr NUMERIC(16, 2),
    sanctioned_rate_pct NUMERIC(6, 2),
    tenure_months INTEGER,
    decision TEXT,
    primary_reason_code TEXT,
    hard_stops TEXT,
    soft_flags TEXT,
    risk_score NUMERIC(8, 4),
    risk_grade TEXT,
    officer_id TEXT,
    credit_committee_required INTEGER,
    manual_turnaround_days INTEGER,
    post_sanction_status_12m TEXT,
    max_dpd_post_sanction NUMERIC(8, 2),
    default_flag NUMERIC(4, 2),
    evidence_requests_raised NUMERIC(6, 2),
    critical_or_high_gaps NUMERIC(6, 2),
    rework_loops INTEGER DEFAULT 0
);

-- ----------------------------------------------------------------------------
-- 4. DOCUMENT INTELLIGENCE & EVIDENCE REPOSITORY
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS documents (
    document_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    doc_type TEXT NOT NULL,
    file_name TEXT NOT NULL,
    mime_type TEXT,
    file_size_bytes BIGINT,
    storage_uri TEXT,
    upload_channel TEXT DEFAULT 'portal',
    current_version INTEGER NOT NULL DEFAULT 1,
    processing_status TEXT NOT NULL DEFAULT 'PENDING',
    ocr_confidence NUMERIC(5, 4),
    sha256 TEXT,
    is_duplicate BOOLEAN NOT NULL DEFAULT FALSE,
    linked_gap_id TEXT,
    rework_loop INTEGER NOT NULL DEFAULT 0,
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS document_versions (
    version_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    file_name TEXT NOT NULL,
    storage_uri TEXT,
    sha256 TEXT NOT NULL,
    page_count INTEGER,
    ocr_confidence NUMERIC(5, 4),
    processing_status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (document_id, version_number)
);

CREATE TABLE IF NOT EXISTS extracted_data (
    extraction_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL DEFAULT 1,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    field_name TEXT NOT NULL,
    field_value TEXT,
    numeric_value NUMERIC(18, 4),
    reporting_period TEXT,
    source_page INTEGER,
    confidence NUMERIC(5, 4),
    needs_manual_review BOOLEAN NOT NULL DEFAULT FALSE,
    extracted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Dataset compatibility table (maps directly to evidence_repository.csv)
CREATE TABLE IF NOT EXISTS evidence_repository (
    evidence_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    doc_type TEXT,
    file_name TEXT,
    upload_channel TEXT,
    received_date DATE,
    page_count INTEGER,
    sha256 TEXT,
    status TEXT,
    ocr_confidence NUMERIC(5, 4),
    extracted_fields_count INTEGER,
    rework_loop INTEGER,
    linked_gap_id TEXT
);

-- ----------------------------------------------------------------------------
-- 5. FINANCIAL, BANKING, GST, ITR, KYC, BUREAU, UDYAM RECORDS
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS udyam_records (
    udyam_number TEXT PRIMARY KEY,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    enterprise_name TEXT,
    type_of_organisation TEXT,
    major_activity TEXT,
    nic_division INTEGER,
    nic_description TEXT,
    state TEXT,
    district TEXT,
    date_of_incorporation DATE,
    registration_date DATE,
    investment_plant_machinery_inr NUMERIC(16, 2),
    turnover_declared_inr NUMERIC(16, 2),
    category_declared TEXT,
    employees INTEGER,
    registration_status TEXT
);

CREATE TABLE IF NOT EXISTS kyc_records (
    borrower_id TEXT PRIMARY KEY REFERENCES borrowers(borrower_id),
    pan_synthetic TEXT,
    pan_masked TEXT,
    aadhaar_masked TEXT,
    kyc_mode TEXT,
    pan_name_match_score NUMERIC(6, 4),
    address_match_score NUMERIC(6, 4),
    address_proof_status TEXT,
    video_kyc_status TEXT,
    liveness_score NUMERIC(6, 4),
    face_match_score NUMERIC(6, 4),
    voice_consent_captured INTEGER,
    sanctions_screen_result TEXT,
    pep_flag INTEGER,
    adverse_media_flag INTEGER,
    kyc_overall_status TEXT,
    kyc_date DATE
);

CREATE TABLE IF NOT EXISTS bureau_records (
    borrower_id TEXT PRIMARY KEY REFERENCES borrowers(borrower_id),
    bureau_report_date DATE,
    promoter_bureau_score NUMERIC(6, 2),
    commercial_cmr_rank NUMERIC(6, 2),
    active_credit_facilities INTEGER,
    total_outstanding_inr NUMERIC(16, 2),
    total_sanctioned_inr NUMERIC(16, 2),
    overdue_amount_inr NUMERIC(16, 2),
    max_dpd_12m INTEGER,
    dpd30_count_12m INTEGER,
    dpd60_count_12m INTEGER,
    dpd90_count_12m INTEGER,
    enquiries_6m INTEGER,
    written_off_flag INTEGER,
    settled_flag INTEGER,
    suit_filed_flag INTEGER,
    credit_utilization_pct NUMERIC(6, 2),
    oldest_account_age_months INTEGER
);

CREATE TABLE IF NOT EXISTS bank_accounts (
    account_id TEXT PRIMARY KEY,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    account_no_masked TEXT NOT NULL,
    bank_name TEXT NOT NULL,
    account_type TEXT DEFAULT 'CURRENT',
    is_primary BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS bank_transactions (
    txn_id TEXT PRIMARY KEY,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    account_no_masked TEXT,
    bank_name TEXT,
    txn_date DATE,
    narration TEXT,
    mode TEXT,
    debit NUMERIC(16, 2) DEFAULT 0,
    credit NUMERIC(16, 2) DEFAULT 0,
    balance NUMERIC(16, 2),
    txn_category TEXT,
    counterparty TEXT,
    is_cheque_return INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS gst_returns (
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    gstin_masked TEXT,
    tax_period TEXT NOT NULL,
    gstr1_outward_taxable_value NUMERIC(16, 2),
    gstr3b_outward_taxable_value NUMERIC(16, 2),
    output_tax_liability NUMERIC(16, 2),
    itc_available_gstr2b NUMERIC(16, 2),
    itc_claimed_gstr3b NUMERIC(16, 2),
    tax_paid_cash NUMERIC(16, 2),
    tax_paid_itc NUMERIC(16, 2),
    due_date DATE,
    filing_date DATE,
    delay_days INTEGER,
    filing_status TEXT,
    late_fee_inr INTEGER,
    PRIMARY KEY (borrower_id, tax_period)
);

CREATE TABLE IF NOT EXISTS itr_records (
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    assessment_year TEXT,
    financial_year TEXT NOT NULL,
    itr_form TEXT,
    presumptive_44ad INTEGER,
    tax_audit_applicable INTEGER,
    gross_receipts NUMERIC(16, 2),
    net_profit_declared NUMERIC(16, 2),
    total_income NUMERIC(16, 2),
    tax_paid NUMERIC(16, 2),
    filing_date DATE,
    acknowledgement_no TEXT,
    filed_by_due_date INTEGER,
    PRIMARY KEY (borrower_id, financial_year)
);

CREATE TABLE IF NOT EXISTS financial_statements (
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    financial_year TEXT NOT NULL,
    statement_type TEXT,
    revenue NUMERIC(16, 2),
    cogs NUMERIC(16, 2),
    gross_profit NUMERIC(16, 2),
    employee_cost NUMERIC(16, 2),
    other_opex NUMERIC(16, 2),
    ebitda NUMERIC(16, 2),
    depreciation NUMERIC(16, 2),
    interest_expense NUMERIC(16, 2),
    pbt NUMERIC(16, 2),
    tax_expense NUMERIC(16, 2),
    pat NUMERIC(16, 2),
    fixed_assets NUMERIC(16, 2),
    inventory NUMERIC(16, 2),
    trade_receivables NUMERIC(16, 2),
    cash_and_bank NUMERIC(16, 2),
    other_current_assets NUMERIC(16, 2),
    total_assets NUMERIC(16, 2),
    trade_payables NUMERIC(16, 2),
    other_current_liabilities NUMERIC(16, 2),
    working_capital_loans NUMERIC(16, 2),
    term_loans NUMERIC(16, 2),
    current_maturities_term_loans NUMERIC(16, 2),
    net_worth NUMERIC(16, 2),
    PRIMARY KEY (borrower_id, financial_year)
);

-- ----------------------------------------------------------------------------
-- 6. DETERMINISTIC METRICS, BENCHMARKS, EVIDENCE GAPS & GRAPH
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sector_benchmarks (
    sector TEXT PRIMARY KEY,
    sample_count INTEGER,
    median_ebitda_margin NUMERIC(8, 4),
    median_current_ratio NUMERIC(8, 4),
    median_tol_tnw NUMERIC(8, 4),
    median_dscr NUMERIC(8, 4),
    median_receivable_days NUMERIC(8, 3),
    median_inventory_days NUMERIC(8, 3),
    approval_rate NUMERIC(6, 4),
    default_rate_on_sanctioned NUMERIC(6, 4)
);

CREATE TABLE IF NOT EXISTS financial_metrics (
    metric_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    version INTEGER NOT NULL DEFAULT 1,
    total_credits_inr NUMERIC(16, 2),
    total_debits_inr NUMERIC(16, 2),
    avg_monthly_balance_inr NUMERIC(16, 2),
    annualised_bank_credits_inr NUMERIC(16, 2),
    gst_turnover_inr NUMERIC(16, 2),
    itr_gross_receipts_inr NUMERIC(16, 2),
    fs_revenue_inr NUMERIC(16, 2),
    gst_vs_bank_mismatch_pct NUMERIC(8, 4),
    gstr1_vs_3b_gap_pct NUMERIC(8, 4),
    excess_itc_pct NUMERIC(8, 4),
    dscr NUMERIC(8, 4),
    foir NUMERIC(8, 4),
    tol_tnw NUMERIC(8, 4),
    current_ratio NUMERIC(8, 4),
    avg_balance_to_emi NUMERIC(8, 4),
    bounce_count_12m INTEGER,
    roundtrip_share_detected NUMERIC(8, 4),
    undisclosed_liab_pct NUMERIC(8, 4),
    bank_months_present INTEGER,
    itr_years_filed INTEGER,
    calculated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS evidence_gaps (
    gap_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    gap_type TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('Critical', 'High', 'Medium', 'Low')),
    evidence_involved TEXT,
    description TEXT NOT NULL,
    required_evidence TEXT NOT NULL,
    affected_module TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'REQUESTED', 'SUBMITTED', 'RESOLVED', 'WAIVED')),
    rework_loop INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS transaction_relationships (
    relationship_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    source_txn_id TEXT REFERENCES bank_transactions(txn_id),
    target_txn_id TEXT REFERENCES bank_transactions(txn_id),
    counterparty TEXT,
    relationship_type TEXT NOT NULL,
    amount_inr NUMERIC(16, 2),
    days_apart INTEGER,
    suspicion_score NUMERIC(5, 4),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ----------------------------------------------------------------------------
-- 7. POLICIES, PROPOSALS, CAM & LEDGER
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS lending_policies (
    policy_id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    applies_to TEXT NOT NULL,
    parameter TEXT NOT NULL,
    operator TEXT NOT NULL,
    threshold TEXT NOT NULL,
    unit TEXT,
    severity TEXT NOT NULL,
    action_on_breach TEXT NOT NULL,
    rule_text TEXT NOT NULL,
    source_type TEXT NOT NULL,
    effective_date TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS policy_evaluations (
    evaluation_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    policy_id TEXT NOT NULL REFERENCES lending_policies(policy_id),
    policy_version INTEGER NOT NULL DEFAULT 1,
    parameter TEXT NOT NULL,
    observed_value TEXT,
    operator TEXT NOT NULL,
    threshold TEXT NOT NULL,
    result TEXT NOT NULL CHECK (result IN ('PASS', 'FAIL', 'NOT_APPLICABLE', 'DATA_MISSING')),
    severity TEXT NOT NULL,
    action_on_breach TEXT,
    evidence_refs JSONB DEFAULT '[]'::jsonb,
    evaluated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS policy_evaluation_fixtures (
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    policy_id TEXT NOT NULL,
    parameter TEXT,
    observed_value TEXT,
    operator TEXT,
    threshold TEXT,
    result TEXT,
    severity TEXT,
    action_on_breach TEXT,
    PRIMARY KEY (case_id, policy_id)
);

CREATE TABLE IF NOT EXISTS loan_proposals (
    proposal_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    version INTEGER NOT NULL DEFAULT 1,
    recommended_amount_inr NUMERIC(16, 2) NOT NULL,
    recommended_tenure_months INTEGER NOT NULL,
    illustrative_rate_pct NUMERIC(5, 2) NOT NULL,
    estimated_emi_inr NUMERIC(16, 2) NOT NULL,
    repayment_frequency TEXT NOT NULL DEFAULT 'MONTHLY',
    collateral_required BOOLEAN NOT NULL DEFAULT FALSE,
    collateral_notes TEXT,
    risk_mitigations JSONB DEFAULT '[]'::jsonb,
    assumptions JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS credit_appraisal_memos (
    cam_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    version INTEGER NOT NULL DEFAULT 1,
    executive_summary TEXT NOT NULL,
    cam_payload JSONB NOT NULL,
    pdf_storage_uri TEXT,
    generated_by TEXT NOT NULL,
    generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS mock_ledger (
    ledger_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    entry_date DATE,
    entry_type TEXT NOT NULL,
    amount_inr NUMERIC(16, 2) NOT NULL,
    due_date DATE,
    paid_date DATE,
    dpd INTEGER DEFAULT 0,
    status TEXT NOT NULL,
    outstanding_principal_inr NUMERIC(16, 2),
    approval_id TEXT,
    idempotency_key TEXT UNIQUE
);

-- ----------------------------------------------------------------------------
-- 8. MULTI-AGENT EXECUTION, FINDINGS & EVIDENCE GRAPH
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS agent_execution_logs (
    run_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    correlation_id TEXT,
    loop_no INTEGER NOT NULL DEFAULT 0,
    trigger TEXT,
    agent TEXT NOT NULL,
    started_at TIMESTAMPTZ,
    ended_at TIMESTAMPTZ,
    duration_ms BIGINT,
    status TEXT NOT NULL,
    retry_count INTEGER DEFAULT 0,
    fallback_level TEXT,
    error_type TEXT,
    model TEXT,
    tokens_in INTEGER DEFAULT 0,
    tokens_out INTEGER DEFAULT 0,
    tool_calls INTEGER DEFAULT 0,
    input_hash TEXT,
    output_hash TEXT
);

CREATE TABLE IF NOT EXISTS agent_findings (
    finding_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    run_id TEXT REFERENCES agent_execution_logs(run_id),
    agent_name TEXT NOT NULL,
    finding_category TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('Critical', 'High', 'Medium', 'Low', 'Info')),
    confidence NUMERIC(5, 4),
    title TEXT NOT NULL,
    explanation TEXT NOT NULL,
    related_transaction_ids JSONB DEFAULT '[]'::jsonb,
    source_document_refs JSONB DEFAULT '[]'::jsonb,
    recommended_action TEXT,
    status TEXT NOT NULL DEFAULT 'OPEN',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS evidence_references (
    ref_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    source_node_type TEXT NOT NULL,
    source_node_id TEXT NOT NULL,
    target_node_type TEXT NOT NULL,
    target_node_id TEXT NOT NULL,
    relationship_label TEXT NOT NULL,
    weight NUMERIC(5, 4) DEFAULT 1.0,
    metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ----------------------------------------------------------------------------
-- 9. VOICE, VIDEO, APPROVALS, NOTIFICATIONS & AUDIT HASH CHAIN
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS verification_sessions (
    session_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    channel TEXT NOT NULL CHECK (channel IN ('VOICE', 'VIDEO')),
    language TEXT NOT NULL DEFAULT 'en',
    consent_captured BOOLEAN NOT NULL DEFAULT FALSE,
    consent_timestamp TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'SCHEDULED',
    officer_reviewer_id TEXT REFERENCES users(user_id),
    officer_review_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS voice_interactions (
    interaction_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES verification_sessions(session_id) ON DELETE CASCADE,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    language TEXT NOT NULL DEFAULT 'en',
    speaker TEXT NOT NULL CHECK (speaker IN ('BORROWER', 'VOICE_AGENT', 'OFFICER')),
    transcript_text TEXT NOT NULL,
    stt_provider TEXT,
    tts_provider TEXT,
    escalated_to_human BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS video_sessions (
    video_session_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES verification_sessions(session_id) ON DELETE CASCADE,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    recording_uri TEXT,
    checklist JSONB NOT NULL DEFAULT '[]'::jsonb,
    linked_document_ids JSONB DEFAULT '[]'::jsonb,
    review_status TEXT NOT NULL DEFAULT 'PENDING_HUMAN_REVIEW',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS approval_records (
    approval_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL REFERENCES borrowers(borrower_id),
    officer_id TEXT NOT NULL REFERENCES users(user_id),
    decision TEXT NOT NULL CHECK (decision IN ('APPROVE', 'REJECT', 'RETURN_FOR_REWORK')),
    approved_amount_inr NUMERIC(16, 2),
    approved_tenure_months INTEGER,
    approved_rate_pct NUMERIC(5, 2),
    decision_reason TEXT NOT NULL,
    evidence_refs JSONB DEFAULT '[]'::jsonb,
    decided_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS notifications (
    notification_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(user_id),
    case_id TEXT,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    channel TEXT NOT NULL DEFAULT 'IN_APP',
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_trail (
    event_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    borrower_id TEXT NOT NULL,
    event_ts TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actor_type TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    entity_ref TEXT,
    payload_hash TEXT NOT NULL,
    prev_event_hash TEXT,
    event_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dataset_import_runs (
    import_id TEXT PRIMARY KEY,
    source_file TEXT NOT NULL,
    file_sha256 TEXT NOT NULL,
    rows_read INTEGER NOT NULL,
    rows_inserted INTEGER NOT NULL,
    rows_skipped_duplicate INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    imported_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (source_file, file_sha256)
);

-- ----------------------------------------------------------------------------
-- 10. PERFORMANCE INDEXES
-- ----------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS ix_bank_txn_borrower_date ON bank_transactions (borrower_id, txn_date);
CREATE INDEX IF NOT EXISTS ix_bank_txn_counterparty ON bank_transactions (borrower_id, counterparty);
CREATE INDEX IF NOT EXISTS ix_audit_case_ts ON audit_trail (case_id, event_ts);
CREATE INDEX IF NOT EXISTS ix_agent_exec_case_loop ON agent_execution_logs (case_id, loop_no);
CREATE INDEX IF NOT EXISTS ix_policy_eval_case ON policy_evaluations (case_id, result);
CREATE INDEX IF NOT EXISTS ix_pef_case_result ON policy_evaluation_fixtures (case_id, result);
CREATE INDEX IF NOT EXISTS ix_findings_case ON agent_findings (case_id, severity);
CREATE INDEX IF NOT EXISTS ix_gaps_case_status ON evidence_gaps (case_id, status);
CREATE INDEX IF NOT EXISTS ix_evidence_refs_case ON evidence_references (case_id);
CREATE INDEX IF NOT EXISTS ix_loan_apps_status ON loan_applications (status);
CREATE INDEX IF NOT EXISTS ix_mock_ledger_case ON mock_ledger (case_id, entry_date);
