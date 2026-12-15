"""Agno Toolkit for Policy & Compliance feature."""

from __future__ import annotations

import json
from typing import Any

from crednexus.agents.core.tool_registry import AgnoToolkit
from crednexus.modules.policy_compliance.application.services.policy_engine import evaluate_policies


class PolicyComplianceToolkit(AgnoToolkit):
    """Exposes deterministic 33-rule RBI & bank policy evaluation to Agno."""

    def __init__(self) -> None:
        super().__init__(
            name="policy_compliance_tools",
            tools=[self.evaluate_lending_policies],
        )

    def evaluate_lending_policies(
        self,
        case_id: str,
        borrower_id: str,
        policies: list[dict[str, Any]] | None = None,
        parameter_values: dict[str, Any] | None = None,
    ) -> str:
        """Evaluate RBI and bank lending rules against verified borrower parameters."""
        result = evaluate_policies(
            case_id=case_id,
            borrower_id=borrower_id,
            policies=policies or [],
            parameter_values=parameter_values or {},
        )
        return json.dumps(result, default=str)
