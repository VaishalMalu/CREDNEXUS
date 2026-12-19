"""Sensitive ID redaction and hashing before logging or caching."""

from __future__ import annotations

import hashlib
import re

from crednexus.shared.security.pii_masker import mask_pii

_AADHAAR_RE = re.compile(r"\b(\d{4})[\s-]?(\d{4})[\s-]?(\d{4})\b")


def hash_aadhaar(aadhaar: str, salt: str = "") -> str:
    """Return a deterministic SHA-256 token for an Aadhaar number without storing raw digits."""
    digits = re.sub(r"\D", "", aadhaar)
    digest = hashlib.sha256(f"{salt}:{digits}".encode("utf-8")).hexdigest()[:16]
    return f"AADHAAR_SHA256:{digest}"


def redact_sensitive_ids(text: str, *, salt: str = "", hash_aadhaar_tokens: bool = True) -> str:
    """Redact Aadhaar, PAN, GSTIN, phone, and account numbers before logging or caching."""
    if not text:
        return text

    if hash_aadhaar_tokens:
        text = _AADHAAR_RE.sub(lambda m: hash_aadhaar(m.group(0), salt=salt), text)

    return mask_pii(text)
