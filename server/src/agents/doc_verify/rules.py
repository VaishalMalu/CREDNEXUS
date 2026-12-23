"""Ruleset loading, runtime overrides, and idempotency key calculation for doc_verify."""

from __future__ import annotations

import hashlib
import os
from functools import lru_cache
from pathlib import Path

from agents.doc_verify.schemas import (
    ApplicationContext,
    RuleOverridePatch,
    ValidationRuleSet,
)
from config import load_yaml_config
from infrastructure.audit import compute_snapshot_hash

DEFAULT_RULES_PATH = Path(__file__).resolve().parent / "rules.yaml"


def load_rules(rules_path: str | Path | None = None) -> ValidationRuleSet:
    """Load the YAML validation ruleset (respecting `DOC_VERIFY_RULES_PATH` env override)."""
    env_path = os.getenv("DOC_VERIFY_RULES_PATH", "").strip()
    target = Path(rules_path) if rules_path else (Path(env_path) if env_path else DEFAULT_RULES_PATH)
    return load_yaml_config(target, ValidationRuleSet)


@lru_cache(maxsize=1)
def get_default_rules() -> ValidationRuleSet:
    """Return the cached default `ValidationRuleSet` loaded from `rules.yaml`."""
    return load_rules()


def apply_rule_overrides(
    base_rules: ValidationRuleSet, overrides: RuleOverridePatch | None
) -> ValidationRuleSet:
    """Apply optional per-request rule threshold overrides without mutating `base_rules`."""
    if overrides is None:
        return base_rules
    rules = base_rules.model_copy(deep=True)
    if overrides.ocr_confidence_min_pass is not None:
        rules.ocr_confidence.document_min_pass = overrides.ocr_confidence_min_pass
        rules.ocr_confidence.document_critical_min = min(
            rules.ocr_confidence.document_critical_min, overrides.ocr_confidence_min_pass
        )
    if overrides.fuzzy_auto_pass_threshold is not None:
        rules.fuzzy_matching.auto_pass_threshold = overrides.fuzzy_auto_pass_threshold
        rules.fuzzy_matching.exact_match_threshold = max(
            rules.fuzzy_matching.exact_match_threshold, overrides.fuzzy_auto_pass_threshold
        )
        rules.fuzzy_matching.manual_review_low_threshold = min(
            rules.fuzzy_matching.manual_review_low_threshold, overrides.fuzzy_auto_pass_threshold
        )
    if overrides.gst_vs_bank_mismatch_fail_pct is not None:
        rules.financial_tolerances.gst_vs_bank_mismatch_fail_pct = (
            overrides.gst_vs_bank_mismatch_fail_pct
        )
    if overrides.mode == "strict":
        rules.decision_policy.fail_on_high_count_at_least = 1
        rules.decision_policy.manual_review_on_medium_count_at_least = 1
    return rules


def compute_idempotency_key(
    *, context: ApplicationContext, rules: ValidationRuleSet, explicit_key: str | None = None
) -> str:
    """Compute a deterministic idempotency key from application documents and active rules."""
    if explicit_key and explicit_key.strip():
        return hashlib.sha256(
            f"{context.application_id}:{explicit_key.strip()}".encode("utf-8")
        ).hexdigest()
    doc_digests = sorted(
        [
            {
                "document_id": d.document_id,
                "version": d.current_version,
                "sha256": d.sha256 or "",
                "doc_type": d.doc_type,
                "status": d.processing_status,
                "ocr_confidence": d.ocr_confidence,
                "field_count": len(d.extracted_fields),
                "payload_hash": compute_snapshot_hash(d.extracted_payload),
            }
            for d in context.documents
        ],
        key=lambda item: item["document_id"],
    )
    return compute_snapshot_hash(
        {
            "application_id": context.application_id,
            "borrower_id": context.borrower.borrower_id,
            "ruleset_version": rules.ruleset_version,
            "rules_hash": hashlib.sha256(rules.model_dump_json().encode("utf-8")).hexdigest(),
            "documents": doc_digests,
            "gst_count": len(context.existing_gst_returns),
            "itr_count": len(context.existing_itr_records),
            "fs_count": len(context.existing_financial_statements),
        }
    )
