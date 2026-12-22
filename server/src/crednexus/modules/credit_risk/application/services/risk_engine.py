"""Deterministic Credit Risk Assessment Engine.

Computes transparent risk score (0-100) and Risk Grade (A-E) with explicit
data-limitation tracking. Never fabricates bureau scores when missing.
"""

from __future__ import annotations

from typing import Any


def assess_credit_risk(
    *,
    borrower: dict[str, Any],
    bureau: dict[str, Any] | None,
    metrics: dict[str, Any],
    fraud_summary: dict[str, Any],
    sector_benchmark: dict[str, Any] | None = None,
) -> dict[str, Any]:
    score = 75.0
    drivers: list[dict[str, Any]] = []
    data_limitations: list[str] = []

    # 1. Bureau credit score & DPD
    if not bureau or bureau.get("promoter_bureau_score") is None:
        score -= 10.0
        data_limitations.append("Promoter bureau score missing or thin-file (NTC).")
    else:
        b_score = float(bureau["promoter_bureau_score"])
        if b_score >= 750:
            score += 10.0
            drivers.append({"factor": "Promoter Bureau Score", "impact": "+10", "detail": f"Strong score ({b_score:.0f})"})
        elif b_score >= 650:
            score += 3.0
            drivers.append({"factor": "Promoter Bureau Score", "impact": "+3", "detail": f"Acceptable score ({b_score:.0f})"})
        elif b_score >= 600:
            score -= 8.0
            drivers.append({"factor": "Promoter Bureau Score", "impact": "-8", "detail": f"Sub-prime score ({b_score:.0f})"})
        else:
            score -= 22.0
            drivers.append({"factor": "Promoter Bureau Score", "impact": "-22", "detail": f"Below 600 hard stop ({b_score:.0f})"})

        max_dpd = int(bureau.get("max_dpd_12m") or 0)
        if max_dpd >= 90:
            score -= 25.0
            drivers.append({"factor": "12m Max DPD", "impact": "-25", "detail": f"{max_dpd} days overdue (90+ NPA band)"})
        elif max_dpd > 30:
            score -= 10.0
            drivers.append({"factor": "12m Max DPD", "impact": "-10", "detail": f"{max_dpd} days overdue (SMA-1/2)"})

        if int(bureau.get("written_off_flag") or 0) == 1 or int(bureau.get("suit_filed_flag") or 0) == 1:
            score -= 30.0
            drivers.append({"factor": "Derogatory Bureau Flag", "impact": "-30", "detail": "Written-off or suit-filed account present"})

    # 2. DSCR & Repayment capacity
    dscr = metrics.get("dscr_bank_verified")
    if dscr is None:
        score -= 8.0
        data_limitations.append("DSCR could not be computed due to missing cash-flow or obligation data.")
    else:
        dscr_val = float(dscr)
        if dscr_val >= 1.5:
            score += 10.0
            drivers.append({"factor": "DSCR", "impact": "+10", "detail": f"Healthy coverage ({dscr_val:.2f}x)"})
        elif dscr_val >= 1.25:
            score += 4.0
            drivers.append({"factor": "DSCR", "impact": "+4", "detail": f"Adequate coverage ({dscr_val:.2f}x)"})
        elif dscr_val >= 1.0:
            score -= 6.0
            drivers.append({"factor": "DSCR", "impact": "-6", "detail": f"Tight coverage ({dscr_val:.2f}x < 1.25x)"})
        else:
            score -= 20.0
            drivers.append({"factor": "DSCR", "impact": "-20", "detail": f"Insufficient coverage ({dscr_val:.2f}x < 1.0x)"})

    # 3. Business vintage
    vintage = float(borrower.get("vintage_years") or 0)
    if vintage < 1.0:
        score -= 15.0
        drivers.append({"factor": "Business Vintage", "impact": "-15", "detail": f"Under 1 year ({vintage:.1f} yrs)"})
    elif vintage < 2.0:
        score -= 5.0
        drivers.append({"factor": "Business Vintage", "impact": "-5", "detail": f"Thin vintage ({vintage:.1f} yrs)"})
    elif vintage >= 5.0:
        score += 5.0
        drivers.append({"factor": "Business Vintage", "impact": "+5", "detail": f"Established ({vintage:.1f} yrs)"})

    # 4. Fraud & reconciliation penalties
    rt_share = float(fraud_summary.get("roundtrip_share_detected") or 0.0)
    if rt_share >= 0.10:
        score -= 20.0
        drivers.append({"factor": "Circular Flow Indicator", "impact": "-20", "detail": f"Round-trip share {rt_share*100:.1f}%"})

    gst_gap = metrics.get("gst_vs_bank_mismatch_pct")
    if gst_gap is not None and abs(float(gst_gap)) > 0.30:
        score -= 12.0
        drivers.append({"factor": "GST-Bank Variance", "impact": "-12", "detail": f"{abs(float(gst_gap))*100:.1f}% variance"})

    score = max(0.0, min(100.0, round(score, 2)))
    if score >= 80:
        grade = "A"
    elif score >= 68:
        grade = "B"
    elif score >= 55:
        grade = "C"
    elif score >= 40:
        grade = "D"
    else:
        grade = "E"

    return {
        "risk_score": score,
        "risk_grade": grade,
        "risk_category": "LOW" if grade in ("A", "B") else ("MODERATE" if grade == "C" else "HIGH"),
        "drivers": drivers,
        "data_limitations": data_limitations,
        "sector_benchmark": sector_benchmark,
    }
