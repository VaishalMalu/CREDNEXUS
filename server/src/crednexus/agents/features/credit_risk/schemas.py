"""Pydantic schemas for Credit Risk Assessment feature."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CreditRiskOutput(BaseModel):
    risk_grade: str | None = None
    risk_score: float | None = None
    pd_estimate: float | None = None
    drivers: list[Any] = Field(default_factory=list)
