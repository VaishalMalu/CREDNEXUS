# CredNexus Agent Architecture

Specialist agents live under `server/src/agents/<agent_name>/` and implement `BaseUnderwritingAgent` from `server/src/orchestration/`.

## Directory Layout

```text
src/
├── main.py                           # Single Litestar entrypoint
├── config.py                         # Application & agent settings
├── api/                              # Consolidated HTTP layer (controllers, middlewares, schemas)
├── orchestration/                    # Shared multi-agent infrastructure (extensible to N agents)
│   ├── base.py                       # BaseUnderwritingAgent contract
│   ├── contract.py                   # SharedCaseBlackboard, A2AMessage, AgentExecutionResult
│   ├── memory.py                     # Historical case memory helper
│   ├── models.py                     # Unified Agno model factory, CredNexusAgnoModel, fallback
│   ├── orchestrator.py               # MasterUnderwritingOrchestrator + Agno Team/Workflow + gate
│   ├── protocols/                    # A2A JSON-RPC 2.0 & UTCP manual/client
│   └── tool_registry.py              # GLOBAL_TOOL_REGISTRY + AgnoToolkit
├── agents/                           # Active specialist agents
│   ├── doc_verify/                   # AGT_DOC_01: Document verification & readiness gate
│   └── cashflow_analysis/            # AGT_CASH_02: Cash-flow, DSCR, FOIR, GST-vs-Bank
├── infrastructure/
│   ├── audit.py                      # Hash-chained audit events
│   ├── exceptions.py                 # Domain exception hierarchy
│   ├── database/                     # SQLAlchemy session/models + Supabase DocVerifyStore
│   ├── llm/provider.py               # LLMProviderRouter
│   └── security/                     # PII masker, prompt-injection, output & Agno guardrails
└── modules/                          # Pure deterministic domain engines
```

## Adding Agent N+1

See [AGENT_DEVELOPMENT.md](../../../AGENT_DEVELOPMENT.md) for the full standardized architecture guide, four-stage Agno lifecycle, shared helpers, and testing checklist.

1. Create `server/src/agents/<agent_name>/` with `__init__.py`, `agent.py`, `workflow.py`, `prompts.py`, `schemas.py`, `tools.py`, `rules.yaml`, `rules.py`, and `steps/` (`security.py`, `deterministic.py`, `reasoning.py`, `finalization.py`, plus domain step modules).
2. Register the agent in `server/src/orchestration/orchestrator.py` (`PIPELINE_ORDER`, `DELTA_AFFECTED_AGENTS`, and `MasterUnderwritingOrchestrator.__init__`).
3. If exposing new HTTP routes, add a thin Litestar controller under `server/src/api/controllers/` and mount it in `server/src/main.py`.
