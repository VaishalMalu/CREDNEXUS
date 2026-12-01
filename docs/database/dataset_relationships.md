# CredNexus Dataset Relationships & Cardinality

```mermaid
erDiagram
    borrowers ||--o{ historical_cases : "applies (1:N)"
    borrowers ||--|| udyam_records : "registered_as (1:1)"
    borrowers ||--|| kyc_records : "verified_via (1:1)"
    borrowers ||--|| bureau_records : "credit_profile (1:1)"
    borrowers ||--o{ bank_transactions : "transacts (1:N)"
    borrowers ||--o{ gst_returns : "files_monthly (1:N)"
    borrowers ||--o{ itr_records : "files_yearly (1:N)"
    borrowers ||--o{ financial_statements : "reports_yearly (1:N)"
    historical_cases ||--o{ evidence_repository : "collects (1:N)"
    historical_cases ||--o{ policy_evaluation_fixtures : "evaluated_against (1:N)"
    lending_policies ||--o{ policy_evaluation_fixtures : "defines_rule (1:N)"
    historical_cases ||--o{ agent_execution_logs : "investigated_by (1:N)"
    historical_cases ||--o{ audit_trail : "audited_via_hash_chain (1:N)"
    historical_cases ||--o{ mock_ledger : "sanction_postings (1:N)"
```

## Join Keys
- **Primary Entity Key:** `borrower_id` (e.g. `MSME00001`)
- **Primary Case Key:** `case_id` (e.g. `CASE00001`)
- **Public Reference Isolation:** `public_reference/` templates and `public_india_context.csv` use macro/geography/period keys and **never** join on `borrower_id`.
