"""Credit Risk Assessment Agent (AGT_RISK_04)."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from crednexus.agents.core.base import BaseUnderwritingAgent, _hash_payload
from crednexus.agents.core.guardrails import default_agent_guardrails
from crednexus.agents.core.runtime import build_agno_specialist
from crednexus.agents.features.credit_risk.prompts import (
    CREDIT_RISK_AGENT_INSTRUCTIONS,
    CREDIT_RISK_AGENT_NAME,
    CREDIT_RISK_AGENT_ROLE,
)
from crednexus.agents.features.credit_risk.tools import CreditRiskToolkit
from crednexus.modules.credit_risk.application.services.classical_scorers import score_thin_file_pd
from crednexus.modules.credit_risk.application.services.risk_engine import assess_credit_risk
from crednexus.shared.contracts.agent_contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)


class CreditRiskAgent(BaseUnderwritingAgent):
    agent_id = "AGT_RISK_04"
    agent_name = "credit_risk_agent"
    feature_name = "credit_risk"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.toolkit = CreditRiskToolkit()
        self.agno_agent = build_agno_specialist(
            name=CREDIT_RISK_AGENT_NAME,
            role=CREDIT_RISK_AGENT_ROLE,
            instructions=CREDIT_RISK_AGENT_INSTRUCTIONS,
            llm_router=self.llm_router,
            tools=[self.toolkit],
            pre_hooks=default_agent_guardrails(),
        )

    async def execute(
        self,
        request: AgentExecutionRequest,
        blackboard: SharedCaseBlackboard,
        context: dict[str, Any],
    ) -> AgentExecutionResult:
        started_at = datetime.now(UTC)
        t0 = time.perf_counter()
        risk = assess_credit_risk(
            borrower=context["borrower"],
            bureau=context.get("bureau"),
            metrics=blackboard.financial_metrics,
            fraud_summary={"roundtrip_share_detected": blackboard.financial_metrics.get("roundtrip_share_detected", 0.0)},
            sector_benchmark=context.get("sector_benchmark"),
        )
        pd_model = score_thin_file_pd(
            metrics=blackboard.financial_metrics,
            borrower=context["borrower"],
            bureau=context.get("bureau"),
        )
        risk.update(pd_model)

        cf_msgs = [
            m
            for m in blackboard.a2a_messages
            if m.sender_agent == "cashflow_agent" and m.recipient_agent == self.agent_name
        ]
        if cf_msgs:
            cf_payload = cf_msgs[-1].payload
            if any(
                k in cf_payload
                for k in (
                    "bank_observed_monthly_emi",
                    "declared_monthly_repayments",
                    "effective_monthly_debt_service",
                    "debt_service_basis",
                )
            ):
                risk["debt_service_context"] = {
                    "cash_available_for_debt_service": cf_payload.get("cash_available_for_debt_service"),
                    "operating_expense_evidence_sufficient": cf_payload.get("operating_expense_evidence_sufficient"),
                    "bank_observed_monthly_emi": cf_payload.get("bank_observed_monthly_emi"),
                    "declared_monthly_repayments": cf_payload.get("declared_monthly_repayments"),
                    "effective_monthly_debt_service": cf_payload.get("effective_monthly_debt_service"),
                    "debt_service_basis": cf_payload.get("debt_service_basis"),
                    "dscr_bank_verified": cf_payload.get("dscr_bank_verified"),
                    "dscr_existing_only": cf_payload.get("dscr_existing_only"),
                    "dscr_after_proposed_loan": cf_payload.get("dscr_after_proposed_loan"),
                }
                limitations = list(risk.get("data_limitations") or [])
                declared = cf_payload.get("declared_monthly_repayments")
                observed = cf_payload.get("bank_observed_monthly_emi")
                if declared is not None and (observed is None or float(declared) > float(observed)):
                    limitations.append(
                        f"Borrower-declared monthly repayments (INR {float(declared):,.2f}) exceed "
                        f"bank-observed EMI (INR {float(observed or 0.0):,.2f}); conservative DSCR "
                        f"({cf_payload.get('dscr_after_proposed_loan')}) differs from bank-verified DSCR "
                        f"({cf_payload.get('dscr_bank_verified')})."
                    )
                cash_avail = cf_payload.get("cash_available_for_debt_service")
                if (
                    cf_payload.get("audited_ebitda_inr") is None
                    and cash_avail is None
                    and cf_payload.get("operating_expense_evidence_sufficient") is False
                ):
                    limitations.append(
                        "Bank-derived cash available for debt service is unavailable due to insufficient operating expense evidence."
                    )
                elif cash_avail is not None and float(cash_avail) < 0:
                    limitations.append(
                        f"Negative verified monthly net operating cash flow (INR {float(cash_avail):,.2f}/month); repayment capacity is negative."
                    )
                if limitations:
                    risk["data_limitations"] = limitations

        blackboard.risk_assessment = risk
        self.emit_a2a_message(
            blackboard,
            request,
            recipient_agent="policy_agent",
            message_type="FINDING_REPORT",
            payload={"risk_grade": risk.get("risk_grade"), "risk_score": risk.get("risk_score")},
        )
        ended_at = datetime.now(UTC)
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED,
            confidence=0.90,
            output_payload=risk,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider="deterministic_scoring",
            model_name="risk-scorecard-v1",
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload(risk),
        )
