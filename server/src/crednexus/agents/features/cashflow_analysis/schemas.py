"""Pydantic schemas for Cash-Flow Analysis feature."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CashFlowAnalysisOutput(BaseModel):
    metrics: dict[str, Any] = Field(default_factory=dict)
    narrative: str = ""
