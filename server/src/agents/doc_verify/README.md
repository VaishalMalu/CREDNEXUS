# Document Verification Agent (`src/agents/doc_verify/`)

Independent, plugin-registered Agno 3.3 agent for MSME loan document verification.

## Structure

- `__init__.py` — exports `AGENT_SPEC` (`AgentPluginSpec`) for auto-discovery by `agents.registry`, `workflows.underwriting`, and `main.py`
- `config.py` / `rules.yaml` — agent-local configurable ruleset loaded via `config.load_yaml_config`
- `prompts.py`, `tools.py`, `agent.py`, `workflow.py` — Agno Toolkit, Reasoning Agent, and conditional Workflow
- `guards.py` — doc-verify deterministic failure lock and authenticity claim sanitizer
- `schemas/` — Pydantic input, output, and rule schemas
- `validators/` — PAN, GSTIN (+mod-36 checksum), IFSC, Udyam, masked Aadhaar, dates, amounts, missing pages, duplicates, OCR confidence, classification, completeness, fuzzy matcher, and cross-document checks
- `repositories/` — read-only Supabase adapter (composes centralized `database.SupabaseRestClient`) and in-memory test repository
- `services/` — idempotency, deterministic `PASS`/`FAIL`/`MANUAL_REVIEW` decision engine, Financial Analysis readiness gate, and orchestration service
- `api/` — FastAPI `APIRouter` mounted by `src/main.py` at `/api/v1/agents/doc-verify`
- `migrations/001_document_verification_tables.sql` — idempotent Supabase schema
- `tests/` — agent unit, workflow, security, repository, and registry tests

## Adding Future Agents

Create `src/agents/<agent_name>/` with its own `__init__.py` exporting `AGENT_SPEC: AgentPluginSpec` (with optional `depends_on=("doc_verify",)`). `agents.registry`, `workflows/underwriting.py`, and `main.py` auto-discover and wire it in topological order with zero restructuring.
