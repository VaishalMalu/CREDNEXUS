"""Agno Toolkit for Fraud Investigation feature."""

from __future__ import annotations

import json
from typing import Any

from crednexus.agents.core.tool_registry import AgnoToolkit
from crednexus.modules.fraud_investigation.application.services.fraud_detector import (
    investigate_transactions,
)


class FraudInvestigationToolkit(AgnoToolkit):
    """Exposes deterministic transaction graph & anomaly detection to Agno."""

    def __init__(self) -> None:
        super().__init__(
            name="fraud_investigation_tools",
            tools=[self.investigate_fraud_graph],
        )

    def investigate_fraud_graph(
        self,
        case_id: str,
        transactions: list[dict[str, Any]] | None = None,
        metrics: dict[str, Any] | None = None,
    ) -> str:
        """Detect circular round-tripping, counterparty concentration, and cheque returns."""
        result = investigate_transactions(
            case_id=case_id,
            transactions=transactions or [],
            metrics=metrics or {},
        )
        return json.dumps(result, default=str)
