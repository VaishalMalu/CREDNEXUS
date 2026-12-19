"""Comprehensive audit & edge-case regression suite for Document Intelligence."""

from __future__ import annotations

import concurrent.futures
from pathlib import Path

from crednexus.modules.document_intelligence.application.services.document_classifier import classify_document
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
    validate_gstin,
    validate_pan,
    validate_udyam,
)
from crednexus.modules.document_intelligence.application.services.ingestion import (
    IngestionConfig,
    IngestionRouter,
    PageCache,
)
from crednexus.modules.document_intelligence.application.services.ingestion.docling_worker import EnginePageOutput
from crednexus.modules.document_intelligence.application.services.ingestion.preflight import (
    PreflightResult,
    evaluate_preflight_text,
    extract_native_page,
)
from crednexus.modules.document_intelligence.application.services.paddle_ocr_adapter import (
    OCRBlock,
    OCRDocumentResult,
    OCRPageResult,
)
from crednexus.modules.document_intelligence.application.services.pdf_extractor import extract_document_content


def _ocr_doc(text: str) -> OCRDocumentResult:
    return OCRDocumentResult(
        success=True,
        ocr_engine="paddleocr",
        model_version="ingestion-v2",
        processing_time_ms=10.0,
        page_count=1,
        pages=[OCRPageResult(page_number=1, text=text, blocks=[OCRBlock(text=text, confidence=0.92)])],
    )


def test_zero_byte_and_corrupted_pdf(tmp_path: Path) -> None:
    empty_pdf = tmp_path / "empty.pdf"
    empty_pdf.write_bytes(b"")
    pre = extract_native_page(empty_pdf, 1)
    assert pre.passed is False

    corrupt_pdf = tmp_path / "corrupt.pdf"
    corrupt_pdf.write_bytes(b"%PDF-1.4\ngarbage-bytes-no-xref")
    pre_corrupt = extract_native_page(corrupt_pdf, 1)
    assert pre_corrupt.passed is False


def test_media_upload_returns_needs_review(tmp_path: Path) -> None:
    video = tmp_path / "kyc.mp4"
    video.write_bytes(b"fake-mp4")
    res = extract_document_content(file_path=video, doc_type="VIDEO_KYC", document_id="VID-1")
    assert res["processing_status"] == "NEEDS_REVIEW"
    assert res["needs_manual_review"] is True


def test_preflight_rejects_low_alnum_and_malformed_tables() -> None:
    noisy = "!!!! .... ---- **** #### $$$$ @@@@ " * 10
    assert evaluate_preflight_text(noisy).passed is False

    malformed_tables = [["a"], ["b", "c", "d"], ["e", "f", "g", "h", "i"]]
    good_text = "GSTR-3B Return Summary " + ("Taxable Value 100000 " * 10)
    assert evaluate_preflight_text(good_text, table_rows=malformed_tables).passed is False


def test_timeout_triggers_single_page_escalation() -> None:
    cfg = IngestionConfig(confidence_threshold=0.75, enable_escalation=True)

    def pre(_p: Path, _pg: int, **_kw: object) -> PreflightResult:
        return PreflightResult(passed=False, text="", reason="scanned")

    def paddle_timeout(_p: Path, _pg: int, **_kw: object) -> EnginePageOutput:
        return EnginePageOutput(text="", confidence=0.0, timed_out=True, error="paddle_timeout")

    def docling_ok(_p: Path, _pg: int, **_kw: object) -> EnginePageOutput:
        return EnginePageOutput(text="INCOME TAX DEPARTMENT PAN ABCDE1234F", confidence=0.90)

    router = IngestionRouter(config=cfg, preflight_fn=pre, docling_fn=docling_ok, paddle_fn=paddle_timeout)
    res = router.process_page(file_path=Path("pan.jpg"), doc_id="D1", doc_type="PAN", page_number=1, file_sha256="s1")
    assert res.escalated is True
    assert res.escalation_reason == "timeout"
    assert res.source_engine == "docling"


def test_concurrent_multi_page_processing(tmp_path: Path) -> None:
    cfg = IngestionConfig(max_workers=4, cache_dir=str(tmp_path))

    def pre(_p: Path, pg: int, **_kw: object) -> PreflightResult:
        return PreflightResult(passed=True, text=f"Page {pg} " + ("GSTR-3B Taxable 50000 " * 10), confidence=0.98)

    router = IngestionRouter(config=cfg, preflight_fn=pre)
    results = router.process_document(file_path=Path("multi.pdf"), doc_id="M1", doc_type="GST_RETURN", page_numbers=[1, 2, 3, 4])
    assert [r.page for r in results] == [1, 2, 3, 4]
    assert all(r.source_engine == "native_text" for r in results)


def test_all_document_extractors_and_validators() -> None:
    # PAN
    pan_m, _ = extract_pan(_ocr_doc("INCOME TAX DEPARTMENT\nPermanent Account Number\nABCDE1234F\n01/05/1995"), document_id="D1", file_checksum="c1")
    assert pan_m.pan_number == "ABCDE1234F"
    assert validate_pan(pan_m)[0].status == "PASS"

    # Aadhaar (masked)
    aad_m, _ = extract_aadhaar(_ocr_doc("UIDAI\nAadhaar\n1234 5678 9012"), document_id="D2", file_checksum="c2")
    assert validate_aadhaar(aad_m)[0].status == "PASS"

    # GST Registration
    gst_m, _ = extract_gst_registration(_ocr_doc("Certificate of Registration\nGSTIN 27ABCDE1234F1Z5\nLegal Name: ACME"), document_id="D3", file_checksum="c3")
    assert gst_m.gstin == "27ABCDE1234F1Z5"
    assert validate_gstin(gst_m)[0].status == "PASS"

    # Udyam
    udy_m, _ = extract_udyam(_ocr_doc("Udyam Registration Certificate\nUDYAM-PY-03-0060371\nSIDANEX"), document_id="D4", file_checksum="c4")
    assert udy_m.udyam_number == "UDYAM-PY-03-0060371"
    assert validate_udyam(udy_m)[0].status == "PASS"

    # GST Return, Bank Statement, ITR, Financial Statement
    assert extract_gst_return(_ocr_doc("GSTR-3B Taxable Value 100000"), document_id="D5", file_checksum="c5")[0] is not None
    assert extract_bank_statement(_ocr_doc("Statement of Account\nOpening Balance 10000\nClosing Balance 25000"), document_id="D6", file_checksum="c6")[0] is not None
    assert extract_itr(_ocr_doc("Indian Income Tax Return\nAssessment Year 2025-26\nGross Total Income 1200000"), document_id="D7", file_checksum="c7")[0] is not None
    assert extract_financial_statement(_ocr_doc("Balance Sheet\nTotal Assets 5000000\nTotal Liabilities 5000000"), document_id="D8", file_checksum="c8")[0] is not None


def test_wrong_document_classification() -> None:
    cls = classify_document(full_text="Udyam Registration Certificate UDYAM-PY-03-0060371", user_selected_doc_type="GST_REGISTRATION")
    assert cls.detected_doc_type == "UDYAM_CERT"
    assert cls.type_mismatch is True
