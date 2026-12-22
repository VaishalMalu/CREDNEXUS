"""PII masking utilities for Indian financial identifiers before LLM or log emission."""

from __future__ import annotations

import re

# Indian PAN: 5 letters, 4 digits, 1 letter (e.g., ABCDE1234F)
_PAN_RE = re.compile(r"\b([A-Z]{5})([0-9]{4})([A-Z])\b")
# Indian Aadhaar: 12 digits (optionally space/hyphen separated)
_AADHAAR_RE = re.compile(r"\b(\d{4})[\s-]?(\d{4})[\s-]?(\d{4})\b")
# Indian GSTIN: 2 digits + PAN + 1 entity + Z + checksum
_GSTIN_RE = re.compile(r"\b(\d{2})([A-Z]{5}\d{4}[A-Z])([1-9A-Z])(Z)([0-9A-Z])\b")
# Bank account numbers (9-18 digits)
_ACCOUNT_RE = re.compile(r"\b(\d{5,14})(\d{4})\b")
# Indian mobile numbers (+91 or 10-digit starting 6-9)
_PHONE_RE = re.compile(r"(?:\+91[\s-]?)?\b([6-9]\d{2})\d{4}(\d{3})\b")
# Email addresses
_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")


def mask_pii(text: str) -> str:
    """Mask PAN, Aadhaar, GSTIN, mobile numbers, emails, and long account numbers."""
    if not text:
        return text
    masked = _GSTIN_RE.sub(r"\1XXXXX****X\3\4\5", text)
    masked = _PAN_RE.sub(r"XXXXX****\3", masked)
    masked = _AADHAAR_RE.sub(r"XXXX-XXXX-\3", masked)
    masked = _PHONE_RE.sub(r"\1****\2", masked)
    masked = _EMAIL_RE.sub(r"\1***@\2", masked)
    masked = _ACCOUNT_RE.sub(lambda m: "X" * len(m.group(1)) + m.group(2), masked)
    return masked


def mask_pan(pan: str | None) -> str | None:
    if not pan:
        return pan
    cleaned = pan.strip().upper()
    if len(cleaned) == 10:
        return f"XXXXX{cleaned[5:9]}{cleaned[9]}"
    return "XXXXX*****"


def mask_gstin(gstin: str | None) -> str | None:
    if not gstin:
        return gstin
    cleaned = gstin.strip().upper()
    if len(cleaned) == 15:
        return f"{cleaned[:2]}XXXXX{cleaned[7:11]}{cleaned[11:]}"
    return "XX-MASKED-GSTIN"
