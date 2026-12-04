# CredNexus User & Dataset Guide

This guide explains the seeded user accounts, how the 1,000-case MSME dataset (`../dataset/crednexus_datasets`) is loaded into CredNexus, and how Borrowers, Credit Officers, and Policy Admins use it end-to-end.

---

## 1. User Accounts & Roles

Three pre-seeded accounts are created automatically on local startup (`server/api/bootstrap_dev.py`) with password **`CredNexus@2026`** (in development/POC mode; rotate before production):

| Role | Email | Default Landing Surface | Primary Capabilities |
|---|---|---|---|
| **MSME Borrower** | `borrower@crednexus.in` | Borrower Portal | Linked to `MSME00001` (`CASE00001`). Submit new loan applications, upload Bank/GST/ITR/KYC docs, run 1-click Account Aggregator & DigiLocker pulls, complete Video KYC, and use the multilingual Voice Assistant (EN / தமிழ் / हिन्दी). |
| **Credit Officer** | `officer@crednexus.in` | Loan Management Overview & Queue | Browse/filter/paginate all 1,000 MSME applications, inspect Quick View or full Case Workspace (Financials & Triangulation, Docs & Video KYC, Fraud & Txns, Policy Rules, Evidence Graph, EMI Simulator, CAM PDF), and issue human-gated decisions (`APPROVE`, `RETURN_FOR_REWORK`, `REJECT`). |
| **Policy Admin** | `admin@crednexus.in` | Admin & Governance Console | Monitor LLM/agent latency and token telemetry, toggle/manage the 33 lending policies, review Government & RBI policy intelligence, and inspect the SHA-256 hash-chained audit trail. |

New MSME borrowers can also self-register from the **Create Borrower Account** tab on the login screen (`POST /api/v1/auth/register`), which creates a `borrower` user and isolates their portal to only their own submitted applications.

---

## 2. Dataset Inventory Loaded into CredNexus

Source directory: `../dataset/crednexus_datasets` (`d:\Projects\VirtusaProject\dataset\crednexus_datasets`).

When running locally with SQLite (`DATABASE_URL=sqlite+aiosqlite:///./data/crednexus_local.db` from `server/`), `server/api/bootstrap_dev.py` bulk-loads the complete dataset on startup:

| Dataset File | Target Table | Loaded Rows | Purpose in Application |
|---|---|---:|---|
| `borrowers.csv` | `borrowers` | 1,000 | MSME business profiles, sector, state, vintage, turnover, requested loan terms |
| *(derived per borrower)* | `loan_applications` | 1,000 | Active `CASE00001`–`CASE01000` records in the Underwriting Queue (`READY_FOR_REVIEW`) |
| `historical_cases.csv` | `historical_cases` | 1,000 | Historical sanction/default outcomes used for similar-case memory lookup |
| `kyc_records.csv` | `kyc_records` | 1,000 | Masked PAN/Aadhaar, name/address match scores, sanctions screening status |
| `bureau_records.csv` | `bureau_records` | 1,000 | Promoter bureau score, CMR rank, DPD history, active credit facilities |
| `udyam_records.csv` | `udyam_records` | 1,000 | Udyam registration number, MSME category, registration status |
| `gst_returns.csv` | `gst_returns` | 11,316 | Monthly/quarterly GSTR-1, GSTR-3B outward taxable values, ITC, filing delays |
| `itr_records.csv` | `itr_records` | 2,857 | Assessment-year gross receipts, net profit, tax paid, filing timeliness |
| `financial_statements.csv` | `financial_statements` | 2,919 | Revenue, EBITDA, PAT, net worth, term/working-capital debt, receivables |
| `bank_transactions.csv` | `bank_transactions` | 322,257 | Account-level debit/credit ledger entries, cheque returns, counterparty flows |
| `lending_policies.csv` | `lending_policies` | 33 | Deterministic policy rules (`POL001`–`POL033`) evaluated per case |
| `preprocessed/sector_benchmarks.csv` | `sector_benchmarks` | 12 | Sector median EBITDA margin, DSCR, current ratio, TOL/TNW, approval/default rates |

---

## 3. Role-by-Role Walkthrough

### A. MSME Borrower Workflow (`borrower@crednexus.in`)
1. **Onboarding Tour:** First-time sign-in displays a 3-screen MSME walkthrough (replayable anytime via **Tour** in the top bar).
2. **Active Case Card:** Displays `CASE00001` (`Surya Mart`, `₹21,00,000`), a 4-stage progress bar (**Apply → Docs & KYC → Review → Approval**), and any officer-requested **Evidence Gaps** with 1-click **Upload Now**.
3. **Step 1 — Loan Request:** Use the `−` / `+` amount stepper, quick tenure pills (`12m`–`60m`), and **Recommended MSME Facilities** (`WORKING_CAPITAL_TERM`, `MSME_TERM_LOAN`, `CGTMSE_MSE_LOAN`) with live Monthly EMI preview.
4. **Step 2 — Documents & Instant Fetch:** Upload `BANK_STATEMENT`, `GST_RETURN`, `ITR`, `KYC_PAN`, or `UDYAM_CERT` via the checklist, or trigger **Account Aggregator Fetch** and **DigiLocker KYC / Udyam**.
5. **Step 3 — Video KYC & Voice Help:** Start a consent-based Video KYC session and ask questions in English, Tamil, or Hindi via the Voice Assistant.

### B. Credit Officer Workflow (`officer@crednexus.in`)
1. **Loan Management Overview:** View KPIs, the monthly stacked volume bar chart (hover/click bars for sector breakdown), **In-Process Applications**, **Recent Cases**, and **Export** visible cases to CSV.
2. **Browse All 1,000 Cases:** Search by business name, `CASE_ID`, or `MSME_ID`; filter by status pill; paginate across all 50 pages; or click **Quick View** for a fast case summary modal.
3. **Case Workspace (`Open Desk`):**
   - **Financials & Metrics:** Inspect 24-tick meters (DSCR, FOIR, GST vs Bank mismatch) and the Cash-Flow Triangulation comparison chart, or raise an Evidence Request for the borrower.
   - **Docs & Video KYC:** Review uploaded documents (OCR confidence, duplicate SHA-256 flags) and verify/flag Video KYC sessions.
   - **Run Multi-Agent Underwriting / Delta Recalculate:** Execute the underwriting pipeline, inspect **Fraud & Txns**, **Policy Rules**, **Evidence Graph**, **EMI & Stress Simulator**, and download the **CAM PDF**.
   - **Human Decision Gate:** Adjust sanctioned amount, tenure, and rate, enter mandatory rationale, and click **Approve Sanction**, **Return for Rework**, or **Reject Application**.

### C. Policy Admin Workflow (`admin@crednexus.in`)
1. **Agent & LLM Telemetry:** View active LLM provider health (Groq `openai/gpt-oss-120b` or Ollama `gpt-oss:120b`), execution latency bar chart, token usage, and recent agent runs.
2. **Lending Policies / Gov & Private Intel / Audit Hash Chain:** Toggle active lending policies, compare sector benchmarks, and verify tamper-evident SHA-256 audit events.

---

## 4. Reloading or Ingesting the Dataset

- **Local SQLite (automatic):** If `server/data/crednexus_local.db` is missing or has fewer than 100 borrowers, starting the backend from `server/` (`..\.venv\Scripts\python.exe -m uvicorn api.main:app --reload --port 8000`) automatically loads all 1,000 borrowers and related records.
- **PostgreSQL / Supabase:** Use the ingestion scripts in `server/scripts/`:
  ```powershell
  cd server
  ..\.venv\Scripts\python.exe scripts/ingest_dataset_to_supabase.py --dataset-dir ../../dataset/crednexus_datasets --limit-borrowers 1000
  ```
