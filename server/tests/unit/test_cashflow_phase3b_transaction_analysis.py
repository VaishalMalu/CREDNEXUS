"""Unit tests for Phase 3B deterministic bank transaction categorization & monthly cash-flow analysis."""

from __future__ import annotations

from typing import Any

import pytest

from crednexus.agents.features.cashflow_analysis.agent import CashFlowAnalysisAgent
from crednexus.agents.features.cashflow_analysis.transaction_analyzer import (
    CAT_BUSINESS_SALES,
    CAT_EXISTING_LOAN_REPAYMENTS,
    CAT_INTERNAL_TRANSFER,
    CAT_LOAN_PROCEEDS,
    CAT_OPERATING_EXPENSES,
    CAT_OWNER_FUNDS,
    CAT_UNCATEGORIZED_UNKNOWN,
    analyze_bank_transactions,
)
from crednexus.shared.contracts.agent_contract import AgentExecutionStatus, SharedCaseBlackboard


def _six_month_complete_bank_context(
    *,
    monthly_sales: float = 500_000.0,
    monthly_opex: float = 350_000.0,
    include_opex_in_last_month: bool = True,
    balances: bool = True,
) -> dict[str, Any]:
    txns: list[dict[str, Any]] = []
    months = ["2025-01", "2025-02", "2025-03", "2025-04", "2025-05", "2025-06"]
    for idx, ym in enumerate(months, start=1):
        bal = 250_000.0 + idx * 25_000.0 if balances else None
        txns.append(
            {
                "txn_id": f"S_{idx}",
                "txn_date": f"{ym}-05",
                "credit": monthly_sales,
                "debit": 0.0,
                "balance": bal,
                "narration": f"UPI MERCHANT SETTLEMENT INV-{idx:03d}",
                "counterparty": "POS SETTLEMENT PARTNER",
                "is_cheque_return": 0,
            }
        )
        if include_opex_in_last_month or idx < 6:
            txns.append(
                {
                    "txn_id": f"R_{idx}",
                    "txn_date": f"{ym}-10",
                    "credit": 0.0,
                    "debit": monthly_opex,
                    "balance": bal,
                    "narration": "OFFICE RENT & PAYROLL PAYMENT",
                    "counterparty": "LANDLORD INFRA",
                    "is_cheque_return": 0,
                }
            )
        else:
            # Generic unlabelled debit in month 6 without operating expense verification
            txns.append(
                {
                    "txn_id": f"U_{idx}",
                    "txn_date": f"{ym}-10",
                    "credit": 0.0,
                    "debit": monthly_opex,
                    "balance": bal,
                    "narration": "NEFT DEBIT REF 99812",
                    "counterparty": "",
                    "is_cheque_return": 0,
                }
            )
        txns.append(
            {
                "txn_id": f"E_{idx}",
                "txn_date": f"{ym}-15",
                "credit": 0.0,
                "debit": 40_000.0,
                "balance": bal,
                "narration": "HDFC LOAN EMI AUTO DEBIT",
                "counterparty": "HDFC BANK",
                "is_cheque_return": 0,
            }
        )
    return {
        "application_id": "APP_P3B_01",
        "borrower": {
            "borrower_id": "BORR_P3B_01",
            "business_name": "Precision Components",
            "owner_name": "Ramesh Iyer",
            "requested_amount_inr": 1_200_000.0,
            "requested_tenure_months": 36,
            "proposed_rate_pct": 12.0,
        },
        "transactions": txns,
        "gst_returns": [
            {
                "tax_period": "2025-01",
                "gstr1_outward_taxable_value": monthly_sales * 6,
                "gstr3b_outward_taxable_value": monthly_sales * 6,
                "itc_available_gstr2b": 50_000.0,
                "itc_claimed_gstr3b": 50_000.0,
                "delay_days": 0,
            }
        ],
        "itr_records": [{"financial_year": "FY2024-25", "gross_receipts": monthly_sales * 12}],
        "financial_statements": [],
        "documents": [
            {"document_id": "DOC_BNK_P3B", "doc_type": "BANK_STATEMENT", "processing_status": "EXTRACTED", "ocr_confidence": 0.95},
            {"document_id": "DOC_GST_P3B", "doc_type": "GST_RETURN", "processing_status": "EXTRACTED", "ocr_confidence": 0.95},
        ],
    }


def test_phase3b_strong_evidence_required_and_generic_keywords_rejected() -> None:
    txns = [
        # Generic business/tax/rail strings alone MUST NOT classify as BUSINESS_SALES
        {"txn_id": "G1", "txn_date": "2025-01-02", "credit": 100_000.0, "debit": 0.0, "narration": "NEFT-ALPHA PVT LTD", "counterparty": "ALPHA PVT LTD"},
        {"txn_id": "G2", "txn_date": "2025-01-03", "credit": 120_000.0, "debit": 0.0, "narration": "RTGS XYZ TRADERS LLP", "counterparty": "XYZ TRADERS LLP"},
        {"txn_id": "G3", "txn_date": "2025-01-04", "credit": 80_000.0, "debit": 0.0, "narration": "GST INVOICE 2025", "counterparty": ""},
        # User-input or OCR-extracted revenue category label without strong supporting evidence MUST NOT qualify
        {"txn_id": "U1", "txn_date": "2025-01-05", "credit": 90_000.0, "debit": 0.0, "txn_category": "BUSINESS_SALES", "narration": "NEFT-BETA ENTERPRISES", "_source_origin": "user_input"},
        {"txn_id": "O1", "txn_date": "2025-01-06", "credit": 75_000.0, "debit": 0.0, "txn_category": "OPERATING_REVENUE", "narration": "IMPS CREDIT", "_source_origin": "ocr_extraction", "_from_ocr": True},
        # Strong positive sales evidence MUST qualify
        {"txn_id": "S1", "txn_date": "2025-01-07", "credit": 200_000.0, "debit": 0.0, "narration": "CUSTOMER RECEIPT AGAINST SALES INVOICE 41", "counterparty": "OEM PARTNER"},
        {"txn_id": "S2", "txn_date": "2025-01-08", "credit": 150_000.0, "debit": 0.0, "narration": "POS SETTLEMENT BATCH 77", "counterparty": "MERCHANT ACQ"},
    ]

    result = analyze_bank_transactions(txns)
    cat = result["transaction_categorization"]

    assert cat.business_sales_inr == 350_000.0
    assert cat.business_sales_count == 2
    assert cat.uncategorized_inflows_inr == 465_000.0

    by_id = {row.txn_id: row for row in result["categorized_transactions_lineage"]}
    assert by_id["G1"].credit_category == CAT_UNCATEGORIZED_UNKNOWN
    assert by_id["G2"].credit_category == CAT_UNCATEGORIZED_UNKNOWN
    assert by_id["G3"].credit_category == CAT_UNCATEGORIZED_UNKNOWN
    assert by_id["U1"].credit_category == CAT_UNCATEGORIZED_UNKNOWN
    assert by_id["U1"].uncertain_reason == "UNVERIFIED_EXTERNAL_CATEGORY_LABEL"
    assert by_id["O1"].credit_category == CAT_UNCATEGORIZED_UNKNOWN
    assert by_id["O1"].uncertain_reason == "UNVERIFIED_EXTERNAL_CATEGORY_LABEL"
    assert by_id["S1"].credit_category == CAT_BUSINESS_SALES
    assert by_id["S2"].credit_category == CAT_BUSINESS_SALES


def test_phase3b_exclusions_all_seven_categories_and_dual_sided_row() -> None:
    txns = [
        {"txn_id": "T1", "txn_date": "2025-01-05", "credit": 300_000.0, "debit": 0.0, "narration": "SALES RECEIPT COLLECTION FROM CUSTOMER"},
        {"txn_id": "T2", "txn_date": "2025-01-06", "credit": 200_000.0, "debit": 200_000.0, "narration": "SELF TRANSFER OWN ACCOUNT SWEEP"},
        {"txn_id": "T3", "txn_date": "2025-01-07", "credit": 500_000.0, "debit": 0.0, "narration": "TERM LOAN DISBURSAL PROCEEDS"},
        {"txn_id": "T4", "txn_date": "2025-01-08", "credit": 250_000.0, "debit": 0.0, "narration": "PROMOTER CAPITAL INFUSION"},
        {"txn_id": "T5", "txn_date": "2025-01-09", "credit": 0.0, "debit": 120_000.0, "narration": "STAFF SALARY AND WAREHOUSE RENT"},
        # Dual-sided DB row: confirmed EMI on debit leg, generic unlabelled credit on credit leg
        {"txn_id": "T6", "txn_date": "2025-01-10", "credit": 40_000.0, "debit": 35_000.0, "txn_category": "EMI", "narration": ""},
        # Cheque return / reversal must NEVER count as revenue
        {"txn_id": "T7", "txn_date": "2025-01-11", "credit": 95_000.0, "debit": 0.0, "narration": "CUSTOMER RECEIPT CHQ RET REVERSAL", "is_cheque_return": 1},
    ]

    result = analyze_bank_transactions(txns)
    cat = result["transaction_categorization"]

    assert cat.business_sales_inr == 300_000.0
    assert cat.internal_transfers_inflow_inr == 200_000.0
    assert cat.internal_transfers_outflow_inr == 200_000.0
    assert cat.loan_proceeds_inr == 500_000.0
    assert cat.owner_funds_inr == 250_000.0
    assert cat.operating_expenses_inr == 120_000.0
    assert cat.existing_loan_repayments_inr == 35_000.0
    assert cat.uncategorized_inflows_inr == 135_000.0

    by_id = {row.txn_id: row for row in result["categorized_transactions_lineage"]}
    assert by_id["T2"].credit_category == CAT_INTERNAL_TRANSFER
    assert by_id["T2"].debit_category == CAT_INTERNAL_TRANSFER
    assert by_id["T3"].credit_category == CAT_LOAN_PROCEEDS
    assert by_id["T4"].credit_category == CAT_OWNER_FUNDS
    assert by_id["T5"].debit_category == CAT_OPERATING_EXPENSES
    assert by_id["T6"].debit_category == CAT_EXISTING_LOAN_REPAYMENTS
    assert by_id["T6"].credit_category == CAT_UNCATEGORIZED_UNKNOWN
    assert by_id["T7"].credit_category == CAT_UNCATEGORIZED_UNKNOWN


@pytest.mark.asyncio
async def test_phase3b_per_month_opex_sufficiency_blocks_null_cash_flow_assumption() -> None:
    # Months 1..5 have verified sales + opex; month 6 lacks verified opex -> month 6 net flow None & cash available None
    ctx = _six_month_complete_bank_context(include_opex_in_last_month=False)
    bb = SharedCaseBlackboard(case_id="CASE_NO_OPEX", borrower_id="BORR_P3B_01", correlation_id="CORR_P3B_1")

    res = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_NO_OPEX",
        borrower_id="BORR_P3B_01",
        correlation_id="CORR_P3B_1",
        loop_no=0,
        trigger="phase3b_opex_gate",
        blackboard=bb,
        context=ctx,
    )
    out = res.output_payload

    assert len(out["monthly_cashflow"]) == 6
    m5, m6 = out["monthly_cashflow"][4], out["monthly_cashflow"][5]
    assert m5["monthly_evidence_sufficient"] is True
    assert m5["net_operating_cash_flow_inr"] == 150_000.0
    assert m6["operating_expense_evidence_sufficient"] is False
    assert m6["monthly_evidence_sufficient"] is False
    assert m6["net_operating_cash_flow_inr"] is None
    assert m6["net_cash_flow_after_debt_inr"] is None

    assert out["average_monthly_net_cash_flow_inr"] is None
    assert out["cash_available_for_debt_service"] is None
    assert out["dscr_existing_only"] is None
    assert out["dscr_after_proposed_loan"] is None
    assert any(f.category == "INSUFFICIENT_OPERATING_EXPENSE_EVIDENCE" for f in res.findings)
    assert any("Insufficient operating expense evidence" in fl for fl in out["flags"])


@pytest.mark.asyncio
async def test_phase3b_distinct_positive_zero_negative_and_unknown_preservation() -> None:
    # 1) Positive net operating cash flow (no audited FS, 6M verified sales & opex)
    ctx_pos = _six_month_complete_bank_context(monthly_sales=500_000.0, monthly_opex=350_000.0, balances=False)
    bb_pos = SharedCaseBlackboard(case_id="CASE_POS", borrower_id="BORR_P3B_01", correlation_id="CORR_POS")
    res_pos = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_POS", borrower_id="BORR_P3B_01", correlation_id="CORR_POS", loop_no=0, trigger="p3b_pos", blackboard=bb_pos, context=ctx_pos
    )
    assert res_pos.output_payload["cash_available_for_debt_service"] == 150_000.0
    assert res_pos.output_payload["average_monthly_net_cash_flow_inr"] == 150_000.0
    # Missing balance snapshots must stay None, NEVER 0.0
    assert res_pos.output_payload["average_monthly_balance_inr"] is None

    # 2) Exact zero net operating cash flow (sales == opex == 300,000)
    ctx_zero = _six_month_complete_bank_context(monthly_sales=300_000.0, monthly_opex=300_000.0)
    bb_zero = SharedCaseBlackboard(case_id="CASE_Z", borrower_id="BORR_P3B_01", correlation_id="CORR_Z")
    res_zero = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_Z", borrower_id="BORR_P3B_01", correlation_id="CORR_Z", loop_no=0, trigger="p3b_zero", blackboard=bb_zero, context=ctx_zero
    )
    assert res_zero.output_payload["cash_available_for_debt_service"] == 0.0
    assert res_zero.output_payload["average_monthly_net_cash_flow_inr"] == 0.0
    assert res_zero.output_payload["dscr_existing_only"] == 0.0
    assert res_zero.output_payload["dscr_after_proposed_loan"] == 0.0

    # 3) Negative net operating cash flow (sales 200k < opex 280k -> -80k preserved negatively, DSCR None)
    ctx_neg = _six_month_complete_bank_context(monthly_sales=200_000.0, monthly_opex=280_000.0)
    bb_neg = SharedCaseBlackboard(case_id="CASE_N", borrower_id="BORR_P3B_01", correlation_id="CORR_N")
    res_neg = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_N", borrower_id="BORR_P3B_01", correlation_id="CORR_N", loop_no=0, trigger="p3b_neg", blackboard=bb_neg, context=ctx_neg
    )
    assert res_neg.output_payload["cash_available_for_debt_service"] == -80_000.0
    assert res_neg.output_payload["average_monthly_net_cash_flow_inr"] == -80_000.0
    assert res_neg.output_payload["monthly_cashflow"][0]["net_operating_cash_flow_inr"] == -80_000.0
    assert res_neg.output_payload["dscr_existing_only"] is None
    assert res_neg.output_payload["dscr_after_proposed_loan"] is None
    assert any(f.category == "NON_POSITIVE_BANK_OPERATING_CASHFLOW" for f in res_neg.findings)


@pytest.mark.asyncio
async def test_phase3b_separates_confirmed_emis_recurring_opex_and_unverified_nach_ecs() -> None:
    ctx = _six_month_complete_bank_context(monthly_sales=500_000.0, monthly_opex=300_000.0)
    # Add recurring bare NACH/ECS debit across 3 months WITHOUT loan/lender evidence
    for idx, ym in enumerate(["2025-02", "2025-03", "2025-04"], start=1):
        ctx["transactions"].append(
            {
                "txn_id": f"NACH_{idx}",
                "txn_date": f"{ym}-20",
                "credit": 0.0,
                "debit": 18_500.0,
                "balance": 200_000.0,
                "narration": "NACH DR 991244 AUTO MANDATE",
                "counterparty": "CLEARING CORP",
                "is_cheque_return": 0,
            }
        )
    # Add an undated transaction to ensure monthly buckets exclude it cleanly
    ctx["transactions"].append(
        {
            "txn_id": "UNDATED_1",
            "txn_date": "",
            "credit": 0.0,
            "debit": 15_000.0,
            "narration": "GENERIC DEBIT",
        }
    )

    bb = SharedCaseBlackboard(case_id="CASE_3WAY", borrower_id="BORR_P3B_01", correlation_id="CORR_3WAY")
    res = await CashFlowAnalysisAgent().run_with_contract(
        case_id="CASE_3WAY",
        borrower_id="BORR_P3B_01",
        correlation_id="CORR_3WAY",
        loop_no=0,
        trigger="p3b_3way",
        blackboard=bb,
        context=ctx,
    )
    out = res.output_payload

    assert len(out["recurring_debt_obligations"]) == 1
    assert out["recurring_debt_obligations"][0]["obligation_bucket"] == "CONFIRMED_LOAN_REPAYMENT"
    assert out["recurring_debt_obligations"][0]["average_amount_inr"] == 40_000.0

    assert len(out["recurring_operating_expenses"]) == 1
    assert out["recurring_operating_expenses"][0]["obligation_bucket"] == "RECURRING_OPERATING_EXPENSE"
    assert out["recurring_operating_expenses"][0]["average_amount_inr"] == 300_000.0

    assert len(out["unverified_recurring_obligations"]) == 1
    assert out["unverified_recurring_obligations"][0]["obligation_bucket"] == "UNVERIFIED_RECURRING_OBLIGATION"
    assert out["unverified_recurring_obligations"][0]["average_amount_inr"] == 18_500.0

    # Confirmed bank EMI stays 40,000/mo — NOT inflated by recurring opex or unverified NACH
    assert out["bank_observed_monthly_emi"] == 40_000.0
    assert out["average_monthly_debt_repayment_inr"] == 40_000.0
    assert any(f.category == "UNVERIFIED_RECURRING_OBLIGATIONS" for f in res.findings)
    assert len(out["monthly_cashflow"]) == 6

    # 36 metrics keys preserved + single A2A message to credit_risk_agent preserved
    assert len(bb.financial_metrics) == 36
    cf_a2a = [m for m in bb.a2a_messages if m.sender_agent == "cashflow_agent" and m.recipient_agent == "credit_risk_agent"]
    assert len(cf_a2a) == 1
    assert cf_a2a[0].payload["business_sales_inr"] == 3_000_000.0
    assert cf_a2a[0].payload["operating_expenses_inr"] == 1_800_000.0
    assert cf_a2a[0].payload["unverified_recurring_obligations_count"] == 1
