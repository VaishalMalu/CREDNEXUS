"""Phase 1 unit tests for Agent 2 (CashFlowAnalysisAgent) blackboard integration."""

from __future__ import annotations

import pytest

from crednexus.agents.features.cashflow_analysis import CashFlowAnalysisAgent
from crednexus.agents.features.document_intelligence import DocumentIntelligenceAgent
from crednexus.agents.features.underwriting_pipeline import MasterUnderwritingOrchestrator
from crednexus.shared.contracts.agent_contract import AgentExecutionStatus, SharedCaseBlackboard


def _base_borrower() -> dict:
    return {
        "borrower_id": "MSME_CF_P1",
        "business_name": "Cauvery Precision Works",
        "constitution": "Proprietorship",
        "sector": "Motor Vehicle Parts",
        "vintage_years": 5.0,
        "annual_turnover_ttm_inr": 12_000_000,
        "requested_amount_inr": 1_500_000,
        "requested_tenure_months": 36,
    }


def _complete_context() -> dict:
    return {
        "borrower": _base_borrower(),
        "transactions": [
            {"txn_id": "T1", "txn_date": "2025-01-05", "credit": 900_000, "debit": 0, "balance": 200_000, "is_cheque_return": 0},
            {"txn_id": "T2", "txn_date": "2025-02-05", "credit": 900_000, "debit": 0, "balance": 250_000, "is_cheque_return": 0},
            {"txn_id": "T3", "txn_date": "2025-03-05", "credit": 900_000, "debit": 0, "balance": 300_000, "is_cheque_return": 0},
            {"txn_id": "T4", "txn_date": "2025-04-05", "credit": 900_000, "debit": 0, "balance": 350_000, "is_cheque_return": 0},
            {"txn_id": "T5", "txn_date": "2025-05-05", "credit": 900_000, "debit": 0, "balance": 400_000, "is_cheque_return": 0},
            {"txn_id": "T6", "txn_date": "2025-06-05", "credit": 900_000, "debit": 0, "balance": 450_000, "is_cheque_return": 0},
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
        "bureau": {"promoter_bureau_score": 760, "max_dpd_12m": 0, "written_off_flag": 0, "total_outstanding_inr": 250_000},
        "kyc": {"pan_masked": "AB****1F", "kyc_overall_status": "Complete", "sanctions_screen_result": "Clear"},
        "udyam": {"udyam_number": "UDYAM-TN-01-0001234", "registration_status": "Active"},
        "documents": [
            {"document_id": "DOC_BANK_01", "doc_type": "BANK_STATEMENT", "file_name": "bank_6m.pdf", "processing_status": "EXTRACTED", "ocr_confidence": 0.94, "is_duplicate": False},
            {"document_id": "DOC_ITR_01", "doc_type": "ITR", "file_name": "itr_2y.pdf", "processing_status": "EXTRACTED", "ocr_confidence": 0.93, "is_duplicate": False},
            {"document_id": "DOC_FS_01", "doc_type": "FINANCIAL_STATEMENT", "file_name": "audited_fs.pdf", "processing_status": "EXTRACTED", "ocr_confidence": 0.95, "is_duplicate": False},
            {"document_id": "DOC_DECL_01", "doc_type": "PROPRIETORSHIP_DECLARATION", "file_name": "prop_decl.pdf", "processing_status": "EXTRACTED", "ocr_confidence": 0.92, "is_duplicate": False},
        ],
        "evidence_gaps": [],
        "policies": [],
    }


@pytest.mark.asyncio
async def test_agent2_consumes_agent1_verified_complete_blackboard() -> None:
    ctx = _complete_context()
    bb = SharedCaseBlackboard(case_id="CASE_P1_OK", borrower_id="MSME_CF_P1", correlation_id="CORR_P1_OK")

    doc_agent = DocumentIntelligenceAgent()
    res1 = await doc_agent.run_with_contract(
        case_id="CASE_P1_OK",
        borrower_id="MSME_CF_P1",
        correlation_id="CORR_P1_OK",
        loop_no=0,
        trigger="unit_test",
        blackboard=bb,
        context=ctx,
    )
    bb.execution_history.append(res1)

    cf_agent = CashFlowAnalysisAgent()
    res2 = await cf_agent.run_with_contract(
        case_id="CASE_P1_OK",
        borrower_id="MSME_CF_P1",
        correlation_id="CORR_P1_OK",
        loop_no=0,
        trigger="unit_test",
        blackboard=bb,
        context=ctx,
    )

    assert res2.status in (AgentExecutionStatus.COMPLETED, AgentExecutionStatus.FALLBACK_APPLIED)
    assert res2.confidence == 0.92
    assert len(bb.financial_metrics) == 36
    dq = res2.output_payload["document_quality"]
    assert dq["agent1_status"] == "COMPLETED"
    assert dq["checklist_verified"] is True
    assert dq["is_financial_evidence_complete"] is True
    assert dq["missing_financial_docs"] == []
    assert dq["insufficient_financial_records"] == []
    assert dq["agent1_a2a_message_types"] == ["FINDING_REPORT"]
    assert "DOC_BANK_01" in res2.evidence_references

    cf_msgs = [m for m in bb.a2a_messages if m.sender_agent == "cashflow_agent"]
    assert len(cf_msgs) == 1
    assert cf_msgs[0].recipient_agent == "credit_risk_agent"


@pytest.mark.asyncio
async def test_agent2_flags_missing_docs_low_ocr_needs_review_and_duplicates() -> None:
    ctx = {
        "borrower": _base_borrower(),
        "transactions": [
            {"txn_id": "T1", "txn_date": "2025-01-05", "credit": 400_000, "debit": 0, "balance": 100_000, "is_cheque_return": 0}
        ],
        "gst_returns": [],
        "itr_records": [],
        "financial_statements": [],
        "documents": [
            {"document_id": "DOC_LOW_OCR", "doc_type": "GST_RETURN", "file_name": "gst_scan.png", "processing_status": "NEEDS_REVIEW", "ocr_confidence": 0.28, "is_duplicate": False},
            {"document_id": "DOC_DUP", "doc_type": "KYC_PAN", "file_name": "pan_copy.pdf", "processing_status": "EXTRACTED", "ocr_confidence": 0.94, "is_duplicate": True},
        ],
        "evidence_gaps": [
            {"gap_id": "GAP_01", "status": "OPEN", "affected_module": "bank_statement_analysis"}
        ],
    }
    bb = SharedCaseBlackboard(case_id="CASE_P1_FLAGS", borrower_id="MSME_CF_P1", correlation_id="CORR_P1_FLAGS")

    doc_res = await DocumentIntelligenceAgent().run_with_contract(
        case_id="CASE_P1_FLAGS",
        borrower_id="MSME_CF_P1",
        correlation_id="CORR_P1_FLAGS",
        loop_no=0,
        trigger="unit_test",
        blackboard=bb,
        context=ctx,
    )
    bb.execution_history.append(doc_res)

    cf_res = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_P1_FLAGS",
        borrower_id="MSME_CF_P1",
        correlation_id="CORR_P1_FLAGS",
        loop_no=0,
        trigger="unit_test",
        blackboard=bb,
        context=ctx,
    )

    assert cf_res.confidence == 0.92
    dq = cf_res.output_payload["document_quality"]
    assert dq["checklist_verified"] is True
    assert dq["is_financial_evidence_complete"] is False
    assert set(dq["missing_financial_docs"]) == {"BANK_STATEMENT_6M", "ITR_2Y", "AUDITED_FS_2Y"}
    assert dq["needs_review_docs"] == ["DOC_LOW_OCR"]
    assert dq["duplicate_docs"] == ["DOC_DUP"]
    assert len(dq["low_ocr_docs"]) == 1
    assert dq["low_ocr_docs"][0]["document_id"] == "DOC_LOW_OCR"
    assert dq["open_evidence_gaps"] == 1
    assert dq["agent1_a2a_message_types"] == ["EVIDENCE_GAP"]

    categories = {f.category for f in cf_res.findings}
    assert {
        "FINANCIAL_DOCUMENT_COMPLETENESS",
        "FINANCIAL_DATA_SUFFICIENCY",
        "OCR_QUALITY",
        "DOCUMENT_REVIEW_REQUIRED",
        "DUPLICATE_DOCUMENT",
    }.issubset(categories)


@pytest.mark.asyncio
async def test_agent2_standalone_distinguishes_doc_presence_from_insufficient_records() -> None:
    # Standalone execution (Agent 1 never ran): all financial docs uploaded,
    # but only 2 months of bank transactions exist.
    ctx = {
        "borrower": _base_borrower(),
        "transactions": [
            {"txn_id": "T1", "txn_date": "2025-01-05", "credit": 500_000, "debit": 0, "balance": 120_000, "is_cheque_return": 0},
            {"txn_id": "T2", "txn_date": "2025-02-05", "credit": 550_000, "debit": 0, "balance": 180_000, "is_cheque_return": 0},
        ],
        "gst_returns": [],
        "itr_records": [],
        "financial_statements": [],
        "documents": [
            {"document_id": "DOC_BS_1", "doc_type": "BANK_STATEMENT", "file_name": "jan_feb_bank.pdf", "processing_status": "EXTRACTED", "ocr_confidence": 0.94},
            {"document_id": "DOC_ITR_1", "doc_type": "ITR", "file_name": "itr.pdf", "processing_status": "EXTRACTED", "ocr_confidence": 0.91},
            {"document_id": "DOC_FS_1", "doc_type": "FINANCIAL_STATEMENT", "file_name": "fs.pdf", "processing_status": "EXTRACTED", "ocr_confidence": 0.92},
        ],
        "evidence_gaps": [],
    }
    bb = SharedCaseBlackboard(case_id="CASE_STANDALONE", borrower_id="MSME_CF_P1", correlation_id="CORR_SA")

    res = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_STANDALONE",
        borrower_id="MSME_CF_P1",
        correlation_id="CORR_SA",
        loop_no=0,
        trigger="standalone_test",
        blackboard=bb,
        context=ctx,
    )

    assert res.status in (AgentExecutionStatus.COMPLETED, AgentExecutionStatus.FALLBACK_APPLIED)
    assert res.confidence == 0.92
    dq = res.output_payload["document_quality"]
    assert dq["agent1_status"] == "NOT_RUN"
    assert dq["checklist_verified"] is False
    # Completeness must NOT be reported True when Agent 1 did not verify checklist.
    assert dq["is_financial_evidence_complete"] is False
    # Bank statement doc IS present; must NOT be marked missing solely for < 6 months of transactions.
    assert "BANK_STATEMENT" in dq["available_financial_doc_types"]
    assert dq["missing_financial_docs"] == []
    assert "BANK_TRANSACTIONS_LT_6M" in dq["insufficient_financial_records"]
    assert dq["transaction_data_availability"]["bank_months_present"] == 2
    assert dq["transaction_data_availability"]["has_sufficient_bank_months_6m"] is False
    assert len(bb.a2a_messages) == 1
    assert bb.a2a_messages[0].recipient_agent == "credit_risk_agent"


@pytest.mark.asyncio
async def test_agent2_delta_execution_handles_skipped_agent1_with_context_fallback() -> None:
    ctx = _complete_context()
    ctx["documents"][0]["processing_status"] = "NEEDS_REVIEW"
    ctx["documents"][0]["ocr_confidence"] = 0.40
    ctx["documents"][1]["is_duplicate"] = True

    orch = MasterUnderwritingOrchestrator()
    bb = await orch.run_case(
        case_id="CASE_DELTA_P1",
        borrower_id="MSME_CF_P1",
        context=ctx,
        changed_modules=["gst_reconciliation"],
        loop_no=1,
        trigger="gst_updated",
    )

    by_agent = {r.agent_name: r for r in bb.execution_history}
    assert by_agent["document_agent"].status == AgentExecutionStatus.SKIPPED_UNCHANGED
    cf_res = by_agent["cashflow_agent"]
    assert cf_res.status in (AgentExecutionStatus.COMPLETED, AgentExecutionStatus.FALLBACK_APPLIED)
    assert cf_res.confidence == 0.92

    dq = cf_res.output_payload["document_quality"]
    assert dq["agent1_status"] == "SKIPPED_UNCHANGED"
    assert dq["checklist_verified"] is False
    assert dq["is_financial_evidence_complete"] is False
    assert dq["needs_review_docs"] == ["DOC_BANK_01"]
    assert dq["duplicate_docs"] == ["DOC_ITR_01"]
    assert dq["low_ocr_docs"] == [{"document_id": "DOC_BANK_01", "doc_type": "BANK_STATEMENT", "ocr_confidence": 0.4}]
    assert len([m for m in bb.a2a_messages if m.sender_agent == "cashflow_agent"]) == 1
