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
        proposed_rate_pct: float | None = None,
    ) -> str:
        """Compute deterministic DSCR, FOIR, Nayak MPBF, and GST-vs-Bank mismatch."""
        result = compute_case_financial_metrics(
            borrower=borrower,
            transactions=transactions or [],
            gst_returns=gst_returns or [],
            itr_records=itr_records or [],
            financial_statements=financial_statements or [],
            bureau_record=bureau_record,
            proposed_rate_pct=proposed_rate_pct,
        )
        return json.dumps(result, default=str)

    def simulate_stress_scenario(
        self,
        requested_amount_inr: float,
        tenure_months: int,
        annual_rate_pct: float,
        monthly_surplus_inr: float | None,
        existing_monthly_emi_inr: float | None,
        cashflow_stress_pct: float = 0.0,
    ) -> str:
        """Simulate deterministic DSCR/EMI impact under verified cash-flow stress."""
        result = simulate_financial_scenario(
            requested_amount_inr=requested_amount_inr,
            tenure_months=tenure_months,
            annual_rate_pct=annual_rate_pct,
            monthly_surplus_inr=monthly_surplus_inr,
            existing_monthly_emi_inr=existing_monthly_emi_inr,
            cashflow_stress_pct=cashflow_stress_pct,
        )
        return json.dumps(result, default=str)
