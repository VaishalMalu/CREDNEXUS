"""Agent-local configuration & validation rules loader for `doc_verify`."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from agents.doc_verify.schemas.rules import RuleOverridePatch, ValidationRuleSet
from config.loader import load_yaml_config

DEFAULT_RULES_PATH = Path(__file__).resolve().parent / "rules.yaml"


def load_validation_rules(rules_path: str | Path | None = None) -> ValidationRuleSet:
    """Load and validate `doc_verify` rules from YAML using the shared config loader."""
    env_override = os.getenv("DOC_VERIFY_RULES_PATH", "").strip()
    target = Path(rules_path) if rules_path else (Path(env_override) if env_override else DEFAULT_RULES_PATH)
    return load_yaml_config(target, ValidationRuleSet)


def apply_rule_overrides(
    base_rules: ValidationRuleSet,
    overrides: RuleOverridePatch | None,
) -> ValidationRuleSet:
    """Return a derived copy of ValidationRuleSet with explicit runtime overrides applied."""
    if overrides is None:
        return base_rules
    rules = base_rules.model_copy(deep=True)
    if overrides.ocr_confidence_min_pass is not None:
        rules.ocr_confidence.document_min_pass = overrides.ocr_confidence_min_pass
        rules.ocr_confidence.document_critical_min = min(
            rules.ocr_confidence.document_critical_min,
            overrides.ocr_confidence_min_pass,
        )
    if overrides.fuzzy_auto_pass_threshold is not None:
        rules.fuzzy_matching.auto_pass_threshold = overrides.fuzzy_auto_pass_threshold
        rules.fuzzy_matching.exact_match_threshold = max(
            rules.fuzzy_matching.exact_match_threshold,
            overrides.fuzzy_auto_pass_threshold,
        )
        rules.fuzzy_matching.manual_review_low_threshold = min(
            rules.fuzzy_matching.manual_review_low_threshold,
            overrides.fuzzy_auto_pass_threshold,
        )
    if overrides.gst_vs_bank_mismatch_fail_pct is not None:
        rules.financial_tolerances.gst_vs_bank_mismatch_fail_pct = (
            overrides.gst_vs_bank_mismatch_fail_pct
        )
    if overrides.mode == "strict":
        rules.decision_policy.fail_on_high_count_at_least = 1
        rules.decision_policy.manual_review_on_medium_count_at_least = 1
    return rules


@lru_cache(maxsize=1)
def get_default_rules() -> ValidationRuleSet:
    """Return cached default ValidationRuleSet for `doc_verify`."""
    return load_validation_rules()
