"""Deterministic Loan Structuring Engine."""

from __future__ import annotations

import uuid
from typing import Any

from crednexus.modules.financial_engine.application.services.calculator import calculate_emi

GRADE_BASE_RATES: dict[str, float] = {
    "A": 9.50,
    "B": 10.00,
    "C": 10.75,
    "D": 12.00,
    "E": 13.50,
}


def _extract_policy_sizing_and_rate(
    policy_evaluations: list[dict[str, Any]],
    grade: str,
) -> tuple[float, float]:
    """Read pricing rate (POL030-POL033) and turnover cap (POL027) from DB-backed policies."""
    turnover_cap_ratio = 0.25
    grade_rate = GRADE_BASE_RATES.get(grade, 11.25)
    for pe in policy_evaluations:
        if pe.get("parameter") == "loan_to_turnover_pct" and pe.get("threshold"):
            try:
                turnover_cap_ratio = float(pe["threshold"])
            except ValueError:
                pass
        if pe.get("parameter") == "risk_grade" and str(pe.get("threshold")) == grade:
            action = str(pe.get("action_on_breach") or "")
            for token in action.replace("%", " ").split():
                try:
                    grade_rate = float(token)
                    break
                except ValueError:
                    continue
    return grade_rate, turnover_cap_ratio


def propose_loan_structure(
    *,
    case_id: str,
    borrower: dict[str, Any],
    metrics: dict[str, Any],
    risk_assessment: dict[str, Any],
    policy_evaluations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Propose an explainable loan structure using DB-configured policy sizing and pricing."""
    requested_amount = float(borrower.get("requested_amount_inr") or 500_000.0)
    requested_tenure = int(borrower.get("requested_tenure_months") or 36)
    grade = str(risk_assessment.get("risk_grade") or "C")

    illustrative_rate, turnover_cap_ratio = _extract_policy_sizing_and_rate(policy_evaluations, grade)

    annual_turnover = float(
        borrower.get("annual_turnover_ttm_inr")
        or metrics.get("annualised_bank_credits_inr")
        or requested_amount * 4
    )
    max_by_turnover = round(annual_turnover * turnover_cap_ratio, 2)

    hard_stops = [p for p in policy_evaluations if p["result"] == "FAIL" and "Hard stop" in p["severity"]]
    soft_fails = [p for p in policy_evaluations if p["result"] == "FAIL" and "Soft" in p["severity"]]

    recommended_amount = min(requested_amount, max_by_turnover) if max_by_turnover > 0 else requested_amount
    if soft_fails and not hard_stops:
        recommended_amount = round(recommended_amount * 0.85, -3)

    recommended_amount = max(100_000.0, round(recommended_amount, 2))
    emi = calculate_emi(recommended_amount, illustrative_rate, requested_tenure)

    collateral_required = recommended_amount > 1_000_000.0
    collateral_notes = (
        "Collateral coverage >= 1.0x or CGTMSE guarantee required for loans above INR 10,00,000 (illustrative)."
        if collateral_required
        else "Eligible for collateral-free MSE window up to INR 10,00,000 subject to product terms."
    )

    mitigations = [
        f"Address {len(soft_fails)} soft policy flag(s) prior to final sanction." if soft_fails else "All soft policy thresholds satisfied.",
        "Mandatory human credit officer review and sanction approval before ledger posting.",
    ]
    if hard_stops:
        mitigations.insert(0, f"BLOCKED BY {len(hard_stops)} HARD STOP(S): Cannot recommend sanction without resolution/exception.")

    return {
        "proposal_id": f"PRP_{uuid.uuid4().hex[:10].upper()}",
        "case_id": case_id,
        "recommended_amount_inr": recommended_amount,
        "recommended_tenure_months": requested_tenure,
        "illustrative_rate_pct": illustrative_rate,
        "estimated_emi_inr": emi,
        "repayment_frequency": "MONTHLY",
        "collateral_required": collateral_required,
        "collateral_notes": collateral_notes,
        "hard_stop_count": len(hard_stops),
        "risk_mitigations": mitigations,
        "assumptions": {
            "rate_basis": f"Illustrative base rate for Risk Grade {grade} (not a final bank-approved rate)",
            "sizing_cap_rule": "POL027: max 25% of annual turnover",
            "annual_turnover_used_inr": annual_turnover,
        },
    }
