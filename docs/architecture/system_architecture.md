# CredNexus System Architecture & Agent Specifications

## 1. Architectural Boundaries (Modular Monolith + Clean Architecture)
CredNexus is deployed as a single modular monolith with strict layer isolation:
- **Presentation (`apps/api/` & `apps/web/`):** Thin Litestar controllers (`routes_auth.py`, `routes_cases.py`, `routes_underwriting.py`, `routes_verification_admin.py`, `routes_aa_realtime.py`) handling HTTP validation, JWT auth, RBAC, and SSE streaming. Zero business logic in routes or React components.
- **Application & Domain (`src/crednexus/modules/*`):** 15 isolated business modules containing pure Python deterministic engines (`calculator.py`, `fraud_detector.py`, `policy_engine.py`, `risk_engine.py`, `structuring_engine.py`, `pdf_extractor.py`, `graph_builder.py`, `cam_builder.py`, `audit_service.py`, `ledger_service.py`, `voice_service.py`, `video_service.py`).
- **Multi-Agent Orchestration (`src/crednexus/agents/`):**
  - `orchestrator/master_orchestrator.py`: Controlled DAG orchestrator managing `SharedCaseBlackboard` and `A2AMessage` contracts.
  - `agno_runtime.py`: Wraps `agno.agent.Agent` (`agno 3.2.1`) for Ollama `gpt-oss:120b` with explicit deterministic fallback telemetry.
  - 9 dedicated specialist agent modules: `document_agent`, `cashflow_agent`, `fraud_agent`, `credit_risk_agent`, `policy_agent`, `loan_structuring_agent`, `cam_agent`, `voice_agent`, and `video_agent`.
- **Infrastructure (`src/crednexus/infrastructure/`):** Async SQLAlchemy 2.0 (Supabase PostgreSQL / SQLite test harness), `LLMProviderRouter`, `account_aggregator.py` (AA consent sandbox), `digilocker.py` (DigiLocker consent sandbox), `local_storage.py` (MIME + size + SHA-256), and `case_memory.py` (historical case similarity).

```mermaid
flowchart LR
    API["Litestar API + SSE"] --> ORCH["Master Orchestrator"]
    ORCH --> DOC["document_agent (PyMuPDF + Tesseract)"]
    ORCH --> CASH["cashflow_agent (Deterministic Math)"]
    ORCH --> FRD["fraud_agent (Txn Graph)"]
    ORCH --> RSK["credit_risk_agent"]
    ORCH --> POL["policy_agent (33 Rules)"]
    ORCH --> STR["loan_structuring_agent"]
    ORCH --> CAM["cam_agent (ReportLab PDF)"]
    API --> VOICE["voice_agent (EN/TA/HI)"]
    API --> VIDEO["video_agent (Webcam + Review)"]
    API --> AA["AA & DigiLocker Sandboxes"]
```

## 2. Delta Recalculation Engine
When new evidence resolves a gap (e.g., `gst_reconciliation`), `MasterUnderwritingOrchestrator.resolve_affected_agents()` consults `DELTA_AFFECTED_AGENTS` and only re-executes downstream impacted agents while recording `SKIPPED_UNCHANGED` for unaffected upstream agents.

## 3. Security & Governance Controls
1. **PII Masking (`pii_masker.py`):** Regex masks PAN, Aadhaar, GSTIN, mobile numbers, and bank account numbers before any LLM call.
2. **Prompt-Injection Guard (`prompt_injection_guard.py`):** Scans uploaded documents and borrower text for OWASP LLM01 override directives.
3. **RBAC (`rbac.py`):** Borrowers can only view/upload to their own cases; Agents (`agent_system`) cannot approve loans, modify roles, or alter audit logs.
4. **Immutable Audit Chain (`audit_service.py`):** Every case event is SHA-256 hash-chained (`prev_event_hash -> event_hash`).
5. **Human-Gated Mock Ledger (`ledger_service.py`):** Sanction postings require an `ApprovalRecordORM` with `decision = 'APPROVE'` and an `idempotency_key`.

## 4. Pending Production Integrations
- **Ollama `gpt-oss:120b` GPU Host:** Replace local `explicit_fallback` when an Ollama server with `gpt-oss:120b` is reachable on `OLLAMA_BASE_URL`.
- **Live Regulated APIs:** Sarvam STT/TTS (`SARVAM_API_KEY`), licensed RBI Account Aggregator FIPs, NeGD DigiLocker OAuth2, and Core Banking System (CBS) sanction APIs.
