-- ============================================================================
-- CredNexus - Migration 003: Supabase / PostgreSQL Dataset Load & Sync Queries
--
-- OPTION A (Recommended for Supabase):
--   Run `python scripts/ingest_dataset_to_supabase.py` with DATABASE_URL set
--   to your Supabase Session Pooler connection string. It performs idempotent,
--   provenance-tracked ingestion of all CSVs in dataset/crednexus_datasets/.
--
-- OPTION B (Direct psql \copy from dataset/crednexus_datasets/):
--   psql "$DATABASE_URL" -f migrations/003_supabase_dataset_load.sql
--
-- OPTION C (Post-load synchronization query - Run in Supabase SQL Editor):
--   After loading borrowers and historical_cases, run the INSERT INTO loan_applications
--   and INSERT INTO evidence_gaps statements below to populate active underwriting cases.
-- ============================================================================

-- Sync historical_cases into active loan_applications for underwriting desk queue
INSERT INTO loan_applications (
    case_id,
    borrower_id,
    product_code,
    application_date,
    requested_amount_inr,
    requested_tenure_months,
    loan_purpose,
    status,
    current_stage,
    rework_loop_count,
    is_synthetic_demo
)
SELECT
    hc.case_id,
    hc.borrower_id,
    CASE
        WHEN b.loan_product ILIKE '%Working Capital%' THEN 'WORKING_CAPITAL_TERM'
        WHEN b.loan_product ILIKE '%CGTMSE%' THEN 'CGTMSE_MSE_LOAN'
        WHEN b.loan_product ILIKE '%GST%' THEN 'GST_INVOICE_LINE'
        ELSE 'MSME_TERM_LOAN'
    END AS product_code,
    COALESCE(hc.application_date, b.application_date, CURRENT_DATE),
    COALESCE(hc.requested_amount_inr, b.requested_amount_inr, 500000.00),
    COALESCE(hc.tenure_months, b.requested_tenure_months, 36),
    COALESCE(b.loan_purpose, 'Working Capital'),
    CASE
        WHEN hc.decision = 'Approved' THEN 'APPROVED'
        WHEN hc.decision = 'Rejected' THEN 'REJECTED'
        ELSE 'READY_FOR_REVIEW'
    END AS status,
    'COMPLETED' AS current_stage,
    COALESCE(hc.rework_loops, 0),
    TRUE
FROM historical_cases hc
JOIN borrowers b ON b.borrower_id = hc.borrower_id
ON CONFLICT (case_id) DO NOTHING;

-- Sync udyam/kyc/business profiles into businesses table
INSERT INTO businesses (
    business_id,
    borrower_id,
    legal_name,
    udyam_number,
    pan_masked,
    incorporation_date,
    industry_category
)
SELECT
    'BUS_' || b.borrower_id,
    b.borrower_id,
    b.business_name,
    u.udyam_number,
    k.pan_masked,
    u.date_of_incorporation,
    b.sector
FROM borrowers b
LEFT JOIN udyam_records u ON u.borrower_id = b.borrower_id
LEFT JOIN kyc_records k ON k.borrower_id = b.borrower_id
ON CONFLICT (borrower_id) DO NOTHING;

-- Verify row counts in Supabase
SELECT 'borrowers' AS table_name, COUNT(*) AS row_count FROM borrowers
UNION ALL SELECT 'loan_applications', COUNT(*) FROM loan_applications
UNION ALL SELECT 'bank_transactions', COUNT(*) FROM bank_transactions
UNION ALL SELECT 'gst_returns', COUNT(*) FROM gst_returns
UNION ALL SELECT 'itr_records', COUNT(*) FROM itr_records
UNION ALL SELECT 'financial_statements', COUNT(*) FROM financial_statements
UNION ALL SELECT 'kyc_records', COUNT(*) FROM kyc_records
UNION ALL SELECT 'bureau_records', COUNT(*) FROM bureau_records
UNION ALL SELECT 'udyam_records', COUNT(*) FROM udyam_records
UNION ALL SELECT 'lending_policies', COUNT(*) FROM lending_policies
UNION ALL SELECT 'evidence_repository', COUNT(*) FROM evidence_repository
UNION ALL SELECT 'policy_evaluation_fixtures', COUNT(*) FROM policy_evaluation_fixtures
UNION ALL SELECT 'agent_execution_logs', COUNT(*) FROM agent_execution_logs
UNION ALL SELECT 'audit_trail', COUNT(*) FROM audit_trail
UNION ALL SELECT 'mock_ledger', COUNT(*) FROM mock_ledger;
