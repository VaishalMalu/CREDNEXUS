"""Stage 3 (Conditional LLM Reasoning): advisory narrative generation for cash-flow metrics."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from agents.cashflow_analysis.prompts import CASHFLOW_SYSTEM_PROMPT
from agents.cashflow_analysis.schemas import CashFlowNarrativeReport
from config import PlatformSettings
from infrastructure.security import mask_pii, wrap_untrusted_payload
from orchestration.lifecycle import ReasoningRunResult, run_conditional_reasoning


def build_cashflow_fallback_report(
    summary: str,
    flags: list[str],
    reason: str,
) -> CashFlowNarrativeReport:
    """Build a deterministic fallback narrative report preserving all quality flags."""
    return CashFlowNarrativeReport(
        executive_summary=summary,
        data_quality_notes=list(flags),
        fallback_reason=reason,
    )


async def run_cashflow_reasoning(
    *,
    settings: PlatformSettings,
    agent_builder: Callable[[PlatformSettings, Any], Any],
    application_id: str,
    det_summary: str,
    metrics: dict[str, Any],
    flags: list[str],
) -> ReasoningRunResult[CashFlowNarrativeReport]:
    """Invoke the Agno CashFlow agent to narrate locked deterministic financial metrics."""
    safe_metrics = json.loads(mask_pii(json.dumps(metrics, default=str)))
    payload = {
        "application_id": application_id,
        "locked_financial_metrics": safe_metrics,
        "data_quality_flags": flags,
        "deterministic_summary": mask_pii(det_summary),
    }
    prompt = (
        f"{CASHFLOW_SYSTEM_PROMPT}\n"
        "Do NOT alter any computed ratios, EMIs, DSCRs, FOIRs, or fabricate missing values.\n\n"
        f"{wrap_untrusted_payload(payload)}"
    )
    return await run_conditional_reasoning(
        settings=settings,
        agent_builder=agent_builder,
        prompt=prompt,
        schema_cls=CashFlowNarrativeReport,
        fallback_factory=lambda reason: build_cashflow_fallback_report(det_summary, flags, reason),
        allow_raw_text_wrap=lambda text: CashFlowNarrativeReport(
            executive_summary=text or det_summary,
            data_quality_notes=list(flags),
        ),
        context_label=application_id,
        failure_prefix="agno_cashflow_run_failed",
    )
