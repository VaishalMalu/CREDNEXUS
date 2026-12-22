"""Shared post-LLM output guardrails: immutability, authenticity scrubber & deterministic lock."""

from __future__ import annotations

import re
from typing import Any

from infrastructure.audit import compute_snapshot_hash
from infrastructure.exceptions import DeterministicLockViolationError

DEFAULT_EXTERNAL_NOTICE = (
    "Format, completeness, OCR quality, and cross-document checks were executed locally. "
    "Official document authenticity has NOT been verified via authorized external government "
    "APIs (NSDL/Income Tax, GST Portal, UIDAI, Udyam, or RBI IFSC lookup)."
)

_UNVERIFIED_AUTHENTICITY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(officially|government|nsdl|uidai|gst\s+portal|udyam\s+portal)\s+"
        r"(verified|authenticated|validated|confirmed)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(document|pan|gstin|aadhaar|udyam)\s+is\s+(officially\s+)?"
        r"(authentic|genuine|100%\s+legitimate|government[- ]verified)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bno\s+further\s+verification\s+required\b", re.IGNORECASE),
    re.compile(r"\bdefinitively\s+authentic\b", re.IGNORECASE),
)


def verify_source_immutability(expected_hash: str, current_snapshot: Any) -> None:
    """Abort if source application/document snapshot changed during execution."""
    actual_hash = compute_snapshot_hash(current_snapshot)
    if actual_hash != expected_hash:
        raise DeterministicLockViolationError(
            "Source data snapshot hash changed during agent workflow.",
            details={"expected_hash": expected_hash, "actual_hash": actual_hash},
        )


def scrub_authenticity_claims(text: str, *, external_apis_enabled: bool = False) -> tuple[str, bool]:
    """Scrub misleading official authenticity claims when external verification APIs are off."""
    if not text or external_apis_enabled:
        return text, False
    scrubbed = text
    modified = False
    for pattern in _UNVERIFIED_AUTHENTICITY_PATTERNS:
        if pattern.search(scrubbed):
            modified = True
            scrubbed = pattern.sub(
                "[format-checked only; external government verification not performed]",
                scrubbed,
            )
    return scrubbed, modified
