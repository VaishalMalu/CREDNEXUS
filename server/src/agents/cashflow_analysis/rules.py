"""Ruleset loader for configurable Cash-Flow Analysis thresholds and field groups."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field

from config import load_yaml_config

DEFAULT_RULES_PATH = Path(__file__).resolve().parent / "rules.yaml"


class CashFlowRuleSet(BaseModel):
    """Typed schema for `cashflow_analysis/rules.yaml`."""

    ruleset_version: str = "1.0.0"
    ocr_confidence_threshold: float = Field(default=0.70, ge=0.0, le=1.0)
    ocr_reconciliation_tolerance_pct: float = Field(default=0.10, ge=0.0, le=1.0)
    gst_bank_mismatch_gap_threshold: float = Field(default=0.25, ge=0.0, le=1.0)
    security_max_transactions_scanned: int = Field(default=200, ge=0)
    default_confidence: float = Field(default=0.92, ge=0.0, le=1.0)

    financial_checklist_codes: tuple[str, ...] = ()
    financial_doc_types: frozenset[str] = frozenset()
    financial_doc_keywords: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    outside_liability_fields: tuple[str, ...] = ()
    debt_category_fields: tuple[str, ...] = ()
    current_ratio_liab_fields: tuple[str, ...] = ()
    current_ratio_asset_fields: tuple[str, ...] = ()
    loan_term_dependent_metrics: tuple[str, ...] = ()


def load_rules(rules_path: str | Path | None = None) -> CashFlowRuleSet:
    """Load the YAML ruleset (respecting `CASHFLOW_RULES_PATH` env override)."""
    env_path = os.getenv("CASHFLOW_RULES_PATH", "").strip()
    target = Path(rules_path) if rules_path else (Path(env_path) if env_path else DEFAULT_RULES_PATH)
    return load_yaml_config(target, CashFlowRuleSet)


@lru_cache(maxsize=1)
def get_default_rules() -> CashFlowRuleSet:
    """Return cached default `CashFlowRuleSet` loaded from `rules.yaml`."""
    return load_rules()


DEFAULT_OCR_CONFIDENCE_THRESHOLD = get_default_rules().ocr_confidence_threshold
