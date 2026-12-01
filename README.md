# CredNexus — Enterprise-Grade Agentic MSME Loan Underwriting Desk

**Competition:** Virtusa Jatayu Season 6 – Stage 2 (POC Development Phase)  
**Team:** Jatayu Deploy · **Institution:** Sri Manakula Vinayagar Engineering College  
**Architecture:** Modular Monolith + Clean Architecture + Domain-Driven Design  

> **Core Philosophy:** *AI investigates and recommends. Deterministic systems calculate and enforce policy. The human Credit Officer decides.*

---

## 1. Architecture Overview

CredNexus is a multi-agent MSME loan underwriting platform built as a **Modular Monolith** (`src/crednexus/modules/*` + `src/crednexus/agents/*`) backed by **Supabase PostgreSQL**, **Python + Litestar**, **React + TypeScript + Tailwind CSS**, and **Ollama (`gpt-oss:120b`)** with an explicit, logged deterministic fallback.

```mermaid
flowchart LR
    U["Borrower / Credit Officer / Admin (React + TS)"] --> API["Litestar REST API (/api/v1)"]
    API --> ORCH["Master Underwriting Orchestrator (A2A)"]
    ORCH --> DOC["Document Intelligence Agent (PyMuPDF)"]
    ORCH --> CASH["Cash-Flow Analysis Agent (Deterministic Python)"]
    ORCH --> FRAUD["Fraud Investigation Agent (Txn Graph)"]
    ORCH --> RISK["Credit Risk Agent"]
    ORCH --> POL["Policy & Compliance Agent (33 Rules)"]
    ORCH --> STR["Loan Structuring Agent"]
    ORCH --> CAM["CAM Generation Agent (ReportLab PDF)"]
    API --> VV["Voice (EN/TA/HI) & Video Verification"]
    API --> DB[("Supabase PostgreSQL + Audit Hash Chain")]
    API --> LEDGER["Mock Core-Banking Ledger (Human-Gated)"]
```

## 2. Repository Structure

- `apps/api/`: Litestar REST API, auth/RBAC middleware, OpenAPI docs (`/schema`).
- `apps/web/`: React 18 + TypeScript + Tailwind CSS enterprise portal (EN / தமிழ் / हिन्दी).
- `src/crednexus/modules/`: 15 isolated business modules (financial engine, fraud, policy, CAM, mock ledger, voice, video, audit, etc.).
- `src/crednexus/agents/`: Master Orchestrator + specialized A2A agents + Delta Recalculation Engine.
- `migrations/`: Supabase-ready PostgreSQL DDL (`001`), seed data (`002`), and dataset sync (`003`).
- `scripts/ingest_dataset_to_supabase.py`: Idempotent, SHA-256 provenance-tracked CSV loader for `dataset/crednexus_datasets/`.
- `tests/`: Unit, security, and end-to-end integration tests.
- `docs/`: Architecture, dataset inventory/relationships/quality, and developer setup guides.

## 3. Quick Start (Supabase + Local)

### Step 1: Run Supabase SQL Migrations
1. Open your **Supabase Dashboard → SQL Editor**.
2. Execute `migrations/001_crednexus_supabase_schema.sql` to create all normalized tables and indexes.
3. Execute `migrations/002_seed_roles_policies_products.sql` to seed RBAC roles, 33 lending policies, 12 sector benchmarks, loan products, and demo users.

### Step 2: Ingest Synthetic Dataset into Supabase
```bash
cp .env.example .env
# Set DATABASE_URL=postgresql+asyncpg://postgres.[ref]:[password]@aws-0-[region].pooler.supabase.com:6543/postgres
python scripts/ingest_dataset_to_supabase.py --dataset-dir ../dataset/crednexus_datasets --limit-borrowers 100
```

### Step 3: Run Backend & Frontend
```bash
# Backend (from crednexus-stage2/)
uvicorn apps.api.main:app --reload --port 8000

# Frontend (from crednexus-stage2/apps/web/)
npm install && npm run dev
```

### Demo Accounts (Password: `CredNexus@2026`)
- **Credit Officer:** `officer@crednexus.in`
- **Borrower:** `borrower@crednexus.in`
- **Administrator:** `admin@crednexus.in`

## 4. Model Execution Note (`gpt-oss:120b`)
GPT-OSS-120B via Ollama requires ~70–80 GB VRAM/RAM (quantized). On developer laptops without a 120B runtime, CredNexus logs an explicit `explicit_fallback` status to `agent_execution_logs` and uses deterministic rules/narratives—never silently switching models or fabricating financial math.
