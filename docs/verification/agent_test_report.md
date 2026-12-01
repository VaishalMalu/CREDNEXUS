# CredNexus Agent & LLM Verification Report

## 1. Ollama & `gpt-oss:120b` Availability Check
- Probed `http://localhost:11434/api/tags` (with network access enabled): **Timed out**; Ollama is not installed or running on this Windows host.
- **Configured Behaviour**: `LLMProviderRouter` detects unavailability and transitions to `explicit_fallback` (`deterministic_rules` / `crednexus-deterministic-v1`) while recording `fallback_level = "explicit_fallback"` in `agent_execution_logs`.

## 2. Multi-Agent & Orchestrator Verification
- **Pipeline Tested**: `document_agent` -> `cashflow_agent` -> `fraud_agent` -> `credit_risk_agent` -> `policy_agent` -> `loan_structuring_agent` -> `cam_agent`.
- **Delta Recalculation Verified**: Re-running with `changed_modules=["gst_reconciliation"]` skipped `document_agent` and `fraud_agent` (`SKIPPED_UNCHANGED`) while re-executing downstream impacted agents.
- **Security Controls Verified**:
  - `mask_pii()` masks Indian PAN, Aadhaar, GSTIN, mobile numbers, and account numbers.
  - `scan_untrusted_text()` flags/blocks OWASP LLM01 override attempts.
  - `require_permission(agent, "approval:decide")` raises `AuthorizationError`.
