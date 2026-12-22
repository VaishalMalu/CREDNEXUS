# CredNexus Agno Agent Architecture

Every agent lives under `server/src/agents/<agent_name>/` and is orchestrated centrally via **Agno** (`Team` + `Workflow`) in `server/src/agents/orchestrator.py`.

## Directory Layout

```text
src/
├── agents/
│   ├── orchestrator.py           # Unified Agno Team (all 10 agents) & Workflow orchestrator
│   ├── core/                     # Agno runtime, models, base contract, guardrails, memory, tool registry
│   ├── protocols/                # A2A & UTCP protocols
│   ├── doc_verify/               # Document verification agent (rules.yaml, validators, Agno agent)
│   ├── document_intelligence/    # AGT_DOC_01: OCR/document completeness & MSME checklist
│   ├── cashflow_analysis/        # AGT_CASH_02: DSCR, FOIR, GST-vs-Bank & Nayak MPBF
│   ├── fraud_investigation/      # AGT_FRAUD_03: Circular round-tripping & transaction graph
│   ├── credit_risk/              # AGT_RISK_04: Risk scorecard & thin-file PD scoring
│   ├── policy_compliance/        # AGT_POL_05: 33 RBI & institutional policy rules
│   ├── loan_structuring/         # AGT_STR_06: Loan sizing, KFS, 20L cap & STP routing
│   ├── cam_generation/           # AGT_CAM_07: Credit Appraisal Memo synthesis
│   └── borrower_verification/    # AGT_VOICE_08 + AGT_VIDEO_09: Multilingual Voice & Video PD
├── api/
│   ├── controllers/
│   ├── middlewares/
│   └── schemas/
├── database/
├── infrastructure/               # DB session/models, storage, integrations, LLM, security, audit, exceptions
├── modules/
├── config.py
└── main.py
```

## Adding a New Agent

1. Create `server/src/agents/<agent_name>/` with `__init__.py`, `prompts.py`, `schemas.py`, `tools.py`, and `agent.py`.
2. Register the agent in `server/src/agents/orchestrator.py` (`ALL_AGENT_NAMES`, `MasterUnderwritingOrchestrator.__init__`, and `PIPELINE_ORDER`/`DELTA_AFFECTED_AGENTS` if part of the underwriting DAG).
3. Add a thin Litestar controller under `server/src/api/controllers/<agent_name>.py`, export it from `server/src/api/controllers/__init__.py`, and mount it in `server/src/main.py`.
