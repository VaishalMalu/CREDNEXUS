"""Agno Toolkit for Loan Structuring feature."""

from __future__ import annotations

import json
from typing import Any

from crednexus.agents.core.tool_registry import AgnoToolkit
from crednexus.modules.loan_structuring.application.services.structuring_engine import (
    propose_loan_structure,
)


class LoanStructuringToolkit(AgnoToolkit):
    """Exposes deterministic loan sizing, KFS, and STP routing to Agno."""

    def __init__(self) -> None:
        super().__init__(
            name="loan_structuring_tools",
            tools=[self.propose_structure],
        )

    def propose_structure(
        self,
        case_id: str,
        borrower: dict[str, Any],
        metrics: dict[str, Any] | None = None,
        risk_assessment: dict[str, Any] | None = None,
        policy_evaluations: list[dict[str, Any]] | None = None,
    ) -> str:
        """Compute loan sizing, tenure, KFS disclosures, and counter-offer mitigations."""
        result = propose_loan_structure(
            case_id=case_id,
            borrower=borrower,
            metrics=metrics or {},
            risk_assessment=risk_assessment or {},
            policy_evaluations=policy_evaluations or [],
        )
        return json.dumps(result, default=str)
