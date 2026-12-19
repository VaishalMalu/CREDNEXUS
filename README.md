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
- **Closed-Loop Delta Recalculation:** When missing or inconsistent evidence is requested and re-uploaded, only affected downstream investigations re-run—unchanged upstream agents are skipped (`SKIPPED_UNCHANGED`).
- **Human-in-the-Loop Governance:** AI generates an evidence-linked Credit Appraisal Memo (CAM PDF), while sanction posting to the Mock Core-Banking Ledger requires explicit Credit Officer approval and an idempotency key.

### Recent Upgrades (A2A, UTCP, Agents & Supabase)
- **Official A2A Protocol (JSON-RPC 2.0):** Added `/.well-known/agent.json` and `/.well-known/agent-card.json` discovery, `tasks/send` / `tasks/get` / `tasks/cancel` endpoints, centralized `JsonRpcMethod` enum, typed `DataPart`/`TextPart` payloads, `X-Correlation-ID` + `Authorization` forwarding, and HTTPS downgrade protection.
- **UTCP Tool Discovery (`GET /utcp`):** Added native UTCP manual endpoint and `UtcpClient` with role-based tag filtering and `${VAR}` client-side auth substitution for deterministic financial, reconciliation, and fraud-graph tools.
- **Agent Hardening & Evidence-Based Confidence:** Hardened `VideoVerificationAgent` (isolated checklist state, key-based consent lookup, `biometric_claim=False`) and replaced static confidence scores in `document_agent`, `fraud_agent`, and `policy_agent` with evidence-backed scoring.
- **Live Supabase PostgreSQL Wiring:** Connected backend `asyncpg` engine to Supabase Shared Session Pooler (`41` verified `public` tables).

### Plain-English Overview (Use Case, Solution, Innovations, Features & Tech Stack)

- **Use Case:** Indian MSMEs apply for business loans using messy bank statements, GST returns, ITRs, Udyam certificates, KYC, and credit bureau reports. Credit Officers currently spend days manually cross-checking these files.
- **Our Solution (How the Workflow Works in Plain English):**
  1. **Upload & Extract:** The borrower uploads documents; the Document Agent reads them and tags every number with its exact source file, page number, and confidence score.
  2. **Check Cash & Fraud:** Deterministic Python engines calculate real operating cash flow (DSCR/FOIR, shadow debt, 4-way Bank–GST–ITR alignment) while the Fraud Agent checks for circular trading loops.
  3. **Score Risk & Policy:** The Risk and Policy Agents check bureau history and 33 RBI/internal lending rules, then the Structuring Agent suggests safe loan options.
  4. **Human Approval:** The CAM Agent generates an evidence-linked PDF memo, and **only a human Credit Officer** can approve and post the sanction to the Mock Core-Banking Ledger.
- **Key Innovations:**
  - **4-Pillar Hybrid AI:** LLMs never do financial math—deterministic Python engines handle all ratios and 33 policy rules.
  - **Closed-Loop Delta Recalculation:** If a borrower uploads a missing document, only affected downstream agents re-run (`SKIPPED_UNCHANGED` for the rest).
  - **UTCP + Official A2A:** Agents discover tools in 1 hop via `GET /utcp` and communicate over JSON-RPC 2.0 (`/.well-known/agent.json`, `tasks/send`).
  - **Honest Governance:** `VideoVerificationAgent` never fakes biometrics (`biometric_claim=False`), and every action is recorded in a SHA-256 hash-chained audit trail.
- **Core Features:** Borrower Portal (KYB intake, AA/DigiLocker sandboxes, Voice EN/TA/HI, Video KYC), Credit Officer Desk (queue, fraud graph, 33 rules, evidence graph, EMI simulator, CAM PDF), Admin Console (policy config, telemetry, audit chain).
- **Tech Stack:** React 18 + TypeScript + Tailwind CSS (Frontend) · Python + Litestar + SQLAlchemy Async (Backend) · Agno 3.2 + A2A + UTCP (Agents) · Supabase PostgreSQL (`41` tables) · Ollama (`gpt-oss:120b`) / OpenAI-compatible + Sarvam AI (Voice).

#### Visual Workflow (Borrower, Credit Officer & Admin)
```mermaid
flowchart TB
    B["<b>1. Borrower</b><br/>Applies with PAN/Udyam/GSTIN, uploads Bank/GST/ITR docs, and completes Voice or Video KYC"]
    E["<b>2. CredNexus AI + Deterministic Engine</b><br/>Reads docs with page citations → Checks cash flow & fraud graph → Runs 33 policy rules → Creates CAM PDF"]
    O{"<b>3. Credit Officer</b><br/>Reviews evidence & CAM PDF"}
    L["<b>Approved:</b> Sanction posted to Mock Core Ledger + SHA-256 Audit Trail"]
    A["<b>4. Admin</b><br/>Configures 33 lending rules, loan products & monitors agent telemetry"]

    B --> E --> O
    O -- "Approve" --> L
    O -- "Request Missing Docs" --> B
    A -. "Sets Rules & Caps" .-> E
    L -. "Logs Audit Hash" .-> A
```

#### Tech Stack Overview
| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Tailwind CSS, Vite |
| **Backend API** | Python, Litestar (Async ASGI), Pydantic v2, SQLAlchemy 2.0 Async |
| **Multi-Agent & Protocols** | Agno 3.2, Official A2A (JSON-RPC 2.0), UTCP (`GET /utcp`) |
| **Deterministic Engines** | Python Financial/Reconciliation Engine, Transaction Graph Fraud, 33-Rule Policy Engine, ReportLab PDF |
| **Database & Storage** | Supabase PostgreSQL (`41` tables via `asyncpg` Shared Session Pooler), SHA-256 Deduplicated File Storage |
| **LLM & Voice** | Ollama (`gpt-oss:120b`) / OpenAI-Compatible + Deterministic Fallback, Sarvam AI (EN/TA/HI) |

#### Implementation Status & Next Steps (Completed vs. Partial / External)
| Area | Status | Details & What Is Needed Next |
| :--- | :--- | :--- |
| **Core Underwriting & 10 Agno Agents** | Completed | Deterministic financial/reconciliation/fraud-graph/33-policy engines, evidence-based confidence, and `SourceLineagePointer` schemas. |
| **A2A (JSON-RPC 2.0) & UTCP (`/utcp`)** | Completed | `/.well-known/agent.json`, `tasks/send`, `tasks/get`, `tasks/cancel`, `JsonRpcMethod`, and `UtcpClient` role-based filtering. |
| **Supabase PostgreSQL** | Completed | Connected via `postgresql+asyncpg://` Shared Session Pooler with `41` verified `public` tables. |
| **Borrower & Officer UI** | Completed | Production KYB intake (Entity PAN, Debt/Bank, `>₹20L` Collateral, RBI Consents) + Officer Document Checklist (`Received`/`Pending` + `Ask Borrower to Upload`). |
| **Video/Voice PD & Live WebRTC** | Partial | DB-backed PD & Live Call scheduling/response/completion APIs and deterministic geofence/fact-check/triage engines are live; **needs external LiveKit/STUN-TURN & S3/MinIO** for live media relay/recording. |
| **Multi-Worker Scale & Out-of-Band Alerts** | External Needed | **Needs Redis** for multi-worker `GLOBAL_A2A_TASK_STORE`, **SMTP/SMS/WhatsApp** webhooks, and live **Ollama/OpenAI + `SARVAM_API_KEY`**. |

---

## 2. System Architecture

```mermaid
flowchart TB
    subgraph Client["Presentation Layer (React 18 + TypeScript + Tailwind CSS)"]
        UI_B["Borrower Portal (KYB Intake: GSTIN/Udyam/PAN, Doc Upload, AA & DigiLocker, Voice EN/TA/HI, Video KYC, Onboarding Tour)"]
        UI_O["Credit Officer Desk (Loan Mgmt Queue, Quick-View, Working Capital Cap & Bureau/Udyam/KYC Snapshot, Fraud Graph, 33 Rules, Evidence Graph, EMI Sim, CAM PDF)"]
        UI_A["Admin Console (Policy Config, Gov & Private Intel, Agent Telemetry, Audit Hash Chain)"]
    end

    subgraph API["API Gateway & Security Layer (Python + Litestar)"]
        AUTH["JWT Auth & RBAC Guard"]
        SEC["PII Masker (PAN/Aadhaar/GSTIN) & OWASP LLM01 Prompt-Injection Guard"]
        REST["Versioned REST (/api/v1/*) & Real-Time SSE (/api/v1/aa/stream)"]
    end

    subgraph Orch["Multi-Agent Orchestration (Agno 3.2 + A2A Blackboard)"]
        MO["Master Underwriting Orchestrator (DAG + Delta Recalculation Engine)"]
        BB["Shared Case-File Blackboard & A2A Messages"]
        A_DOC["Document Agent (PyMuPDF + Tesseract OCR)"]
        A_CASH["Cash-Flow Agent"]
        A_FRD["Fraud Agent (Txn Graph)"]
        A_RSK["Credit Risk Agent"]
        A_POL["Policy Agent (33 Rules)"]
        A_STR["Loan Structuring Agent"]
        A_CAM["CAM Agent (ReportLab PDF)"]
        A_VV["Voice Agent (EN/TA/HI) & Video Agent"]
    end

    subgraph Det["Deterministic Domain Engines & Integrations"]
        FIN["Financial Engine (EMI, DSCR, FOIR, Working Capital Cap 20% Turnover, GST-Bank-ITR Reconciliation)"]
        AA["Account Aggregator (AA) & DigiLocker Consent Sandboxes"]
        LED["Idempotent Mock Core-Banking Ledger"]
        AUD["Immutable SHA-256 Hash-Chained Audit Trail"]
    end

    subgraph Data["Persistence & Model Runtime"]
        LLM["Ollama (gpt-oss:120b) + Explicit Deterministic Fallback"]
        DB[("Supabase PostgreSQL / SQLite Dev + CI Fallback Seeding")]
        FS["Secure File Storage (MIME + Size + SHA-256 Dedup)"]
    end

    UI_B --> REST
    UI_O --> REST
    UI_A --> REST
    REST --> AUTH --> SEC
    SEC --> MO
    MO <--> BB
    MO --> A_DOC & A_CASH & A_FRD & A_RSK & A_POL & A_STR & A_CAM
    REST --> A_VV
    A_CASH & A_FRD & A_FRD & A_RSK & A_POL & A_STR --> FIN
    A_CASH & A_CAM --> LLM
    REST --> AA & LED & AUD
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

## 5. Implemented & Verified Features (Current State)

- **10 Dedicated Agent Modules (`server/src/crednexus/agents/`):** `orchestrator` (Agno `Team` + cyclic `max_hops=12` supervisor), `document_agent`, `cashflow_agent`, `fraud_agent`, `credit_risk_agent`, `policy_agent`, `loan_structuring_agent`, `cam_agent`, `voice_agent`, and `video_agent`, backed by `agno 3.2.1` (`CredNexusAgnoModel` + `arun`), Pydantic v2 `DeterministicToolRegistry`, `SharedCaseBlackboard`, and bidirectional `A2AMessage` handoffs.
- **Official A2A Protocol (`server/api/controllers/a2a.py` & `a2a_client.py`):** Standards-compliant `GET /.well-known/agent.json` Agent Card discovery, `POST /a2a` JSON-RPC 2.0 (`tasks/send`, `tasks/get`, `tasks/cancel`) with `submitted -> working -> completed` lifecycle and `Artifact` outputs, `A2ARuntimeClient` dynamic discovery, and an adversarial **`OBJECTION`** A2A debate loop (auto-applying a 10% haircut + mandatory covenant when fraud/GST variance triggers).
- **Cash-Flow Quality, Intra-Month Troughs & Shadow Debt (`calculator.py`):** Inflow Purity Filter (`non_operating_credits_inr`, `inflow_purity_ratio`), Intra-Month Liquidity Troughs (`intra_month_trough_inr`, `trough_below_emi_flag`), 20% revenue shock stress (`stressed_dscr_20pct_shock`), and Shadow Debt / Informal EMI periodicity & NACH/fintech detector (`shadow_emi_detected_inr`, `true_foir_with_shadow_debt`).
- **CredNexus Constitution-Aligned MSME Checklist, RBI 2026 Guardrails & Counterfactual Offers:** Entity-constitution & `> ₹7.5 Cr` Working Capital checklist (`constitution_checklist.py`), **RBI ₹20 Lakh collateral-free MSE cap** (effective April 1, 2026), **14-working-day SLA tracking** (`<= ₹25 Lakh`), automated **Key Fact Statement (KFS)**, **STP vs. Assisted routing**, **Turnover-Indexed Working Capital Cap (20% turnover)**, and 3 **Counterfactual Safe Counter-Offers** (`TICKET_RIGHT_SIZING`, `SEASONAL_STEP_UP_EMI`, `DEBT_CONSOLIDATION_BT`).
- **Indian Banking KYB, Concentration Risk & Borrower Queries:** Borrower intake captures `GSTIN`, `Udyam`, and `PAN` (masked to `udyam_records` & `kyc_records`); the Officer Desk surfaces Promoter CIBIL, Commercial CMR, Inflow Purity/Shadow Debt radar, Counter-Offers, Counterparty Concentration (`top2_counterparty_concentration_pct`), and one-click **Auto-Drafted Query-to-Borrower** items citing exact `txn_id`s.
- **Token-Aware Complexity Routing & Security:** `LLMProviderRouter` enforces `task_complexity` (`low`/`medium`/`high`) and per-case `case_token_budget`, alongside JWT + bcrypt auth, RBAC, Indian PII masking, OWASP LLM01 prompt-injection defense, SHA-256 hash-chained audit trail, and human-gated idempotent Mock Core-Banking Ledger.
- **Document Intelligence & OCR:** PyMuPDF PDF extraction + `pytesseract` OCR adapter + semantic document-type keyword verification (`NEEDS_REVIEW` flagging) + SHA-256 duplicate detection.
- **Loan Management & Borrower UX:** Upgraded Credit Officer Queue (`Loan Management Overview` with visual charts, tick-meter cards, pagination, quick-view modal) + post-login 3-slide Indian MSME Onboarding Tour + Account Aggregator & DigiLocker sandboxes + Real-Time SSE & Gov/Private Policy Intelligence + Interactive Evidence Graph & CAM PDF + Multilingual (`en`, `ta`, `hi`) Voice & Video KYC.
- **Automated Dataset Bootstrap & CI/CD:** `server/api/bootstrap_dev.py` auto-loads the 1,000-case synthetic dataset when present (see [Dataset & User Guide](docs/user-guide/dataset_and_user_guide.md)) or falls back to deterministic CI seed cases (`CASE00001`, `CASE00003`, `POL001`, `POL009`, KYC/Udyam). GitHub Actions ([ci.yml](.github/workflows/ci.yml)) runs `backend-tests` and `frontend-build` on every push/PR to `main`.
- **Verified Test & Build Status:** `pytest -v` in `server/` (**22/22 passing** locally with dataset) and `tsc --noEmit` / `npm run build` passing in CI.

---

## 6. Virtusa Jatayu Stage 2 Alignment & Pending Items

### Virtusa Stage 2 Requirements Status
| Requirement | Status | Notes |
|---|---|---|
| Working Model (Full-Stack Live Demo) | **Implemented & Verified** | React + Litestar + Supabase / SQLite Dev + CI (`backend-tests` & `frontend-build` green) |
| Documented Modular Code & Architecture Docs | **Implemented & Verified** | `docs/architecture/`, `docs/database/`, `docs/verification/`, [Dataset & User Guide](docs/user-guide/dataset_and_user_guide.md) |
| Word Architecture Document (`Sample Architecture Document.doc` template) | **Pending Manual Completion** | Fill Virtusa's `.doc` template from `docs/architecture/system_architecture.md` |
| Final Evaluation Pitch Deck (20m pitch + 10m Q&A) | **Pending Manual Completion** | Due Dec 31, 2026 |

### Pending External / Production Integrations
1. **Ollama `gpt-oss:120b` Runtime:** Configured in `provider.py` and `agno_runtime.py`; requires a GPU/high-RAM host running `ollama run gpt-oss:120b`. Until connected, `LLMProviderRouter` executes `explicit_fallback` (`deterministic_rules`) and logs it transparently.
2. **Live External Keys (Production Roadmap):** `SARVAM_API_KEY` (production STT/TTS), licensed RBI Account Aggregator FIP credentials, NeGD DigiLocker OAuth2 credentials, and live Core Banking System (CBS) APIs.
3. **Demo Credential Rotation:** Seeded POC accounts (`CredNexus@2026`) must be rotated or removed before any external/public deployment.

---

## 7. Project Structure (`client/` & `server/`)

```text
CREDNEXUS/
├── client/                  # React 18 + TypeScript + Tailwind CSS + Vite frontend
│   ├── public/
│   ├── src/
│   │   ├── @types/
│   │   ├── api/
│   │   ├── components/
│   │   ├── features/        # auth, borrower, underwriting, admin
│   │   ├── hooks/
│   │   ├── i18n/
│   │   └── utils/
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   └── vite.config.ts
├── server/                  # Python + Litestar + Agno modular monolith backend
│   ├── api/                 # Litestar entrypoint, controllers, middlewares, schemas
│   ├── data/                # Local SQLite DB, uploads, CAM PDFs, video sessions
│   ├── migrations/          # Supabase / PostgreSQL DDL and seed SQL
│   ├── scripts/             # Dataset ingestion scripts
│   ├── src/crednexus/       # agents, modules, infrastructure, shared
│   ├── tests/               # unit, integration, security tests
│   └── pyproject.toml
├── docker/                  # Dockerfile.api & Dockerfile.web
├── docs/                    # Architecture, database, user-guide, verification
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## 8. Quick Start (Supabase + Local Development)

### Step 1: Initialize Supabase Schema & Seed Data
In your **Supabase Dashboard → SQL Editor**, execute in order:
1. [`server/migrations/001_crednexus_supabase_schema.sql`](server/migrations/001_crednexus_supabase_schema.sql)
2. [`server/migrations/002_seed_roles_policies_products.sql`](server/migrations/002_seed_roles_policies_products.sql)
3. [`server/migrations/004_msme_application_details.sql`](server/migrations/004_msme_application_details.sql) (adds storage for application form sections 1–22; run against an existing Supabase database. Existing local SQLite databases upgrade on backend startup.)

### Step 2: Configure Environment & Ingest Dataset
```powershell
copy .env.example .env
# Populate SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, and DATABASE_URL in .env

cd server
# Option A: Ingest via Supabase PostgREST HTTPS API
..\.venv\Scripts\python.exe scripts/ingest_dataset_via_supabase_rest.py --dataset-dir ../../dataset/crednexus_datasets --limit-borrowers 50

# Option B: Ingest directly via PostgreSQL Session Pooler DSN
..\.venv\Scripts\python.exe scripts/ingest_dataset_to_supabase.py --dataset-dir ../../dataset/crednexus_datasets --limit-borrowers 100
```

### Step 3: Run Backend, Frontend & Tests
```powershell
# Terminal 1 — Backend API (http://127.0.0.1:8000, OpenAPI at /schema)
cd server
..\.venv\Scripts\python.exe -m uvicorn api.main:app --reload --port 8000

# Terminal 2 — Frontend Portal (http://localhost:5173)
cd client
npm install
npm run dev

# Run Full Automated Test Suite (unit, boundary, security & E2E tests)
cd server
..\.venv\Scripts\python.exe -m pytest -v
```

### Demo Accounts (POC Synthetic Data — Password: `CredNexus@2026`)
| Role | Email | Capabilities |
|---|---|---|
| **Credit Officer** | `officer@crednexus.in` | Underwriting desk, run agents, delta recalc, evidence requests, CAM PDF, approve/reject, mock ledger |
| **Borrower** | `borrower@crednexus.in` | Loan applications, document upload, AA & DigiLocker fetch, multilingual voice assistant, video KYC |
| **Administrator** | `admin@crednexus.in` | 33 lending policies, Gov & Private policy intelligence, agent/LLM telemetry, SHA-256 audit logs |


## Document Intelligence & OCR Pipeline

CredNexus uses a modular, per-page routed ingestion pipeline (`server/src/crednexus/modules/document_intelligence/application/services/ingestion/`):

1. **Pre-flight (`native_text`)**: Extracts embedded PDF text & vector tables via PyMuPDF (`fitz`) and skips OCR when text density and table structure pass.
2. **Job-Split Routing**:
   - Table-heavy / multi-column docs (`GST_RETURN`, `BALANCE_SHEET`, `PROFIT_AND_LOSS`, `ITR`, `BANK_STATEMENT`) → **Docling** (`DocumentConverter` / `Granite Docling` / `Docling Serve`).
   - Scanned IDs & images (`PAN`, `AADHAAR`, `UDYAM_CERT`, `GST_REGISTRATION`, `.jpg`/`.png`) → **RapidOCR** (CPU) / **PaddleOCR-VL-v1.6** (GPU) with **SuryaOCR** fallback.
3. **Quality-Gated Escalation & Security**: Single-page escalation on timeout/low confidence, SHA-256 `PageCache`, and Aadhaar/PII redaction before caching or logging.

### Run OCR Tests & Benchmark
```powershell
# Unit, audit & production coverage tests (25 tests)
& ".venv\Scripts\pytest.exe" "server\tests\unit\test_production_coverage.py" "server\tests\unit\test_document_intelligence_audit.py" "server\tests\unit\test_ingestion_pipeline.py" "server\tests\unit\test_paddleocr_document_engine.py" -q

# Ingestion benchmark
$env:PYTHONPATH = "server\src"
& ".venv\Scripts\python.exe" "server\scripts\benchmark_ingestion.py"
```

See [OCR_PRE_PUSH_AUDIT.md](./OCR_PRE_PUSH_AUDIT.md) and [OCR_GPU_TEAM_TESTING.md](./OCR_GPU_TEAM_TESTING.md) for the full audit and GPU testing guide.

### Contributor Summary — Vaishal Malu
- **Repository**: https://github.com/VaishalMalu/CREDNEXUS.git
- **Implemented**:
  - Modular per-page ingestion router (`native_text` pre-flight → `Docling` / `RapidOCR` / `PaddleOCR-VL-v1.6` / `SuryaOCR` fallback) with quality-gated escalation and SHA-256 `PageCache`.
  - PAN reverse-side instruction guard, header-mapped Bank Statement table parser, and Aadhaar/Udyam extraction tuning.
  - Aadhaar/PII redaction before caching/logging, borrower-friendly UI (`DocumentFirstAutofill.tsx`), and Credit Officer `Borrower Profile` card (`CaseWorkspaceView.tsx`).
  - 29 automated unit, generalization, and production-coverage tests (`29 passed`).
