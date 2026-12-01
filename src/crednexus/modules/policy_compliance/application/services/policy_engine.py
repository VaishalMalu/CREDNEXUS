"""Deterministic Policy & Compliance Evaluation Engine.

Enforces all configurable lending rules from the lending_policies table.
LLMs may explain policy outcomes but can NEVER override a hard policy rule.
"""

from __future__ import annotations

import uuid
from typing import Any


def _evaluate_operator(observed: Any, operator: str, threshold: str) -> bool:
    if operator in ("==", "!="):
        obs_str = str(observed).strip()
        # Handle numeric equality like 0 == "0"
        try:
            obs_num = float(observed)
            thr_num = float(threshold)
            return obs_num == thr_num if operator == "==" else obs_num != thr_num
        except (TypeError, ValueError):
            return obs_str.lower() == threshold.strip().lower() if operator == "==" else obs_str.lower() != threshold.strip().lower()

    obs_val = float(observed)
    thr_val = float(threshold)
    if operator == ">=":
        return obs_val >= thr_val
    if operator == "<=":
        return obs_val <= thr_val
    if operator == "<":
        return obs_val < thr_val
    if operator == ">":
        return obs_val > thr_val
    if operator == "abs<=":
        return abs(obs_val) <= thr_val
    raise ValueError(f"Unsupported policy operator: {operator}")


def evaluate_policies(
    *,
    case_id: str,
    borrower_id: str,
    policies: list[dict[str, Any]],
    parameter_values: dict[str, Any],
) -> list[dict[str, Any]]:
    """Evaluate every active policy deterministically against observed values."""
    results: list[dict[str, Any]] = []
    risk_grade = parameter_values.get("risk_grade")

    for pol in policies:
        if not pol.get("is_active", True):
            continue

        param = pol["parameter"]
        operator = pol["operator"]
        threshold = str(pol["threshold"])
        observed = parameter_values.get(param)

        # Pricing rules POL030-POL033 only apply to the matching risk grade
        if param == "risk_grade" and risk_grade is not None and str(risk_grade) != threshold:
            result_status = "NOT_APPLICABLE"
        elif param == "collateral_coverage" and float(parameter_values.get("requested_amount_inr") or 0) <= 1_000_000:
            result_status = "NOT_APPLICABLE"
        elif observed is None or observed == "":
            result_status = "DATA_MISSING"
        else:
            passed = _evaluate_operator(observed, operator, threshold)
            result_status = "PASS" if passed else "FAIL"

        results.append(
            {
                "evaluation_id": f"PEV_{uuid.uuid4().hex[:10].upper()}",
                "case_id": case_id,
                "borrower_id": borrower_id,
                "policy_id": pol["policy_id"],
                "category": pol["category"],
                "parameter": param,
                "observed_value": None if observed is None else str(observed),
                "operator": operator,
                "threshold": threshold,
                "unit": pol.get("unit"),
                "result": result_status,
                "severity": pol["severity"],
                "action_on_breach": pol["action_on_breach"],
                "rule_text": pol["rule_text"],
                "source_type": pol["source_type"],
            }
        )

    return results
