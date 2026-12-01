-- ============================================================================
-- CredNexus - Migration 002: Seed Roles, Permissions, Loan Products,
-- Lending Policies (from dataset/crednexus_datasets/lending_policies.csv),
-- Sector Benchmarks (from dataset/crednexus_datasets/preprocessed/sector_benchmarks.csv),
-- and Demo Users.
-- Run this in Supabase SQL Editor after 001_crednexus_supabase_schema.sql.
-- ============================================================================

-- 1. ROLES
INSERT INTO roles (role_id, role_name, description) VALUES
('ROLE_BORROWER', 'borrower', 'MSME borrower who submits applications, uploads documents, and responds to evidence requests'),
('ROLE_OFFICER', 'credit_officer', 'Human credit officer who reviews AI findings, CAMs, and makes final sanction decisions'),
('ROLE_ADMIN', 'admin', 'Platform administrator managing policies, models, users, datasets, and audit logs'),
('ROLE_AGENT', 'agent_system', 'Scoped AI agent service identity; cannot approve loans, change roles, or alter audit logs')
ON CONFLICT (role_id) DO NOTHING;

-- 2. PERMISSIONS
INSERT INTO permissions (permission_id, permission_code, module_name, description) VALUES
('PERM_APP_CREATE', 'application:create', 'underwriting', 'Create and submit loan applications'),
('PERM_APP_READ_OWN', 'application:read_own', 'underwriting', 'View own loan applications'),
('PERM_APP_READ_ALL', 'application:read_all', 'underwriting', 'View all assigned loan applications'),
('PERM_DOC_UPLOAD', 'document:upload', 'document_intelligence', 'Upload borrower documents'),
('PERM_DOC_REVIEW', 'document:review', 'document_intelligence', 'Inspect documents and extraction results'),
('PERM_UNDERWRITE_RUN', 'underwriting:run_agents', 'underwriting', 'Trigger multi-agent underwriting investigation'),
('PERM_EVIDENCE_REQUEST', 'evidence:request', 'underwriting', 'Request additional evidence from borrower'),
('PERM_CAM_GENERATE', 'cam:generate', 'cam_generation', 'Generate and download Credit Appraisal Memo'),
('PERM_APPROVE_DECISION', 'approval:decide', 'approval_audit', 'Approve, reject, or return loan applications'),
('PERM_LEDGER_POST', 'ledger:post', 'mock_ledger', 'Post approved sanctions to mock banking ledger'),
('PERM_ADMIN_POLICY', 'admin:policy', 'policy_compliance', 'Manage lending policy rules'),
('PERM_ADMIN_USERS', 'admin:users', 'authentication', 'Manage users and roles'),
('PERM_ADMIN_AUDIT', 'admin:audit', 'approval_audit', 'Inspect immutable audit logs and agent metrics')
ON CONFLICT (permission_id) DO NOTHING;

INSERT INTO role_permissions (role_id, permission_id) VALUES
('ROLE_BORROWER', 'PERM_APP_CREATE'),
('ROLE_BORROWER', 'PERM_APP_READ_OWN'),
('ROLE_BORROWER', 'PERM_DOC_UPLOAD'),
('ROLE_OFFICER', 'PERM_APP_READ_ALL'),
('ROLE_OFFICER', 'PERM_DOC_REVIEW'),
('ROLE_OFFICER', 'PERM_UNDERWRITE_RUN'),
('ROLE_OFFICER', 'PERM_EVIDENCE_REQUEST'),
('ROLE_OFFICER', 'PERM_CAM_GENERATE'),
('ROLE_OFFICER', 'PERM_APPROVE_DECISION'),
('ROLE_OFFICER', 'PERM_LEDGER_POST'),
('ROLE_ADMIN', 'PERM_APP_READ_ALL'),
('ROLE_ADMIN', 'PERM_DOC_REVIEW'),
('ROLE_ADMIN', 'PERM_ADMIN_POLICY'),
('ROLE_ADMIN', 'PERM_ADMIN_USERS'),
('ROLE_ADMIN', 'PERM_ADMIN_AUDIT'),
('ROLE_AGENT', 'PERM_DOC_REVIEW'),
('ROLE_AGENT', 'PERM_CAM_GENERATE')
ON CONFLICT DO NOTHING;

-- 3. LOAN PRODUCTS
INSERT INTO loan_products (product_code, product_name, description, min_amount_inr, max_amount_inr, min_tenure_months, max_tenure_months, base_interest_rate_pct, collateral_free_limit_inr) VALUES
('WORKING_CAPITAL_TERM', 'MSME Working Capital Term Loan', 'Cash-flow backed working capital facility for registered MSMEs', 100000.00, 25000000.00, 12, 60, 10.75, 1000000.00),
('MSME_TERM_LOAN', 'MSME Business Expansion Term Loan', 'Medium-term capital expenditure and business expansion loan', 250000.00, 50000000.00, 12, 84, 10.50, 1000000.00),
('CGTMSE_MSE_LOAN', 'CGTMSE Collateral-Free MSE Loan', 'Collateral-free credit facility covered under CGTMSE guarantee norms', 100000.00, 10000000.00, 12, 60, 11.25, 10000000.00),
('GST_INVOICE_LINE', 'GST Cash-Flow Credit Line', 'Revolving working capital line sized to GST-verified turnover', 100000.00, 15000000.00, 6, 36, 11.00, 1000000.00)
ON CONFLICT (product_code) DO NOTHING;

-- 4. LENDING POLICIES (33 Rules from dataset/crednexus_datasets/lending_policies.csv)
INSERT INTO lending_policies (policy_id, category, applies_to, parameter, operator, threshold, unit, severity, action_on_breach, rule_text, source_type, effective_date) VALUES
('POL001', 'KYC', 'ALL products', 'kyc_overall_status', '==', 'Complete', '-', 'Hard stop', 'Reject / hold until KYC complete', 'KYC must be complete (PAN, address, video/voice KYC) before sanction.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL002', 'KYC', 'ALL products', 'sanctions_screen_result', '!=', 'Confirmed Match', '-', 'Hard stop', 'Reject and escalate to compliance', 'No confirmed sanctions/watchlist match.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL003', 'Bureau', 'ALL products', 'promoter_bureau_score', '>=', '600', 'score', 'Hard stop', 'Reject', 'Promoter bureau score below 600 is a hard stop.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL004', 'Bureau', 'ALL products', 'promoter_bureau_score', '>=', '650', 'score', 'Soft - officer override', 'Officer review; consider reduced limit', 'Promoter score preferred at 650 or above; NTC/thin file goes to officer.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL005', 'Bureau', 'ALL products', 'max_dpd_12m', '<', '90', 'days', 'Hard stop', 'Reject', 'No 90+ DPD in last 12 months (IRAC: >90 days overdue = NPA).', 'Regulatory reference - VERIFY current circular before citing', '2025-04-01'),
('POL006', 'Bureau', 'ALL products', 'max_dpd_12m', '<=', '30', 'days', 'Soft - officer override', 'Officer review', 'Max DPD in 12 months preferred at 30 or below (SMA-1 starts at 31 days).', 'Regulatory reference - VERIFY current circular before citing', '2025-04-01'),
('POL007', 'Bureau', 'ALL products', 'written_off_flag', '==', '0', 'flag', 'Hard stop', 'Reject', 'No written-off or suit-filed accounts.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL008', 'Cash flow', 'ALL products', 'dscr_bank_verified', '>=', '1.0', 'x', 'Hard stop', 'Reject', 'DSCR below 1.0x on bank-verified obligations is a hard stop.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL009', 'Cash flow', 'ALL products', 'dscr_bank_verified', '>=', '1.25', 'x', 'Soft - officer override', 'Reduce amount / add collateral', 'Target DSCR of 1.25x or above (pro-forma with proposed EMI).', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL010', 'Cash flow', 'ALL products', 'foir', '<=', '0.65', 'ratio', 'Soft - officer override', 'Reduce amount', 'Fixed obligations to income ratio at most 65%.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL011', 'Cash flow', 'ALL products', 'avg_balance_to_emi', '>=', '1.5', 'x', 'Soft - officer override', 'Request additional liquidity evidence', 'Average bank balance at least 1.5x monthly obligations.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL012', 'Business', 'ALL products', 'vintage_years', '>=', '1.0', 'years', 'Hard stop', 'Reject', 'Minimum 1 year in business.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL013', 'Business', 'ALL products', 'vintage_years', '>=', '2.0', 'years', 'Soft - officer override', 'Add promoter guarantee / conditions', 'Preferred vintage 2 years or more.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL014', 'Business', 'ALL products', 'udyam_status', '==', 'Active', '-', 'Soft - officer override', 'Request updated Udyam', 'Udyam registration must be active.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL015', 'Reconciliation', 'ALL products', 'gst_vs_bank_mismatch_pct', 'abs<=', '0.3', 'ratio', 'Hard stop', 'Refer to fraud desk', 'Bank business credits vs GST turnover gap above 30% is a hard stop.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL016', 'Reconciliation', 'ALL products', 'gst_vs_bank_mismatch_pct', 'abs<=', '0.15', 'ratio', 'Soft - officer override', 'Request sales ledger and reconciliation', 'Gap above 15% needs evidence.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL017', 'Reconciliation', 'ALL products', 'gstr1_vs_3b_gap_pct', 'abs<=', '0.1', 'ratio', 'Soft - officer override', 'Request GSTR-1 vs 3B explanation', 'GSTR-1 vs GSTR-3B turnover gap at most 10%.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL018', 'Reconciliation', 'ALL products', 'excess_itc_pct', '<=', '0.05', 'ratio', 'Soft - officer override', 'Request ITC reconciliation', 'ITC claimed should not exceed GSTR-2B eligible ITC by more than 5%.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL019', 'Compliance', 'ALL products', 'gst_avg_delay_days', '<=', '10', 'days', 'Soft - officer override', 'Officer review', 'Average GSTR-3B filing delay at most 10 days.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL020', 'Conduct', 'ALL products', 'bounce_count_12m', '<=', '3', 'count', 'Soft - officer override', 'Request explanation', 'At most 3 cheque returns in 12 months.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL021', 'Fraud', 'ALL products', 'roundtrip_share_detected', '<', '0.1', 'ratio', 'Hard stop', 'Refer to fraud desk', 'Circular same-party credit/debit flows of 10% or more of credits = fraud referral.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL022', 'Fraud', 'ALL products', 'undisclosed_liab_pct', '<', '0.25', 'ratio', 'Hard stop', 'Request all lender statements', 'Bureau outstanding exceeding declared debt by 25% or more = undisclosed liabilities.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL023', 'Balance sheet', 'ALL products', 'tol_tnw', '<=', '3.5', 'x', 'Soft - officer override', 'Reduce amount', 'Total outside liabilities / tangible net worth at most 3.5x.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL024', 'Balance sheet', 'ALL products', 'current_ratio', '>=', '1.1', 'x', 'Soft - officer override', 'Reduce WC limit', 'Current ratio at least 1.1x.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL025', 'Collateral', 'ALL products', 'collateral_coverage', '>=', '1.0', 'x', 'Soft - officer override', 'Add security', 'Collateral coverage of 1.0x for loans above INR 1,000,000 unless CGTMSE-covered.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL026', 'Collateral', 'ALL products', 'requested_amount_inr', '<=', '1000000', 'INR', 'Condition', 'Collateral-free eligible', 'Collateral-free window for MSE loans (RBI instruction; confirm current limit).', 'Regulatory reference - VERIFY current circular before citing', '2025-04-01'),
('POL027', 'Sizing', 'ALL products', 'loan_to_turnover_pct', '<=', '0.25', 'ratio', 'Soft - officer override', 'Reduce amount', 'Requested amount at most 25% of annual turnover (illustrative sizing).', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL028', 'Documentation', 'ALL products', 'bank_months_present', '>=', '12', 'months', 'Condition', 'Request missing months', '12 months of bank statements required.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL029', 'Documentation', 'ALL products', 'itr_years_filed', '>=', '2', 'years', 'Condition', 'Request ITRs', 'At least 2 years of ITR (3 preferred) unless vintage is under 3 years.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL030', 'Pricing', 'ALL products', 'risk_grade', '==', 'A', '% p.a.', 'Condition', 'Price at 9.50%+', 'Grade A base rate 9.50% (product premium applies).', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL031', 'Pricing', 'ALL products', 'risk_grade', '==', 'B', '% p.a.', 'Condition', 'Price at 10.00%+', 'Grade B base rate 10.00%.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL032', 'Pricing', 'ALL products', 'risk_grade', '==', 'C', '% p.a.', 'Condition', 'Price at 10.75%+', 'Grade C base rate 10.75%.', 'Synthetic bank policy (illustrative)', '2025-04-01'),
('POL033', 'Pricing', 'ALL products', 'risk_grade', '==', 'D', '% p.a.', 'Condition', 'Price at 12.00%+', 'Grade D base rate 12.00%; E grade not lendable.', 'Synthetic bank policy (illustrative)', '2025-04-01')
ON CONFLICT (policy_id) DO NOTHING;

-- 5. SECTOR BENCHMARKS (12 sectors from dataset/crednexus_datasets/preprocessed/sector_benchmarks.csv)
INSERT INTO sector_benchmarks (sector, sample_count, median_ebitda_margin, median_current_ratio, median_tol_tnw, median_dscr, median_receivable_days, median_inventory_days, approval_rate, default_rate_on_sanctioned) VALUES
('Education & Training', 29, 0.2100, 1.0140, 1.4260, 2.7400, 20.650, 0.000, 0.5170, 0.0670),
('Fabricated Metal Products', 95, 0.1490, 2.0410, 0.4590, 2.2570, 61.770, 50.131, 0.6210, 0.0340),
('Food & Beverage Service', 61, 0.1530, 0.7000, 0.8920, 2.0940, 1.974, 5.738, 0.6560, 0.0750),
('Food Products', 131, 0.1400, 1.5100, 0.7300, 2.1880, 35.621, 39.423, 0.5880, 0.0390),
('Human Health Services', 20, 0.2000, 1.2430, 0.6780, 2.7000, 25.514, 10.318, 0.7000, 0.2140),
('IT Services', 41, 0.2440, 1.6540, 2.2760, 3.3930, 48.859, 0.000, 0.6830, 0.0360),
('Land Transport & Logistics', 65, 0.1530, 1.1380, 0.4550, 2.0920, 32.800, 3.010, 0.5690, 0.0810),
('Motor Vehicle Parts', 57, 0.1550, 2.2210, 0.4540, 2.1570, 67.605, 44.292, 0.6140, 0.0860),
('Retail Trade', 172, 0.0890, 1.1040, 5.8470, 1.2390, 5.319, 45.608, 0.4480, 0.1170),
('Rubber & Plastics', 82, 0.1350, 1.8760, 0.5300, 1.9350, 51.623, 44.212, 0.5000, 0.0490),
('Wearing Apparel', 110, 0.1230, 2.1660, 0.7170, 1.6500, 58.040, 49.119, 0.5180, 0.0530),
('Wholesale Trade', 137, 0.0500, 1.5560, 2.3550, 0.7710, 41.865, 35.611, 0.2190, 0.1000)
ON CONFLICT (sector) DO NOTHING;

-- 6. DEMO USERS (Password for all demo accounts: CredNexus@2026 — rotate before external deployment)
INSERT INTO users (user_id, email, full_name, password_hash, role_id, preferred_language, is_active, is_verified) VALUES
('USR_ADMIN_001', 'admin@crednexus.in', 'CredNexus System Administrator', '$2b$12$bCyVqVWYMhzLvIT51NsXGuMjCGNHfOjEdI.AK9KeeqzpUsT09ON86', 'ROLE_ADMIN', 'en', TRUE, TRUE),
('USR_OFFICER_001', 'officer@crednexus.in', 'Arvind Krishnan (Senior Credit Officer)', '$2b$12$bCyVqVWYMhzLvIT51NsXGuMjCGNHfOjEdI.AK9KeeqzpUsT09ON86', 'ROLE_OFFICER', 'en', TRUE, TRUE),
('USR_BORROWER_001', 'borrower@crednexus.in', 'Sri Murugan Auto Components', '$2b$12$bCyVqVWYMhzLvIT51NsXGuMjCGNHfOjEdI.AK9KeeqzpUsT09ON86', 'ROLE_BORROWER', 'ta', TRUE, TRUE)
ON CONFLICT (user_id) DO NOTHING;
