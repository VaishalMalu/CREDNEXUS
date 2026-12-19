"""Unit tests for the modular MSME document ingestion pipeline."""

from __future__ import annotations

from pathlib import Path

from crednexus.modules.document_intelligence.application.services.ingestion import (
    IngestionConfig,
    IngestionRouter,
    PageCache,
    select_primary_engine,
)
from crednexus.modules.document_intelligence.application.services.ingestion.docling_worker import EnginePageOutput
from crednexus.modules.document_intelligence.application.services.ingestion.preflight import (
    PreflightResult,
    evaluate_preflight_text,
)


def test_preflight_fast_path_skips_ocr() -> None:
    text = (
        "GSTR-3B Return Summary for GSTIN 27ABCDE1234F1Z5. "
        "Total Taxable Value 1500000, CGST 135000, SGST 135000. "
        "Filed on 20-05-2025."
    )
    pre = evaluate_preflight_text(text, table_rows=[["Tax", "Amount"], ["CGST", "135000"]])
    assert pre.passed is True
    assert pre.confidence >= 0.95


def test_job_routing_splits_docling_and_paddle() -> None:
    assert select_primary_engine("GST_RETURN", "gstr3b.pdf") == "docling"
    assert select_primary_engine("BALANCE_SHEET", "bs.pdf") == "docling"
    assert select_primary_engine("PAN", "pan.pdf") == "paddleocr"
    assert select_primary_engine("AADHAAR", "aadhaar.jpg") == "paddleocr"


def test_quality_gated_escalation_and_aadhaar_redaction(tmp_path: Path) -> None:
    cfg = IngestionConfig(confidence_threshold=0.75, cache_dir=str(tmp_path), redaction_salt="test-salt")
    calls: list[str] = []

    def preflight(_path: Path, _page: int, **_kw: object) -> PreflightResult:
        return PreflightResult(passed=False, text="", reason="scanned")

    def docling(_path: Path, _page: int, **_kw: object) -> EnginePageOutput:
        calls.append("docling")
        return EnginePageOutput(text="low conf", confidence=0.40)

    def paddle(_path: Path, _page: int, **_kw: object) -> EnginePageOutput:
        calls.append("paddle")
        return EnginePageOutput(
            text="UIDAI Aadhaar 1234 5678 9012 Name: Ramesh",
            confidence=0.91,
            bbox=[[10.0, 20.0, 100.0, 40.0]],
        )

    router = IngestionRouter(config=cfg, preflight_fn=preflight, docling_fn=docling, paddle_fn=paddle)
    res = router.process_page(
        file_path=Path("doc.pdf"),
        doc_id="DOC-1",
        doc_type="GST_RETURN",
        page_number=1,
        file_sha256="abc123",
    )

    assert calls == ["docling", "paddle"]
    assert res.escalated is True
    assert res.source_engine == "paddleocr"

    contract = res.to_dict()
    assert set(contract.keys()) == {
        "doc_id",
        "page",
        "sha256",
        "source_engine",
        "confidence",
        "text",
        "table_rows",
        "bbox",
    }

    # Second call hits SHA-256 cache without invoking engines, and cached text is redacted
    cached = router.process_page(
        file_path=Path("doc.pdf"),
        doc_id="DOC-1",
        doc_type="GST_RETURN",
        page_number=1,
        file_sha256="abc123",
    )
    assert cached.cache_hit is True
    assert "1234 5678 9012" not in cached.text
    assert "AADHAAR_SHA256:" in cached.text
    assert calls == ["docling", "paddle"]
