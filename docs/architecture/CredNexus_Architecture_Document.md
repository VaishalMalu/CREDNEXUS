# CredNexus — Software Architecture Document (SAD)
**Use Case:** Enterprise Agentic MSME Loan Underwriting Desk  
**Competition:** Virtusa Jatayu Season 6 – Stage 2 (POC Development Phase)  
**Team:** Jatayu Deploy · **Institution:** Sri Manakula Vinayagar Engineering College, Puducherry  
**Document Version:** 2.0 · **Status:** Production-Ready POC  

---

## 1. Executive Summary

Indian Micro, Small, and Medium Enterprise (MSME) lending is slowed down by fragmented financial evidence: bank statements, GST returns (GSTR-1, GSTR-3B, GSTR-2B), Income Tax Returns (ITR), Udyam certificates, KYC records, and credit bureau reports. Traditional manual underwriting suffers from slow turnaround times, inconsistent ratio calculations, and weak audit traceability.

**CredNexus** solves this with a **4-Pillar Hybrid Architecture** that combines:
1. **Zero-Training Foundation Models** with strict schema-locked extraction and Source Lineage Pointers (`source_doc_id`, `page_number`, `confidence_score`).
2. **Deterministic Financial & Graph Engines** in Python so LLMs never compute EMI, DSCR, FOIR, TOL/TNW, or override lending policies.
3. **Stateful Multi-Agent Orchestration** using **Agno 3.2**, a **Shared Case-File Blackboard**, **A2A (Agent-to-Agent JSON-RPC 2.0)**, and **UTCP (Universal Tool Calling Protocol)**.
4. **Human-in-the-Loop (HITL) Governance** where AI investigates and recommends, while an authenticated Credit Officer approves any sanction before posting to the idempotent Mock Core-Banking Ledger.

---

## 2. Architectural Goals & Governance Principles

| Principle | How CredNexus Enforces It |
| :--- | :--- |
| **Zero Autonomous Disbursal** | No agent can disburse funds. Posting to `mock_ledger` requires explicit Credit Officer approval, a mandatory reason, and an idempotency key. |
| **Deterministic Math First** | All financial ratios (DSCR, FOIR, inflow purity, shadow debt, cash troughs, 20% working capital cap) and 33 policy rules execute in pure Python. |
| **Evidence-Linked Traceability** | Every extracted field carries a `SourceLineagePointer` (`source_doc_id`, `page_number`, `confidence_score`), and every CAM claim cites exact transaction IDs. |
| **Closed-Loop Delta Recalculation** | When a borrower uploads missing evidence, only affected downstream agents re-run; unchanged upstream agents are skipped (`SKIPPED_UNCHANGED`). |
| **Security & Privacy by Design** | PII masking (PAN, Aadhaar, GSTIN), OWASP LLM01 prompt-injection scanning (`scan_untrusted_text`), JWT + RBAC, and a SHA-256 hash-chained `audit_trail`. |

---

## 3. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Client["Presentation Layer (React 18 + TypeScript + Tailwind CSS)"]
        UI_B["Borrower Portal (KYB Intake, Doc Upload, AA & DigiLocker, Voice EN/TA/HI, Video KYC)"]
        UI_O["Credit Officer Desk (Queue, Bureau/Udyam/KYC Snapshot, Fraud Graph, 33 Rules, Evidence Graph, EMI Sim, CAM PDF)"]
        UI_A["Admin Console (Policy Config, Agent Telemetry, Audit Hash Chain)"]
    end

    subgraph API["API Gateway & Security Layer (Python + Litestar)"]
        AUTH["JWT Auth & RBAC Guard"]
        SEC["PII Masker & OWASP LLM01 Prompt-Injection Guard"]
        REST["Versioned REST (/api/v1/*), A2A (/.well-known/agent.json, /a2a), UTCP (/utcp), SSE"]
    end

    subgraph Orch["Multi-Agent Orchestration (Agno 3.2 + A2A + UTCP)"]
        MO["Master Underwriting Orchestrator (DAG + Delta Recalculation)"]
        BB["Shared Case-File Blackboard & A2A Message Log"]
        A_DOC["Document Agent (PyMuPDF + OCR)"]
        A_CASH["Cash-Flow Agent"]
        A_FRD["Fraud Agent (Txn Graph)"]
        A_RSK["Credit Risk Agent"]
        A_POL["Policy Agent (33 Rules)"]
        A_STR["Loan Structuring Agent"]
        A_CAM["CAM Agent (ReportLab PDF)"]
        A_VV["Voice Agent (Sarvam) & Video Verification Agent"]
    end

    subgraph Det["Deterministic Engines & Core Integrations"]
        FIN["Financial, 4-Way Reconciliation & Counterfactual Offer Engine"]
        LED["Idempotent Mock Core-Banking Ledger"]
        AUD["Immutable SHA-256 Hash-Chained Audit Trail"]
    end

    subgraph Data["Persistence & Model Runtime"]
        LLM["Ollama (gpt-oss:120b) / OpenAI-Compatible + Deterministic Fallback"]
        DB[("Supabase PostgreSQL (41 Tables via Shared Session Pooler)")]
        FS["Secure Document & Video Storage (SHA-256 Dedup)"]
    end

    UI_B & UI_O & UI_A --> REST
    REST --> AUTH --> SEC --> MO
    MO <--> BB
    MO --> A_DOC & A_CASH & A_FRD & A_RSK & A_POL & A_STR & A_CAM
    REST --> A_VV
    A_CASH & A_FRD & A_RSK & A_POL & A_STR --> FIN
    A_CASH & A_CAM --> LLM
    REST --> LED & AUD
    LED & AUD & BB --> DB
    A_DOC --> FS
```

---

## 4. Multi-Agent, A2A & UTCP Architecture

### 4.1 Specialist Agent Roster (10 Agents)
1. **Master Underwriting Orchestrator:** Coordinates the 8-stage underwriting DAG, manages the `SharedCaseBlackboard`, handles adversarial objection loops, and runs delta recalculation.
2. **Document Agent:** Extracts structured fields with `SourceLineagePointer` metadata using PyMuPDF and OCR.
3. **Cash-Flow Agent:** Computes operating inflow purity, shadow EMIs, cash troughs, DSCR, FOIR, and 4-way Bank–GST–ITR–Financials reconciliation.
4. **Fraud Agent:** Builds counterparty transaction graphs to detect circular trading, round-tripping, and statement tampering.
5. **Credit Risk Agent:** Evaluates bureau history, business vintage, and classical Probability of Default (PD) scoring.
6. **Policy Agent:** Evaluates 33 internal credit and RBI MSE rules (including the ₹20L collateral-free MSE cap and >₹7.5 Cr working capital facilities).
7. **Loan Structuring Agent:** Generates safe, policy-compliant counterfactual loan offers (amount, tenure, pricing, covenants, KFS).
8. **CAM Agent:** Compiles the final citation-locked Credit Appraisal Memo (CAM) as a structured JSON + ReportLab PDF.
9. **Voice Agent:** Supports multilingual borrower clarification in English, Tamil, and Hindi.
10. **Video Verification Agent:** Captures consent-gated verification checklists with isolated state (`biometric_claim=False` — never fabricates liveness/biometric scores).

### 4.2 Official A2A Protocol (JSON-RPC 2.0)
- **Discovery:** Exposes `GET /.well-known/agent.json` and `GET /.well-known/agent-card.json` with `streaming=False` capability metadata.
- **Task Lifecycle:** Supports `tasks/send`, `tasks/get`, and `tasks/cancel` via a centralized `JsonRpcMethod` enum, typed `DataPart`/`TextPart` payloads, `X-Correlation-ID` + `Authorization` forwarding, and HTTPS downgrade protection.

### 4.3 UTCP (Universal Tool Calling Protocol)
- **Discovery:** Exposes `GET /utcp` returning a native JSON manual of deterministic underwriting tools.
- **Least-Privilege Execution:** `UtcpClient` filters tools by agent role tags and resolves `${VAR}` auth placeholders client-side, eliminating MCP wrapper overhead.

---

## 5. Data & Persistence Architecture (Supabase PostgreSQL)

CredNexus runs on **Supabase PostgreSQL** (connected via `postgresql+asyncpg://` through the IPv4-compatible Shared Session Pooler) with **41 normalized tables** covering:
- **Borrower & KYB:** `borrowers`, `businesses`, `kyc_records`, `udyam_records`, `bureau_records`
- **Financials & Evidence:** `bank_accounts`, `bank_transactions`, `gst_returns`, `itr_records`, `financial_statements`, `financial_metrics`, `documents`, `document_versions`, `extracted_data`, `evidence_references`, `evidence_gaps`
- **Agentic & Governance:** `agent_execution_logs`, `agent_findings`, `credit_appraisal_memos`, `policy_evaluations`, `loan_applications`, `loan_proposals`, `approval_records`, `mock_ledger`, `audit_trail`

---

## 6. Security, FinOps & Production Readiness

- **Token-Aware Model Routing:** Fast, low-cost models handle intake and policy checks, while reasoning models are reserved for complex fraud forensics and CAM synthesis.
- **Evidence-Based Confidence:** Agents report low confidence (`0.25–0.30`) when supporting evidence is missing rather than returning static `1.0` placeholders.
- **Full Auditability:** Every state transition, agent run, and human decision is hashed and chained in `audit_trail` for regulatory inspection.
