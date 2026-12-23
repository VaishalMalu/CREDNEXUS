"""Schema-Based Deterministic Tool Registry & Agno Toolkit Base for CredNexus Agents.

Exposes pure Python financial, fraud-graph, policy, structuring, and KYB
calculators with strict Pydantic v2 input schemas so LLM agents never perform
arithmetic directly.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

from modules.document_intelligence.application.services.constitution_checklist import (
    evaluate_hdfc_msme_checklist,
)
from modules.financial_engine.application.services.calculator import (
    compute_case_financial_metrics,
)
from modules.fraud_investigation.application.services.fraud_detector import (
    investigate_transactions,
)
from modules.loan_structuring.application.services.structuring_engine import (
    propose_loan_structure,
)
from modules.policy_compliance.application.services.policy_engine import evaluate_policies

try:
    from agno.tools import Toolkit as AgnoToolkit  # type: ignore
except ImportError:

    class AgnoToolkit:  # type: ignore[no-redef]
        """Fallback base class when Agno is unavailable."""

        def __init__(
            self,
            name: str = "toolkit",
            tools: list[Any] | None = None,
            **kwargs: Any,
        ) -> None:
            self.name = name
            self.tools = tools or []


class FinancialMetricsToolInput(BaseModel):
    borrower: dict[str, Any]
    transactions: list[dict[str, Any]] = Field(default_factory=list)
    gst_returns: list[dict[str, Any]] = Field(default_factory=list)
    itr_records: list[dict[str, Any]] = Field(default_factory=list)
    financial_statements: list[dict[str, Any]] = Field(default_factory=list)
    bureau_record: dict[str, Any] | None = None
    proposed_rate_pct: float | None = None


class FraudGraphToolInput(BaseModel):
    case_id: str
    transactions: list[dict[str, Any]] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)


class PolicyEvalToolInput(BaseModel):
    case_id: str
    borrower_id: str
    policies: list[dict[str, Any]] = Field(default_factory=list)
    parameter_values: dict[str, Any] = Field(default_factory=dict)


class LoanStructureToolInput(BaseModel):
    case_id: str
    borrower: dict[str, Any]
    metrics: dict[str, Any] = Field(default_factory=dict)
    risk_assessment: dict[str, Any] = Field(default_factory=dict)
    policy_evaluations: list[dict[str, Any]] = Field(default_factory=list)


class HdfcChecklistToolInput(BaseModel):
    borrower: dict[str, Any]
    documents: list[dict[str, Any]] = Field(default_factory=list)
    kyc: dict[str, Any] | None = None
    udyam: dict[str, Any] | None = None


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    description: str
    input_schema: type[BaseModel]
    handler: Callable[..., Any]

    def to_json_schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.input_schema.model_json_schema(),
        }


class DeterministicToolRegistry:
    """Central registry of schema-validated deterministic tools."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {
            "compute_financial_metrics": RegisteredTool(
                name="compute_financial_metrics",
                description=(
                    "Compute DSCR, FOIR, Working Capital Cap (20% turnover), "
                    "and GST-vs-Bank variance deterministically."
                ),
                input_schema=FinancialMetricsToolInput,
                handler=compute_case_financial_metrics,
            ),
            "investigate_fraud_graph": RegisteredTool(
                name="investigate_fraud_graph",
                description=(
                    "Analyze transaction graph for circular round-tripping "
                    "and counterparty concentration."
                ),
                input_schema=FraudGraphToolInput,
                handler=investigate_transactions,
            ),
            "evaluate_lending_policies": RegisteredTool(
                name="evaluate_lending_policies",
                description=(
                    "Evaluate configurable RBI and bank lending policies "
                    "against verified metrics."
                ),
                input_schema=PolicyEvalToolInput,
                handler=evaluate_policies,
            ),
            "propose_loan_structure": RegisteredTool(
                name="propose_loan_structure",
                description=(
                    "Size loan amount, tenure, KFS, RBI 20L collateral-free cap, and STP routing."
                ),
                input_schema=LoanStructureToolInput,
                handler=propose_loan_structure,
            ),
            "evaluate_hdfc_checklist": RegisteredTool(
                name="evaluate_hdfc_checklist",
                description=(
                    "Evaluate MSME documents against entity constitution "
                    "and >7.5 Cr turnover rules."
                ),
                input_schema=HdfcChecklistToolInput,
                handler=evaluate_hdfc_msme_checklist,
            ),
        }

    def list_schemas(self) -> list[dict[str, Any]]:
        return [tool.to_json_schema() for tool in self._tools.values()]

    def invoke(self, tool_name: str, payload: dict[str, Any]) -> Any:
        tool = self._tools.get(tool_name)
        if tool is None:
            raise KeyError(f"Tool '{tool_name}' is not registered.")
        validated = tool.input_schema.model_validate(payload)
        return tool.handler(**validated.model_dump())


GLOBAL_TOOL_REGISTRY = DeterministicToolRegistry()
