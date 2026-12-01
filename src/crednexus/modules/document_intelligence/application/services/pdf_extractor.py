"""Document Intelligence Extractor using PyMuPDF + Prompt-Injection Guard."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF

from crednexus.shared.security.pii_masker import mask_pii
from crednexus.shared.security.prompt_injection_guard import scan_untrusted_text


def extract_document_content(
    *,
    file_path: str | Path,
    doc_type: str,
) -> dict[str, Any]:
    """Extract text, page count, and key financial/identity tokens from PDF or text files."""
    path = Path(file_path)
    ext = path.suffix.lower()
    pages_text: list[str] = []

    if ext == ".pdf":
        with fitz.open(path) as doc:
            for page in doc:
                pages_text.append(page.get_text("text") or "")
    else:
        pages_text.append(path.read_text(encoding="utf-8", errors="replace"))

    full_text = "\n".join(pages_text)
    scan = scan_untrusted_text(full_text, raise_on_detect=False)
    safe_preview = mask_pii(scan.sanitized_text[:1500])

    # Deterministic regex extraction (never invents missing values)
    amounts = re.findall(r"(?:INR|Rs\.?|₹)\s*([\d,]+(?:\.\d{1,2})?)", full_text, re.I)
    periods = re.findall(r"(?:FY\s*\d{4}-\d{2,4}|\d{4}-\d{2})", full_text, re.I)

    unreadable_pages = [i + 1 for i, txt in enumerate(pages_text) if len(txt.strip()) < 20]
    confidence = 0.94 if not unreadable_pages else max(0.45, 0.94 - 0.1 * len(unreadable_pages))

    return {
        "doc_type": doc_type,
        "page_count": len(pages_text),
        "unreadable_pages": unreadable_pages,
        "ocr_confidence": round(confidence, 4),
        "prompt_injection_detected": not scan.is_safe,
        "matched_injection_rules": scan.matched_rules,
        "extracted_amounts_sample": amounts[:10],
        "reporting_periods": list(dict.fromkeys(periods))[:6],
        "safe_preview": safe_preview,
        "needs_manual_review": (not scan.is_safe) or bool(unreadable_pages),
    }
