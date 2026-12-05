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
