# CREDNEXUS Agent Development Guide

This guide documents the standardized, workflow-driven modular architecture for building and maintaining specialist agents in CREDNEXUS using **Agno**.

Every specialist agent lives under `server/src/agents/<agent_name>/` and follows the same directory structure, four-stage execution lifecycle, and shared orchestration contracts.

---

## 1. Standard Directory Layout

```text
server/src/agents/<agent_name>/
├── __init__.py          # Public package exports (agent class, builders, workflow entry points)
├── agent.py             # Thin: BaseUnderwritingAgent adapter, build_<name>_agent(), entry points
├── workflow.py          # Native Agno 4-stage Workflow wiring the lifecycle steps explicitly
├── schemas.py           # Pydantic request/output/state models and rule schemas
├── prompts.py           # Versioned agent name, role, system prompt, and non-override rules
├── tools.py             # Read-only Agno Toolkit exposing deterministic helper tools
├── rules.yaml           # Externalized business rules, thresholds, keywords, and matrices
├── rules.py             # Typed YAML loader, runtime overrides, and idempotency key helpers
└── steps/
    ├── __init__.py      # Exports public step functions/constants
    ├── security.py      # Stage 1: prompt-injection & untrusted text scanning
    ├── deterministic.py # Stage 2: orchestrates pure deterministic domain step modules
    ├── reasoning.py     # Stage 3: conditional Agno LLM reasoning + fallback + output scrubbing
    ├── finalization.py  # Stage 4: immutability/lock verification, A2A messaging, audit, output
    └── <domain>.py      # Focused deterministic modules (e.g., format_validation.py, ocr_reconciliation.py)
```

### Size & Responsibility Discipline

| File | Responsibility | Target Guideline |
| --- | --- | --- |
| `agent.py` | Agent initialization, Agno `Agent` builder, store/audit/blackboard entry points | Keep concise (≤ ~320 lines) |
| `workflow.py` | Declares state dataclass + wires the 4-stage native Agno `Workflow` | Keep concise (≤ ~220 lines) |
| `steps/*.py` | Single-responsibility, directly unit-testable functions | One cohesive concern per file |
| `rules.yaml` | Configurable thresholds, checklists, keywords, severity policies | No magic constants duplicated in code |

> **Rule:** Never place validation matrices, OCR reconciliation, transaction categorization, or financial math directly inside `agent.py` or `workflow.py`.

---

## 2. The Four-Stage Execution Lifecycle

Every agent uses `build_four_stage_workflow(...)` from `orchestration.lifecycle`, producing a native Agno `Workflow` with four ordered stages:

```text
1. security_scan
      │  Scan untrusted document text, OCR previews, and narrations
      │  via `orchestration.lifecycle.scan_text_fields_for_injection`.
      ▼
2. deterministic_<domain>
      │  Execute pure Python validation / financial calculation modules.
      │  Snapshot/hash source data and lock deterministic issues or metrics.
      ▼
3. conditional_llm_reasoning   [Agno Condition]
      │  Runs ONLY when `enable_llm_reasoning` is true AND reasoning is needed.
      │  Uses `orchestration.lifecycle.run_conditional_reasoning` with timeout,
      │  PII masking, untrusted-payload wrapping, and deterministic fallback.
      ▼
4. enforce_and_finalize
         Verify source immutability (`verify_source_immutability`),
         enforce deterministic locks (never downgrade/drop deterministic issues),
         attach advisory-only LLM notes, emit A2A message, and return typed output.
```

---

## 3. Shared Infrastructure to Reuse (Do Not Duplicate)

Always reuse centralized platform modules instead of re-implementing them inside an agent:

| Capability | Import From | Key Helpers |
| --- | --- | --- |
| 4-stage Agno Workflow | `orchestration.lifecycle` | `build_four_stage_workflow`, `ReasoningRunResult` |
| Conditional LLM reasoning + fallback | `orchestration.lifecycle` | `run_conditional_reasoning`, `coerce_structured_report` |
| Security scanning | `orchestration.lifecycle` & `infrastructure.security` | `scan_text_fields_for_injection`, `default_agent_guardrails`, `wrap_untrusted_payload` |
| PII masking & output guards | `infrastructure.security` | `mask_pii`, `scrub_authenticity_claims`, `verify_source_immutability` |
| Model factory & fallback | `orchestration.models` | `build_agno_model`, `DeterministicFallbackModel`, `resolve_platform_settings` |
| Agent contracts & A2A | `orchestration.base`, `orchestration.contract` | `BaseUnderwritingAgent`, `SharedCaseBlackboard`, `AgentExecutionRequest`, `AgentExecutionResult`, `AgentFindingDTO` |
| Hash-chained audit & snapshots | `infrastructure.audit` | `compute_snapshot_hash`, `build_audit_event`, `verify_audit_chain` |
| YAML rules loading | `config` | `load_yaml_config` |
| Domain exceptions | `infrastructure.exceptions` | `DeterministicLockViolationError` |

---

## 4. Reference Implementations

Two production agents follow this architecture:

- **`server/src/agents/doc_verify/` (`AGT_DOC_01`)**
  - `steps/`: `security.py`, `fuzzy_matching.py`, `format_validation.py`, `quality_checks.py`, `completeness.py`, `cross_document.py`, `decision.py`, `deterministic.py`, `reasoning.py`, `finalization.py`
  - Includes DRY `make_verification_issue` helper in `steps/decision.py`
  - Preserves deterministic lock (`enforce_deterministic_lock`), idempotency (`compute_idempotency_key`), HITL resolution (`resolve_review_item`), and hash-chained audit logging (`log_verification_audit`).
- **`server/src/agents/cashflow_analysis/` (`AGT_CASH_02`)**
  - `steps/`: `security.py`, `input_adapter.py`, `document_quality.py`, `ocr_reconciliation.py`, `transaction_analysis.py`, `financial_guards.py`, `deterministic.py`, `reasoning.py`, `finalization.py`
  - Externalizes OCR confidence thresholds, reconciliation tolerances, checklist codes, keywords, and guard field lists in `rules.yaml`.

---

## 5. Step-by-Step: Adding Agent N+1

1. **Create the package** under `server/src/agents/<agent_name>/` matching the directory layout in Section 1.
2. **Define schemas (`schemas.py`)** for inputs, step summaries, final output, and the advisory LLM report (Pydantic `BaseModel`).
3. **Externalize rules (`rules.yaml` + `rules.py`)** using `load_yaml_config` and `@lru_cache(maxsize=1)`.
4. **Write prompts (`prompts.py`)** with explicit non-override, no-mutation, and untrusted-data boundary instructions.
5. **Expose read-only tools (`tools.py`)** by subclassing `AgnoToolkit` (or Agno `Toolkit`) so the LLM agent can inspect deterministic helpers without mutating state.
6. **Implement `steps/` modules**:
   - `security.py`: call `scan_text_fields_for_injection(...)`.
   - `<domain>.py`: pure deterministic business/validation/math functions.
   - `deterministic.py`: compose the domain modules into a single typed output.
   - `reasoning.py`: mask PII, wrap untrusted data with `wrap_untrusted_payload`, call `run_conditional_reasoning(...)`, and scrub unverified claims.
   - `finalization.py`: call `verify_source_immutability(...)`, enforce deterministic locks, emit A2A message (`agent.emit_a2a_message(...)`), and construct the typed result.
7. **Assemble `workflow.py`**: define a scoped `@dataclass` state object and wire the four step functions into `build_four_stage_workflow(...)`.
8. **Write thin `agent.py`**: implement `build_<agent>_agent()` (attaching `default_agent_guardrails()` and toolkit) and subclass `BaseUnderwritingAgent` delegating `execute()` to `run_<agent>_workflow(...)`.
9. **Export public symbols in `__init__.py`**.
10. **Register the agent** in `server/src/orchestration/orchestrator.py` (`PIPELINE_ORDER`, `DELTA_AFFECTED_AGENTS`, and `MasterUnderwritingOrchestrator.__init__`).
11. **Add tests**:
    - Update `server/tests/unit/test_feature_agent_structure.py` to include `<agent_name>`.
    - Add `server/tests/unit/test_<agent_name>_steps.py` covering every individual step module and a full workflow regression test (including deterministic fallback, security flags, immutability, and A2A output).
12. **Verify domain boundaries**: agents must never import from `api.*` (enforced by `server/tests/unit/test_domain_boundaries.py`).

---

## 6. Verification Checklist

Run from `server/`:

```powershell
# Lint check (imports, undefined names, syntax)
.venv\Scripts\ruff.exe check --select F src/agents/<agent_name>

# Architecture, step unit, and regression tests
.venv\Scripts\python.exe -m pytest tests/unit -q

# Security & integration tests (when applicable)
.venv\Scripts\python.exe -m pytest tests/security tests/integration -q
```

Before opening a PR, confirm:
- [ ] All deterministic calculations and validation rules remain outside LLM reasoning.
- [ ] `agent.py` contains only initialization and entry-point delegation.
- [ ] `workflow.py` clearly displays all four stages using native Agno `Workflow`, `Step`, and `Condition`.
- [ ] Thresholds and checklists live in `rules.yaml`, not hardcoded across modules.
- [ ] Fallback mode (`enable_llm_reasoning=False` / `deterministic_only`) completes cleanly with deterministic results.
- [ ] Existing API contracts, database stores, audit chains, and idempotency behavior are preserved.
