"""Document Intelligence Extractor: PaddleOCR-VL-1.6 Ingestion Router + Structured Fields."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from infrastructure.security.pii_masker import mask_pii
from infrastructure.security.prompt_injection_guard import scan_untrusted_text
from modules.document_intelligence.application.services.document_classifier import (
    classify_document,
)
from modules.document_intelligence.application.services.document_extractors import (
    extract_aadhaar,
    extract_bank_statement,
    extract_financial_statement,
    extract_gst_registration,
    extract_gst_return,
    extract_itr,
    extract_pan,
    extract_udyam,
)
from modules.document_intelligence.application.services.document_validator import (
    validate_aadhaar,
    validate_bank_statement,
    validate_gstin,
    validate_pan,
    validate_udyam,
)
from modules.document_intelligence.application.services.ingestion import (
    IngestionConfig,
    IngestionRouter,
    PageCache,
)
from modules.document_intelligence.application.services.paddle_ocr_adapter import (
    OCRBlock,
    OCRDocumentResult,
    OCRPageResult,
)
from modules.document_intelligence.domain.document_schemas import (
    DocumentProcessingState,
    FieldEvidence,
    ValidationResultItem,
)
from modules.document_intelligence.domain.schemas import SourceLineagePointer

_PLAIN_TEXT_EXTS = {".txt", ".csv", ".json", ".md"}
_SHARED_PAGE_CACHE = PageCache()


def _compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _extract_summary_fields(
    *,
    full_text: str,
    path: Path,
    ext: str,
    confidence: float,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]], list[str], list[str]]:
    """Extract normalized MSME summary fields and field-level lineage pointers."""
    amounts = re.findall(r"(?:INR|Rs\.?|₹)\s*([\d,]+(?:\.\d{1,2})?)", full_text, re.I)
    periods = re.findall(r"(?:FY\s*\d{4}-\d{2,4}|\d{4}-\d{2})", full_text, re.I)

    gstins = sorted(set(re.findall(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b", full_text)))
    udyam_nums = sorted(set(re.findall(r"\bUDYAM-[A-Z]{2}-\d{2}-\d{7}\b", full_text, re.I)))
    raw_pans = re.findall(r"\b[A-Z]{5}\d{4}[A-Z]\b", full_text)
    masked_pans = sorted({f"{p[:2]}****{p[-2:]}" for p in raw_pans})
    ifsc_codes = sorted(set(re.findall(r"\b[A-Z]{4}0[A-Z0-9]{6}\b", full_text)))
    ay_matches = sorted(
        set(re.findall(r"(?:AY|Assessment Year)[:\s]*(\d{4}-\d{2,4})", full_text, re.I))
    )

    def _extract_labeled_inr(label_pattern: str) -> float | None:
        match = re.search(
            rf"{label_pattern}[^\n]{{0,40}}(?:INR|Rs\.?|₹)\s*([\d,]+(?:\.\d{{1,2}})?)",
            full_text,
            re.I,
        )
        if not match:
            return None
        try:
            return float(match.group(1).replace(",", ""))
        except ValueError:
            return None

    structured_fields: dict[str, Any] = {
        "gstins": gstins,
        "udyam_numbers": [u.upper() for u in udyam_nums],
        "pans_masked": masked_pans,
        "ifsc_codes": ifsc_codes,
        "assessment_years": ay_matches,
        "turnover_or_receipts_inr": _extract_labeled_inr(
            r"(?:Gross Turnover|Gross Receipts|Outward Taxable Supplies)"
        ),
        "ebitda_inr": _extract_labeled_inr(r"EBITDA"),
        "net_worth_inr": _extract_labeled_inr(r"(?:Tangible Net Worth|Net Worth)"),
        "closing_balance_inr": _extract_labeled_inr(r"Closing Balance"),
    }
    if ext == ".csv":
        csv_lines = [ln for ln in full_text.splitlines() if ln.strip()]
        structured_fields["csv_row_count"] = max(0, len(csv_lines) - 1)
        structured_fields["csv_headers"] = (
            [h.strip() for h in csv_lines[0].split(",")] if csv_lines else []
        )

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
    return structured_fields, field_lineage, amounts[:10], list(dict.fromkeys(periods))[:6]


def extract_document_content(
    *,
    file_path: str | Path,
    doc_type: str,
    document_id: str = "DOC_UNASSIGNED",
    file_checksum: str | None = None,
) -> dict[str, Any]:
    """Run routed OCR/text extraction, classification, and deterministic validation."""
    path = Path(file_path)
    ext = path.suffix.lower()

    if ext in (".webm", ".mp4", ".wav"):
        return {
            "doc_type": doc_type,
            "doc_type_match": True,
            "processing_status": DocumentProcessingState.NEEDS_REVIEW.value,
            "page_count": 1,
            "unreadable_pages": [],
            "ocr_confidence": 1.0,
            "ocr_engine": "media_upload",
            "model_version": "n/a",
            "processing_time_ms": 0.0,
            "prompt_injection_detected": False,
            "matched_injection_rules": [],
            "extracted_amounts_sample": [],
            "reporting_periods": [],
            "safe_preview": "Media verification recording stored.",
            "needs_manual_review": True,
            "review_reason": "Video/Audio KYC requires human Credit Officer review.",
            "structured_data": {},
            "structured_fields": {},
            "field_lineage": {},
            "field_evidence": [],
            "validation_results": [],
        }

    checksum = file_checksum or (_compute_sha256(path) if path.exists() else "")

    if ext in _PLAIN_TEXT_EXTS and path.exists():
        raw_text = path.read_text(encoding="utf-8", errors="replace")
        ocr_res = OCRDocumentResult(
            success=bool(raw_text.strip()),
            ocr_engine="plain_text_csv",
            model_version="native",
            processing_time_ms=0.0,
            page_count=1,
            pages=[OCRPageResult(page_number=1, text=raw_text)],
            error_message=None if raw_text.strip() else "Empty text file.",
        )
    else:
        page_numbers = [1]
        if ext == ".pdf" and path.exists():
            try:
                import fitz

                with fitz.open(str(path)) as pdf_doc:
                    page_numbers = list(range(1, max(1, len(pdf_doc)) + 1))
            except Exception:
                page_numbers = [1]

        ingestion_cfg = IngestionConfig.from_env()
        router = IngestionRouter(
            config=ingestion_cfg,
            cache=PageCache(ingestion_cfg.cache_dir) if ingestion_cfg.cache_dir else _SHARED_PAGE_CACHE,
        )
        routed_pages = router.process_document(
            file_path=path,
            doc_id=document_id,
            doc_type=doc_type,
            page_numbers=page_numbers,
        )
        ocr_pages = [
            OCRPageResult(
                page_number=r.page,
                text=r.text,
                blocks=[
                    OCRBlock(text=r.text, bbox=b, confidence=r.confidence)
                    for b in (r.bbox or [[]])[:1]
                ],
                tables=[{"rows": r.table_rows}] if r.table_rows else [],
            )
            for r in routed_pages
        ]
        engines = sorted({r.source_engine for r in routed_pages})
        ocr_res = OCRDocumentResult(
            success=any(bool(r.text.strip()) for r in routed_pages),
            ocr_engine="+".join(engines) if engines else "none",
            model_version="ingestion-v2",
            processing_time_ms=round(sum(r.latency_ms for r in routed_pages), 2),
            page_count=len(routed_pages),
            pages=ocr_pages,
            fallback_used=any(r.escalated for r in routed_pages),
            fallback_reason=next((r.escalation_reason for r in routed_pages if r.escalated), None),
            error_message=(
                None if any(bool(r.text.strip()) for r in routed_pages) else "No text extracted."
            ),
        )

    if not ocr_res.success:
        return {
            "doc_type": doc_type,
            "doc_type_match": False,
            "processing_status": DocumentProcessingState.FAILED.value,
            "page_count": ocr_res.page_count,
            "unreadable_pages": [],
            "ocr_confidence": 0.0,
            "ocr_engine": ocr_res.ocr_engine,
            "model_version": ocr_res.model_version,
            "processing_time_ms": ocr_res.processing_time_ms,
            "fallback_used": ocr_res.fallback_used,
            "fallback_reason": ocr_res.fallback_reason,
            "error_message": ocr_res.error_message,
            "prompt_injection_detected": False,
            "matched_injection_rules": [],
            "extracted_amounts_sample": [],
            "reporting_periods": [],
            "safe_preview": "",
            "needs_manual_review": True,
            "review_reason": ocr_res.error_message or "OCR processing failed.",
            "structured_data": {},
            "structured_fields": {},
            "field_lineage": {},
            "field_evidence": [],
            "validation_results": [],
        }

    full_text = "\n".join(p.text for p in ocr_res.pages)
    scan = scan_untrusted_text(full_text, raise_on_detect=False)
    safe_preview = mask_pii(scan.sanitized_text[:1500])

    classification = classify_document(full_text=full_text, user_selected_doc_type=doc_type)
    detected = classification.detected_doc_type

    structured_data: dict[str, Any] = {}
    evidences: list[FieldEvidence] = []
    validations: list[ValidationResultItem] = []

    if detected == "PAN":
        model, evidences = extract_pan(ocr_res, document_id=document_id, file_checksum=checksum)
        validations = validate_pan(model)
        structured_data = model.model_dump()
    elif detected == "AADHAAR":
        model, evidences = extract_aadhaar(ocr_res, document_id=document_id, file_checksum=checksum)
        validations = validate_aadhaar(model)
        structured_data = model.model_dump()
    elif detected == "GST_REGISTRATION":
        model, evidences = extract_gst_registration(
            ocr_res, document_id=document_id, file_checksum=checksum
        )
        validations = validate_gstin(model)
        structured_data = model.model_dump()
    elif detected == "UDYAM_CERT":
        model, evidences = extract_udyam(ocr_res, document_id=document_id, file_checksum=checksum)
        validations = validate_udyam(model)
        structured_data = model.model_dump()
    elif detected == "BANK_STATEMENT":
        model, evidences = extract_bank_statement(
            ocr_res, document_id=document_id, file_checksum=checksum
        )
        validations = validate_bank_statement(model)
        structured_data = model.model_dump()
    elif detected == "GST_RETURN":
        model, evidences = extract_gst_return(
            ocr_res, document_id=document_id, file_checksum=checksum
        )
        structured_data = model.model_dump()
    elif detected == "ITR":
        model, evidences = extract_itr(ocr_res, document_id=document_id, file_checksum=checksum)
        structured_data = model.model_dump()
    elif detected in ("BALANCE_SHEET", "PROFIT_AND_LOSS", "FINANCIAL_STATEMENT"):
        model, evidences = extract_financial_statement(
            ocr_res, document_id=document_id, file_checksum=checksum
        )
        structured_data = model.model_dump()

    unreadable_pages = [p.page_number for p in ocr_res.pages if len(p.text.strip()) < 10]
    low_res_pages = [p.page_number for p in ocr_res.pages if p.low_resolution_warning]

    # Compute genuine average confidence only from blocks that actually reported confidence
    confs = [b.confidence for p in ocr_res.pages for b in p.blocks if b.confidence is not None]
    if confs:
        avg_conf: float | None = round(sum(confs) / len(confs), 3)
    elif ocr_res.ocr_engine == "plain_text_csv" and not unreadable_pages:
        avg_conf = 0.94
    else:
        avg_conf = None

    effective_conf = avg_conf if avg_conf is not None else 0.0
    structured_fields, field_lineage, amounts_sample, periods = _extract_summary_fields(
        full_text=full_text,
        path=path,
        ext=ext,
        confidence=effective_conf,
    )

    if classification.classification_status == "UNSUPPORTED":
        proc_state = DocumentProcessingState.UNSUPPORTED_DOCUMENT
    elif classification.type_mismatch or unreadable_pages or low_res_pages or (not scan.is_safe):
        proc_state = DocumentProcessingState.NEEDS_REVIEW
    else:
        proc_state = DocumentProcessingState.COMPLETED

    return {
        "doc_type": doc_type,
        "detected_doc_type": detected,
        "doc_type_match": not classification.type_mismatch,
        "processing_status": proc_state.value,
        "page_count": ocr_res.page_count,
        "unreadable_pages": unreadable_pages,
        "low_resolution_pages": low_res_pages,
        "ocr_confidence": effective_conf,
        "ocr_confidence_available": avg_conf is not None,
        "ocr_engine": ocr_res.ocr_engine,
        "model_version": ocr_res.model_version,
        "processing_time_ms": ocr_res.processing_time_ms,
        "fallback_used": ocr_res.fallback_used,
        "fallback_reason": ocr_res.fallback_reason,
        "prompt_injection_detected": not scan.is_safe,
        "matched_injection_rules": scan.matched_rules,
        "extracted_amounts_sample": amounts_sample,
        "reporting_periods": periods,
        "safe_preview": safe_preview,
        "needs_manual_review": proc_state
        in (
            DocumentProcessingState.NEEDS_REVIEW,
            DocumentProcessingState.UNSUPPORTED_DOCUMENT,
            DocumentProcessingState.PARTIAL,
        ),
        "review_reason": (
            "Document type mismatch"
            if classification.type_mismatch
            else (
                "Low resolution or unreadable pages"
                if (unreadable_pages or low_res_pages)
                else None
            )
        ),
        "classification": classification.model_dump(),
        "structured_data": structured_data,
        "structured_fields": structured_fields,
        "field_lineage": field_lineage,
        "field_evidence": [e.model_dump() for e in evidences],
        "validation_results": [v.model_dump() for v in validations],
        "pages": [
            {
                "page_number": p.page_number,
                "image_width": p.image_width,
                "image_height": p.image_height,
                "low_resolution_warning": p.low_resolution_warning,
                "block_count": len(p.blocks),
                "table_count": len(p.tables),
            }
            for p in ocr_res.pages
        ],
    }
