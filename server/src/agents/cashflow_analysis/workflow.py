"""Four-stage native Agno Workflow for Cash-Flow Analysis (`cashflow_analysis`)."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from agno.workflow import StepInput, StepOutput

from agents.cashflow_analysis.rules import DEFAULT_OCR_CONFIDENCE_THRESHOLD
from agents.cashflow_analysis.schemas import CashFlowNarrativeReport
from agents.cashflow_analysis.steps.deterministic import (
    build_deterministic_summary,
    compute_verified_case_financials,
)
from agents.cashflow_analysis.steps.finalization import finalize_cashflow_result
from agents.cashflow_analysis.steps.reasoning import run_cashflow_reasoning
from agents.cashflow_analysis.steps.security import scan_cashflow_inputs
from config import PlatformSettings
from infrastructure.audit import compute_snapshot_hash
from orchestration.base import BaseUnderwritingAgent
from orchestration.contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    SharedCaseBlackboard,
)
from orchestration.lifecycle import ReasoningRunResult, build_four_stage_workflow
from orchestration.models import resolve_platform_settings

logger = logging.getLogger(__name__)


@dataclass
class CashFlowWorkflowState:
    """Mutable workflow state scoped to a single cash-flow execution."""

    verified: dict[str, Any] | None = None
    metrics_hash: str = ""
    det_summary: str = ""
    prompt_injection_flags: list[str] = field(default_factory=list)
    reasoning: ReasoningRunResult[CashFlowNarrativeReport] | None = None
    result: AgentExecutionResult | None = None


async def run_cashflow_workflow(
    *,
    request: AgentExecutionRequest,
    blackboard: SharedCaseBlackboard,
    context: dict[str, Any],
    agent: BaseUnderwritingAgent,
    settings: PlatformSettings | None = None,
    ocr_confidence_threshold: float = DEFAULT_OCR_CONFIDENCE_THRESHOLD,
    enable_llm: bool | None = None,
) -> AgentExecutionResult:
    """Execute the standardized 4-stage Agno Workflow for Cash-Flow Analysis."""
    from agents.cashflow_analysis.agent import build_cashflow_agent

    cfg = resolve_platform_settings(settings)
    llm_enabled = cfg.enable_llm_reasoning if enable_llm is None else enable_llm
    started_at = datetime.now(UTC)
    started_perf = time.perf_counter()
    state = CashFlowWorkflowState()

    def security_scan(_: StepInput) -> StepOutput:
        step_t0 = time.perf_counter()
        flags = scan_cashflow_inputs(context)
        state.prompt_injection_flags.extend(flags)
        logger.info(
            "[cashflow_agent] step=security_scan case_id=%s flags=%d duration_ms=%d",
            request.case_id,
            len(flags),
            int((time.perf_counter() - step_t0) * 1000),
        )
        return StepOutput(content={"flags": len(flags)})

    def deterministic_cashflow(_: StepInput) -> StepOutput:
        step_t0 = time.perf_counter()
        verified = compute_verified_case_financials(
            context,
            case_id=request.case_id,
            borrower_id=request.borrower_id,
            blackboard=blackboard,
            ocr_confidence_threshold=ocr_confidence_threshold,
            request=request,
        )
        state.verified = verified
        metrics = verified["metrics"]
        spec_outputs = verified["spec_outputs"]
        doc_quality = verified["doc_quality"]
        blackboard.financial_metrics = metrics
        state.metrics_hash = compute_snapshot_hash(metrics)
        state.det_summary = build_deterministic_summary(
            spec_outputs=spec_outputs,
            metrics=metrics,
            doc_quality=doc_quality,
        )
        logger.info(
            "[cashflow_agent] step=deterministic_cashflow case_id=%s data_quality=%s "
            "dscr_existing=%s dscr_after=%s flags=%d findings=%d upstream_doc_verify=%s "
            "duration_ms=%d",
            request.case_id,
            spec_outputs["data_quality"],
            spec_outputs["dscr_existing_only"],
            spec_outputs["dscr_after_proposed_loan"],
            len(spec_outputs["flags"]),
            len(verified["all_findings"]),
            doc_quality.agent1_status,
            int((time.perf_counter() - step_t0) * 1000),
        )
        return StepOutput(content={"data_quality": spec_outputs["data_quality"]})

    async def conditional_reasoning(_: StepInput) -> StepOutput:
        assert state.verified is not None
        step_t0 = time.perf_counter()
        reasoning = await run_cashflow_reasoning(
            settings=cfg,
            agent_builder=lambda s, model: build_cashflow_agent(s, model=model),
            application_id=state.verified["spec_outputs"]["application_id"],
            det_summary=state.det_summary,
            metrics=state.verified["metrics"],
            flags=list(state.verified["spec_outputs"]["flags"]),
        )
        state.reasoning = reasoning
        logger.info(
            "[cashflow_agent] step=agno_reasoning_agent case_id=%s provider=%s model=%s "
            "fallback=%s duration_ms=%d",
            request.case_id,
            reasoning.provider,
            reasoning.model,
            reasoning.fallback_used,
            int((time.perf_counter() - step_t0) * 1000),
        )
        return StepOutput(
            content={"provider": reasoning.provider, "fallback": reasoning.fallback_used}
        )

    def enforce_and_finalize(_: StepInput) -> StepOutput:
        assert state.verified is not None
        step_t0 = time.perf_counter()
        result, a2a_type = finalize_cashflow_result(
            agent=agent,
            request=request,
            blackboard=blackboard,
            verified=state.verified,
            metrics_hash=state.metrics_hash,
            det_summary=state.det_summary,
            prompt_injection_flags=state.prompt_injection_flags,
            reasoning=state.reasoning,
            llm_enabled=llm_enabled,
            started_at=started_at,
            started_perf=started_perf,
        )
        state.result = result
        logger.info(
            "[cashflow_agent] step=enforce_and_finalize case_id=%s status=%s a2a_type=%s "
            "data_quality=%s llm_ran=%s duration_ms=%d total_ms=%d",
            request.case_id,
            result.status.value,
            a2a_type,
            state.verified["spec_outputs"]["data_quality"],
            state.reasoning is not None,
            int((time.perf_counter() - step_t0) * 1000),
            result.duration_ms,
        )
        return StepOutput(content={"status": result.status.value})

    workflow = build_four_stage_workflow(
        name="MSMECashFlowAnalysisWorkflow",
        description="Hybrid deterministic + conditional native Agno cash-flow analysis workflow.",
        security_step=security_scan,
        deterministic_step=deterministic_cashflow,
        should_run_reasoning=lambda _: bool(llm_enabled),
        reasoning_step=conditional_reasoning,
        finalization_step=enforce_and_finalize,
        deterministic_step_name="deterministic_cashflow",
        reasoning_step_name="agno_reasoning_agent",
        finalization_step_name="enforce_and_finalize",
    )
    await workflow.arun(input={"case_id": request.case_id})
    if state.result is None:
        raise RuntimeError("CashFlow workflow completed without producing a result.")
    return state.result
