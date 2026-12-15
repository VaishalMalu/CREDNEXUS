"""Agno Toolkit for Credit Risk Assessment feature."""

from __future__ import annotations

import json
from typing import Any

from crednexus.agents.core.tool_registry import AgnoToolkit
from crednexus.modules.credit_risk.application.services.classical_scorers import score_thin_file_pd
from crednexus.modules.credit_risk.application.services.risk_engine import assess_credit_risk


class CreditRiskToolkit(AgnoToolkit):
    """Exposes deterministic risk scorecard and thin-file PD scoring to Agno."""

    def __init__(self) -> None:
        super().__init__(
            name="credit_risk_tools",
            tools=[self.assess_risk, self.score_pd],
        )

    def assess_risk(
        self,
        borrower: dict[str, Any],
        bureau: dict[str, Any] | None = None,
        metrics: dict[str, Any] | None = None,
        fraud_summary: dict[str, Any] | None = None,
        sector_benchmark: dict[str, Any] | None = None,
    ) -> str:
        """Compute deterministic MSME credit risk grade and scorecard."""
        result = assess_credit_risk(
            borrower=borrower,
            bureau=bureau,
            metrics=metrics or {},
            fraud_summary=fraud_summary or {},
            sector_benchmark=sector_benchmark,
        )
        return json.dumps(result, default=str)

    def score_pd(
        self,
        metrics: dict[str, Any],
        borrower: dict[str, Any],
        bureau: dict[str, Any] | None = None,
    ) -> str:
        """Compute classical thin-file Probability of Default (PD) score."""
        result = score_thin_file_pd(
            metrics=metrics,
            borrower=borrower,
            bureau=bureau,
        )
        return json.dumps(result, default=str)
