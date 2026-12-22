"""Pillar 3: Lightweight Auditable Classical Classifiers & Thin-File PD Scorer.

Provides sub-millisecond, deterministic, RBI-auditable scoring without LLM calls:
1. Bank Narration Classifier (OPERATING_REVENUE vs NON_OPERATING vs SHADOW_EMI vs BOUNCE_OR_PENAL).
2. Thin-File Default Risk Scorer (0-1000 score with additive SHAP-style feature drivers).
"""

from __future__ import annotations

from typing import Any

_NON_OP_TOKENS = ("self", "promoter", "sister", "loan disbursal", "fd closure", "refund", "reversal")
_SHADOW_EMI_TOKENS = ("razorpay", "cashfree", "nach", "ecs", "bajaj", "kreditbee", "lendingkart", "indifi", "flexiloans", "chit")
_BUREAU_EMI_TOKENS = ("emi", "term loan", "hdfc loan", "icici loan", "sbi loan")
_BOUNCE_TOKENS = ("bounce", "return", "dishonour", "penal", "chq ret")


def classify_bank_narration(
    *,
    narration: str = "",
    counterparty: str = "",
    credit: float = 0.0,
    debit: float = 0.0,
    is_cheque_return: int = 0,
) -> dict[str, Any]:
    """Classify a single Indian bank narration line in <1ms."""
    text = f"{narration} {counterparty}".lower()
    if is_cheque_return == 1 or any(tok in text for tok in _BOUNCE_TOKENS):
        return {"label": "BOUNCE_OR_PENAL", "confidence": 0.98}
    if credit > 0 and any(tok in text for tok in _NON_OP_TOKENS):
        return {"label": "NON_OPERATING", "confidence": 0.94}
    if debit > 0 and any(tok in text for tok in _BUREAU_EMI_TOKENS):
        return {"label": "BUREAU_EMI", "confidence": 0.92}
    if debit > 0 and any(tok in text for tok in _SHADOW_EMI_TOKENS):
        return {"label": "SHADOW_EMI", "confidence": 0.91}
    return {"label": "OPERATING_REVENUE" if credit >= debit else "OPERATING_EXPENSE", "confidence": 0.88}


# Provisional heuristic penalty for missing DSCR (not a statistically calibrated PD adjustment):
# strictly worse than marginal 1.0x coverage (-25.0), less severe than verified 0.0x (-125.0).
_MISSING_DSCR_HEURISTIC_DELTA = -40.0


def score_thin_file_pd(
    *,
    metrics: dict[str, Any],
    borrower: dict[str, Any],
    bureau: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute an auditable 0-1000 credit score with additive feature drivers."""
    base_score = 650.0
    drivers: list[dict[str, Any]] = []

    raw_dscr = metrics.get("dscr_bank_verified")
    if raw_dscr is None or raw_dscr == "":
        dscr_driver_val: float | str = "MISSING"
        dscr_delta = _MISSING_DSCR_HEURISTIC_DELTA
    else:
        dscr_num = float(raw_dscr)
        dscr_driver_val = dscr_num
        dscr_delta = round(min(120.0, max(-150.0, (dscr_num - 1.25) * 100.0)), 1)
    drivers.append({"feature": "dscr_bank_verified", "value": dscr_driver_val, "impact_points": dscr_delta})

    vintage = float(borrower.get("vintage_years") or 0.0)
    vintage_delta = round(min(80.0, max(-80.0, (vintage - 3.0) * 20.0)), 1)
    drivers.append({"feature": "vintage_years", "value": vintage, "impact_points": vintage_delta})

    bounces = int(metrics.get("bounce_count_12m") or 0)
    bounce_delta = round(-min(150.0, bounces * 35.0), 1)
    drivers.append({"feature": "bounce_count_12m", "value": bounces, "impact_points": bounce_delta})

    shadow_emi = float(metrics.get("shadow_emi_detected_inr") or 0.0)
    shadow_delta = -45.0 if shadow_emi > 0 else 20.0
    drivers.append({"feature": "shadow_emi_detected_inr", "value": shadow_emi, "impact_points": shadow_delta})

    purity = float(metrics.get("inflow_purity_ratio") or 1.0)
    purity_delta = round((purity - 0.85) * 100.0, 1)
    drivers.append({"feature": "inflow_purity_ratio", "value": purity, "impact_points": purity_delta})

    bureau_score = float((bureau or {}).get("promoter_bureau_score") or 0.0)
    bureau_delta = round(min(90.0, max(-90.0, (bureau_score - 700.0) * 0.5)), 1) if bureau_score > 0 else -20.0
    drivers.append({"feature": "promoter_bureau_score", "value": bureau_score or "THIN_FILE", "impact_points": bureau_delta})

    final_score = int(max(0, min(1000, round(base_score + sum(d["impact_points"] for d in drivers)))))
    pd_pct = round(max(0.5, min(45.0, (1000 - final_score) / 22.0)), 2)

    return {
        "thin_file_pd_score": final_score,
        "estimated_pd_pct": pd_pct,
        "shap_feature_drivers": drivers,
    }
