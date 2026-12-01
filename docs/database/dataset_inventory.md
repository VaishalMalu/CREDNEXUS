# CredNexus Dataset Inventory

> **Provenance Notice:** All borrower, transaction, GST, ITR, KYC, bureau, and decision records in `dataset/` are **synthetic** and generated for POC underwriting validation. Public aggregate indicators (Udyam, RBI, MoSPI) are stored separately and never joined as borrower-level verification.

## 1. Primary Dataset Pack (`dataset/crednexus_datasets/`)
Generated reproducibly (`generate_dataset.py --n 1000 --seed 42`) covering 1,000 Indian MSMEs (Oct 2024 – Sep 2025 transaction history, Nov 2025 applications, 11-month simulated performance to Nov 2026).

| File | Rows | Columns | Primary Key | Purpose |
|---|---:|---:|---|---|
| `borrowers.csv` | 1,000 | 22 | `borrower_id` | MSME profile, sector, vintage, loan request |
| `historical_cases.csv` | 1,000 | 24 | `case_id` | Case decisions, risk scores, post-sanction status |
| `udyam_records.csv` | 1,000 | 16 | `udyam_number` | Udyam registration, NIC division, declared turnover |
| `kyc_records.csv` | 1,000 | 17 | `borrower_id` | Masked PAN/Aadhaar, video/voice KYC, sanctions screen |
| `bureau_records.csv` | 1,000 | 18 | `borrower_id` | Promoter score, CMR rank, DPD, active credit facilities |
| `bank_transactions.csv` | 322,257 | 13 | `txn_id` | 12-month bank statement transactions, narration, mode |
| `gst_returns.csv` | 11,316 | 15 | `(borrower_id, tax_period)` | GSTR-1 vs GSTR-3B turnover, GSTR-2B ITC, filing delays |
| `itr_records.csv` | 2,857 | 13 | `(borrower_id, financial_year)` | Multi-year ITR receipts, profit, tax paid |
| `financial_statements.csv` | 2,919 | 26 | `(borrower_id, financial_year)` | P&L and Balance Sheet line items |
| `lending_policies.csv` | 33 | 12 | `policy_id` | Configurable policy rules (Hard stop, Soft, Condition) |
| `evidence_repository.csv` | 13,049 | 14 | `evidence_id` | Document inventory, SHA-256, OCR confidence, rework loop |
| `policy_evaluation_fixtures.csv` | 33,000 | 10 | `(case_id, policy_id)` | Expected rule evaluation outputs for validation |
| `agent_execution_logs.csv` | 15,020 | 19 | `run_id` | Multi-agent run telemetry, retries, tokens, fallback |
| `audit_trail.csv` | 19,413 | 11 | `event_id` | SHA-256 hash-chained audit events per case |
| `mock_ledger.csv` | 7,393 | 11 | `ledger_id` | Simulated sanction, disbursement, and EMI postings |

## 2. Preprocessed & Ground-Truth Files (`dataset/crednexus_datasets/preprocessed/`)
| File | Rows | Purpose |
|---|---:|---|
| `bank_monthly_summary.csv` | 11,928 | Monthly credits, debits, closing/avg balance, cheque returns |
| `gst_bank_itr_reconciliation.csv` | 1,000 | Cross-source turnover gaps & anomaly flags |
| `model_features.csv` | 1,000 | Engineered underwriting ratios (DSCR, FOIR, TOL/TNW) |
| `model_features_ml_ready.csv` | 1,000 | Winsorized, imputed, z-scored feature matrix |
| `sector_benchmarks.csv` | 12 | Sector median EBITDA, DSCR, current ratio, approval rate |
| `gap_register_ground_truth.csv` | 806 | Deliberately injected evidence gaps for scoring gap detection |
| `archetype_ground_truth.csv` | 1,000 | Hidden evaluation labels (`clean`, `stressed`, `gst_underreport`, `roundtrip`, `thin_new`, `undisclosed_debt`) |

## 3. Sample & Reference Packs
- `dataset/crednexus_indian_dataset/`: 25-case starter sample pack + `public_india_context.csv` + `public_source_registry.csv`.
- `dataset/CredNexus_Indian_MSME_200_Case_Dataset(1).xlsx`: 200-case Excel workbook for quick inspection.
