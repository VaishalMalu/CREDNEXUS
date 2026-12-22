"""Pipeline configuration constants, delta dependency map, and schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field

MAX_ORCHESTRATOR_HOPS = 12

PIPELINE_ORDER: list[str] = [
    "document_agent",
    "cashflow_agent",
    "fraud_agent",
    "credit_risk_agent",
    "policy_agent",
    "loan_structuring_agent",
    "cam_agent",
]

# Dependency map for selective Delta Recalculation:
# Changing a specific evidence domain only re-runs affected downstream agents.
DELTA_AFFECTED_AGENTS: dict[str, set[str]] = {
    "all": set(PIPELINE_ORDER),
    "gst_reconciliation": {
        "cashflow_agent",
        "credit_risk_agent",
        "policy_agent",
        "loan_structuring_agent",
        "cam_agent",
    },
    "bank_statement_analysis": {
        "cashflow_agent",
        "fraud_agent",
        "credit_risk_agent",
        "policy_agent",
        "loan_structuring_agent",
        "cam_agent",
    },
    "financial_spreading": {
        "cashflow_agent",
        "credit_risk_agent",
        "policy_agent",
        "loan_structuring_agent",
        "cam_agent",
    },
    "credit_bureau_analysis": {
        "fraud_agent",
        "credit_risk_agent",
        "policy_agent",
        "loan_structuring_agent",
        "cam_agent",
    },
    "kyc_verification": {"policy_agent", "cam_agent"},
}


class UnderwritingRunConfig(BaseModel):
    case_id: str
    borrower_id: str
    changed_modules: list[str] = Field(default_factory=list)
    loop_no: int = 0
    trigger: str = "initial_underwriting"
