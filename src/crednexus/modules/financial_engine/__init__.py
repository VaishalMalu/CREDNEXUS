"""Public facade for the Financial Engine domain module."""

from .application.services.calculator import (
    calculate_emi,
    compute_case_financial_metrics,
    simulate_financial_scenario,
)

__all__ = [
    "calculate_emi",
    "compute_case_financial_metrics",
    "simulate_financial_scenario",
]
