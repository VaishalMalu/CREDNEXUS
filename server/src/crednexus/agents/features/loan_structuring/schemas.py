"""Pydantic schemas for Loan Structuring feature."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class LoanStructuringOutput(BaseModel):
    proposal_id: str | None = None
    recommended_amount_inr: float = 0.0
    recommended_tenure_months: int | None = None
    risk_mitigations: list[str] = Field(default_factory=list)
    extra: dict[str, Any] = Field(default_factory=dict)
