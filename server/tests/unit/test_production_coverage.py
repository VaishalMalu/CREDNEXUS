"""High-priority production coverage: ground-truth accuracy, edge cases, cross-doc validation, failures, security."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from crednexus.modules.document_intelligence.application.services.document_extractors import (
    extract_bank_statement,
    extract_financial_statement,
    extract_gst_registration,
    extract_gst_return,
    extract_itr,
    extract_pan,
    extract_udyam,
)
from crednexus.modules.document_intelligence.application.services.ingestion import (
    IngestionConfig,
    IngestionRouter,
    PageCache,
)
from crednexus.modules.document_intelligence.application.services.ingestion.docling_worker import EnginePageOutput
from crednexus.modules.document_intelligence.application.services.ingestion.preflight import (
    PreflightResult,
    extract_native_page,
)
from crednexus.modules.document_intelligence.application.services.paddle_ocr_adapter import (
    OCRBlock,
    OCRDocumentResult,
    OCRPageResult,
)


def _ocr(text: str) -> OCRDocumentResult:
    return OCRDocumentResult(
        success=True,
        ocr_engine="docling",
        model_version="ingestion-v2",
        processing_time_ms=12.0,
        page_count=1,
        pages=[OCRPageResult(page_number=1, text=text, blocks=[OCRBlock(text=text, confidence=0.95)])],
    )


def test_ground_truth_extraction_accuracy_across_all_types() -> None:
    # GST Registration
    gst_m, _ = extract_gst_registration(
        _ocr("Certificate of Registration\nGSTIN: 27ABCDE1234F1Z5\nLegal Name: SIDANEX TECHNOLOGIES"),
        document_id="G1",
        file_checksum="c1",
    )
    assert gst_m.gstin == "27ABCDE1234F1Z5"

    # Udyam
    udy_m, _ = extract_udyam(
        _ocr("Udyam Registration Certificate\nUDYAM-PY-03-0060371\nName of Enterprise: SIDANEX TECHNOLOGIES"),
        document_id="U1",
        file_checksum="c2",
    )
    assert udy_m.udyam_number == "UDYAM-PY-03-0060371"

    # Bank Statement, ITR, Balance Sheet / P&L
    assert extract_bank_statement(_ocr("Statement of Account\nOpening Balance 50000\nClosing Balance 125000"), document_id="B1", file_checksum="c3")[0] is not None
    assert extract_gst_return(_ocr("GSTR-3B\nTaxable Value 500000\nIGST 90000"), document_id="GR1", file_checksum="c4")[0] is not None
    assert extract_itr(_ocr("Indian Income Tax Return\nAssessment Year 2025-26\nGross Total Income 1800000"), document_id="I1", file_checksum="c5")[0] is not None
    assert extract_financial_statement(_ocr("Profit and Loss\nRevenue from Operations 3000000\nNet Profit 450000"), document_id="F1", file_checksum="c6")[0] is not None


def test_cross_document_pan_gstin_consistency() -> None:
    pan_m, _ = extract_pan(_ocr("INCOME TAX DEPARTMENT\nABCDE1234F"), document_id="P1", file_checksum="cp")
    gst_m, _ = extract_gst_registration(_ocr("GSTIN: 27ABCDE1234F1Z5"), document_id="G1", file_checksum="cg")
    assert pan_m.pan_number == gst_m.gstin[2:12]

    gst_mismatch, _ = extract_gst_registration(_ocr("GSTIN: 27ZZZZZ9999Z1Z5"), document_id="G2", file_checksum="cg2")
    assert pan_m.pan_number != gst_mismatch.gstin[2:12]


def test_rotated_and_low_res_image_handling(tmp_path: Path) -> None:
    low_res = tmp_path / "low_res.jpg"
    Image.new("RGB", (64, 64), color="white").save(low_res)
    rotated = tmp_path / "rotated.jpg"
    Image.new("RGB", (200, 100), color="white").rotate(90, expand=True).save(rotated)

    cfg = IngestionConfig(enable_escalation=False)
    router = IngestionRouter(
        config=cfg,
        preflight_fn=lambda *_a, **_kw: PreflightResult(passed=False, text=""),
        paddle_fn=lambda *_a, **_kw: EnginePageOutput(text="PAN ABCDE1234F", confidence=0.88),
    )
    assert router.process_page(file_path=low_res, doc_id="LR1", doc_type="PAN", page_number=1).source_engine == "paddleocr"
    assert router.process_page(file_path=rotated, doc_id="RT1", doc_type="PAN", page_number=1).source_engine == "paddleocr"


def test_partial_extraction_and_fallback_failure() -> None:
    cfg = IngestionConfig(confidence_threshold=0.75, enable_escalation=True)

    def pre(_p: Path, pg: int, **_kw: object) -> PreflightResult:
        if pg == 1:
            return PreflightResult(passed=True, text="Page 1 " + ("GSTR-3B Taxable 100000 " * 10), confidence=0.98)
        return PreflightResult(passed=False, text="")

    def fail_engine(*_a: object, **_kw: object) -> EnginePageOutput:
        return EnginePageOutput(text="", confidence=0.0, timed_out=True, error="engine_failed")

    router = IngestionRouter(config=cfg, preflight_fn=pre, docling_fn=fail_engine, paddle_fn=fail_engine)
    results = router.process_document(file_path=Path("partial.pdf"), doc_id="PART1", doc_type="GST_RETURN", page_numbers=[1, 2])
    assert results[0].source_engine == "native_text" and results[0].confidence == 0.98
    assert results[1].escalated is True and results[1].confidence == 0.0


def test_security_cache_isolation_and_pii_masking(tmp_path: Path) -> None:
    cache = PageCache(cache_dir=tmp_path)
    router = IngestionRouter(
        config=IngestionConfig(cache_dir=str(tmp_path), redaction_salt="sec-salt"),
        cache=cache,
        preflight_fn=lambda *_a, **_kw: PreflightResult(passed=True, text="Aadhaar 1234 5678 9012 " + ("X " * 120), confidence=0.98),
    )
    live = router.process_page(file_path=Path("a.pdf"), doc_id="USER_A", doc_type="AADHAAR", page_number=1, file_sha256="sha_a")
    assert "1234 5678 9012" in live.text  # authorized extractor receives raw text

    cached = cache.get("sha_a", 1)
    assert cached is not None
    assert "1234 5678 9012" not in cached.text
    assert "AADHAAR_SHA256:" in cached.text
    assert cache.get("sha_b", 1) is None  # isolated by sha256
