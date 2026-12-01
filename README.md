# CredNexus — Enterprise Agentic MSME Loan Underwriting Desk

**Competition:** Virtusa Jatayu Season 6 – Stage 2 (POC Development Phase)  
**Team:** Jatayu Deploy · **Institution:** Sri Manakula Vinayagar Engineering College, Puducherry  
**Architecture:** Modular Monolith · Clean Architecture · Domain-Driven Design  

> **Core Governance Principle:** *AI investigates and recommends. Deterministic Python systems calculate and enforce policy. The human Credit Officer decides.*

---

## 1. Executive Summary

Indian MSME loan underwriting is fragmented across bank statements, GST returns (GSTR-1 / GSTR-3B / GSTR-2B), Income Tax Returns (ITR), financial statements, KYC, Udyam registration, and credit bureau reports. Manual reconciliation causes slow turnaround times, inconsistent decisions, and poor evidence traceability.

**CredNexus** transforms MSME underwriting into an evidence-driven, auditable multi-agent workflow:
- **Deterministic Financial & Policy Math:** LLMs never compute EMI, DSCR, FOIR, TOL/TNW, or override hard policy rules.
- **Closed-Loop Delta Recalculation:** When missing or inconsistent evidence is requested and re-uploaded, only affected downstream investigations re-run—unchanged upstream agents are skipped.
- **Human-in-the-Loop Governance:** AI generates an evidence-linked Credit Appraisal Memo (CAM PDF), while sanction posting to the Mock Core-Banking Ledger requires explicit Credit Officer approval and an idempotency key.

---

## 2. System Architecture

```mermaid
flowchart TB
    subgraph Client["Presentation Layer (React 18 + TypeScript + Tailwind CSS)"]
        UI_B["Borrower Portal (Application, Doc Upload, AA Consent, Voice EN/TA/HI, Video KYC)"]
        UI_O["Credit Officer Desk (Queue, Financials, Fraud Graph, 33 Rules, Evidence Graph, EMI Sim, CAM PDF)"]
        UI_A["Admin Console (Policy Config, Gov & Private Intel, Agent Telemetry, Audit Hash Chain)"]
    end

    subgraph API["API Gateway & Security Layer (Python + Litestar)"]
        AUTH["JWT Auth & RBAC Guard"]
        SEC["PII Masker (PAN/Aadhaar/GSTIN) & OWASP LLM01 Prompt-Injection Guard"]
        REST["Versioned REST (/api/v1/*) & Real-Time SSE (/api/v1/aa/stream)"]
    end

    subgraph Orch["Multi-Agent Orchestration (Agno + A2A Blackboard)"]
        MO["Master Underwriting Orchestrator (DAG + Delta Recalculation Engine)"]
        BB["Shared Case-File Blackboard & A2A Messages"]
        A_DOC["Document Agent (PyMuPDF)"]
        A_CASH["Cash-Flow Agent"]
        A_FRD["Fraud Agent (Txn Graph)"]
        A_RSK["Credit Risk Agent"]
        A_POL["Policy Agent (33 Rules)"]
        A_STR["Loan Structuring Agent"]
        A_CAM["CAM Agent (ReportLab PDF)"]
    end

    subgraph Det["Deterministic Domain Engines & Integrations"]
        FIN["Financial Engine (EMI, DSCR, FOIR, GST-Bank-ITR Reconciliation)"]
        AA["Account Aggregator (AA) Consent & FIP Sandbox"]
        VV["Voice (EN/TA/HI) & Consent Video Verification"]
        LED["Idempotent Mock Core-Banking Ledger"]
        AUD["Immutable SHA-256 Hash-Chained Audit Trail"]
    end

    subgraph Data["Persistence & Model Runtime"]
        LLM["Ollama (gpt-oss:120b) + Explicit Deterministic Fallback"]
        DB[("Supabase PostgreSQL (Normalized Schema & Synthetic MSME Dataset)")]
        FS["Secure File Storage (MIME + Size + SHA-256 Dedup)"]
    end

    UI_B --> REST
    UI_O --> REST
    UI_A --> REST
    REST --> AUTH --> SEC
    SEC --> MO
    MO <--> BB
    MO --> A_DOC & A_CASH & A_FRD & A_RSK & A_POL & A_STR & A_CAM
    A_CASH & A_FRD & A_RSK & A_POL & A_STR --> FIN
    A_CASH & A_CAM --> LLM
    REST --> AA & VV & LED & AUD
    AA & LED & AUD & BB --> DB
    A_DOC --> FS
```

---

## 3. Multi-Agent Collaboration & Delta Recalculation Flow

```mermaid
sequenceDiagram
    actor Borrower
    actor Officer as Credit Officer
    participant API as Litestar API
    participant Orch as Master Orchestrator
    participant Doc as Document & CashFlow Agents
    participant Fraud as Fraud & Risk Agents
    participant Pol as Policy & Structuring Agents
    participant CAM as CAM & Audit Ledger

    Officer->>API: POST /underwriting/cases/{id}/run
    API->>Orch: Load SharedCaseBlackboard
    Orch->>Doc: Run Document & Cash-Flow Analysis
    Orch->>Fraud: Run Transaction Graph & Risk Scoring
    Orch->>Pol: Evaluate 33 Lending Policies & Size Loan
    Orch->>CAM: Generate Evidence-Linked CAM PDF
    Orch-->>Officer: Present Findings, Evidence Graph & Gaps

    Note over Officer,Borrower: Scenario C — GST vs Bank Mismatch Detected
    Officer->>API: Raise Evidence Gap (gst_reconciliation)
    Borrower->>API: Upload Sales Ledger CSV (SHA-256 verified)
    Officer->>API: POST /run (changed_modules: ["gst_reconciliation"])
    Orch->>Doc: Skip document_agent (SKIPPED_UNCHANGED) & Re-run cashflow_agent
    Orch->>Fraud: Skip fraud_agent (SKIPPED_UNCHANGED) & Update credit_risk_agent
    Orch->>Pol: Re-evaluate Policies & Loan Proposal
    Orch->>CAM: Generate Updated CAM Version

    Note over Officer,CAM: Mandatory Human Approval Gate
    Officer->>API: POST /decision (APPROVE + Mandatory Reason)
    API->>CAM: Append SHA-256 Audit Event & Post Idempotent Mock Ledger Entry
```

---

## 4. Database Architecture (Supabase PostgreSQL)

```mermaid
erDiagram
    users ||--o{ borrowers : "owns"
    borrowers ||--o{ loan_applications : "submits"
    borrowers ||--|| kyc_records : "verified_by"
    borrowers ||--|| bureau_records : "scored_by"
    borrowers ||--|| udyam_records : "registered_as"
    borrowers ||--o{ bank_transactions : "transacts"
    borrowers ||--o{ gst_returns : "files"
    borrowers ||--o{ itr_records : "files"
    borrowers ||--o{ financial_statements : "reports"
    loan_applications ||--o{ documents : "attaches"
    loan_applications ||--o{ evidence_gaps : "tracks"
    loan_applications ||--o{ agent_execution_logs : "runs"
    loan_applications ||--o{ agent_findings : "produces"
    loan_applications ||--o{ policy_evaluations : "checked_against"
    lending_policies ||--o{ policy_evaluations : "defines"
    loan_applications ||--o{ loan_proposals : "sizes"
    loan_applications ||--o{ credit_appraisal_memos : "generates"
    loan_applications ||--o{ approval_records : "decided_by"
    loan_applications ||--o{ mock_ledger : "posts_sanction"
    loan_applications ||--o{ audit_trail : "hash_chained"
```

---

## 5. Technology Stack

| Layer | Technology |
|---|---|
| **Frontend** | React 18, TypeScript, Tailwind CSS v4, Vite, Lucide Icons, i18n (`en`, `ta`, `hi`) |
| **Backend API** | Python 3.12+, Litestar, Pydantic v2, Uvicorn, Server-Sent Events (SSE) |
| **Agent Runtime** | Agno (`3.2+`), A2A-compatible `SharedCaseBlackboard` & `A2AMessage` contracts |
| **LLM Runtime** | Ollama (`gpt-oss:120b` primary) + explicit logged `deterministic_rules` fallback |
| **Database** | Supabase PostgreSQL (SQLAlchemy 2.0 async + `asyncpg` / `psycopg`), SQLite test harness |
| **Document & PDF** | PyMuPDF (`fitz`) extraction + ReportLab CAM PDF generation |
| **Voice & Video** | Multilingual Web Speech STT/TTS (`en-IN`, `ta-IN`, `hi-IN`) + Sarvam/Pipecat adapter + Webcam `MediaRecorder` |
| **Testing & CI** | Pytest, `pytest-asyncio`, Litestar `AsyncTestClient`, GitHub Actions, Docker Compose |

---

## 6. Repository Structure

```text
crednexus-stage2/
├── apps/
│   ├── api/                        # Litestar REST & SSE controllers, auth/RBAC dependencies
│   └── web/                        # React + TypeScript + Tailwind enterprise portal
├── src/crednexus/
│   ├── modules/                    # 15 isolated business modules (financial_engine, fraud, policy, cam, ledger, etc.)
│   ├── agents/                     # Master Orchestrator, Agno runtime, specialist A2A agents
│   ├── infrastructure/             # Supabase/SQLAlchemy ORM, LLM router, AA sandbox, file storage, case memory
│   └── shared/                     # Config, exceptions, JWT/RBAC, PII masker, OWASP LLM01 guard, contracts
├── migrations/                     # Supabase SQL DDL (001), seed rules/policies (002), dataset sync (003)
├── scripts/                        # Idempotent Supabase PostgreSQL & PostgREST dataset ingestion scripts
├── tests/                          # Unit, security, and end-to-end ASGI integration tests
├── docs/
│   ├── architecture/               # System architecture documentation
│   ├── database/                   # Dataset inventory, relationships, and data quality report
│   └── verification/               # 8 stage-2 audit & verification reports
├── docker/                         # API & Web Dockerfiles
├── docker-compose.yml
└── pyproject.toml
```

---

## 7. Quick Start (Supabase + Local Development)

### Step 1: Initialize Supabase Schema & Seed Data
In your **Supabase Dashboard → SQL Editor**, execute in order:
1. [`migrations/001_crednexus_supabase_schema.sql`](migrations/001_crednexus_supabase_schema.sql)
2. [`migrations/002_seed_roles_policies_products.sql`](migrations/002_seed_roles_policies_products.sql)

### Step 2: Configure Environment & Ingest Dataset
```powershell
cd crednexus-stage2
copy .env.example .env
# Populate SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, and DATABASE_URL in .env

# Option A: Ingest via Supabase PostgREST HTTPS API
.\.venv\Scripts\python.exe scripts/ingest_dataset_via_supabase_rest.py --dataset-dir ../dataset/crednexus_datasets --limit-borrowers 50

# Option B: Ingest directly via PostgreSQL Session Pooler DSN
.\.venv\Scripts\python.exe scripts/ingest_dataset_to_supabase.py --dataset-dir ../dataset/crednexus_datasets --limit-borrowers 100
```

### Step 3: Run Backend, Frontend & Tests
```powershell
# Terminal 1 — Backend API (http://127.0.0.1:8000, OpenAPI at /schema)
cd crednexus-stage2
.\.venv\Scripts\uvicorn.exe apps.api.main:app --reload --port 8000

# Terminal 2 — Frontend Portal (http://localhost:5173)
cd crednexus-stage2\apps\web
npm install
npm run dev

# Run Full Automated Test Suite (13/13 unit, security & E2E tests)
cd crednexus-stage2
.\.venv\Scripts\pytest.exe -v
```

### Demo Accounts (POC Synthetic Data — Password: `CredNexus@2026`)
| Role | Email | Capabilities |
|---|---|---|
| **Credit Officer** | `officer@crednexus.in` | Underwriting desk, run agents, delta recalc, evidence requests, CAM PDF, approve/reject, mock ledger |
| **Borrower** | `borrower@crednexus.in` | Loan applications, document upload, AA consent fetch, multilingual voice assistant, video KYC |
| **Administrator** | `admin@crednexus.in` | 33 lending policies, Gov & Private policy intelligence, agent/LLM telemetry, SHA-256 audit logs |

---

## 8. Provenance & Governance Disclaimers

- **Synthetic Data:** All borrower, transaction, GST, ITR, KYC, and bureau records in the POC dataset are synthetic (`SYN-*` / `MSME*`). Live Account Aggregator, GSTN, DigiLocker, and Core Banking integrations are represented via clearly labeled sandbox adapters.
- **Model Execution (`gpt-oss:120b`):** When Ollama is not reachable on `OLLAMA_BASE_URL`, `LLMProviderRouter` logs an explicit `explicit_fallback` status to `agent_execution_logs` and uses deterministic rules—never silently switching models or fabricating financial calculations.
- **Verification Reports:** Complete audit evidence is documented in [`docs/verification/`](docs/verification/).
