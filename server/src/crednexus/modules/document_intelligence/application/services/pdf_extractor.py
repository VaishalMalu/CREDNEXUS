"""Document Intelligence Extractor: PyMuPDF + Extensible Tesseract OCR + Type Verification."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

from PIL import Image

try:
    import pymupdf  # type: ignore
except Exception:
    pymupdf = None

from crednexus.modules.document_intelligence.domain.schemas import SourceLineagePointer
from crednexus.shared.security.pii_masker import mask_pii
from crednexus.shared.security.prompt_injection_guard import scan_untrusted_text

DOC_TYPE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "BANK_STATEMENT": ("bank", "statement", "account", "ifsc", "debit", "credit", "balance", "neft", "rtgs", "upi", "txn"),
    "GST_RETURN": ("gst", "gstin", "gstr", "taxable", "cgst", "sgst", "igst", "itc", "outward"),
    "ITR": ("itr", "income tax", "assessment year", "gross", "total income", "acknowledgement", "pan"),
    "FINANCIAL_STATEMENT": ("balance sheet", "profit", "loss", "revenue", "ebitda", "assets", "liabilities", "net worth"),
    "KYC_PAN": ("permanent account", "income tax", "pan", "aadhaar", "dob", "father"),
    "UDYAM_CERT": ("udyam", "msme", "enterprise", "nic", "micro", "small", "medium"),
}


def _tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


def _ocr_image(image: Image.Image) -> tuple[str, str]:
    if _tesseract_available():
        try:
            import pytesseract

            text = pytesseract.image_to_string(image)
            return text, "pytesseract"
        except Exception:
            pass
    return "", "ocr_binary_unavailable"


def extract_document_content(
    *,
    file_path: str | Path,
    doc_type: str,
) -> dict[str, Any]:
    """Extract text via PyMuPDF / Tesseract OCR and verify document type match."""
    path = Path(file_path)
    ext = path.suffix.lower()
    pages_text: list[str] = []
    ocr_engine = "pymupdf_text"

    if ext in (".webm", ".mp4", ".wav"):
        return {
            "doc_type": doc_type,
            "doc_type_match": True,
            "page_count": 1,
            "unreadable_pages": [],
            "ocr_confidence": 1.0,
            "ocr_engine": "media_upload",
            "prompt_injection_detected": False,
            "matched_injection_rules": [],
            "extracted_amounts_sample": [],
            "reporting_periods": [],
            "safe_preview": "Media verification recording stored.",
            "needs_manual_review": True,
            "review_reason": "Video/Audio KYC requires human Credit Officer review.",
        }

    if ext == ".pdf":
        if pymupdf is None:
            ocr_engine = "pymupdf_unavailable_manual_required"
            pages_text.append("")
        else:
            with pymupdf.open(path) as doc:
                for page in doc:
                    txt = page.get_text("text") or ""
                    if len(txt.strip()) < 20:
                        pix = page.get_pixmap(dpi=150)
                        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                        ocr_txt, eng = _ocr_image(img)
                        if ocr_txt.strip():
                            txt = ocr_txt
                            ocr_engine = eng
                    pages_text.append(txt)
    elif ext in (".png", ".jpg", ".jpeg"):
        with Image.open(path) as img:
            txt, ocr_engine = _ocr_image(img)
            pages_text.append(txt)
    else:
        ocr_engine = "plain_text_csv"
        pages_text.append(path.read_text(encoding="utf-8", errors="replace"))

    full_text = "\n".join(pages_text)
    scan = scan_untrusted_text(full_text, raise_on_detect=False)
    safe_preview = mask_pii(scan.sanitized_text[:1500])

    amounts = re.findall(r"(?:INR|Rs\.?|₹)\s*([\d,]+(?:\.\d{1,2})?)", full_text, re.I)
    periods = re.findall(r"(?:FY\s*\d{4}-\d{2,4}|\d{4}-\d{2})", full_text, re.I)
    unreadable_pages = [i + 1 for i, txt in enumerate(pages_text) if len(txt.strip()) < 20]

    # Structured Indian MSME field extraction
    gstins = sorted(set(re.findall(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b", full_text)))
    udyam_nums = sorted(set(re.findall(r"\bUDYAM-[A-Z]{2}-\d{2}-\d{7}\b", full_text, re.I)))
    raw_pans = re.findall(r"\b[A-Z]{5}\d{4}[A-Z]\b", full_text)
    masked_pans = sorted({f"{p[:2]}****{p[-2:]}" for p in raw_pans})
    ifsc_codes = sorted(set(re.findall(r"\b[A-Z]{4}0[A-Z0-9]{6}\b", full_text)))
    ay_matches = sorted(set(re.findall(r"(?:AY|Assessment Year)[:\s]*(\d{4}-\d{2,4})", full_text, re.I)))

    def _extract_labeled_inr(label_pattern: str) -> float | None:
        m = re.search(rf"{label_pattern}[^\n]{{0,40}}(?:INR|Rs\.?|₹)\s*([\d,]+(?:\.\d{{1,2}})?)", full_text, re.I)
        if not m:
            return None
        try:
            return float(m.group(1).replace(",", ""))
        except ValueError:
            return None

    structured_fields: dict[str, Any] = {
        "gstins": gstins,
        "udyam_numbers": [u.upper() for u in udyam_nums],
        "pans_masked": masked_pans,
        "ifsc_codes": ifsc_codes,
        "assessment_years": ay_matches,
        "turnover_or_receipts_inr": _extract_labeled_inr(r"(?:Gross Turnover|Gross Receipts|Outward Taxable Supplies)"),
        "ebitda_inr": _extract_labeled_inr(r"EBITDA"),
        "net_worth_inr": _extract_labeled_inr(r"(?:Tangible Net Worth|Net Worth)"),
        "closing_balance_inr": _extract_labeled_inr(r"Closing Balance"),
    }
    if ext == ".csv":
        csv_lines = [ln for ln in full_text.splitlines() if ln.strip()]
        structured_fields["csv_row_count"] = max(0, len(csv_lines) - 1)
        structured_fields["csv_headers"] = [h.strip() for h in csv_lines[0].split(",")] if csv_lines else []

    # Verify extracted text matches declared document type
    expected_kws = DOC_TYPE_KEYWORDS.get(doc_type, ())
    lower_text = full_text.lower()
    matched_kws = [kw for kw in expected_kws if kw in lower_text]
    doc_type_match = True
    review_reason: str | None = None

    if ocr_engine == "ocr_binary_unavailable":
        confidence = 0.20
        doc_type_match = False
        review_reason = "Image uploaded without Tesseract OCR binary installed; flagged for manual officer verification."
    elif unreadable_pages and len(unreadable_pages) == len(pages_text):
        confidence = 0.25
        doc_type_match = False
        review_reason = f"No readable text extracted for {doc_type}; flagged for manual review."
    elif expected_kws and len(matched_kws) == 0:
        confidence = 0.28
        doc_type_match = False
        review_reason = f"Document content does not match declared type '{doc_type}' (0 domain keywords matched)."
    else:
        confidence = 0.94 if not unreadable_pages else max(0.55, 0.94 - 0.1 * len(unreadable_pages))

    needs_review = (not scan.is_safe) or bool(unreadable_pages) or (not doc_type_match)
    doc_ref = path.name
    field_lineage = {
        k: SourceLineagePointer(
            source_doc_id=doc_ref,
            page_number=1,
            confidence_score=round(confidence, 4),
        ).model_dump()
        for k, v in structured_fields.items()
        if v not in (None, [], "")
    }

    return {
        "doc_type": doc_type,
        "doc_type_match": doc_type_match,
        "matched_domain_keywords": matched_kws[:6],
        "page_count": len(pages_text),
        "unreadable_pages": unreadable_pages,
        "ocr_confidence": round(confidence, 4),
        "ocr_engine": ocr_engine,
        "prompt_injection_detected": not scan.is_safe,
        "matched_injection_rules": scan.matched_rules,
        "extracted_amounts_sample": amounts[:10],
        "reporting_periods": list(dict.fromkeys(periods))[:6],
        "structured_fields": structured_fields,
        "field_lineage": field_lineage,
        "safe_preview": safe_preview,
        "needs_manual_review": needs_review,
        "review_reason": review_reason,
    }
