"""Unit tests for HDFC-aligned MSME constitution checklist and >7.5 Cr WC tiering."""

from __future__ import annotations

import pytest

from crednexus.modules.document_intelligence.application.services.constitution_checklist import (
    evaluate_hdfc_msme_checklist,
)
from crednexus.modules.loan_structuring.application.services.structuring_engine import propose_loan_structure


def test_hdfc_checklist_proprietorship_standard_vs_pvt_ltd_gt_7_5_cr():
    std_chk = evaluate_hdfc_msme_checklist(
        borrower={"constitution": "Proprietorship", "annual_turnover_ttm_inr": 12_000_000},
        documents=[{"doc_type": "BANK_STATEMENT", "status": "EXTRACTED"}],
        kyc={"pan_masked": "AB****1F", "kyc_overall_status": "Complete"},
        udyam={"udyam_number": "UDYAM-TN-01-0001234"},
    )
    assert std_chk["turnover_bracket"] == "LE_7_5_CR"
    codes_std = {i["doc_code"] for i in std_chk["items"]}
    assert "PROPRIETORSHIP_DECL" in codes_std
    assert "AUDITOR_DIRECTOR_REPORT" not in codes_std

    high_chk = evaluate_hdfc_msme_checklist(
        borrower={"constitution": "Private Limited", "annual_turnover_ttm_inr": 95_000_000},
        documents=[
            {"doc_type": "MOA_AOA", "status": "EXTRACTED"},
            {"doc_type": "BOARD_RESOLUTION", "status": "EXTRACTED"},
        ],
    )
    assert high_chk["turnover_bracket"] == "GT_7_5_CR"
    codes_high = {i["doc_code"]: i["status"] for i in high_chk["items"]}
    assert codes_high["MOA_AOA"] == "PROVIDED"
    assert codes_high["BOARD_RESOLUTION"] == "PROVIDED"
    assert codes_high["AUDITOR_DIRECTOR_REPORT"] == "MISSING"
    assert codes_high["FINANCIAL_PROJECTIONS"] == "MISSING"

    prop = propose_loan_structure(
        case_id="CASE_WC_GT75",
        borrower={"annual_turnover_ttm_inr": 95_000_000, "requested_amount_inr": 15_000_000, "requested_tenure_months": 36},
        metrics={"annualised_bank_credits_inr": 95_000_000},
        risk_assessment={"risk_grade": "A"},
        policy_evaluations=[],
    )
    facilities = prop["assumptions"]["eligible_facilities"]
    assert "Letter of Credit (LC)" in facilities
    assert "Bank Guarantee (BG)" in facilities
    assert "Cash Credit / Overdraft (CC/OD)" in facilities
    assert prop["collateral_required"] is True
    assert prop["assumptions"]["routing_mode"] == "ASSISTED_OFFICER_REVIEW"


def test_rbi_20_lakh_collateral_free_cap_kfs_and_stp_routing():
    stp_prop = propose_loan_structure(
        case_id="CASE_STP_18L",
        borrower={"annual_turnover_ttm_inr": 10_000_000, "requested_amount_inr": 1_800_000, "requested_tenure_months": 36},
        metrics={"annualised_bank_credits_inr": 10_000_000},
        risk_assessment={"risk_grade": "A"},
        policy_evaluations=[],
    )
    assert stp_prop["collateral_required"] is False
    assert stp_prop["assumptions"]["routing_mode"] == "STP_ELIGIBLE"
    assert stp_prop["assumptions"]["rbi_14_day_sla_applicable"] is True
    kfs = stp_prop["assumptions"]["key_fact_statement"]
    assert kfs["principal_inr"] == 1_800_000.0
    assert kfs["collateral_free_mse_cap_inr"] == 2_000_000.0
    assert kfs["total_repayable_inr"] > kfs["principal_inr"]


@pytest.mark.asyncio
async def test_tool_registry_and_adversarial_a2a_objection_loop():
    from crednexus.agents.orchestrator.master_orchestrator import MasterUnderwritingOrchestrator
    from crednexus.agents.tool_registry import GLOBAL_TOOL_REGISTRY

    schemas = GLOBAL_TOOL_REGISTRY.list_schemas()
    assert len(schemas) == 5
    assert any(s["name"] == "compute_financial_metrics" for s in schemas)

    # Trigger adversarial OBJECTION via GST vs Bank variance > 25%
    orch = MasterUnderwritingOrchestrator()
    bb = await orch.run_case(
        case_id="CASE_ADV_01",
        borrower_id="MSME_ADV_01",
        context={
            "borrower": {
                "borrower_id": "MSME_ADV_01",
                "business_name": "Apex Traders",
                "sector": "Trading",
                "vintage_years": 4.0,
                "annual_turnover_ttm_inr": 10_000_000,
                "requested_amount_inr": 2_000_000,
                "requested_tenure_months": 36,
            },
            "transactions": [
                {"txn_id": "T1", "txn_date": "2025-04-01", "credit": 300_000, "debit": 0, "balance": 100_000, "counterparty": "B1", "is_cheque_return": 0}
            ],
            "gst_returns": [
                {"gstr1_outward_taxable_value": 1_200_000, "gstr3b_outward_taxable_value": 1_200_000, "itc_available_gstr2b": 10_000, "itc_claimed_gstr3b": 10_000, "delay_days": 0}
            ],
            "bureau": {"promoter_bureau_score": 730, "max_dpd_12m": 0, "written_off_flag": 0, "total_outstanding_inr": 0},
        },
    )
    assert any(m.message_type == "OBJECTION" and m.sender_agent == "fraud_agent" for m in bb.a2a_messages)
    assert any("A2A OBJECTION COVENANT" in m for m in bb.loan_proposal["risk_mitigations"])


def test_inflow_purity_shadow_debt_counter_offers_and_borrower_queries():
    from crednexus.modules.financial_engine.application.services.calculator import compute_case_financial_metrics
    from crednexus.modules.fraud_investigation.application.services.fraud_detector import investigate_transactions

    txns = [
        {"txn_id": "T1", "txn_date": "2025-04-02", "credit": 500_000, "debit": 0, "balance": 120_000, "counterparty": "BUYER_A", "is_cheque_return": 0},
        {"txn_id": "T2", "txn_date": "2025-04-03", "credit": 0, "debit": 480_000, "balance": 40_000, "counterparty": "BUYER_A", "is_cheque_return": 0},
        {"txn_id": "T3", "txn_date": "2025-04-10", "credit": 200_000, "debit": 0, "balance": 240_000, "counterparty": "SELF_PROMOTER", "narration": "Promoter transfer", "is_cheque_return": 0},
        {"txn_id": "T4", "txn_date": "2025-04-15", "credit": 0, "debit": 25_000, "balance": 15_000, "counterparty": "RAZORPAY_FIN", "narration": "NACH collection", "is_cheque_return": 0},
        {"txn_id": "T5", "txn_date": "2025-05-15", "credit": 0, "debit": 25_000, "balance": 18_000, "counterparty": "RAZORPAY_FIN", "narration": "NACH collection", "is_cheque_return": 1},
    ]
    metrics = compute_case_financial_metrics(
        borrower={
            "annual_turnover_ttm_inr": 15_000_000,
            "requested_amount_inr": 2_500_000,
            "requested_tenure_months": 36,
            "proposed_rate_pct": 11.0,
        },
        transactions=txns,
        gst_returns=[],
        itr_records=[],
        financial_statements=[
            {"financial_year": "FY2024-25", "revenue": 15_000_000, "ebitda": 1_800_000}
        ],
        bureau_record=None,
        proposed_rate_pct=11.0,
    )
    assert metrics["non_operating_credits_inr"] == 200_000.0
    assert metrics["inflow_purity_ratio"] < 1.0
    assert metrics["intra_month_trough_inr"] == 15_000.0
    assert metrics["trough_below_emi_flag"] is True
    assert metrics["shadow_emi_detected_inr"] == 25_000.0
    assert metrics["true_foir_with_shadow_debt"] > metrics["foir"]
    assert metrics["stressed_dscr_20pct_shock"] < metrics["dscr_bank_verified"]

    prop = propose_loan_structure(
        case_id="CASE_CF_01",
        borrower={"annual_turnover_ttm_inr": 15_000_000, "requested_amount_inr": 2_500_000, "requested_tenure_months": 36},
        metrics=metrics,
        risk_assessment={"risk_grade": "B"},
        policy_evaluations=[],
    )
    opt_codes = {o["option_code"] for o in prop["assumptions"]["counter_offers"]}
    assert {"TICKET_RIGHT_SIZING", "SEASONAL_STEP_UP_EMI", "DEBT_CONSOLIDATION_BT"}.issubset(opt_codes)

    fraud = investigate_transactions(case_id="CASE_CF_01", transactions=txns, metrics=metrics)
    assert fraud["top2_counterparty_concentration_pct"] > 0.50
    assert len(fraud["borrower_queries"]) >= 2


def test_source_lineage_pointer_and_6_group_document_schemas():
    from crednexus.modules.document_intelligence.domain.schemas import (
        EntityKybFields,
        ExtractedCaseDocumentPackage,
        LoanCollateralFields,
        SourceLineagePointer,
    )

    ptr = SourceLineagePointer(source_doc_id="DOC_GST_01", page_number=1, confidence_score=0.94)
    pkg = ExtractedCaseDocumentPackage(
        case_id="CASE_SCHEMA_01",
        entity_kyb=EntityKybFields(legal_name="Sri Lakshmi Auto", gstin="33AABCS1429B1Z5"),
        loan_collateral=LoanCollateralFields(requested_loan_amount=2_000_000.0),
        field_lineage={"entity_kyb.gstin": ptr},
    )
    assert pkg.field_lineage["entity_kyb.gstin"].source_doc_id == "DOC_GST_01"
    assert pkg.field_lineage["entity_kyb.gstin"].confidence_score == 0.94


def test_pillar3_classical_narration_classifier_and_thin_file_pd_scorer():
    from crednexus.modules.credit_risk.application.services.classical_scorers import (
        classify_bank_narration,
        score_thin_file_pd,
    )

    assert classify_bank_narration(narration="NEFT-TVS MOTORS", credit=500_000)["label"] == "OPERATING_REVENUE"
    assert classify_bank_narration(narration="Promoter self transfer", credit=100_000)["label"] == "NON_OPERATING"
    assert classify_bank_narration(narration="RAZORPAY NACH", debit=25_000)["label"] == "SHADOW_EMI"
    assert classify_bank_narration(narration="CHQ RET", debit=50_000, is_cheque_return=1)["label"] == "BOUNCE_OR_PENAL"

    pd_res = score_thin_file_pd(
        metrics={"dscr_bank_verified": 1.85, "bounce_count_12m": 0, "shadow_emi_detected_inr": 0, "inflow_purity_ratio": 0.96},
        borrower={"vintage_years": 5.0},
        bureau=None,
    )
    assert 0 <= pd_res["thin_file_pd_score"] <= 1000
    assert len(pd_res["shap_feature_drivers"]) == 6
