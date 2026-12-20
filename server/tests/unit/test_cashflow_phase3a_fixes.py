"""Targeted unit tests verifying all Phase 3A code-review bug fixes."""

from __future__ import annotations

from pathlib import Path

import pytest

from crednexus.agents.features.cashflow_analysis import CashFlowAnalysisAgent
from crednexus.agents.features.underwriting_pipeline import MasterUnderwritingOrchestrator
from crednexus.modules.credit_risk.application.services.classical_scorers import score_thin_file_pd
from crednexus.modules.document_intelligence.domain.schemas import (
    BankStatementFields,
    BankTransactionLineItem,
    ExtractedCaseDocumentPackage,
    SourceLineagePointer,
)
from crednexus.shared.contracts.agent_contract import AgentExecutionStatus, SharedCaseBlackboard


def _complete_6m_context(*, ebitda: float = 1_800_000.0, rate_pct: float | None = 12.0) -> dict:
    borrower: dict = {
        "borrower_id": "BORR_FIX_01",
        "business_name": "Coimbatore Gears Pvt Ltd",
        "constitution": "Proprietorship",
        "sector": "Manufacturing",
        "vintage_years": 5.0,
        "annual_turnover_ttm_inr": 18_000_000,
        "requested_amount_inr": 2_000_000,
        "requested_tenure_months": 36,
    }
    if rate_pct is not None:
        borrower["proposed_rate_pct"] = rate_pct

    return {
        "application_id": "APP_FIX_01",
        "borrower": borrower,
        "transactions": [
            {"txn_id": f"T{i}", "txn_date": f"2025-0{i}-05", "credit": 1_500_000, "debit": 0, "balance": 400_000, "is_cheque_return": 0}
            for i in range(1, 7)
        ],
        "gst_returns": [
            {"tax_period": "2025-01", "gstr1_outward_taxable_value": 1_500_000, "gstr3b_outward_taxable_value": 1_500_000, "itc_available_gstr2b": 80_000, "itc_claimed_gstr3b": 80_000, "delay_days": 0}
        ],
        "itr_records": [
            {"financial_year": "FY2023-24", "gross_receipts": 16_000_000},
            {"financial_year": "FY2024-25", "gross_receipts": 18_000_000},
        ],
        "financial_statements": [
            {"financial_year": "FY2024-25", "revenue": 18_000_000, "ebitda": ebitda, "net_worth": 4_000_000}
        ],
        "bureau": {"promoter_bureau_score": 760, "max_dpd_12m": 0, "written_off_flag": 0, "total_outstanding_inr": 500_000},
        "kyc": {"kyc_overall_status": "Complete", "sanctions_screen_result": "Clear"},
        "udyam": {"registration_status": "Active"},
        "documents": [
            {"document_id": "DOC_BANK_01", "doc_type": "BANK_STATEMENT", "processing_status": "EXTRACTED", "ocr_confidence": 0.94},
            {"document_id": "DOC_GST_01", "doc_type": "GST_RETURN", "processing_status": "EXTRACTED", "ocr_confidence": 0.94},
            {"document_id": "DOC_ITR_01", "doc_type": "ITR", "processing_status": "EXTRACTED", "ocr_confidence": 0.94},
            {"document_id": "DOC_FS_01", "doc_type": "FINANCIAL_STATEMENT", "processing_status": "EXTRACTED", "ocr_confidence": 0.94},
        ],
        "evidence_gaps": [],
        "policies": [],
    }


def test_fix1_classical_scorer_distinguishes_missing_zero_and_positive_dscr() -> None:
    borrower = {"vintage_years": 5.0}
    base_metrics = {"bounce_count_12m": 0, "shadow_emi_detected_inr": 0.0, "inflow_purity_ratio": 0.95}

    res_missing = score_thin_file_pd(metrics={**base_metrics, "dscr_bank_verified": None}, borrower=borrower, bureau=None)
    res_zero = score_thin_file_pd(metrics={**base_metrics, "dscr_bank_verified": 0.0}, borrower=borrower, bureau=None)
    res_one = score_thin_file_pd(metrics={**base_metrics, "dscr_bank_verified": 1.0}, borrower=borrower, bureau=None)

    drv_missing = next(d for d in res_missing["shap_feature_drivers"] if d["feature"] == "dscr_bank_verified")
    drv_zero = next(d for d in res_zero["shap_feature_drivers"] if d["feature"] == "dscr_bank_verified")

    assert drv_missing["value"] == "MISSING"
    assert drv_missing["impact_points"] == -40.0
    assert drv_zero["value"] == 0.0
    assert drv_zero["impact_points"] == -125.0

    # Missing DSCR must never score better than 1.0x, and 0.0x must score worse than missing.
    assert res_zero["thin_file_pd_score"] < res_missing["thin_file_pd_score"] < res_one["thin_file_pd_score"]
    assert res_zero["estimated_pd_pct"] > res_missing["estimated_pd_pct"] > res_one["estimated_pd_pct"]


@pytest.mark.asyncio
async def test_fix2_zero_and_negative_ebitda_disable_14pct_proxy_and_preserve_ebitda() -> None:
    # 1) Zero audited EBITDA
    ctx_zero = _complete_6m_context(ebitda=0.0, rate_pct=12.0)
    bb_zero = SharedCaseBlackboard(case_id="CASE_EB0", borrower_id="BORR_FIX_01", correlation_id="CORR_EB0")
    res_zero = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_EB0",
        borrower_id="BORR_FIX_01",
        correlation_id="CORR_EB0",
        loop_no=0,
        trigger="zero_ebitda",
        blackboard=bb_zero,
        context=ctx_zero,
    )
    assert res_zero.output_payload["audited_ebitda_inr"] == 0.0
    assert res_zero.output_payload["cash_available_for_debt_service"] == 0.0
    assert res_zero.output_payload["dscr_after_proposed_loan"] == 0.0
    assert bb_zero.financial_metrics["dscr_bank_verified"] == 0.0
    assert any(f.category == "NON_POSITIVE_EBITDA" for f in res_zero.findings)
    assert any("Non-positive audited EBITDA" in fl for fl in res_zero.output_payload["flags"])

    # 2) Negative audited EBITDA: audited EBITDA preserved, 14% proxy disabled, dscr_bank_verified unavailable (None)
    ctx_neg = _complete_6m_context(ebitda=-600_000.0, rate_pct=12.0)
    bb_neg = SharedCaseBlackboard(case_id="CASE_EBN", borrower_id="BORR_FIX_01", correlation_id="CORR_EBN")
    res_neg = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_EBN",
        borrower_id="BORR_FIX_01",
        correlation_id="CORR_EBN",
        loop_no=0,
        trigger="neg_ebitda",
        blackboard=bb_neg,
        context=ctx_neg,
    )
    assert res_neg.output_payload["audited_ebitda_inr"] == -600_000.0
    assert res_neg.output_payload["cash_available_for_debt_service"] == 0.0
    assert res_neg.output_payload["dscr_after_proposed_loan"] == 0.0
    assert bb_neg.financial_metrics["dscr_bank_verified"] is None
    assert any(f.category == "NON_POSITIVE_EBITDA" for f in res_neg.findings)


@pytest.mark.asyncio
async def test_fix3_existing_debt_three_values_distinct_and_available_to_credit_risk_via_a2a() -> None:
    ctx = _complete_6m_context(ebitda=1_800_000.0, rate_pct=12.0)
    # Add 30,000/mo bank-observed EMI (180,000 total across 6 months) vs 50,000/mo declared
    ctx["transactions"][0]["debit"] = 180_000.0
    ctx["transactions"][0]["txn_category"] = "EMI"
    ctx["existing_debt"] = {"monthly_repayments": 50_000.0}

    orch = MasterUnderwritingOrchestrator()
    bb = await orch.run_case(case_id="CASE_DEBT_3", borrower_id="BORR_FIX_01", context=ctx)

    cf_res = next(r for r in bb.execution_history if r.agent_name == "cashflow_agent")
    out = cf_res.output_payload
    assert out["bank_observed_monthly_emi"] == 30_000.0
    assert out["declared_monthly_repayments"] == 50_000.0
    assert out["effective_monthly_debt_service"] == 50_000.0
    assert out["existing_monthly_debt_service"] == 50_000.0
    assert out["debt_service_basis"] == "DECLARED_AND_BANK_MISMATCH"
    # Bank-verified DSCR stays strictly bank-observed (30k), distinct from conservative DSCR (50k).
    assert bb.financial_metrics["monthly_existing_emi_inr"] == 30_000.0
    assert bb.financial_metrics["dscr_bank_verified"] > out["dscr_after_proposed_loan"]
    assert any(f.category == "EXISTING_DEBT_MISMATCH" for f in cf_res.findings)

    # Verify CreditRiskAgent received all 3 debt fields via A2A & logged limitation
    debt_ctx = bb.risk_assessment["debt_service_context"]
    assert debt_ctx["bank_observed_monthly_emi"] == 30_000.0
    assert debt_ctx["declared_monthly_repayments"] == 50_000.0
    assert debt_ctx["effective_monthly_debt_service"] == 50_000.0
    assert any("Borrower-declared monthly repayments" in lim for lim in bb.risk_assessment["data_limitations"])


@pytest.mark.asyncio
async def test_fix4_evidence_refs_deduplicated_normalized_and_lineage_distinguished(tmp_path: Path) -> None:
    fs_file = tmp_path / "audited_fs_fy25.txt"
    fs_file.write_text(
        "Audited Balance Sheet & Profit and Loss FY 2024-25\n"
        "Gross Turnover: INR 18,000,000.00\n"
        "EBITDA: INR 1,800,000.00\n",
        encoding="utf-8",
    )
    pkg = ExtractedCaseDocumentPackage(
        case_id="CASE_EV_01",
        bank_statement=BankStatementFields(
            transactions=[
                BankTransactionLineItem(
                    txn_id="PKG_T1",
                    txn_date="2025-01-05",
                    credit_amount=500_000.0,
                    lineage=SourceLineagePointer(source_doc_id="DOC_BS_REAL", page_number=1, confidence_score=0.95),
                )
            ]
        ),
        metadata={"ocr_confidence": 0.95},
    )
    ctx = {
        "application_id": "APP_EV_01",
        "borrower": {"borrower_id": "BORR_EV_01", "requested_amount_inr": 1_000_000, "requested_tenure_months": 36, "proposed_rate_pct": 12.0},
        "transactions": [],
        "extracted_package": pkg,
        "documents": [
            {"document_id": "DOC_FS_OCR", "doc_type": "FINANCIAL_STATEMENT", "file_name": fs_file.name, "storage_uri": str(fs_file), "processing_status": "EXTRACTED", "ocr_confidence": 0.94},
            {"document_id": "DOC_META_ONLY", "doc_type": "ITR", "file_name": "itr.pdf", "processing_status": "EXTRACTED", "ocr_confidence": 0.91},
            {"document_id": "DOC_MISSING_01", "doc_type": "GST_RETURN", "file_name": "missing.pdf", "processing_status": "MISSING"},
            {"document_id": "DOC_DUP_01", "doc_type": "BANK_STATEMENT", "file_name": "dup.pdf", "processing_status": "EXTRACTED", "ocr_confidence": 0.95, "is_duplicate": True},
        ],
    }
    bb = SharedCaseBlackboard(case_id="CASE_EV_01", borrower_id="BORR_EV_01", correlation_id="CORR_EV")
    res = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_EV_01",
        borrower_id="BORR_EV_01",
        correlation_id="CORR_EV",
        loop_no=0,
        trigger="evidence_test",
        blackboard=bb,
        context=ctx,
    )

    refs = res.output_payload["evidence_refs"]
    assert "DOC_MISSING_01" not in refs
    assert "DOC_DUP_01" not in refs
    assert not any(r.startswith("PACKAGE:") for r in refs)
    # Filename must not duplicate canonical document_id DOC_FS_OCR
    assert "DOC_FS_OCR" in refs
    assert fs_file.name not in refs
    assert "DOC_BS_REAL" in refs

    lineage = res.output_payload["evidence_lineage"]
    assert lineage["DOC_FS_OCR.turnover_or_receipts_inr"]["verification_level"] == "FIELD_EXTRACTION"
    assert lineage["DOC_FS_OCR._extraction_provenance"]["verification_level"] == "EXTRACTION_PROVENANCE"
    assert lineage["DOC_META_ONLY._metadata"]["verification_level"] == "DOCUMENT_METADATA_ONLY"
    assert lineage["DOC_META_ONLY._metadata"]["content_extracted"] is False


@pytest.mark.asyncio
async def test_fix5_and_fix7_untrusted_ocr_blocks_complete_and_zero_threshold_honored() -> None:
    ctx = _complete_6m_context(ebitda=1_800_000.0, rate_pct=12.0)
    # Inject an untrusted inline extraction (ocr_confidence=None) on an EXTRACTED document
    ctx["documents"][0]["extraction"] = {
        "doc_type": "BANK_STATEMENT",
        "doc_type_match": True,
        "needs_manual_review": False,
        "ocr_confidence": None,
        "structured_fields": {},
    }
    ctx["documents"][0]["ocr_confidence"] = None

    bb = SharedCaseBlackboard(case_id="CASE_UNTR", borrower_id="BORR_FIX_01", correlation_id="CORR_UNT")
    res = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_UNTR",
        borrower_id="BORR_FIX_01",
        correlation_id="CORR_UNT",
        loop_no=0,
        trigger="untrusted_ocr",
        blackboard=bb,
        context=ctx,
    )
    assert res.output_payload["data_quality"] == "INCOMPLETE_FINANCIAL_DATA"
    assert any("Untrusted OCR extractions excluded" in fl for fl in res.output_payload["flags"])

    # Also verify missing rate does not mask incomplete evidence behind NEEDS_LOAN_RATE alone
    ctx["borrower"].pop("proposed_rate_pct")
    bb_rate = SharedCaseBlackboard(case_id="CASE_UNTR_R", borrower_id="BORR_FIX_01", correlation_id="CORR_UR")
    res_rate = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_UNTR_R",
        borrower_id="BORR_FIX_01",
        correlation_id="CORR_UR",
        loop_no=0,
        trigger="untrusted_no_rate",
        blackboard=bb_rate,
        context=ctx,
    )
    assert res_rate.output_payload["data_quality"] == "INCOMPLETE_FINANCIAL_DATA_AND_LOAN_RATE"

    # Explicit ocr_confidence_threshold = 0.0 must be honored (not reverted to 0.70)
    ctx_thr = _complete_6m_context(ebitda=1_800_000.0, rate_pct=12.0)
    ctx_thr["ocr_confidence_threshold"] = 0.0
    ctx_thr["documents"][0]["ocr_confidence"] = 0.25
    bb_thr = SharedCaseBlackboard(case_id="CASE_THR0", borrower_id="BORR_FIX_01", correlation_id="CORR_T0")
    res_thr = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_THR0",
        borrower_id="BORR_FIX_01",
        correlation_id="CORR_T0",
        loop_no=0,
        trigger="zero_threshold",
        blackboard=bb_thr,
        context=ctx_thr,
    )
    assert res_thr.output_payload["ocr_reconciliation"]["ocr_confidence_threshold"] == 0.0


@pytest.mark.asyncio
async def test_fix6_ambiguous_non_id_and_undated_transactions_preserved_and_flagged() -> None:
    ctx = {
        "application_id": "APP_TXN_DEDUP",
        "borrower": {"borrower_id": "BORR_TXN_01", "requested_amount_inr": 1_000_000, "requested_tenure_months": 36, "proposed_rate_pct": 12.0},
        "transactions": [
            {"txn_id": "DB_1", "txn_date": "2025-04-01", "credit": 100_000, "debit": 0, "balance": 200_000, "counterparty": "Buyer A"}
        ],
        "bank_transactions": [
            # Exact ID duplicate -> skipped
            {"txn_id": "DB_1", "date": "2025-04-01", "credit": 100_000, "debit": 0, "balance": 200_000},
            # Ambiguous match without txn_id -> preserved and flagged for review
            {"date": "2025-04-01", "credit": 100_000, "debit": 0, "balance": 300_000},
            # Two legitimate same-day identical transactions without txn_id -> both preserved, flagged
            {"date": "2025-05-01", "credit": 25_000, "debit": 0, "balance": 325_000},
            {"date": "2025-05-01", "credit": 25_000, "debit": 0, "balance": 350_000},
            # Undated transaction -> preserved and flagged
            {"date": "", "credit": 10_000, "debit": 0, "balance": 360_000},
        ],
    }
    bb = SharedCaseBlackboard(case_id="CASE_TXN_F6", borrower_id="BORR_TXN_01", correlation_id="CORR_F6")
    res = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_TXN_F6",
        borrower_id="BORR_TXN_01",
        correlation_id="CORR_F6",
        loop_no=0,
        trigger="txn_dedup_test",
        blackboard=bb,
        context=ctx,
    )

    # DB_1 (100k) + ambiguous non-ID (100k) + 2x same-day (50k) + undated (10k) = 260k; exact ID dup skipped
    assert bb.financial_metrics["total_credits_inr"] == 260_000.0
    assert bb.financial_metrics["bank_months_present"] == 2  # undated excluded from monthly timeline
    categories = {f.category for f in res.findings}
    assert "AMBIGUOUS_DUPLICATE_TRANSACTIONS" in categories
    assert "UNDATED_BANK_TRANSACTIONS" in categories
    assert any("Potential duplicate transactions without txn_id" in fl for fl in res.output_payload["flags"])
    assert any("Undated bank transactions present" in fl for fl in res.output_payload["flags"])


@pytest.mark.asyncio
async def test_fix8_orchestrator_missing_rate_with_active_dscr_policy_and_cam_na() -> None:
    ctx = _complete_6m_context(ebitda=1_800_000.0, rate_pct=None)
    ctx["policies"] = [
        {
            "policy_id": "POL008",
            "category": "Cash flow",
            "applies_to": "All",
            "parameter": "dscr_bank_verified",
            "operator": ">=",
            "threshold": "1.0",
            "unit": "x",
            "severity": "Hard stop",
            "action_on_breach": "Reject",
            "rule_text": "DSCR >= 1.0x",
            "source_type": "RBI/Internal",
            "is_active": True,
        }
    ]

    orch = MasterUnderwritingOrchestrator()
    bb = await orch.run_case(case_id="CASE_POL_NA", borrower_id="BORR_FIX_01", context=ctx)

    assert len(bb.execution_history) == 7
    assert bb.financial_metrics["dscr_bank_verified"] is None
    assert bb.policy_evaluations[0]["policy_id"] == "POL008"
    assert bb.policy_evaluations[0]["result"] == "DATA_MISSING"
    dscr_drv = next(d for d in bb.risk_assessment["shap_feature_drivers"] if d["feature"] == "dscr_bank_verified")
    assert dscr_drv["value"] == "MISSING"
    assert "Nonex" not in bb.cam_summary["executive_summary"]
    assert "N/A" in bb.cam_summary["executive_summary"]
