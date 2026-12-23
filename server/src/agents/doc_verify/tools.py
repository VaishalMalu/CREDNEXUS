"""Agno Toolkit exposing read-only deterministic verification helpers."""

from __future__ import annotations

import json

from agno.tools import Toolkit

from agents.doc_verify.steps.format_validation import (
    GSTIN_RE,
    IFSC_RE,
    PAN_RE,
    compute_gstin_checksum,
)
from agents.doc_verify.steps.fuzzy_matching import (
    match_addresses,
    match_names,
)


class DocumentVerificationToolkit(Toolkit):
    """Read-only deterministic tools callable by the Agno Reasoning Agent.

    None of these tools mutate source data, modify database state, or alter
    deterministic validation decisions.
    """

    def __init__(self) -> None:
        super().__init__(
            name="doc_verification_tools",
            tools=[
                self.check_fuzzy_name_match,
                self.check_fuzzy_address_match,
                self.verify_pan_format,
                self.verify_gstin_checksum,
                self.verify_ifsc_format,
                self.compute_percentage_variance,
            ],
        )

    def check_fuzzy_name_match(self, name_a: str, name_b: str) -> str:
        """Compare two business or person names after legal suffix normalization."""
        res = match_names(name_a, name_b)
        return json.dumps(
            {
                "score": res.score,
                "exact_normalized": res.exact_normalized,
                "normalized_left": res.normalized_left,
                "normalized_right": res.normalized_right,
                "algorithm": res.algorithm,
            }
        )

    def check_fuzzy_address_match(self, address_a: str, address_b: str) -> str:
        """Compare two Indian postal addresses after expanding common abbreviations."""
        res = match_addresses(address_a, address_b)
        return json.dumps(
            {
                "score": res.score,
                "exact_normalized": res.exact_normalized,
                "normalized_left": res.normalized_left,
                "normalized_right": res.normalized_right,
                "algorithm": res.algorithm,
            }
        )

    def verify_pan_format(self, pan_masked_or_raw: str) -> str:
        """Validate 10-character Indian PAN structural format (does not verify with NSDL)."""
        cleaned = (pan_masked_or_raw or "").strip().upper()
        is_valid = bool(PAN_RE.match(cleaned))
        return json.dumps(
            {
                "format_valid": is_valid,
                "entity_code": cleaned[3] if is_valid else None,
                "external_verification": "NOT_PERFORMED",
            }
        )

    def verify_gstin_checksum(self, gstin: str) -> str:
        """Validate 15-character GSTIN format and mod-36 check digit (no live GST portal call)."""
        cleaned = (gstin or "").strip().upper()
        if not GSTIN_RE.match(cleaned):
            return json.dumps(
                {
                    "format_valid": False,
                    "checksum_valid": False,
                    "external_verification": "NOT_PERFORMED",
                }
            )
        expected = compute_gstin_checksum(cleaned[:14])
        return json.dumps(
            {
                "format_valid": True,
                "checksum_valid": cleaned[14] == expected,
                "state_code": cleaned[:2],
                "external_verification": "NOT_PERFORMED",
            }
        )

    def verify_ifsc_format(self, ifsc: str) -> str:
        """Validate 11-character RBI IFSC structural format."""
        cleaned = (ifsc or "").strip().upper()
        return json.dumps(
            {
                "format_valid": bool(IFSC_RE.match(cleaned)),
                "bank_prefix": cleaned[:4] if len(cleaned) >= 4 else None,
                "external_verification": "NOT_PERFORMED",
            }
        )

    def compute_percentage_variance(self, value_a: float, value_b: float) -> str:
        """Compute symmetric percentage variance between two financial values."""
        denom = max(abs(value_a), abs(value_b), 1.0)
        pct = round((abs(value_a - value_b) / denom) * 100.0, 2)
        return json.dumps(
            {
                "absolute_difference": round(abs(value_a - value_b), 2),
                "variance_pct": pct,
            }
        )
