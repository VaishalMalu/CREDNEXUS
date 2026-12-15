"""Agno Toolkit for Cash-Flow Analysis feature."""

from __future__ import annotations

import json
from typing import Any

from crednexus.agents.core.tool_registry import AgnoToolkit
from crednexus.modules.financial_engine.application.services.calculator import (
    compute_case_financial_metrics,
    simulate_financial_scenario,
)


class CashFlowToolkit(AgnoToolkit):
    """Exposes deterministic financial ratio & scenario simulation calculators to Agno."""

    def __init__(self) -> None:
        super().__init__(
            name="cashflow_analysis_tools",
            tools=[self.compute_financial_metrics, self.simulate_stress_scenario],
        )

    def compute_financial_metrics(
        self,
        borrower: dict[str, Any],
        transactions: list[dict[str, Any]] | None = None,
        gst_returns: list[dict[str, Any]] | None = None,
        itr_records: list[dict[str, Any]] | None = None,
        financial_statements: list[dict[str, Any]] | None = None,
        bureau_record: dict[str, Any] | None = None,
    ) -> str:
        """Compute deterministic DSCR, FOIR, Nayak MPBF, and GST-vs-Bank mismatch."""
        result = compute_case_financial_metrics(
            borrower=borrower,
            transactions=transactions or [],
            gst_returns=gst_returns or [],
            itr_records=itr_records or [],
            financial_statements=financial_statements or [],
            bureau_record=bureau_record,
        )
        return json.dumps(result, default=str)

    def simulate_stress_scenario(
        self,
        base_metrics: dict[str, Any],
        revenue_shock_pct: float = 0.0,
        rate_delta_bps: float = 0.0,
    ) -> str:
        """Simulate deterministic DSCR/FOIR impact under revenue shock or rate change."""
        result = simulate_financial_scenario(
            base_metrics=base_metrics,
            revenue_shock_pct=revenue_shock_pct,
            rate_delta_bps=rate_delta_bps,
        )
        return json.dumps(result, default=str)
