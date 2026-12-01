# CredNexus System Architecture & Agent Specifications

## 1. Architectural Boundaries
CredNexus enforces a **Modular Monolith** with Clean Architecture:
- **Presentation (`apps/api/`)**: Thin Litestar controllers handling HTTP validation, JWT auth, and RBAC. Zero business logic in routes.
- **Application & Domain (`src/crednexus/modules/*`)**: Pure Python deterministic services (`calculator.py`, `fraud_detector.py`, `policy_engine.py`, `risk_engine.py`, `structuring_engine.py`, `cam_builder.py`, `audit_service.py`, `ledger_service.py`).
- **Orchestration (`src/crednexus/agents/`)**: Controlled DAG orchestrator (`MasterUnderwritingOrchestrator`) passing typed `SharedCaseBlackboard` and `A2AMessage` contracts.
- **Infrastructure (`src/crednexus/infrastructure/`)**: Async SQLAlchemy (Supabase PostgreSQL / SQLite test harness), `LLMProviderRouter` (Ollama `gpt-oss:120b` + explicit fallback), `local_storage.py`, `case_memory.py`.

## 2. Delta Recalculation Engine
When new evidence resolves a gap (e.g., `gst_reconciliation`), `MasterUnderwritingOrchestrator.resolve_affected_agents()` consults `DELTA_AFFECTED_AGENTS` and only re-executes downstream impacted agents while recording `SKIPPED_UNCHANGED` for unaffected upstream agents.

## 3. Security & Governance Controls
1. **PII Masking (`pii_masker.py`)**: Regex masks PAN, Aadhaar, GSTIN, mobile numbers, and bank account numbers before any LLM call.
2. **Prompt-Injection Guard (`prompt_injection_guard.py`)**: Scans uploaded documents and borrower text for OWASP LLM01 override directives.
3. **RBAC (`rbac.py`)**: Borrowers can only view/upload to their own cases; Agents (`agent_system`) cannot approve loans, modify roles, or alter audit logs.
4. **Immutable Audit Chain (`audit_service.py`)**: Every case event is SHA-256 hash-chained (`prev_event_hash -> event_hash`).
5. **Human-Gated Mock Ledger (`ledger_service.py`)**: Sanction postings require an `ApprovalRecordORM` with `decision = 'APPROVE'` and an `idempotency_key`.
