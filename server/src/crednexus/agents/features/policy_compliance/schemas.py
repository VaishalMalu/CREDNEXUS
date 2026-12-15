"""Pydantic schemas for Policy & Compliance feature."""

from __future__ import annotations

from pydantic import BaseModel


class PolicyComplianceOutput(BaseModel):
    total: int = 0
    hard_stops: int = 0
