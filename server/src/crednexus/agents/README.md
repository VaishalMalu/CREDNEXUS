# CredNexus Feature-Wise Agno Agent Architecture

`server/src/crednexus/agents/` organizes every CredNexus specialist agent **feature-wise** on top of the **Agno** framework (`agno.agent.Agent`, `agno.team.Team`, `agno.workflow.Workflow`, `agno.tools.Toolkit`, and `agno.guardrails.BaseGuardrail`).

## Directory Layout

```
agents/
├── core/                         # Shared Agno runtime, contracts, guardrails, memory, and tool registry
│   ├── runtime.py                # CredNexusAgnoModel + Agno Agent / Team / Workflow builders
│   ├── base.py                   # BaseUnderwritingAgent + A2A SharedCaseBlackboard contract
│   ├── guardrails.py             # Agno pre-hooks for PII masking & prompt-injection sanitization
│   ├── memory.py                 # Historical case memory context adapter
│   └── tool_registry.py          # Schema-validated deterministic tool registry + AgnoToolkit base
├── protocols/                    # Inter-agent & external tool protocols
│   ├── a2a_protocol.py           # A2A AgentCard, TaskState, JSON-RPC 2.0 store
│   ├── a2a_client.py             # Dynamic A2A discovery & task dispatch client
│   └── utcp_client.py            # Role-scoped UTCP v1.0 tool manual & client
└── features/                     # Feature-wise self-contained Agno agent packages
    ├── document_intelligence/    # AGT_DOC_01: OCR/document completeness & HDFC MSME checklist
    ├── cashflow_analysis/        # AGT_CASH_02: DSCR, FOIR, GST-vs-Bank & Nayak MPBF
    ├── fraud_investigation/      # AGT_FRAUD_03: Circular round-tripping & transaction graph
    ├── credit_risk/              # AGT_RISK_04: Risk scorecard & thin-file PD scoring
    ├── policy_compliance/        # AGT_POL_05: 33 RBI & institutional policy rules
    ├── loan_structuring/         # AGT_STR_06: Loan sizing, KFS, 20L cap & STP routing
    ├── cam_generation/           # AGT_CAM_07: Credit Appraisal Memo synthesis
    ├── borrower_verification/    # AGT_VOICE_08 + AGT_VIDEO_09: Multilingual Voice & Video PD
    └── underwriting_pipeline/    # MasterUnderwritingOrchestrator + Agno Team & Agno Workflow
```

## Standard Feature Package Structure

Every feature under `features/<feature_name>/` separates concerns consistently:

- `prompts.py`: Agent name, role, instructions, and system prompt constants.
- `schemas.py`: Pydantic v2 input/output contracts for the feature.
- `tools.py`: `AgnoToolkit` subclass exposing deterministic domain services from `crednexus.modules.<domain>` as Agno tools.
- `agent.py` (or `<role>_agent.py`): `BaseUnderwritingAgent` subclass wiring the Agno `Agent`, `Toolkit`, and `default_agent_guardrails()`.
- `__init__.py`: Feature barrel exports.

## Adding a New Agent Feature

1. Create `server/src/crednexus/agents/features/<new_feature>/` with `__init__.py`, `prompts.py`, `schemas.py`, `tools.py`, and `agent.py`.
2. Export it from `crednexus/agents/features/__init__.py` (and `specialists.py` if it is a specialist).
3. If it participates in the underwriting DAG, register it in `features/underwriting_pipeline/schemas.py` (`PIPELINE_ORDER`, `DELTA_AFFECTED_AGENTS`) and `orchestrator.py`.
