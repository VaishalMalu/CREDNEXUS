"""Cash-Flow Analysis Agent (AGT_CASH_02)."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from crednexus.agents.agno_runtime import build_agno_specialist
from crednexus.agents.base import BaseUnderwritingAgent, _hash_payload
from crednexus.modules.financial_engine.application.services.calculator import compute_case_financial_metrics
from crednexus.shared.contracts.agent_contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)


class CashFlowAnalysisAgent(BaseUnderwritingAgent):
    agent_id = "AGT_CASH_02"
    agent_name = "cashflow_agent"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.agno_agent = build_agno_specialist(
            name="CashFlowAnalysisAgent",
            instructions="Explain deterministic DSCR, FOIR, and GST-vs-Bank-vs-ITR cash-flow metrics without altering numbers.",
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
        llm_resp = await self.llm_router.generate_explanation(
            system_prompt="You are a senior MSME cash-flow analyst. Explain these verified metrics concisely without altering numbers.",
            user_prompt=det_summary,
            deterministic_summary=det_summary,
        )

        ended_at = datetime.now(UTC)
        return AgentExecutionResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            case_id=request.case_id,
            execution_id=request.execution_id,
            status=AgentExecutionStatus.COMPLETED if llm_resp.fallback_level == "primary" else AgentExecutionStatus.FALLBACK_APPLIED,
            confidence=0.92,
            output_payload={"metrics": metrics, "narrative": llm_resp.content},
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
