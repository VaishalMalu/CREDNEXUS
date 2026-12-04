"""Comprehensive financial formula & 33-policy verification tests."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from crednexus.modules.financial_engine.application.services.calculator import (
    calculate_emi,
    compute_case_financial_metrics,
    generate_repayment_schedule,
)
from crednexus.modules.policy_compliance.application.services.policy_engine import evaluate_policies

DATASET_DIR = Path(__file__).resolve().parents[4] / "dataset" / "crednexus_datasets"


def test_emi_and_amortization_boundary_cases():
    # Zero principal or zero tenure -> 0.0
    assert calculate_emi(0, 10.5, 36) == 0.0
    assert calculate_emi(500_000, 10.5, 0) == 0.0
    # Zero interest rate -> exact principal / tenure
    assert calculate_emi(120_000, 0.0, 12) == 10_000.0
    # Amortization closing balance reduces monotonically
    sched = generate_repayment_schedule(120_000, 12.0, 12, limit_rows=12)
    assert len(sched) == 12
    assert sched[-1].closing_balance_inr == 0.0


def test_financial_metrics_missing_vs_zero_and_ratios():
    borrower = {
        "vintage_years": 3.0,
        "annual_turnover_ttm_inr": 6_000_000,
        "requested_amount_inr": 1_200_000,
        "requested_tenure_months": 36,
        "collateral_value_inr": 1_500_000,
    }
    txns = [
        {"txn_id": "T1", "txn_date": "2025-01-10", "credit": 500_000, "debit": 0, "balance": 200_000, "is_cheque_return": 0},
        {"txn_id": "T2", "txn_date": "2025-02-10", "credit": 500_000, "debit": 50_000, "balance": 250_000, "txn_category": "EMI", "is_cheque_return": 0},
    ]
    gst = [
        {"gstr1_outward_taxable_value": 3_000_000, "gstr3b_outward_taxable_value": 2_500_000, "itc_available_gstr2b": 100_000, "itc_claimed_gstr3b": 120_000, "delay_days": 4},
    ]
    itr = [{"financial_year": "FY2024-25", "gross_receipts": 5_800_000}]
    fs = [
        {
            "financial_year": "FY2024-25",
            "revenue": 5_900_000,
            "ebitda": 900_000,
            "net_worth": 2_000_000,
            "working_capital_loans": 400_000,
            "term_loans": 600_000,
            "current_maturities_term_loans": 100_000,
            "trade_payables": 300_000,
            "other_current_liabilities": 100_000,
            "inventory": 600_000,
            "trade_receivables": 500_000,
            "cash_and_bank": 300_000,
            "other_current_assets": 100_000,
        }
    ]
    bureau = {"total_outstanding_inr": 1_100_000}

    m = compute_case_financial_metrics(
        borrower=borrower,
        transactions=txns,
        gst_returns=gst,
        itr_records=itr,
        financial_statements=fs,
        bureau_record=bureau,
        proposed_rate_pct=10.5,
    )
    assert m["bank_months_present"] == 2
    assert m["annualised_bank_credits_inr"] == 6_000_000.0
    assert m["tol_tnw"] == 0.75  # (400k+600k+100k+300k+100k) / 2M
    assert round(m["current_ratio"], 2) == 1.67  # 1.5M / 0.9M
    assert m["excess_itc_pct"] == 0.2
    assert m["gst_avg_delay_days"] == 4.0
    assert m["dscr_bank_verified"] is not None and m["dscr_bank_verified"] > 0
    assert m["foir"] is not None and m["foir"] > 0
    assert m["collateral_coverage"] == 1.25


def test_all_33_lending_policies_from_dataset():
    pol_file = DATASET_DIR / "lending_policies.csv"
    if not pol_file.exists():
        pytest.skip(f"External dataset file not present in CI environment: {pol_file}")
    with pol_file.open("r", encoding="utf-8") as f:
        policies = [{**row, "is_active": True} for row in csv.DictReader(f)]
    assert len(policies) == 33

    # Clean passing profile for Grade A
    params = {
        "kyc_overall_status": "Complete",
        "sanctions_screen_result": "Clear",
        "promoter_bureau_score": 760,
        "max_dpd_12m": 0,
        "written_off_flag": 0,
        "dscr_bank_verified": 1.65,
        "foir": 0.42,
        "avg_balance_to_emi": 2.4,
        "vintage_years": 5.0,
        "udyam_status": "Active",
        "gst_vs_bank_mismatch_pct": 0.04,
        "gstr1_vs_3b_gap_pct": 0.02,
        "excess_itc_pct": 0.01,
        "gst_avg_delay_days": 2,
        "bounce_count_12m": 0,
        "roundtrip_share_detected": 0.0,
        "undisclosed_liab_pct": 0.0,
        "tol_tnw": 1.2,
        "current_ratio": 1.5,
        "collateral_coverage": 1.2,
        "requested_amount_inr": 800_000,
        "loan_to_turnover_pct": 0.15,
        "bank_months_present": 12,
        "itr_years_filed": 3,
        "risk_grade": "A",
    }
    evals = evaluate_policies(case_id="C_CLEAN", borrower_id="B_CLEAN", policies=policies, parameter_values=params)
    assert len(evals) == 33
    failed = [e for e in evals if e["result"] == "FAIL"]
    assert failed == []
    # POL030 matches Grade A -> PASS; POL031..POL033 -> NOT_APPLICABLE
    by_id = {e["policy_id"]: e["result"] for e in evals}
    assert by_id["POL030"] == "PASS"
    assert by_id["POL031"] == "NOT_APPLICABLE"
