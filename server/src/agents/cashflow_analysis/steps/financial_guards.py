"""Deterministic financial guards: incomplete ratios, missing loan terms, EBITDA, and debt."""

from __future__ import annotations

import uuid
from typing import Any

from agents.cashflow_analysis.rules import get_default_rules
from agents.cashflow_analysis.steps.input_adapter import _safe_float
from orchestration.contract import AgentFindingDTO, FindingSeverity

_RULES = get_default_rules()
_OUTSIDE_LIABILITY_FIELDS = _RULES.outside_liability_fields
_DEBT_CATEGORY_FIELDS = _RULES.debt_category_fields
_CURRENT_RATIO_LIAB_FIELDS = _RULES.current_ratio_liab_fields
_CURRENT_RATIO_ASSET_FIELDS = _RULES.current_ratio_asset_fields
_LOAN_TERM_DEPENDENT_METRICS = _RULES.loan_term_dependent_metrics


def _apply_incomplete_ratio_guards(
    metrics: dict[str, Any],
    merged_inputs: dict[str, Any],
) -> tuple[list[str], list[AgentFindingDTO]]:
    """Prevent missing liability/debt components on OCR-supplemented FS from reading as zero."""
    if not merged_inputs.get("ocr_fs_supplemented"):
        return [], []

    fs_list: list[dict[str, Any]] = merged_inputs["financial_statements"]
    if not fs_list:
        return [], []

    sorted_fs = sorted(fs_list, key=lambda x: str(x.get("financial_year", "")), reverse=True)
    latest_fs = sorted_fs[0]
    if not latest_fs.get("_from_ocr"):
        return [], []

    incomplete_ratios: list[str] = []
    has_any_outside_liab = any(
        k in latest_fs and latest_fs[k] is not None for k in _OUTSIDE_LIABILITY_FIELDS
    )
    has_any_debt_category = any(
        k in latest_fs and latest_fs[k] is not None for k in _DEBT_CATEGORY_FIELDS
    )
    has_curr_liab = any(
        k in latest_fs and latest_fs[k] is not None for k in _CURRENT_RATIO_LIAB_FIELDS
    )
    has_curr_assets = any(
        k in latest_fs and latest_fs[k] is not None for k in _CURRENT_RATIO_ASSET_FIELDS
    )

    if not has_any_outside_liab:
        metrics["tol_tnw"] = None
        incomplete_ratios.append("tol_tnw")

    if not (has_curr_liab and has_curr_assets):
        metrics["current_ratio"] = None
        incomplete_ratios.append("current_ratio")

    if not has_any_debt_category and metrics.get("undisclosed_liab_pct") is not None:
        metrics["undisclosed_liab_pct"] = None
        incomplete_ratios.append("undisclosed_liab_pct")

    findings: list[AgentFindingDTO] = []
    if incomplete_ratios:
        findings.append(
            AgentFindingDTO(
                finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                agent_name="cashflow_agent",
                category="INCOMPLETE_BALANCE_SHEET_COMPONENTS",
                severity=FindingSeverity.LOW,
                title="Balance-sheet liability/working-capital ratios marked unavailable",
                explanation=(
                    "OCR-extracted financial statement lacked explicit liability or current-asset "
                    f"components; ratios marked unavailable rather than assuming zero: {', '.join(incomplete_ratios)}."
                ),
                recommended_action="Collect detailed audited Balance Sheet schedules to compute leverage and liquidity ratios.",
            )
        )
    return incomplete_ratios, findings


def _apply_missing_loan_terms_guard(
    metrics: dict[str, Any],
    spec_meta: dict[str, Any],
) -> tuple[list[str], list[AgentFindingDTO]]:
    """Prevent assumed 11% rate or 36-month tenure from producing misleading EMI/DSCR values."""
    missing_rate = spec_meta["explicit_rate_pct"] is None or spec_meta["explicit_rate_pct"] <= 0
    missing_tenure = spec_meta["explicit_tenure_months"] is None or spec_meta["explicit_tenure_months"] <= 0
    missing_amount = spec_meta["explicit_amount"] is None or spec_meta["explicit_amount"] <= 0

    if not (missing_rate or missing_tenure or missing_amount):
        return [], []

    for metric_key in _LOAN_TERM_DEPENDENT_METRICS:
        if metric_key in metrics:
            metrics[metric_key] = None

    missing_parts: list[str] = []
    if missing_amount:
        missing_parts.append("requested_amount")
    if missing_rate:
        missing_parts.append("interest_rate_pct")
    if missing_tenure:
        missing_parts.append("tenure_months")

    finding = AgentFindingDTO(
        finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
        agent_name="cashflow_agent",
        category="MISSING_LOAN_TERMS",
        severity=FindingSeverity.MEDIUM,
        title="Proposed EMI and DSCR metrics marked unavailable due to missing loan terms",
        explanation=(
            f"Loan terms unavailable ({', '.join(missing_parts)}); "
            "refusing to assume default 11.0% interest rate or 36-month tenure."
        ),
        recommended_action="Supply explicit requested loan amount, annual interest rate, and tenure months.",
    )
    return list(_LOAN_TERM_DEPENDENT_METRICS), [finding]


def _apply_non_positive_ebitda_guard(
    metrics: dict[str, Any],
    clean_fs: list[dict[str, Any]],
) -> tuple[float | None, list[AgentFindingDTO]]:
    """Preserve audited EBITDA and prevent the 14% proxy from producing falsely positive DSCR when EBITDA <= 0."""
    sorted_fs = sorted(clean_fs, key=lambda x: str(x.get("financial_year", "")), reverse=True)
    latest_fs_ebitda = _safe_float(sorted_fs[0].get("ebitda")) if sorted_fs else None
    if latest_fs_ebitda is None or latest_fs_ebitda > 0:
        return latest_fs_ebitda, []

    # calculator.py uses pure_monthly_credit * 0.14 whenever ebitda <= 0; invalidate that proxy.
    proposed_emi = metrics.get("proposed_emi_inr")
    existing_emi = metrics.get("monthly_existing_emi_inr") or 0.0
    if (
        latest_fs_ebitda == 0.0
        and proposed_emi is not None
        and (float(proposed_emi) + float(existing_emi)) > 0
    ):
        if metrics.get("dscr_bank_verified") is not None:
            metrics["dscr_bank_verified"] = 0.0
        if metrics.get("stressed_dscr_20pct_shock") is not None:
            metrics["stressed_dscr_20pct_shock"] = 0.0
    else:
        metrics["dscr_bank_verified"] = None
        metrics["stressed_dscr_20pct_shock"] = None

    finding = AgentFindingDTO(
        finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
        agent_name="cashflow_agent",
        category="NON_POSITIVE_EBITDA",
        severity=FindingSeverity.HIGH,
        title="Audited EBITDA is zero or negative; 14% bank-credit proxy disabled",
        explanation=(
            f"Latest financial statement reports audited EBITDA of INR {latest_fs_ebitda:,.2f}. "
            "Disabled the 14% operating-credit proxy so repayment capacity is not overstated."
        ),
        recommended_action="Require turnaround evidence or collateralized restructuring; do not underwrite on positive credit-proxy cash flow.",
    )
    return latest_fs_ebitda, [finding]


def _reconcile_existing_debt(
    *,
    spec_meta: dict[str, Any],
    metrics: dict[str, Any],
    txns: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[str], list[AgentFindingDTO]]:
    """Keep bank-observed, borrower-declared, and conservative effective debt service distinct."""
    bank_months_present = int(metrics.get("bank_months_present") or 0)
    raw_bank_emi = _safe_float(metrics.get("monthly_existing_emi_inr"))
    if txns and (bank_months_present >= 6 or (raw_bank_emi is not None and raw_bank_emi > 0)):
        bank_observed: float | None = round(raw_bank_emi or 0.0, 2)
    else:
        bank_observed = None

    raw_declared = spec_meta.get("explicit_existing_monthly_debt_service")
    declared: float | None = round(float(raw_declared), 2) if raw_declared is not None else None

    flags: list[str] = []
    findings: list[AgentFindingDTO] = []

    if bank_observed is not None and declared is not None:
        effective = round(max(bank_observed, declared), 2)
        if bank_observed == 0.0 and declared > 0.0:
            basis = "DECLARED_ONLY_UNVERIFIED_IN_BANK"
            flags.append("Borrower-declared monthly debt not observed in bank EMI debits")
            findings.append(
                AgentFindingDTO(
                    finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                    agent_name="cashflow_agent",
                    category="EXISTING_DEBT_UNOBSERVED_IN_BANK",
                    severity=FindingSeverity.MEDIUM,
                    title="Declared monthly debt repayments not observed in bank EMI debits",
                    explanation=(
                        f"Borrower declared INR {declared:,.2f}/month in existing debt repayments while "
                        "bank-observed EMI debits are INR 0.00/month. Conservative DSCR uses declared obligations; "
                        "bank-verified DSCR reflects bank-observed debits only."
                    ),
                    recommended_action="Verify repayment source account or NACH mandates for declared existing debt.",
                )
            )
        else:
            denom = max(bank_observed, declared, 1.0)
            if abs(declared - bank_observed) / denom > 0.10:
                basis = "DECLARED_AND_BANK_MISMATCH"
                flags.append(
                    f"Existing debt mismatch: bank-observed INR {bank_observed:,.2f} vs declared INR {declared:,.2f}"
                )
                findings.append(
                    AgentFindingDTO(
                        finding_id=f"FND_{uuid.uuid4().hex[:8].upper()}",
                        agent_name="cashflow_agent",
                        category="EXISTING_DEBT_MISMATCH",
                        severity=FindingSeverity.MEDIUM,
                        title="Bank-observed EMI differs from borrower-declared monthly repayments",
                        explanation=(
                            f"Bank-observed EMI (INR {bank_observed:,.2f}/mo) differs from declared monthly repayments "
                            f"(INR {declared:,.2f}/mo); conservative effective debt service set to INR {effective:,.2f}/mo."
                        ),
                        recommended_action="Reconcile bureau obligation schedule against bank statement EMI debits.",
                    )
                )
            else:
                basis = "DECLARED_AND_BANK_RECONCILED"
    elif declared is not None:
        effective = declared
        basis = "DECLARED_ONLY_UNVERIFIED_IN_BANK"
        if declared > 0.0:
            flags.append("Borrower-declared monthly debt not verified against 6-month bank statement")
    elif bank_observed is not None:
        effective = bank_observed
        basis = "BANK_OBSERVED_ONLY"
    else:
        effective = None
        basis = "UNAVAILABLE"

    return (
        {
            "bank_observed_monthly_emi": bank_observed,
            "declared_monthly_repayments": declared,
            "effective_monthly_debt_service": effective,
            "debt_service_basis": basis,
        },
        flags,
        findings,
    )
