# CredNexus Database & Dataset Validation Report

## 1. SQL Migration Audit (`migrations/`)
- `001_crednexus_supabase_schema.sql`: Verified normalized tables, primary/foreign keys, check constraints, and 11 performance indexes (`ix_bank_txn_borrower_date`, `ix_audit_case_ts`, `ix_agent_exec_case_loop`, etc.).
- `002_seed_roles_policies_products.sql`: Verified 4 roles, 13 permissions, 4 loan products, 33 lending policies, 12 sector benchmarks, and 3 demo users (bcrypt hash fixed and verified against `CredNexus@2026`).
- `003_supabase_dataset_load.sql`: Verified idempotent `ON CONFLICT (case_id) DO NOTHING` / `ON CONFLICT (borrower_id) DO NOTHING` synchronization queries.

## 2. Dataset Verification (`dataset/crednexus_datasets/`)
Direct CSV audit executed via Python:
- `borrowers.csv`: 1,000 rows, 22 cols, 0 empty cells
- `historical_cases.csv`: 1,000 rows, 24 cols, 2,254 empty cells (expected for rejected/unobserved fields)
- `udyam_records.csv`: 1,000 rows, 16 cols, 0 empty cells
- `kyc_records.csv`: 1,000 rows, 17 cols, 0 empty cells
- `bureau_records.csv`: 1,000 rows, 18 cols, 46 empty cells (thin-file/NTC cases)
- `gst_returns.csv`: 11,316 rows, 15 cols, 336 empty cells
- `itr_records.csv`: 2,857 rows, 13 cols, 0 empty cells
- `financial_statements.csv`: 2,919 rows, 26 cols, 0 empty cells
- `lending_policies.csv`: 33 rows, 12 cols, 0 empty cells
- `evidence_repository.csv`: 13,049 rows, 14 cols, 14,067 empty cells
- `policy_evaluation_fixtures.csv`: 33,000 rows, 10 cols, 29,451 empty cells
- `agent_execution_logs.csv`: 15,020 rows, 19 cols, 14,691 empty cells
- `audit_trail.csv`: 19,413 rows, 11 cols, 0 empty cells
- `mock_ledger.csv`: 7,393 rows, 11 cols, 5,275 empty cells
- `bank_transactions.csv`: 322,257 rows, 13 cols, 0 empty cells

## 3. Live Supabase Status
- Live Supabase `DATABASE_URL` was not configured in this environment; ingestion against live Supabase PostgreSQL remains to be executed by the user using `scripts/ingest_dataset_to_supabase.py` after running `001` and `002` in Supabase SQL Editor.
