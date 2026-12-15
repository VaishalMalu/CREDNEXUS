"""Cash-Flow Analysis Agent (AGT_CASH_02)."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from crednexus.agents.core.base import BaseUnderwritingAgent, _hash_payload
from crednexus.agents.core.guardrails import default_agent_guardrails
from crednexus.agents.core.runtime import build_agno_specialist, run_agno_specialist
from crednexus.agents.features.cashflow_analysis.prompts import (
    CASHFLOW_AGENT_INSTRUCTIONS,
    CASHFLOW_AGENT_NAME,
    CASHFLOW_AGENT_ROLE,
    CASHFLOW_SYSTEM_PROMPT,
)
from crednexus.agents.features.cashflow_analysis.schemas import CashFlowAnalysisOutput
from crednexus.agents.features.cashflow_analysis.tools import CashFlowToolkit
from crednexus.modules.financial_engine.application.services.calculator import (
    compute_case_financial_metrics,
)
from crednexus.shared.contracts.agent_contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)


class CashFlowAnalysisAgent(BaseUnderwritingAgent):
    agent_id = "AGT_CASH_02"
    agent_name = "cashflow_agent"
    feature_name = "cashflow_analysis"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.toolkit = CashFlowToolkit()
        self.agno_agent = build_agno_specialist(
            name=CASHFLOW_AGENT_NAME,
            role=CASHFLOW_AGENT_ROLE,
            instructions=CASHFLOW_AGENT_INSTRUCTIONS,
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
        metrics = compute_case_financial_metrics(
            borrower=context["borrower"],
            transactions=context.get("transactions", []),
            gst_returns=context.get("gst_returns", []),
            itr_records=context.get("itr_records", []),
            financial_statements=context.get("financial_statements", []),
            bureau_record=context.get("bureau"),
        )
        blackboard.financial_metrics = metrics

        det_summary = (
            f"Annualised bank credits: INR {metrics['annualised_bank_credits_inr']:,.2f}; "
            f"DSCR: {metrics['dscr_bank_verified']}x; FOIR: {metrics['foir']}; "
            f"GST vs Bank mismatch: {metrics['gst_vs_bank_mismatch_pct']}."
        )
        llm_resp = await run_agno_specialist(
            self.agno_agent,
            system_prompt=CASHFLOW_SYSTEM_PROMPT,
            user_prompt=det_summary,
            deterministic_summary=det_summary,
            llm_router=self.llm_router,
        )
        mismatch = metrics.get("gst_vs_bank_mismatch_pct")
        self.emit_a2a_message(
            blackboard,
            request,
            recipient_agent="credit_risk_agent",
            message_type="EVIDENCE_GAP" if mismatch is not None and mismatch > 0.25 else "FINDING_REPORT",
            payload={
                "dscr_bank_verified": metrics.get("dscr_bank_verified"),
                "foir": metrics.get("foir"),
                "gst_vs_bank_mismatch_pct": mismatch,
                "nayak_mpbf_limit_inr": metrics.get("nayak_mpbf_limit_inr"),
            },
        )

        ended_at = datetime.now(UTC)
        out = CashFlowAnalysisOutput(metrics=metrics, narrative=llm_resp.content).model_dump()
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED if llm_resp.fallback_level == "primary" else AgentExecutionStatus.FALLBACK_APPLIED,
            confidence=0.92,
            output_payload=out,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            model_provider=llm_resp.provider,
            model_name=llm_resp.model,
            fallback_level=llm_resp.fallback_level,
            tokens_in=llm_resp.tokens_in,
            tokens_out=llm_resp.tokens_out,
            input_hash=_hash_payload(request.input_payload),
            output_hash=_hash_payload(metrics),
        )
