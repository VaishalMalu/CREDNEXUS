"""Pydantic schemas for Fraud Investigation feature."""

from __future__ import annotations

from pydantic import BaseModel


class FraudInvestigationOutput(BaseModel):
    roundtrip_share_detected: float = 0.0
    relationships_count: int = 0
