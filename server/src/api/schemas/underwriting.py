"""Underwriting, Simulation & Officer Decision Validators."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RunUnderwritingRequest(BaseModel):
    changed_modules: list[str] | None = None
    trigger: str = "manual_officer_run"
    parallel_agents: bool = True
    enforce_doc_verify_gate: bool = False


class EvidenceGapRequest(BaseModel):
    gap_type: str
    severity: str = Field(default="High", pattern="^(Critical|High|Medium|Low)$")
    description: str
    required_evidence: str
    affected_module: str = "gst_reconciliation"


class ScenarioSimRequest(BaseModel):
    requested_amount_inr: float = Field(gt=0)
    tenure_months: int = Field(ge=6, le=120)
    annual_rate_pct: float = Field(gt=0, le=36)
    cashflow_stress_pct: float = Field(default=0.0, ge=0.0, le=80.0)


class OfficerDecisionRequest(BaseModel):
    decision: str = Field(pattern="^(APPROVE|REJECT|RETURN_FOR_REWORK)$")
    decision_reason: str = Field(min_length=5)
    approved_amount_inr: float | None = None
    approved_tenure_months: int | None = None
    approved_rate_pct: float | None = None
