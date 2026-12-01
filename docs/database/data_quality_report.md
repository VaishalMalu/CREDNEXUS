# CredNexus Data Quality & Provenance Report

## 1. Deliberately Injected Quality & Risk Scenarios
The `crednexus_datasets` pack intentionally includes realistic MSME data gaps and fraud/stress patterns (documented in `gap_register_ground_truth.csv` and `archetype_ground_truth.csv`):
- **Clean (`~66%`):** Consistent bank, GST, ITR, and bureau records.
- **Stressed (`~14%`):** Frequent cheque returns (`is_cheque_return = 1`), overdrawn balances, late GST filings (`delay_days > 10`), DPD history.
- **GST Underreporting (`~7%`):** Bank business credits exceed GSTR-3B outward taxable value by `> 15%` or `> 30%`, or excess ITC claims (`itc_claimed_gstr3b > itc_available_gstr2b`).
- **Round-Trip / Circular Flows (`~5%`):** Same-party RTGS/NEFT credit and debit within 1–3 days of approximately equal amounts.
- **Undisclosed Debt (`~3%`):** Bureau `total_outstanding_inr` and bank EMI debits exceed declared `working_capital_loans + term_loans` in `financial_statements`.
- **Thin / New-to-Credit (`~5%`):** `< 2` years vintage, missing ITR years, thin/no-hit bureau history.

## 2. Missing Value & Null Handling Rules
1. **Zero vs. Missing:** Numeric `0` (e.g., `overdue_amount_inr = 0`) is treated as an observed zero; `NULL` / empty string is treated as `DATA_MISSING` and triggers `DATA_MISSING` in policy evaluation rather than failing silently.
2. **PII Masking:** `pan_synthetic` is a synthetic placeholder; `pan_masked`, `aadhaar_masked`, `gstin_masked`, and `account_no_masked` are pre-masked. All LLM prompts pass through `PIIMasker` before inference.
3. **Audit Chain Integrity:** `audit_trail.csv` maintains a per-case SHA-256 hash chain (`prev_event_hash -> event_hash`), verified during ingestion and runtime.
4. **Idempotency:** `scripts/ingest_dataset_to_supabase.py` tracks `(source_file, file_sha256)` in `dataset_import_runs` and uses `ON CONFLICT DO NOTHING` to prevent duplicate imports.
