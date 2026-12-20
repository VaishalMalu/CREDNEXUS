"""Backward-compatible re-export for CashFlowAnalysisAgent (AGT_CASH_02)."""

from __future__ import annotations

from crednexus.agents.features.cashflow_analysis.agent import (
    CashFlowAnalysisAgent,
    compute_verified_case_financials,
)

__all__ = ["CashFlowAnalysisAgent", "compute_verified_case_financials"]
