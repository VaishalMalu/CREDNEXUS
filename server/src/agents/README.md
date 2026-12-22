# CredNexus Agno Agent Architecture

Every Agno agent lives directly under `server/src/agents/<agent_name>/` so new agents can be added without modifying existing packages.

## Directory Layout

```text
src/agents/
├── core/                         # Shared Agno runtime, base contract, guardrails, memory, tool registry
│   ├── runtime.py                # CredNexusAgnoModel + Agno Agent / Team / Workflow builders
│   ├── base.py                   # BaseUnderwritingAgent + A2A SharedCaseBlackboard contract
│   ├── guardrails.py             # Shared Agno pre-hooks (prompt-injection + PII masking)
│   ├── memory.py                 # Historical case memory context adapter
│   └── tool_registry.py          # Schema-validated deterministic tool registry + AgnoToolkit base
├── protocols/                    # Inter-agent & external tool protocols
│   ├── a2a_protocol.py           # A2A AgentCard, TaskState, JSON-RPC 2.0 store
│   ├── a2a_client.py             # Dynamic A2A discovery & task dispatch client
│   └── utcp_client.py            # Role-scoped UTCP v1.0 tool manual & client
├── doc_verify/                   # Document verification agent (rules.yaml, validators, Agno workflow)
├── document_intelligence/        # AGT_DOC_01: OCR/document completeness & MSME checklist
├── cashflow_analysis/            # AGT_CASH_02: DSCR, FOIR, GST-vs-Bank & Nayak MPBF
├── fraud_investigation/          # AGT_FRAUD_03: Circular round-tripping & transaction graph
├── credit_risk/                  # AGT_RISK_04: Risk scorecard & thin-file PD scoring
├── policy_compliance/            # AGT_POL_05: 33 RBI & institutional policy rules
├── loan_structuring/             # AGT_STR_06: Loan sizing, KFS, 20L cap & STP routing
├── cam_generation/               # AGT_CAM_07: Credit Appraisal Memo synthesis
├── borrower_verification/        # AGT_VOICE_08 + AGT_VIDEO_09: Multilingual Voice & Video PD
└── underwriting_pipeline/        # MasterUnderwritingOrchestrator + Agno Team & Workflow
```

## Standard Agent Package Structure

Every agent under `src/agents/<agent_name>/` separates concerns consistently:

- `prompts.py`: Agent name, role, instructions, and system prompt constants.
- `schemas.py`: Pydantic v2 input/output contracts.
- `tools.py`: `AgnoToolkit` subclass exposing deterministic domain services from `modules.<domain>`.
- `agent.py` (or `<role>_agent.py`): Agent implementation wiring Agno `Agent`, `Toolkit`, and `default_agent_guardrails()`.
- `__init__.py`: Package exports.

## Adding a New Agent

1. Create `server/src/agents/<agent_name>/` with `__init__.py`, `prompts.py`, `schemas.py`, `tools.py`, and `agent.py`.
2. Export it from `server/src/agents/__init__.py` (if part of the shared barrel).
3. Add a thin Litestar controller under `server/src/api/controllers/<agent_name>.py`, export it from `server/src/api/controllers/__init__.py`, and register it in `server/src/main.py`.
4. If it joins the underwriting DAG, register it in `src/agents/underwriting_pipeline/schemas.py` (`PIPELINE_ORDER`, `DELTA_AFFECTED_AGENTS`) and `orchestrator.py`.
