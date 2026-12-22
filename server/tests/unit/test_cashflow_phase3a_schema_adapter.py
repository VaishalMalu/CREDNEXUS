"""Phase 3A unit tests for CashFlowAnalysisAgent input adapter, output schema, and strict validation."""

from __future__ import annotations

import pytest

from crednexus.agents.features.cashflow_analysis import CashFlowAnalysisAgent
from crednexus.agents.features.underwriting_pipeline import MasterUnderwritingOrchestrator
from crednexus.modules.financial_engine.application.services.calculator import calculate_emi
from crednexus.shared.contracts.agent_contract import AgentExecutionStatus, SharedCaseBlackboard


def _full_financial_context(*, rate_pct: float | None = 12.0, tenure_months: int | None = 36) -> dict:
    borrower: dict = {
        "borrower_id": "BORR_P3A_01",
        "business_name": "Tirupur Knitwear Exports",
        "constitution": "Proprietorship",
        "sector": "Textiles",
        "vintage_years": 6.0,
        "annual_turnover_ttm_inr": 18_000_000,
        "requested_amount_inr": 2_000_000,
    }
    if tenure_months is not None:
        borrower["requested_tenure_months"] = tenure_months
    if rate_pct is not None:
        borrower["proposed_rate_pct"] = rate_pct

    return {
        "application_id": "APP_P3A_FULL",
        "borrower": borrower,
        "transactions": [
            {"txn_id": "T1", "txn_date": "2025-01-05", "credit": 1_500_000, "debit": 50_000, "txn_category": "EMI", "balance": 400_000, "is_cheque_return": 0},
            {"txn_id": "T2", "txn_date": "2025-02-05", "credit": 1_500_000, "debit": 50_000, "txn_category": "EMI", "balance": 450_000, "is_cheque_return": 0},
            {"txn_id": "T3", "txn_date": "2025-03-05", "credit": 1_500_000, "debit": 50_000, "txn_category": "EMI", "balance": 500_000, "is_cheque_return": 0},
            {"txn_id": "T4", "txn_date": "2025-04-05", "credit": 1_500_000, "debit": 50_000, "txn_category": "EMI", "balance": 550_000, "is_cheque_return": 0},
            {"txn_id": "T5", "txn_date": "2025-05-05", "credit": 1_500_000, "debit": 50_000, "txn_category": "EMI", "balance": 600_000, "is_cheque_return": 0},
            {"txn_id": "T6", "txn_date": "2025-06-05", "credit": 1_500_000, "debit": 50_000, "txn_category": "EMI", "balance": 650_000, "is_cheque_return": 0},
        ],
        "gst_returns": [
            {"tax_period": "2025-01", "gstr1_outward_taxable_value": 1_500_000, "gstr3b_outward_taxable_value": 1_500_000, "itc_available_gstr2b": 80_000, "itc_claimed_gstr3b": 80_000, "delay_days": 0}
        ],
        "itr_records": [
            {"financial_year": "FY2023-24", "gross_receipts": 16_000_000},
            {"financial_year": "FY2024-25", "gross_receipts": 18_000_000},
        ],
        "financial_statements": [
            {"financial_year": "FY2023-24", "revenue": 16_000_000, "ebitda": 1_600_000, "net_worth": 3_500_000},
            {"financial_year": "FY2024-25", "revenue": 18_000_000, "ebitda": 1_800_000, "net_worth": 4_200_000},
        ],
        "existing_debt": {"monthly_repayments": 50_000},
        "bureau": {"promoter_bureau_score": 760, "max_dpd_12m": 0, "written_off_flag": 0, "total_outstanding_inr": 600_000},
        "kyc": {"kyc_overall_status": "Complete", "sanctions_screen_result": "Clear"},
        "udyam": {"registration_status": "Active"},
        "documents": [
            {"document_id": "DOC_BANK_01", "doc_type": "BANK_STATEMENT", "file_name": "bank.pdf", "processing_status": "EXTRACTED", "ocr_confidence": 0.94},
            {"document_id": "DOC_GST_01", "doc_type": "GST_RETURN", "file_name": "gst.pdf", "processing_status": "EXTRACTED", "ocr_confidence": 0.94},
            {"document_id": "DOC_ITR_01", "doc_type": "ITR", "file_name": "itr.pdf", "processing_status": "EXTRACTED", "ocr_confidence": 0.94},
            {"document_id": "DOC_FS_01", "doc_type": "FINANCIAL_STATEMENT", "file_name": "fs.pdf", "processing_status": "EXTRACTED", "ocr_confidence": 0.94},
        ],
        "evidence_gaps": [],
        "policies": [],
    }


@pytest.mark.asyncio
async def test_phase3a_page6_spec_input_sample_returns_strict_nulls_and_flags() -> None:
    # Exact Page 6 spec input JSON (1 sample transaction, ITR business_income, no audited FS, no rate)
    ctx = {
        "application_id": "APP_0001",
        "bank_transactions": [
            {
                "date": "2026-07-03",
                "credit": 325_000,
                "debit": 0,
                "balance": 775_000,
            }
        ],
        "gst_turnover": {
            "period": "FY2025-26",
            "taxable_turnover": 1_800_000,
        },
        "itr_summary": {
            "business_income": 2_700_000,
        },
        "existing_debt": {
            "monthly_repayments": 50_000,
        },
        "requested_loan": {
            "amount": 2_000_000,
            "tenure_months": 36,
        },
        "documents": [
            {"document_id": "DOC_BANK_001", "doc_type": "BANK_STATEMENT", "processing_status": "EXTRACTED", "ocr_confidence": 0.93},
            {"document_id": "DOC_GST_001", "doc_type": "GST_RETURN", "processing_status": "EXTRACTED", "ocr_confidence": 0.92},
        ],
    }
    bb = SharedCaseBlackboard(case_id="CASE_APP_0001", borrower_id="BORR_REAL_001", correlation_id="CORR_P3A_1")

    res = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_APP_0001",
        borrower_id="BORR_REAL_001",
        correlation_id="CORR_P3A_1",
        loop_no=0,
        trigger="spec_input_test",
        blackboard=bb,
        context=ctx,
    )

    assert res.status in (AgentExecutionStatus.COMPLETED, AgentExecutionStatus.FALLBACK_APPLIED)
    assert res.confidence == 0.92
    # borrower_id must remain distinct from application_id
    assert bb.borrower_id == "BORR_REAL_001"
    assert res.output_payload["application_id"] == "APP_0001"

    # ITR business_income + 1 sample transaction must NOT yield non-null cash available or DSCR
    assert res.output_payload["cash_available_for_debt_service"] is None
    assert res.output_payload["existing_monthly_debt_service"] == 50_000.0
    assert res.output_payload["proposed_emi"] is None
    assert res.output_payload["dscr_existing_only"] is None
    assert res.output_payload["dscr_after_proposed_loan"] is None
    assert res.output_payload["data_quality"] == "NEEDS_FULL_DATA_AND_LOAN_RATE"
    assert "Only one sample transaction supplied" in res.output_payload["flags"]
    assert "Missing loan interest rate" in res.output_payload["flags"]
    assert res.output_payload["evidence_refs"] == ["DOC_BANK_001", "DOC_GST_001"]

    # blackboard.financial_metrics preserves all 36 keys and does not fabricate EMI/DSCR from 11% fallback
    assert len(bb.financial_metrics) == 36
    assert bb.financial_metrics["proposed_emi_inr"] is None
    assert bb.financial_metrics["dscr_bank_verified"] is None
    assert bb.financial_metrics["gst_turnover_inr"] == 1_800_000.0


@pytest.mark.asyncio
async def test_phase3a_missing_tenure_and_6m_bank_only_not_marked_complete() -> None:
    # 1) Full financial data with explicit rate but missing tenure -> NEEDS_LOAN_TENURE, EMI/DSCR None
    ctx_no_tenure = _full_financial_context(rate_pct=11.5, tenure_months=None)
    bb_no_tenure = SharedCaseBlackboard(case_id="CASE_NO_TEN", borrower_id="BORR_P3A_01", correlation_id="CORR_NT")

    res_nt = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_NO_TEN",
        borrower_id="BORR_P3A_01",
        correlation_id="CORR_NT",
        loop_no=0,
        trigger="no_tenure",
        blackboard=bb_no_tenure,
        context=ctx_no_tenure,
    )

    assert res_nt.output_payload["proposed_emi"] is None
    assert res_nt.output_payload["dscr_after_proposed_loan"] is None
    assert bb_no_tenure.financial_metrics["proposed_emi_inr"] is None
    assert bb_no_tenure.financial_metrics["dscr_bank_verified"] is None
    assert res_nt.output_payload["data_quality"] == "NEEDS_LOAN_TENURE"
    assert "Missing loan tenure" in res_nt.output_payload["flags"]

    # 2) Six months of bank transactions alone (missing FS/GST/ITR) must NOT be COMPLETE
    ctx_6m_only = {
        "application_id": "APP_6M_ONLY",
        "borrower": {
            "borrower_id": "BORR_6M",
            "requested_amount_inr": 1_000_000,
            "requested_tenure_months": 36,
            "proposed_rate_pct": 12.0,
        },
        "transactions": _full_financial_context()["transactions"],
        "gst_returns": [],
        "itr_records": [],
        "financial_statements": [],
        "documents": [
            {"document_id": "DOC_BANK_ONLY", "doc_type": "BANK_STATEMENT", "processing_status": "EXTRACTED", "ocr_confidence": 0.94}
        ],
    }
    bb_6m = SharedCaseBlackboard(case_id="CASE_6M", borrower_id="BORR_6M", correlation_id="CORR_6M")
    res_6m = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_6M",
        borrower_id="BORR_6M",
        correlation_id="CORR_6M",
        loop_no=0,
        trigger="6m_only",
        blackboard=bb_6m,
        context=ctx_6m_only,
    )
    assert res_6m.output_payload["data_quality"] != "COMPLETE"
    assert res_6m.output_payload["data_quality"] == "NEEDS_FULL_DATA"


@pytest.mark.asyncio
async def test_phase3a_complete_financial_evidence_and_loan_terms_computes_dscr_and_emi() -> None:
    ctx = _full_financial_context(rate_pct=12.0, tenure_months=36)
    bb = SharedCaseBlackboard(case_id="CASE_COMPLETE", borrower_id="BORR_P3A_01", correlation_id="CORR_COMP")

    res = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_COMPLETE",
        borrower_id="BORR_P3A_01",
        correlation_id="CORR_COMP",
        loop_no=0,
        trigger="complete_test",
        blackboard=bb,
        context=ctx,
    )

    expected_emi = calculate_emi(2_000_000.0, 12.0, 36)
    expected_cash = round(1_800_000.0 / 12.0, 2)  # 150,000.00
    expected_dscr_existing = round(expected_cash / 50_000.0, 4)  # 3.0
    expected_dscr_after = round(expected_cash / (50_000.0 + expected_emi), 4)

    assert res.output_payload["application_id"] == "APP_P3A_FULL"
    assert res.output_payload["cash_available_for_debt_service"] == expected_cash
    assert res.output_payload["existing_monthly_debt_service"] == 50_000.0
    assert res.output_payload["proposed_emi"] == expected_emi
    assert res.output_payload["dscr_existing_only"] == expected_dscr_existing
    assert res.output_payload["dscr_after_proposed_loan"] == expected_dscr_after
    assert res.output_payload["data_quality"] == "COMPLETE"
    assert res.output_payload["flags"] == []
    assert bb.financial_metrics["proposed_emi_inr"] == expected_emi


@pytest.mark.asyncio
async def test_phase3a_db_primary_and_spec_supplements_missing_only_without_duplication() -> None:
    ctx = {
        "application_id": "APP_DB_PRIMARY",
        "borrower": {
            "borrower_id": "BORR_DB_01",
            "requested_amount_inr": 1_500_000,
            "requested_tenure_months": 36,
            "proposed_rate_pct": 10.75,
        },
        # DB records (primary)
        "transactions": [
            {"txn_id": "DB_T1", "txn_date": "2025-04-01", "credit": 1_000_000, "debit": 0, "balance": 300_000, "is_cheque_return": 0}
        ],
        "gst_returns": [
            {"tax_period": "2025-04", "gstr1_outward_taxable_value": 1_000_000, "gstr3b_outward_taxable_value": 1_000_000}
        ],
        # Spec inputs with explicit duplicate txn_id / period + one new missing period
        "bank_transactions": [
            {"txn_id": "DB_T1", "date": "2025-04-01", "credit": 1_000_000, "debit": 0, "balance": 300_000},
            {"txn_id": "SPEC_T2", "date": "2025-05-01", "credit": 500_000, "debit": 0, "balance": 400_000},
        ],
        "gst_turnover": [
            {"period": "2025-04", "taxable_turnover": 9_999_999},  # duplicate period -> must NOT overwrite/add
            {"period": "2025-05", "taxable_turnover": 500_000},    # missing period -> supplemented
        ],
        "requested_loan": {"amount": 9_999_999, "tenure_months": 12, "interest_rate_pct": 18.0},
    }
    bb = SharedCaseBlackboard(case_id="CASE_DBP", borrower_id="BORR_DB_01", correlation_id="CORR_DBP")

    res = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_DBP",
        borrower_id="BORR_DB_01",
        correlation_id="CORR_DBP",
        loop_no=0,
        trigger="db_primary_test",
        blackboard=bb,
        context=ctx,
    )

    # DB borrower terms remain primary (1,500,000 @ 10.75% for 36m)
    assert res.output_payload["proposed_emi"] == calculate_emi(1_500_000.0, 10.75, 36)
    # Duplicate 2025-04 bank txn & GST period were skipped; only 2025-05 added
    assert bb.financial_metrics["total_credits_inr"] == 1_500_000.0
    assert bb.financial_metrics["gst_turnover_inr"] == 1_500_000.0
    assert bb.borrower_id == "BORR_DB_01"
    assert res.output_payload["application_id"] == "APP_DB_PRIMARY"


@pytest.mark.asyncio
async def test_phase3a_orchestrator_downstream_compatible_when_loan_rate_missing() -> None:
    ctx = _full_financial_context(rate_pct=None, tenure_months=36)
    orch = MasterUnderwritingOrchestrator()

    bb = await orch.run_case(
        case_id="CASE_ORCH_NORATE",
        borrower_id="BORR_P3A_01",
        context=ctx,
    )

    assert len(bb.execution_history) == 7
    assert bb.financial_metrics["proposed_emi_inr"] is None
    assert bb.financial_metrics["dscr_bank_verified"] is None
    assert bb.risk_assessment.get("risk_grade") in {"A", "B", "C", "D", "E"}
    assert len(bb.policy_evaluations) == 0  # policies=[] in fixture; ensures no errors
    assert bb.loan_proposal.get("proposal_id")
    assert bb.cam_summary.get("cam_id")
    assert len([m for m in bb.a2a_messages if m.sender_agent == "cashflow_agent"]) == 1
