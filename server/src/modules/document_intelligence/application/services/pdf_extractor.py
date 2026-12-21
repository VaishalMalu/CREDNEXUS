"""Document Intelligence Extractor: PaddleOCR-VL-1.6 Primary + Explicit Fallback."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from crednexus.modules.document_intelligence.application.services.document_classifier import (
    classify_document,
)
from crednexus.modules.document_intelligence.application.services.document_extractors import (
    extract_aadhaar,
    extract_bank_statement,
    extract_financial_statement,
    extract_gst_registration,
    extract_gst_return,
    extract_itr,
    extract_pan,
    extract_udyam,
)
from crednexus.modules.document_intelligence.application.services.document_validator import (
    validate_aadhaar,
    validate_bank_statement,
    validate_gstin,
    validate_pan,
    validate_udyam,
)
from crednexus.modules.document_intelligence.application.services.paddle_ocr_adapter import (
    OCRBlock,
    OCRDocumentResult,
    OCRPageResult,
    get_paddle_ocr_adapter,
)
from crednexus.modules.document_intelligence.application.services.ingestion import (
    IngestionRouter,
)
from crednexus.modules.document_intelligence.domain.document_schemas import (
    DocumentProcessingState,
    FieldEvidence,
    ValidationResultItem,
)
from crednexus.shared.security.pii_masker import mask_pii
from crednexus.shared.security.prompt_injection_guard import scan_untrusted_text


def _compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_document_content(
    *,
    file_path: str | Path,
    doc_type: str,
    document_id: str = "DOC_UNASSIGNED",
    file_checksum: str | None = None,
) -> dict[str, Any]:
    """Run PaddleOCR-VL-1.6 extraction, classification, and deterministic validation."""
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
            "safe_preview": "Media verification recording stored.",
            "needs_manual_review": True,
            "review_reason": "Video/Audio KYC requires human Credit Officer review.",
            "structured_data": {},
            "field_evidence": [],
            "validation_results": [],
        }

    checksum = file_checksum or (_compute_sha256(path) if path.exists() else "")

    page_numbers = [1]
    if ext == ".pdf" and path.exists():
        try:
            import fitz

            with fitz.open(str(path)) as pdf_doc:
                page_numbers = list(range(1, max(1, len(pdf_doc)) + 1))
        except Exception:
            page_numbers = [1]

    router = IngestionRouter()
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
            blocks=[OCRBlock(text=r.text, bbox=b, confidence=r.confidence) for b in (r.bbox or [[]])[:1]],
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
        error_message=None if any(bool(r.text.strip()) for r in routed_pages) else "No text extracted.",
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
            "safe_preview": "",
            "needs_manual_review": True,
            "review_reason": ocr_res.error_message or "OCR processing failed.",
            "structured_data": {},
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
        model, evidences = extract_gst_registration(ocr_res, document_id=document_id, file_checksum=checksum)
        validations = validate_gstin(model)
        structured_data = model.model_dump()
    elif detected == "UDYAM_CERT":
        model, evidences = extract_udyam(ocr_res, document_id=document_id, file_checksum=checksum)
        validations = validate_udyam(model)
        structured_data = model.model_dump()
    elif detected == "BANK_STATEMENT":
        model, evidences = extract_bank_statement(ocr_res, document_id=document_id, file_checksum=checksum)
        validations = validate_bank_statement(model)
        structured_data = model.model_dump()
    elif detected == "GST_RETURN":
        model, evidences = extract_gst_return(ocr_res, document_id=document_id, file_checksum=checksum)
        structured_data = model.model_dump()
    elif detected == "ITR":
        model, evidences = extract_itr(ocr_res, document_id=document_id, file_checksum=checksum)
        structured_data = model.model_dump()
    elif detected in ("BALANCE_SHEET", "PROFIT_AND_LOSS", "FINANCIAL_STATEMENT"):
        model, evidences = extract_financial_statement(ocr_res, document_id=document_id, file_checksum=checksum)
        structured_data = model.model_dump()

    unreadable_pages = [p.page_number for p in ocr_res.pages if len(p.text.strip()) < 10]
    low_res_pages = [p.page_number for p in ocr_res.pages if p.low_resolution_warning]

    # Compute genuine average confidence only from blocks that actually reported confidence
    confs = [b.confidence for p in ocr_res.pages for b in p.blocks if b.confidence is not None]
    avg_conf = round(sum(confs) / len(confs), 3) if confs else None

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
        "ocr_confidence": avg_conf if avg_conf is not None else 0.0,
        "ocr_confidence_available": avg_conf is not None,
        "ocr_engine": ocr_res.ocr_engine,
        "model_version": ocr_res.model_version,
        "processing_time_ms": ocr_res.processing_time_ms,
        "fallback_used": ocr_res.fallback_used,
        "fallback_reason": ocr_res.fallback_reason,
        "prompt_injection_detected": not scan.is_safe,
        "matched_injection_rules": scan.matched_rules,
        "safe_preview": safe_preview,
        "needs_manual_review": proc_state in (
            DocumentProcessingState.NEEDS_REVIEW,
            DocumentProcessingState.UNSUPPORTED_DOCUMENT,
            DocumentProcessingState.PARTIAL,
        ),
        "review_reason": (
            "Document type mismatch"
            if classification.type_mismatch
            else ("Low resolution or unreadable pages" if (unreadable_pages or low_res_pages) else None)
        ),
        "classification": classification.model_dump(),
        "structured_data": structured_data,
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
