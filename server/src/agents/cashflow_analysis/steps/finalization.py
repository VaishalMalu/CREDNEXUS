"""Stage 4 (Finalization): immutability verification, A2A messaging, and output assembly."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from agents.cashflow_analysis.rules import get_default_rules
from agents.cashflow_analysis.schemas import CashFlowAnalysisOutput, CashFlowNarrativeReport
from agents.cashflow_analysis.steps.reasoning import build_cashflow_fallback_report
from infrastructure.security import verify_source_immutability
from orchestration.base import BaseUnderwritingAgent, hash_payload
from orchestration.contract import (
    AgentExecutionRequest,
    AgentExecutionResult,
    AgentExecutionStatus,
    SharedCaseBlackboard,
)
from orchestration.lifecycle import ReasoningRunResult
from orchestration.models import DeterministicFallbackModel


def finalize_cashflow_result(
    *,
    agent: BaseUnderwritingAgent,
    request: AgentExecutionRequest,
    blackboard: SharedCaseBlackboard,
    verified: dict[str, Any],
    metrics_hash: str,
    det_summary: str,
    prompt_injection_flags: list[str],
    reasoning: ReasoningRunResult[CashFlowNarrativeReport] | None,
    llm_enabled: bool,
    started_at: datetime,
    started_perf: float,
) -> tuple[AgentExecutionResult, str]:
    """Verify metric immutability, emit A2A finding/gap message, and return execution result."""
    rules = get_default_rules()
    merged_inputs = verified["merged_inputs"]
    tx_analysis = verified["tx_analysis"]
    cat_summary = verified["cat_summary"]
    metrics = verified["metrics"]
    doc_quality = verified["doc_quality"]
    ocr_reconciliation = verified["ocr_reconciliation"]
    spec_outputs = verified["spec_outputs"]
    all_findings = verified["all_findings"]

    verify_source_immutability(metrics_hash, metrics)

    active_reasoning = reasoning
    if active_reasoning is None:
        reason = "configured_deterministic_only" if not llm_enabled else "reasoning_skipped"
        token_est = max(1, len(det_summary.split()))
        active_reasoning = ReasoningRunResult(
            report=build_cashflow_fallback_report(
                det_summary,
                list(spec_outputs["flags"]),
                reason=reason,
            ),
            provider="deterministic_only",
            model=DeterministicFallbackModel().id,
            fallback_used=False,
            fallback_reason=reason,
            tokens_in=token_est,
            tokens_out=token_est,
        )

    mismatch = metrics.get("gst_vs_bank_mismatch_pct")
    a2a_message_type = (
        "EVIDENCE_GAP"
        if mismatch is not None and mismatch > rules.gst_bank_mismatch_gap_threshold
        else "FINDING_REPORT"
    )
    agent.emit_a2a_message(
        blackboard,
        request,
        recipient_agent="orchestrator",
        message_type=a2a_message_type,
        payload={
            "application_id": spec_outputs["application_id"],
            "cash_available_for_debt_service": spec_outputs["cash_available_for_debt_service"],
            "existing_monthly_debt_service": spec_outputs["existing_monthly_debt_service"],
            "bank_observed_monthly_emi": spec_outputs["bank_observed_monthly_emi"],
            "declared_monthly_repayments": spec_outputs["declared_monthly_repayments"],
            "effective_monthly_debt_service": spec_outputs["effective_monthly_debt_service"],
            "debt_service_basis": spec_outputs["debt_service_basis"],
            "audited_ebitda_inr": spec_outputs["audited_ebitda_inr"],
            "proposed_emi": spec_outputs["proposed_emi"],
            "dscr_existing_only": spec_outputs["dscr_existing_only"],
            "dscr_after_proposed_loan": spec_outputs["dscr_after_proposed_loan"],
            "dscr_bank_verified": metrics.get("dscr_bank_verified"),
            "foir": metrics.get("foir"),
            "gst_vs_bank_mismatch_pct": mismatch,
            "nayak_mpbf_limit_inr": metrics.get("nayak_mpbf_limit_inr"),
            "data_quality": spec_outputs["data_quality"],
            "flags": spec_outputs["flags"],
            "is_financial_evidence_complete": doc_quality.is_financial_evidence_complete,
            "missing_financial_docs": doc_quality.missing_financial_docs,
            "insufficient_financial_records": doc_quality.insufficient_financial_records,
            "ocr_discrepancies_count": len(ocr_reconciliation.discrepancies),
            "supplemented_domains": merged_inputs["supplemented_domains"],
            "business_sales_inr": cat_summary.business_sales_inr,
            "operating_expenses_inr": cat_summary.operating_expenses_inr,
            "operating_expense_evidence_sufficient": (
                cat_summary.operating_expense_evidence_sufficient
            ),
            "unverified_recurring_obligations_count": len(
                tx_analysis["unverified_recurring_obligations"]
            ),
        },
    )

    narrative = active_reasoning.report.executive_summary or det_summary
    out = CashFlowAnalysisOutput(
        application_id=spec_outputs["application_id"],
        cash_available_for_debt_service=spec_outputs["cash_available_for_debt_service"],
        existing_monthly_debt_service=spec_outputs["existing_monthly_debt_service"],
        bank_observed_monthly_emi=spec_outputs["bank_observed_monthly_emi"],
        declared_monthly_repayments=spec_outputs["declared_monthly_repayments"],
        effective_monthly_debt_service=spec_outputs["effective_monthly_debt_service"],
        debt_service_basis=spec_outputs["debt_service_basis"],
        audited_ebitda_inr=spec_outputs["audited_ebitda_inr"],
        proposed_emi=spec_outputs["proposed_emi"],
        dscr_existing_only=spec_outputs["dscr_existing_only"],
        dscr_after_proposed_loan=spec_outputs["dscr_after_proposed_loan"],
        data_quality=spec_outputs["data_quality"],
        flags=spec_outputs["flags"],
        evidence_refs=spec_outputs["evidence_refs"],
        transaction_categorization=cat_summary,
        monthly_cashflow=tx_analysis["monthly_cashflow"],
        recurring_operating_expenses=tx_analysis["recurring_operating_expenses"],
        recurring_debt_obligations=tx_analysis["recurring_debt_obligations"],
        unverified_recurring_obligations=tx_analysis["unverified_recurring_obligations"],
        average_monthly_business_inflow_inr=tx_analysis["average_monthly_business_inflow_inr"],
        average_monthly_operating_expense_inr=(
            tx_analysis["average_monthly_operating_expense_inr"]
        ),
        average_monthly_debt_repayment_inr=tx_analysis["average_monthly_debt_repayment_inr"],
        average_monthly_net_cash_flow_inr=tx_analysis["average_monthly_net_cash_flow_inr"],
        average_monthly_balance_inr=tx_analysis["average_monthly_balance_inr"],
        categorized_transactions_lineage=tx_analysis["categorized_transactions_lineage"],
        metrics=metrics,
        narrative=narrative,
        document_quality=doc_quality,
        ocr_reconciliation=ocr_reconciliation,
        data_sources_used=merged_inputs["data_sources_used"],
        evidence_lineage=merged_inputs["evidence_lineage"],
        llm_reasoning=active_reasoning.report,
        prompt_injection_flags=sorted(set(prompt_injection_flags)),
        deterministic_lock_verified=True,
    ).model_dump()

    result = AgentExecutionResult(
        agent_id=agent.agent_id,
        agent_name=agent.agent_name,
        case_id=request.case_id,
        execution_id=request.execution_id,
        status=(
            AgentExecutionStatus.COMPLETED
            if not active_reasoning.fallback_used
            else AgentExecutionStatus.FALLBACK_APPLIED
        ),
        confidence=rules.default_confidence,
        findings=all_findings,
        evidence_references=spec_outputs["evidence_refs"],
        output_payload=out,
        started_at=started_at,
        ended_at=datetime.now(UTC),
        duration_ms=int((time.perf_counter() - started_perf) * 1000),
        model_provider=active_reasoning.provider,
        model_name=active_reasoning.model,
        fallback_level="explicit_fallback" if active_reasoning.fallback_used else "primary",
        tokens_in=active_reasoning.tokens_in,
        tokens_out=active_reasoning.tokens_out,
        input_hash=hash_payload(request.input_payload),
        output_hash=hash_payload(metrics),
    )
    return result, a2a_message_type
