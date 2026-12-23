"""Unit tests for DocVerify -> CashFlow standardized contract & readiness gating."""

from __future__ import annotations

import pytest

from agents.doc_verify import DocVerifyAgent
from agents.doc_verify.schemas import ApplicationContext, BorrowerProfile, DocumentRecord
from orchestration.contract import AgentExecutionStatus
from orchestration.orchestrator import MasterUnderwritingOrchestrator


def _base_context() -> dict:
    return {
        "borrower": {
            "borrower_id": "MSME_GATE_01",
            "business_name": "Cauvery Precision Works",
            "constitution": "Proprietorship",
            "sector": "Motor Vehicle Parts",
            "vintage_years": 5.0,
            "annual_turnover_ttm_inr": 12_000_000,
            "requested_amount_inr": 1_500_000,
            "requested_tenure_months": 36,
            "proposed_rate_pct": 11.0,
        },
        "transactions": [
            {"txn_id": f"T{m}", "txn_date": f"2025-0{m}-05", "credit": 900_000, "debit": 0, "balance": 200_000 + m * 50_000, "is_cheque_return": 0}
            for m in range(1, 7)
        ],
        "gst_returns": [
            {"gstr1_outward_taxable_value": 5_400_000, "gstr3b_outward_taxable_value": 5_400_000, "itc_available_gstr2b": 100_000, "itc_claimed_gstr3b": 100_000, "delay_days": 1},
        ],
        "itr_records": [
            {"financial_year": "FY2023-24", "gross_receipts": 10_500_000},
            {"financial_year": "FY2024-25", "gross_receipts": 11_800_000},
        ],
        "financial_statements": [
            {"financial_year": "FY2023-24", "revenue": 10_500_000, "ebitda": 1_500_000, "net_worth": 3_000_000},
            {"financial_year": "FY2024-25", "revenue": 11_800_000, "ebitda": 1_750_000, "net_worth": 3_800_000},
        ],
        "documents": [],
        "evidence_gaps": [],
        "policies": [],
    }


@pytest.mark.asyncio
async def test_doc_verify_readiness_gate_blocks_cashflow_when_not_ready() -> None:
    # Missing mandatory docs & invalid PAN -> doc_verify marks financial_analysis_ready=False
    doc_ctx = ApplicationContext(
        application_id="CASE_GATE_BLOCK",
        borrower=BorrowerProfile(
            borrower_id="MSME_GATE_01",
            business_name="Cauvery Precision Works",
            constitution="Proprietorship",
            pan_number="INVALID",
        ),
        documents=[
            DocumentRecord(
                document_id="DOC_BAD",
                application_id="CASE_GATE_BLOCK",
                borrower_id="MSME_GATE_01",
                doc_type="PAN",
                ocr_confidence=0.35,
            )
        ],
    )
    ctx = {**_base_context(), "doc_verify_context": doc_ctx, "enable_llm_reasoning": False}
    orch = MasterUnderwritingOrchestrator()
    assert isinstance(orch.doc_verify_agent, DocVerifyAgent)

    bb = await orch.run_case(
        case_id="CASE_GATE_BLOCK",
        borrower_id="MSME_GATE_01",
        context=ctx,
    )

    by_agent = {r.agent_name: r for r in bb.execution_history}
    assert by_agent["doc_verify_agent"].status in (
        AgentExecutionStatus.COMPLETED,
        AgentExecutionStatus.FALLBACK_APPLIED,
    )
    assert bb.extracted_fields["financial_analysis_ready"] is False
    assert by_agent["cashflow_agent"].status == AgentExecutionStatus.SKIPPED_UNCHANGED
    assert by_agent["cashflow_agent"].output_payload["blocked_by"] == "doc_verify_agent"
    assert any(
        m.message_type == "READINESS_GATE_BLOCKED" and m.recipient_agent == "cashflow_agent"
        for m in bb.a2a_messages
    )


@pytest.mark.asyncio
async def test_doc_verify_gate_allows_cashflow_when_preverified_ready() -> None:
    ctx = {
        **_base_context(),
        "doc_verify_result": {
            "financial_analysis_ready": True,
            "decision": "PASS",
            "readiness_reason": "Pre-verified ready.",
        },
    }
    orch = MasterUnderwritingOrchestrator()
    bb = await orch.run_case(
        case_id="CASE_GATE_PASS",
        borrower_id="MSME_GATE_01",
        context=ctx,
    )

    by_agent = {r.agent_name: r for r in bb.execution_history}
    assert by_agent["cashflow_agent"].status in (
        AgentExecutionStatus.COMPLETED,
        AgentExecutionStatus.FALLBACK_APPLIED,
    )
    cf_msgs = [m for m in bb.a2a_messages if m.sender_agent == "cashflow_agent"]
    assert len(cf_msgs) == 1
    assert cf_msgs[0].recipient_agent == "orchestrator"


@pytest.mark.asyncio
async def test_delta_execution_skips_doc_verify_and_runs_cashflow() -> None:
    ctx = _base_context()
    ctx["documents"] = [
        {
            "document_id": "DOC_BANK_01",
            "doc_type": "BANK_STATEMENT",
            "file_name": "bank_6m.pdf",
            "processing_status": "NEEDS_REVIEW",
            "ocr_confidence": 0.40,
        },
        {
            "document_id": "DOC_ITR_01",
            "doc_type": "ITR",
            "file_name": "itr.pdf",
            "processing_status": "EXTRACTED",
            "ocr_confidence": 0.94,
            "is_duplicate": True,
        },
    ]

    orch = MasterUnderwritingOrchestrator()
    bb = await orch.run_case(
        case_id="CASE_DELTA_P1",
        borrower_id="MSME_GATE_01",
        context=ctx,
        changed_modules=["gst_reconciliation"],
        loop_no=1,
        trigger="gst_updated",
    )

    by_agent = {r.agent_name: r for r in bb.execution_history}
    assert by_agent["doc_verify_agent"].status == AgentExecutionStatus.SKIPPED_UNCHANGED
    cf_res = by_agent["cashflow_agent"]
    assert cf_res.status in (AgentExecutionStatus.COMPLETED, AgentExecutionStatus.FALLBACK_APPLIED)
    dq = cf_res.output_payload["document_quality"]
    assert dq["agent1_status"] == "SKIPPED_UNCHANGED"
    assert dq["needs_review_docs"] == ["DOC_BANK_01"]
    assert dq["duplicate_docs"] == ["DOC_ITR_01"]
    assert len([m for m in bb.a2a_messages if m.sender_agent == "cashflow_agent"]) == 1
