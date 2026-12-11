"""Loan Application & Document Validators."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CreateApplicationRequest(BaseModel):
    business_name: str = Field(min_length=2, max_length=200)
    constitution: str = "Proprietorship"
    owner_name: str = Field(min_length=2, max_length=120)
    sector: str = "Manufacturing"
    state: str = "Tamil Nadu"
    district: str = "Puducherry"
    vintage_years: float = Field(default=0.0, ge=0.0, le=100.0)
    annual_turnover_ttm_inr: float | None = Field(default=None, gt=0)
    product_code: str = "WORKING_CAPITAL_TERM"
    requested_amount_inr: float = Field(ge=50000, le=20000000)
    requested_tenure_months: int = Field(default=36, ge=6, le=120)
    loan_purpose: str = "Working Capital"
    gstin: str | None = Field(default=None, max_length=15)
    udyam_number: str | None = Field(default=None, max_length=24)
    pan_number: str | None = Field(default=None, max_length=10)
    application_details: dict[str, Any] = Field(default_factory=dict)
    submit_immediately: bool = True
