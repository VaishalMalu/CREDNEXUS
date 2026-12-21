"""Deterministic Financial & Cash-Flow Calculation Engine.

All financial math is executed in deterministic Python. LLMs never compute
authoritative EMI, DSCR, FOIR, or reconciliation percentages.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AmortizationRow:
    installment_no: int
    opening_balance_inr: float
    emi_inr: float
    principal_inr: float
    interest_inr: float
    closing_balance_inr: float


def calculate_emi(principal_inr: float, annual_rate_pct: float, tenure_months: int) -> float:
    """Standard reducing-balance monthly EMI formula."""
    if principal_inr <= 0 or tenure_months <= 0:
        return 0.0
    if annual_rate_pct <= 0:
        return round(principal_inr / tenure_months, 2)
    monthly_rate = (annual_rate_pct / 12.0) / 100.0
    factor = math.pow(1.0 + monthly_rate, tenure_months)
    emi = principal_inr * monthly_rate * factor / (factor - 1.0)
    return round(emi, 2)


def generate_repayment_schedule(
    principal_inr: float,
    annual_rate_pct: float,
    tenure_months: int,
    *,
    limit_rows: int = 12,
) -> list[AmortizationRow]:
    emi = calculate_emi(principal_inr, annual_rate_pct, tenure_months)
    monthly_rate = (annual_rate_pct / 12.0) / 100.0
    balance = principal_inr
    schedule: list[AmortizationRow] = []
    for idx in range(1, min(tenure_months, limit_rows) + 1):
        interest = round(balance * monthly_rate, 2)
        if idx == tenure_months:
            principal_part = round(balance, 2)
            row_emi = round(principal_part + interest, 2)
        else:
            principal_part = round(min(balance, emi - interest), 2)
            row_emi = emi
        closing = round(max(0.0, balance - principal_part), 2)
        schedule.append(
            AmortizationRow(
                installment_no=idx,
                opening_balance_inr=round(balance, 2),
                emi_inr=row_emi,
                principal_inr=principal_part,
                interest_inr=interest,
                closing_balance_inr=closing,
            )
        )
        balance = closing
    return schedule


def compute_case_financial_metrics(
    *,
    borrower: dict[str, Any],
    transactions: list[dict[str, Any]],
    gst_returns: list[dict[str, Any]],
    itr_records: list[dict[str, Any]],
    financial_statements: list[dict[str, Any]],
    bureau_record: dict[str, Any] | None,
    proposed_rate_pct: float | None = None,
) -> dict[str, Any]:
    """Compute all deterministic cash-flow, reconciliation, and balance-sheet ratios."""
    total_credits = sum(float(t.get("credit") or 0) for t in transactions)
    total_debits = sum(float(t.get("debit") or 0) for t in transactions)
    bounce_count = sum(int(t.get("is_cheque_return") or 0) for t in transactions)

    # Monthly aggregation + Inflow Purity + Shadow Debt + Intra-Month Troughs
    monthly_credits: dict[str, float] = {}
    monthly_balances: dict[str, list[float]] = {}
    all_balances: list[float] = []
    emi_debits = 0.0
    non_operating_credits = 0.0
    shadow_emi_debits = 0.0
    shadow_emi_txns_count = 0
    recurring_debit_amounts: dict[float, int] = {}

    non_op_keywords = ("self", "promoter", "sister", "loan disbursal", "fd closure", "refund", "reversal")
    shadow_keywords = ("razorpay", "cashfree", "nach", "ecs", "bajaj", "kreditbee", "lendingkart", "indifi", "flexiloans", "chit")

    for t in transactions:
        dt = str(t.get("txn_date") or "")
        ym = dt[:7] if len(dt) >= 7 else "unknown"
        cr = float(t.get("credit") or 0)
        dr = float(t.get("debit") or 0)
        monthly_credits[ym] = monthly_credits.get(ym, 0.0) + cr
        if t.get("balance") is not None:
            bal_val = float(t["balance"])
            monthly_balances.setdefault(ym, []).append(bal_val)
            all_balances.append(bal_val)
        cat = str(t.get("txn_category") or "").lower()
        nar = str(t.get("narration") or "").lower()
        cp = str(t.get("counterparty") or "").lower()
        combined_text = f"{cat} {nar} {cp}"

        if cr > 0 and any(kw in combined_text for kw in non_op_keywords):
            non_operating_credits += cr

        if "emi" in cat or "loan" in cat or "emi" in nar:
            emi_debits += dr
        elif dr >= 2000.0 and any(kw in combined_text for kw in shadow_keywords):
            shadow_emi_debits += dr
            shadow_emi_txns_count += 1
        elif dr >= 2000.0:
            rounded_dr = round(dr, -1)
            recurring_debit_amounts[rounded_dr] = recurring_debit_amounts.get(rounded_dr, 0) + 1

    # Add recurring fixed-amount debit clusters (>= 2 occurrences) not already tagged as EMI
    for amt_bucket, count in recurring_debit_amounts.items():
        if count >= 2:
            shadow_emi_debits += amt_bucket * count
            shadow_emi_txns_count += count

    operating_credits = max(0.0, total_credits - non_operating_credits)
    inflow_purity_ratio = round(operating_credits / total_credits, 4) if total_credits > 0 else None
    intra_month_trough_inr = round(min(all_balances), 2) if all_balances else None

    months_present = len([k for k in monthly_credits if k != "unknown"])
    avg_monthly_balance = 0.0
    if monthly_balances:
        month_avgs = [sum(vals) / len(vals) for vals in monthly_balances.values() if vals]
        avg_monthly_balance = sum(month_avgs) / len(month_avgs) if month_avgs else 0.0

    # Annualize bank credits if fewer than 12 months
    annualised_bank_credits = (
        (total_credits / months_present) * 12.0 if months_present > 0 else 0.0
    )

    # Cash-flow volatility (coefficient of variation of monthly credits)
    credit_vals = [v for k, v in monthly_credits.items() if k != "unknown"]
    mean_monthly_credit = sum(credit_vals) / len(credit_vals) if credit_vals else 0.0
    if len(credit_vals) > 1 and mean_monthly_credit > 0:
        variance = sum((v - mean_monthly_credit) ** 2 for v in credit_vals) / len(credit_vals)
        cashflow_volatility_cv = round(math.sqrt(variance) / mean_monthly_credit, 4)
    else:
        cashflow_volatility_cv = None

    # GST metrics
    gstr1_total = sum(float(g.get("gstr1_outward_taxable_value") or 0) for g in gst_returns)
    gstr3b_total = sum(float(g.get("gstr3b_outward_taxable_value") or 0) for g in gst_returns)
    itc_avail = sum(float(g.get("itc_available_gstr2b") or 0) for g in gst_returns)
    itc_claim = sum(float(g.get("itc_claimed_gstr3b") or 0) for g in gst_returns)
    delays = [int(g["delay_days"]) for g in gst_returns if g.get("delay_days") is not None]
    gst_avg_delay_days = round(sum(delays) / len(delays), 2) if delays else None

    gst_vs_bank_mismatch_pct = None
    if gst_returns and annualised_bank_credits > 0:
        gst_vs_bank_mismatch_pct = round(
            (annualised_bank_credits - gstr3b_total) / annualised_bank_credits, 4
        )

    gstr1_vs_3b_gap_pct = None
    if gstr1_total > 0:
        gstr1_vs_3b_gap_pct = round((gstr1_total - gstr3b_total) / gstr1_total, 4)

    excess_itc_pct = None
    if itc_avail > 0:
        excess_itc_pct = round(max(0.0, (itc_claim - itc_avail) / itc_avail), 4)

    # ITR & Financial Statements (latest year)
    sorted_itr = sorted(itr_records, key=lambda x: str(x.get("financial_year", "")), reverse=True)
    latest_itr = sorted_itr[0] if sorted_itr else {}
    itr_gross_receipts = float(latest_itr.get("gross_receipts") or 0) if latest_itr else None
    itr_years_filed = len(itr_records)

    sorted_fs = sorted(financial_statements, key=lambda x: str(x.get("financial_year", "")), reverse=True)
    latest_fs = sorted_fs[0] if sorted_fs else {}

    fs_revenue = float(latest_fs["revenue"]) if latest_fs and latest_fs.get("revenue") is not None else None
    ebitda = float(latest_fs["ebitda"]) if latest_fs and latest_fs.get("ebitda") is not None else None
    net_worth = float(latest_fs["net_worth"]) if latest_fs and latest_fs.get("net_worth") is not None else None
    wc_loans = float(latest_fs.get("working_capital_loans") or 0) if latest_fs else 0.0
    term_loans = float(latest_fs.get("term_loans") or 0) if latest_fs else 0.0
    cm_term = float(latest_fs.get("current_maturities_term_loans") or 0) if latest_fs else 0.0
    trade_payables = float(latest_fs.get("trade_payables") or 0) if latest_fs else 0.0
    other_curr_liab = float(latest_fs.get("other_current_liabilities") or 0) if latest_fs else 0.0
    inventory = float(latest_fs.get("inventory") or 0) if latest_fs else 0.0
    receivables = float(latest_fs.get("trade_receivables") or 0) if latest_fs else 0.0
    cash_bank = float(latest_fs.get("cash_and_bank") or 0) if latest_fs else 0.0
    other_curr_assets = float(latest_fs.get("other_current_assets") or 0) if latest_fs else 0.0

    # Balance sheet ratios
    tol_tnw = None
    current_ratio = None
    if latest_fs and net_worth and net_worth > 0:
        total_outside_liab = wc_loans + term_loans + cm_term + trade_payables + other_curr_liab
        tol_tnw = round(total_outside_liab / net_worth, 4)

    curr_liab = wc_loans + cm_term + trade_payables + other_curr_liab
    curr_assets = inventory + receivables + cash_bank + other_curr_assets
    if latest_fs and curr_liab > 0:
        current_ratio = round(curr_assets / curr_liab, 4)

    # Proposed EMI & Debt Service Coverage (never assume missing interest rate, tenure, or 14% inflow proxy)
    req_amt = float(borrower.get("requested_amount_inr") or 0)
    raw_tenure = borrower.get("requested_tenure_months")
    req_tenure: int | None = int(raw_tenure) if raw_tenure is not None and int(raw_tenure) > 0 else None

    raw_rate = proposed_rate_pct if proposed_rate_pct is not None else borrower.get("proposed_rate_pct")
    eff_rate: float | None = float(raw_rate) if raw_rate is not None and float(raw_rate) > 0 else None

    proposed_emi: float | None = None
    if req_amt > 0 and eff_rate is not None and req_tenure is not None:
        proposed_emi = calculate_emi(req_amt, eff_rate, req_tenure)

    monthly_existing_emi = emi_debits / max(months_present, 1)
    shadow_emi_monthly = shadow_emi_debits / max(months_present, 1)
    total_monthly_obligations: float | None = (
        round(proposed_emi + monthly_existing_emi, 2) if proposed_emi is not None else None
    )
    total_obligations_with_shadow: float | None = (
        round(total_monthly_obligations + shadow_emi_monthly, 2)
        if total_monthly_obligations is not None
        else None
    )

    # Monthly cashflow capacity: verified EBITDA only (preserve positive, zero, negative/unavailable)
    monthly_surplus: float | None = None
    if ebitda is not None:
        if ebitda > 0:
            monthly_surplus = ebitda / 12.0
        elif ebitda == 0.0:
            monthly_surplus = 0.0
        else:
            monthly_surplus = None

    dscr_bank_verified = (
        round(monthly_surplus / total_monthly_obligations, 4)
        if monthly_surplus is not None and total_monthly_obligations is not None and total_monthly_obligations > 0
        else None
    )
    stressed_dscr_20pct_shock = (
        round((monthly_surplus * 0.80) / total_monthly_obligations, 4)
        if monthly_surplus is not None and total_monthly_obligations is not None and total_monthly_obligations > 0
        else None
    )
    trough_obligations = total_monthly_obligations if total_monthly_obligations is not None else monthly_existing_emi
    trough_below_emi_flag = (
        intra_month_trough_inr is not None and trough_obligations > 0 and intra_month_trough_inr < trough_obligations
    )
    foir = (
        round(total_monthly_obligations / mean_monthly_credit, 4)
        if total_monthly_obligations is not None and mean_monthly_credit > 0
        else None
    )
    true_foir_with_shadow_debt = (
        round(total_obligations_with_shadow / mean_monthly_credit, 4)
        if total_obligations_with_shadow is not None and mean_monthly_credit > 0
        else None
    )
    avg_balance_to_emi = (
        round(avg_monthly_balance / total_monthly_obligations, 4)
        if total_monthly_obligations is not None and total_monthly_obligations > 0
        else None
    )

    # Undisclosed liabilities check (Bureau vs Financial Statements)
    declared_debt = wc_loans + term_loans + cm_term
    bureau_outstanding = float(bureau_record.get("total_outstanding_inr") or 0) if bureau_record else 0.0
    undisclosed_liab_pct = None
    if bureau_record is not None and bureau_outstanding > 0:
        if declared_debt > 0:
            undisclosed_liab_pct = round(max(0.0, (bureau_outstanding - declared_debt) / max(bureau_outstanding, 1.0)), 4)
        else:
            undisclosed_liab_pct = 1.0

    annual_turnover = float(borrower.get("annual_turnover_ttm_inr") or annualised_bank_credits or 0)
    loan_to_turnover_pct = round(req_amt / annual_turnover, 4) if annual_turnover > 0 else None
    nayak_mpbf_limit_inr = round(annual_turnover * 0.20, 2) if annual_turnover > 0 else None

    collat_val = float(borrower.get("collateral_value_inr") or 0)
    collateral_coverage = round(collat_val / req_amt, 4) if req_amt > 0 else None

    return {
        "total_credits_inr": round(total_credits, 2),
        "total_debits_inr": round(total_debits, 2),
        "annualised_bank_credits_inr": round(annualised_bank_credits, 2),
        "avg_monthly_balance_inr": round(avg_monthly_balance, 2),
        "mean_monthly_credit_inr": round(mean_monthly_credit, 2),
        "cashflow_volatility_cv": cashflow_volatility_cv,
        "monthly_existing_emi_inr": round(monthly_existing_emi, 2),
        "proposed_emi_inr": proposed_emi,
        "dscr_bank_verified": dscr_bank_verified,
        "foir": foir,
        "avg_balance_to_emi": avg_balance_to_emi,
        "gst_turnover_inr": round(gstr3b_total, 2) if gst_returns else None,
        "gstr1_turnover_inr": round(gstr1_total, 2) if gst_returns else None,
        "gst_vs_bank_mismatch_pct": gst_vs_bank_mismatch_pct,
        "gstr1_vs_3b_gap_pct": gstr1_vs_3b_gap_pct,
        "excess_itc_pct": excess_itc_pct,
        "gst_avg_delay_days": gst_avg_delay_days,
        "itr_gross_receipts_inr": itr_gross_receipts,
        "fs_revenue_inr": fs_revenue,
        "tol_tnw": tol_tnw,
        "current_ratio": current_ratio,
        "undisclosed_liab_pct": undisclosed_liab_pct,
        "bounce_count_12m": bounce_count,
        "bank_months_present": months_present,
        "itr_years_filed": itr_years_filed,
        "loan_to_turnover_pct": loan_to_turnover_pct,
        "nayak_mpbf_limit_inr": nayak_mpbf_limit_inr,
        "collateral_coverage": collateral_coverage,
        "non_operating_credits_inr": round(non_operating_credits, 2),
        "inflow_purity_ratio": inflow_purity_ratio,
        "intra_month_trough_inr": intra_month_trough_inr,
        "trough_below_emi_flag": trough_below_emi_flag,
        "stressed_dscr_20pct_shock": stressed_dscr_20pct_shock,
        "shadow_emi_detected_inr": round(shadow_emi_monthly, 2),
        "shadow_emi_txns_count": shadow_emi_txns_count,
        "true_foir_with_shadow_debt": true_foir_with_shadow_debt,
    }


def simulate_financial_scenario(
    *,
    requested_amount_inr: float,
    tenure_months: int,
    annual_rate_pct: float,
    monthly_surplus_inr: float | None,
    existing_monthly_emi_inr: float | None,
    cashflow_stress_pct: float = 0.0,
) -> dict[str, Any]:
    """Interactive scenario simulator for Credit Officers."""
    emi = calculate_emi(requested_amount_inr, annual_rate_pct, tenure_months)
    total_emi: float | None = (
        round(emi + float(existing_monthly_emi_inr), 2)
        if existing_monthly_emi_inr is not None
        else None
    )

    stressed_surplus: float | None
    if monthly_surplus_inr is None:
        stressed_surplus = None
    elif monthly_surplus_inr < 0:
        # Stress on a deficit widens or preserves negative cash burn rather than shrinking the loss.
        stressed_surplus = round(monthly_surplus_inr * (1.0 + cashflow_stress_pct / 100.0), 2)
    else:
        stressed_surplus = round(monthly_surplus_inr * (1.0 - cashflow_stress_pct / 100.0), 2)

    dscr: float | None = None
    if (
        stressed_surplus is not None
        and stressed_surplus >= 0
        and total_emi is not None
        and total_emi > 0
    ):
        dscr = round(stressed_surplus / total_emi, 4)

    schedule = generate_repayment_schedule(requested_amount_inr, annual_rate_pct, tenure_months, limit_rows=12)
    total_payment = round(emi * tenure_months, 2)
    total_interest = round(max(0.0, total_payment - requested_amount_inr), 2)
    return {
        "requested_amount_inr": requested_amount_inr,
        "tenure_months": tenure_months,
        "annual_rate_pct": annual_rate_pct,
        "cashflow_stress_pct": cashflow_stress_pct,
        "proposed_emi_inr": emi,
        "total_monthly_obligations_inr": total_emi,
        "stressed_monthly_surplus_inr": stressed_surplus,
        "projected_dscr": dscr,
        "total_interest_inr": total_interest,
        "total_repayment_inr": total_payment,
        "first_12_months_schedule": [row.__dict__ for row in schedule],
    }
